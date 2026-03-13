import os
import tempfile
import shutil
import time
import logging
import traceback
import pdfplumber
import re
import sys
import win32com.client
import json
import pycld2 as cld2
import copy
import textdistance
import polars as pl
import ast
from typing import Dict
from operator import itemgetter
from utils import extract_pages_from_pdf, check_empty_str, convert_full_date_format_to_datetime, correct_cid_char_pattern, keep_visible_lines
from anytree import AnyNode, RenderTree, Walker, PreOrderIter
from anytree.exporter import DictExporter, JsonExporter
from anytree.importer import JsonImporter
from datetime import datetime, timedelta
from collections import defaultdict
from providers import RtDbConnector, SrpeDevDoc
from providers import DOC_TYPE_TRANSACTIONS, DOC_TYPE_PRICE_LIST 
from providers import REMARK_PARSER_TEXT, REMARK_PARSER_WORD, PATTERN_CLEAR_CID_CHAR, FILE_CONV_STATUS_ERROR, FILE_CONV_STATUS_COMPLETE
from providers import (
    REGEX_UNIT_BLOCK_FLOOR_FLAT_01, REGEX_UNIT_FLOOR_FLAT_01, REGEX_UNIT_BLOCK_FLAT_01, 
    REGEX_VALUE_BASED_CASH, REGEX_VALUE_BASED_PERCENT, REGEX_CDATE_EARLYSETTLE_PPLAN_01, REGEX_CDATE_EARLYSETTLE_PPLAN_02,
    REGEX_UNIT_ONLY_01
)
from providers.constant_sales_managers import * 
from .base_doc_parser import BaseDocParser
from .srpe_text_parser import SrpeTextParser
from .pseudo_word import PseudoWordDoc
from utils import ( parse_block_from_table, parse_flat_from_table, parse_floor_from_table, 
    clean_completion_day, clean_early_settle_amount, clean_payment_plan )

from .srpe_document_parser_pl_cfg_common import *
from .srpe_document_parser_pl_cfg_bullet import *
from .srpe_document_parser_pl_cfg_level import *
from .srpe_document_parser_pl_cfg_date import *
from .srpe_document_parser_pl_cfg_plan import *
from .srpe_document_parser_pl_cfg_text_join import *
from .srpe_document_parser_pl_cfg_text_replace import *
from .srpe_document_parser_pl_cfg_unit import *
from .srpe_document_parser_pl_cfg_misc import *

DIR_REMARK = 'remark'
TAB_TO_SPACE_COUNT = 36
INDENT_THREHOLD_01 = 0.5

PARA_PART3_REMARK = '第三部份：備註 Part 3: Remarks'

TRIM_CHARS = " \t\r\x07"
TRIM_BULLET = r"[ \t\r\x07\']"

# testing only
#     {
#         "regex": r"^Designated residential properties:", 
#         "code": "PARA_CASCADE_CHILD_W_TABLE_02", 
#         "dev_ids" :[7306],  
#         "flags": re.IGNORECASE,
#         "remark": "MONTEGO BAY_蔚藍東岸-4D (7306/4073) or case ",
#     },    

# replace incorrect extract_text parsing by the following pattern
#1 : for wheelock, sino, road king
#2 : for payment plan with chinese & english in the same line e.g. PHOENEXT
#10: Change Stamp Duty to StampDuty to avoid wrong pattern matching of Stamp Duty as discussed with Ryan
# 3: prev version= "from": r"([\)\.].*付款計劃\s*)(\(照售價[減加0-9\.\%]*\)[ ]*)(.*Payment Method[ ]*)(.*Price)", 
# not run the following as infinite loop in regex
    # {
    #     "from": r"(只適用(?:[^附]*\n)+)(附錄 1\nAnnex 1\n)",
    #     "to": r"\g<2>\g<1>",        
    #     "sales_managers" : [SALES_MANAGER_KOWLOON_DEV]
    # },
# 20240724 kenneth remove the following path as ryan with new regex to handle
# { 
#     "from": r'(the Purchaser chooses)( payment method)(((?:(?:and|or|,| )\s*)(?:\([A-Z0-9]{1,5}\)\s*))+)',
#     "to": r'\g<1>\g<3>\g<2> ',  
#     "not_dev_ids": [10005]      
# },            
    

class SrpeDocumentParserPl(BaseDocParser):
    def __init__(self, db_service: RtDbConnector, parser_config):
        parser_config['srpe_path'] = parser_config['srpe_path'].replace("/","\\")
        super().__init__(db_service, parser_config) 
        self.word_app = None
        self.indent_threhold = INDENT_THREHOLD_01
        self.payment_plan_bullet_count = 0
        self.payment_plan_depth = 0
        self.skip_bullet_not_expand_begin = False
        # set as 0 instead
        self.this_table_id = 0
        timestamp_for_tree_folder = datetime.strftime(datetime.now(), '%Y%m%d_%H%M%S')
        
        # flag to control write document tree for debugging
        self.write_doc_tree_file = False
        self.doc_tree_folder = os.path.join(os.getcwd(), "data", "remark_structure", timestamp_for_tree_folder)
        self.default_empty_date = datetime.strptime('2100/01/01', '%Y/%m/%d')
        
    def destroy(self):
        super().destroy()  
        if self.word_app is not None:
            self.word_app.Quit()
        
        
    def log_msg(self, msg, level='info'):
        func_name = sys._getframe().f_code.co_name
        
        if level == 'error':
            self.logger.error(msg)
        elif level == 'table':
            try:
                if type(msg) is list:
                    for table in msg:
                        for rows in table:
                            text = ''
                            for col in rows:
                                text = " | ".join([text, col])
                            print(f'[ {text} ]')                
                self.logger.info(msg)   
            except Exception as err:
                self.logger.error(f'{func_name}: Error: {err}')
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
        # comment for not showing in production mode                                        
        # else:            
        #     self.logger.info(msg)   
    
    def roman_to_integer(self, roman_numeral):
        roman_values = {'i': 1, 'v': 5, 'x': 10, 'l': 50, 'c': 100, 'd': 500, 'm': 1000}

        result = 0
        prev_value = 0

        for char in roman_numeral:
            value = roman_values.get(char.lower(), 0)
            if value > prev_value:
                result += value - 2 * prev_value
            else:
                result += value
            prev_value = value

        return result
    
    def detect_lang(self, text):
        func_name = sys._getframe().f_code.co_name
                
        langs = []
        
        # if text == '***只提供予第一手買家***':
        #     print('hello')
                    
        text_to_detect = re.sub('[\*]+', '', text)
        try:
            res = cld2.detect(text_to_detect)
            for x in res[2]:
                if x[1] != 'un':
                    lang = {'lang': x[1], 'score':x[2]}
                    langs += [lang]

        except Exception as err:
            # explicit convert to str to prevent "expected string or byte-like array"
            match_error_as_info = re.search(r'input contains invalid UTF-8', str(err))
            if match_error_as_info is not None:
                self.logger.info(f"{func_name}: warning: {err}, text: {text}, text_to_detect: {text_to_detect}")
            else:            
                self.logger.error(f"{func_name}: Error: {err}, text: {text}, text_to_detect: {text_to_detect}")
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                        
        return langs        
       

    
    def detect_node_lang(self, node):
        
    # , max_walk_level=2  
    #     while start_node.depth <= max_walk_level:
    #         start_node = start_node.parent
        result, lang_data = [], []
                
        start_node = node

        total_score, total_count = 0, 0
        for i, p_node in enumerate(PreOrderIter(start_node)):           
            for text in p_node.paragraphs:
                if 'langs' in text:
                    lang_data.extend(text['langs'])
              
        lang_scores = defaultdict(lambda: {'total_score':0, 'count': 0})

        for item in lang_data:
            lang = item['lang']
            lang_scores[lang]['total_score'] += item['score']
            lang_scores[lang]['count'] += 1
            total_score += item['score']
            total_count += 1
            
        for lang, scores in lang_scores.items():
            scores['avg_score'] = round(scores['total_score'] / total_count, 2)
            result.append({'lang': lang, 'total_score': scores['total_score'], 'count': scores['count'] ,'avg_score': scores['avg_score']})
            
        result = sorted(result, key=lambda x: x['count'], reverse=True)
        
        return result

        
    def get_bullet_order(self, value, order_type):
        func_name = sys._getframe().f_code.co_name
        
        value = re.sub(r"[ ()\.\']+", '', value)

        if order_type == ORDER_TYPE_ALPHA:
            if value.isupper():
                return ord(value) - ord('A') + 1  # 26+1
            elif len(value) == 1:
                return ord(value) - ord('a') + 1
            elif len(value) == 2 and value[:1] == 'z':
                return ord(value[:1]) +  ord(value[1:2]) - ord('a') * 2 + 2
            # handle ab (1.02), bb (2.02), bc (2.03) ordering format
            elif len(value) == 2 and (ord('a') <= ord(value[:1]) <= ord('y')) :
                return ord(value[:1])-ord('a') + 1 + (ord(value[1:2])-ord('a') + 1)/ 100 
            elif len(value) == 3 and value[:1] == 'z':
                return ord(value[:1]) +  ord(value[1:2]) + ord(value[1:2]) - ord('a') * 3 + 3
        elif order_type == ORDER_TYPE_ALPHA_2:
            if value.isupper():
                return ord(value) - ord('A') + 1  # 26+1
            elif len(value) == 1:
                return ord(value) - ord('a') + 1
            elif len(value) == 2:
                # handle for aa=27,ab=28, ba=52+1=53
                return (ord(value[:1]) - ord('a') + 1) * 26 + ord(value[1:2]) - ord('a') + 1
        elif order_type == ORDER_TYPE_NUMERIC:
            value_int = None
            if value in "一二三四五六七八九十":
                if value == "一": 
                    value_int = 1
                elif value == "二": 
                    value_int = 2
                elif value == "三": 
                    value_int = 3
                elif value == "四": 
                    value_int = 4
                elif value == "五": 
                    value_int = 5
                elif value == "六": 
                    value_int = 6
                elif value == "七": 
                    value_int = 7
                elif value == "八": 
                    value_int = 8
                elif value == "九": 
                    value_int = 9
                elif value == "十": 
                    value_int = 10
            else:
                value_int = int(value)                    
                
            return value_int
        elif order_type == ORDER_TYPE_NUMERIC_ALPHA:
            int_value, decimal_value = 0, 0
            match_int = re.search('^\d+', value)
            if match_int is not None:
                int_value = int(match_int.group(0))
                match_alpha = re.search('[A-Z]+', value)
                if match_alpha is not None:
                    decimal_value = self.get_bullet_order(match_alpha.group(0), ORDER_TYPE_ALPHA)
            
            return int_value + decimal_value/100
        elif order_type == ORDER_TYPE_ROMAN:
            return self.roman_to_integer(value)    
        elif order_type == ORDER_TYPE_ALPHANUMERIC:
            float_value = 0
            # prefix_value =  ord(value[:1].upper()) - ord('A') + 1 
            try:
                # float_value = float(f"{prefix_value}.{value[1:]}")
                for index, char in enumerate(value):
                    if char.isalpha():
                        float_value = float_value + ((ord(char.upper()) - ord('A') + 1) / (10 ** (index*2)))
                    elif char.isdigit():
                        float_value = float_value + (int(char) / (10 ** (index*2)))
            except Exception as err:
                self.logger.error(f'{func_name}: Error: {err}')
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                                
            return float_value
        
        return -1
    
    def substitute_pattern(self, patterns, value, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name
        try:    
            for pattern in patterns:    
                if 'not_dev_ids' in pattern:
                    if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                        continue
                
                if 'dev_ids' in pattern:
                    if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                        continue

                if 'sales_managers' in pattern:
                    if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                        continue

                if 'not_sales_managers' in pattern:
                    if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                        continue
                    
                value = re.sub(pattern['from'], pattern['to'], value)

        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, Pattern: {pattern}, value: {value}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            
        return value        

    def search_custom_level_pattern(self, patterns, value, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name

        custom_level = 0 
        parent_bullet_text = None
        try:    
            for pattern in patterns:    
                if 'not_dev_ids' in pattern:
                    if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                        continue
                
                if 'dev_ids' in pattern:
                    if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                        continue

                if 'sales_managers' in pattern:
                    if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                        continue
                    
                if 'not_sales_managers' in pattern:
                    if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                        continue
                    
                match = re.search(pattern['regex'], value)
                if match is not None:
                    custom_level = pattern['custom_level']
                    if 'parent_bullet_text' in pattern:
                        parent_bullet_text = pattern['parent_bullet_text']

                    break
                

        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, Pattern: {pattern}, value: {value}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            
        return custom_level, parent_bullet_text

       
    def search_pattern(self, patterns, value, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name
        
        match = None
        result = {'code': None, 'regex': None}

        for index, pattern in enumerate(patterns):    
            if 'not_dev_ids' in pattern:
                if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                    continue
            
            if 'dev_ids' in pattern:
                if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                    continue

            if 'sales_managers' in pattern:
                if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                    continue
                
            if 'not_sales_managers' in pattern:
                if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                    continue
                
            try:
                if 'flags' in pattern:
                    match=re.search(pattern['regex'], value, flags=pattern['flags'])
                else:
                    match=re.search(pattern['regex'], value)
                    
                if match is not None:
                    result['code'] = pattern['code']
                    result['regex'] = pattern['regex']
                    result['match'] = match
                    if 'next_action' in pattern:
                        result['next_action'] = pattern['next_action']                   
                    if 'split_char' in pattern:
                        result['split_char'] = pattern['split_char']                   
                    if 'replaces' in pattern:
                        result['replaces']  = pattern['replaces']                   
                    if 'pattern_sub' in pattern:
                        result['pattern_sub'] = pattern['pattern_sub']
                    break
            except Exception as err:
                self.logger.error(f"{func_name}: Error: {err}, Pattern: {pattern}")
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')

        return result
           
    def replace_page_text(self, patterns, value, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name
        
        if value is None:
            return None
        
        value_adj = value
        no_of_patterns = len(patterns)
        for index, pattern in enumerate(patterns):    
            
            if 'not_dev_ids' in pattern:
                if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                    continue
            
            if 'dev_ids' in pattern:
                if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                    continue

            if 'sales_managers' in pattern:
                if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                    continue
                
            if 'not_sales_managers' in pattern:
                if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                    continue

            # self.logger.info(f'index={index}, pattern={pattern}')
            # debug statement
            # if index==53:             
            #     print(f'index={index}, pattern={pattern}')
            #     print('hello')
                
            try:
                if 'repeat_count' in pattern:
                    matches = re.findall(pattern['from'], value_adj)
                    if len(matches) >= pattern['repeat_count']:
                        value_adj = re.sub(pattern['from'], pattern['to'], value_adj)                        
                else:                
                    value_adj = re.sub(pattern['from'], pattern['to'], value_adj)
            except Exception as err:
                self.logger.error(f"{func_name}: Error: {err}, Pattern: {pattern}")
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')

            # for debug   
            # with open(rf'c:/temp/dev_id_{index}.txt', "w", encoding='utf-8') as f:
            #     f.write(value_adj)
            #     f.close()
                
            
        return value_adj   
        
    def parse_pdf_table(self, this_page_index, table_dict, last_table_info, dev_id=None, sales_manager=None):
        
        func_name = sys._getframe().f_code.co_name
        
        table_transformed = False
        if last_table_info is not None and 'table_dict' in last_table_info: 
            if len(last_table_info['table_dict']) == 1:
                table_dict.insert(0, last_table_info['table_dict'][0])
                last_table_info = None
        
        if last_table_info is not None and 'table_dict' in last_table_info:
            if last_table_info['raw_table_str'] is not None and last_table_info['raw_table_str'] == "[['樓層 Floor', '單位 Flat']]":
                table_dict.insert(0, last_table_info['table_dict'][0])
                
        if len(table_dict) > 0:
            regex_unit_merge_amount = r"^\[.*(?:指明住宅物業|Specified Residential Property|指定住宅物業|Specified Residential Property).*(?:特選單位折扣金額|Selected Flat Discount Amount|現金回贈|Cash Rebate).*\]$"
            match_unit_merge_amount = re.search(regex_unit_merge_amount, f'{table_dict[0]}', re.IGNORECASE)
            # exclude words for ALLEGRO_瓏碧-2J-93399231025002PR. doc_id=3609 issue
            regex_exclude_words = r'(Early Completion Benefit"{0,1} Cash Rebate)'
            match_exclude_words = re.search(regex_exclude_words, f'{table_dict[0]}', re.IGNORECASE)
            if match_unit_merge_amount is not None and match_exclude_words is None:
                self.logger.info(f'{func_name} remove first elemnt {table_dict[0]}')
                table_dict.pop(0)
                table_dict_temp = []
                table_dict_temp.append(['Block', "Floor", 'Flat', 'Discount Amount'])
                
                pattern_unit_01 = r"Flat\s*(?P<flat>[A-Z0-9]+) on (?P<floor>\d+)/F of Block\s*(?P<block>[A-Z0-9]+)"
                
                # for L'AQUATIQUE_逸璟．龍灣-6K-71070230328004PR.pdf  page
                index_check = 1 if len(table_dict) > 1 else 0 
                match_unit = re.search(pattern_unit_01, f"{table_dict[index_check]}", flags=re.IGNORECASE)                    
                if match_unit is not None:
                    for row in table_dict:
                        match_unit = re.search(pattern_unit_01, row[0], flags=re.IGNORECASE)
                        if match_unit is not None:
                            table_dict_temp.append([match_unit.group('block'), match_unit.group('floor'), match_unit.group('flat'), row[1]])
                    table_transformed = True

                if not table_transformed:
                    # pattern_unit_02 = r'第[A-Z0-9]+座[G0-9]+樓[A-Z0-9]+單位\s*.*Unit (?P<flat>[A-Z0-9]+) of (?P<floor>(?:[A-Z0-9]+\/F(?:\-[A-Z0-9]+\/F|)\s*(?:,|or|;|\&|\s*and\s*|)\s*)+)in\s*Tower\s*(?P<block>\d+)\s*.*HK(?P<amount>\$[0-9,]+)'
                    pattern_unit_02 = r'Unit (?P<flat>[A-Z0-9]+) of (?P<floor>(?:[A-Z0-9]+\/F(?:\-[A-Z0-9]+\/F|)\s*(?:,|or|;|\&|\s*and\s*|)\s*)+)in\s*Tower\s*(?P<block>\d+)\s*.*HK(?P<amount>\$[0-9,]+)'
                    match_unit = re.search(pattern_unit_02, f"{table_dict[index_check]}", flags=re.IGNORECASE)
                    if match_unit is not None:
                        patterns = [
                            {'from': '\s*(?:and|\&)\s*', 'to': ','},
                            {'from': ',\s*,', 'to': ','},
                        ]
                        
                        for row in table_dict:
                            # change original cell into one line
                            cell_unit_str, split_char = row[0].replace('\n', ' '), ','
                            cell_unit_str = re.sub(r'(Unit [A-Z0-9]+\s*of\s[0-9G]+\/F)\s*(Tower [A-Z0-9]+: Unit [A-Z0-9]+\s*of\s[0-9G]+\/F)', r'\g<1>\n\g<2>', cell_unit_str)                            
                            cell_units = cell_unit_str.split('\n')
                            
                            for cell in cell_units:
                                for pattern in patterns:
                                    cell = re.sub(pattern['from'], pattern['to'], cell)
                                    
                                units = cell.strip(split_char).split(split_char)
                                units = list(reversed(units))

                                for unit in units:
                                    pattern = r'Unit (?P<flat>[A-Z0-9]+) of (?P<floor>(?:[A-Z0-9]+))\/F( in Tower (?P<block>\d+)){0,1}'
                                    match_unit_info = re.search(pattern, unit, flags=re.IGNORECASE)
                                    if match_unit_info is not None:
                                        unit_item = [
                                            match_unit_info['block'] if 'block' in match_unit_info.groupdict() else None, 
                                            match_unit_info['floor'] if 'floor' in match_unit_info.groupdict() else None, 
                                            match_unit_info['flat'] if 'flat' in match_unit_info.groupdict() else None, 
                                            row[1]]
                                        table_dict_temp.append(unit_item)
                                        table_transformed = True                            
                                    else:
                                        self.logger.warning(f"No match unit: {unit} for pattern {pattern} in page {this_page_index+1}")
                                        
                if table_transformed:
                    table_dict = copy.deepcopy(table_dict_temp)
            
            # handle uptify 7606/10372
            if not table_transformed:
                patterns = [
                    {"regex": "^\[.*(?:適用單位|Applicable Unit).*(?:優惠折扣|Discount).*\]$"}
                ]
                for pattern in patterns:
                    validate_floor_flat = re.search(pattern['regex'], f'{table_dict[0]}', re.IGNORECASE)
                    if validate_floor_flat is not None:
                        table_dict.pop(0)
                        table_dict_temp = []
                        table_dict_temp.append(["Floor", 'Flat', 'Discount'])
                        
                        for row in table_dict:
                            discount_str = row[1].replace('\n', ' ') if row[1] is not None else ''
                            match_dis_percent = re.search(r"([-]{0,1}[0-9\.]+\%\s*of\sthe\sPrice)", discount_str, flags=re.IGNORECASE)
                            discount_per = match_dis_percent.group(0) if match_dis_percent is not None else discount_str
                            match_floor_flats =re.findall(r"(\d+)([A-Z]+)", row[0], flags=re.IGNORECASE)
                            table_dict_temp.extend( [ [item[0], item[1], discount_per.lower()] for item in match_floor_flats ])
                            
                        table_dict = copy.deepcopy(table_dict_temp)
                    
            # if re.search(r'(指定住宅物業|Specific Residential Units)', f'{table_dict[0]}', re.IGNORECASE):
            #     table_dict.pop(0)


                
        table_str = f"{table_dict}"
        
        if re.search(PATTERN_REDUNDANT_HEADER_IN_TABLE_01, f"{table_dict[0]}", re.IGNORECASE):
            table_dict.pop(0)
        elif re.search(PATTERN_REDUNDANT_HEADER_IN_TABLE_02, f"{table_dict[0]}", re.IGNORECASE):
            table_dict[1][-1] = table_dict[0][-1]
            table_dict.pop(0)
        
        if re.search(PATTERN_PAYMENT_PLAN_IN_HEADER_IN_TABLE_01, f"{table_dict[0]}", re.IGNORECASE):
            table_dict[0].pop(2)
            for inner_list in table_dict[1:]:    
                if len(inner_list) >= 2:        
                    inner_list[-2:] = [inner_list[-2] + ' ' + inner_list[-1]]
            
        match = self.search_regex_pattern(PATTERN_TABLE_TYPE, table_str, dev_id=dev_id, sales_manager=sales_manager)
        pattern_match, clear_cell = False, False
        rematch = {'code': None}
        if match['code'] is not None:
            pattern_match = (match['code'] is not None)   
            if pattern_match:
                if '$' in table_str:
                    match['code'] += f'_{REGEX_VALUE_BASED_CASH}'
                elif re.search(r"[0-9]{1,3}\,[0-9]{3}", table_str):    
                    match['code'] += f'_{REGEX_VALUE_BASED_CASH}'                
                if  '%' in table_str:
                    match['code'] += f'_{REGEX_VALUE_BASED_PERCENT}'
                    
            for index, line in enumerate(table_dict):
                if index > 0 and sum('%' in item for item in line if item is not None) > 1:
                    split_list = [line[i:i + 3] for i in range(0, len(line), 3)]
                    table_dict.pop(index)
                    for item in reversed(split_list):
                        if any(i is not None for i in item):
                            table_dict.insert(index, item)
                line_str = f"{line}"
                if dev_id == 8885 and line[0]:
                    line[0]= line[0].replace('\n',' ')
                    unit_type_search = re.search(r'((?:Studio|One-bedroom|Two-bedroom|Three-bedroom)) \(i\.e\. Unit.*\)', line[0], flags=re.IGNORECASE)
                    if unit_type_search:
                        line[0] = unit_type_search.group(1)
                if re.search(PATTERN_ADD_SUP_TEXT_IN_TABLE, line_str, re.IGNORECASE):
                    line[3] = ' '.join([line[3], 'discount on the price'])
                if all(sub_value in line[1] for sub_value in [',', '-'] if line[1]):
                    if line[1] and '/F' in line[1]:
                        # Split and clean the second element
                        cleaned_values = [value.strip() for value in line[1].split(',')]
                        # Create the output lists
                        output_lists = [[line[0], value] + line[2:] for value in cleaned_values]
                        table_dict.pop(index)
                        table_dict[index:index] = output_lists
                    
            # handle MOUNT PAVILIA_傲瀧-1N duplicated table header
            remove_lines = []
            for index, line in enumerate(table_dict):
                if match['code'].startswith('FLAT_TYPE_01'):
                    table_dict[index] = [s.replace('Studio and One-bedroom', 'Studio and One-bedroom without Store Room') for s in line]
                    
                if index > 0:
                    line_check = f'[{line}]'
                    match_header = self.search_regex_pattern(PATTERN_TABLE_TYPE, line_check, dev_id=dev_id, sales_manager=sales_manager)
                    if match_header['code'] is not None and re.search('UNIT_(BLOCK|FLOOR)', match_header['code'], flags=re.IGNORECASE):
                        remove_lines.append(index)
            # reverse line index for remove to retain order of removal e.g. 7, 3, 2
            remove_lines.reverse()
            for index in remove_lines:
                table_dict.pop(index)
            # page diff should be consecutive e.g. page 7 & 8 but not page 7 & 9 
            # and no of column in these two table are the same
        elif last_table_info['page_index'] >= 0 and (this_page_index - last_table_info['page_index']) <= 1 \
            and len(last_table_info['table_dict'][0]) == len(table_dict[0]):
            len_this_rows, len_last_rows = len(table_dict), len(last_table_info['raw_table_dict'])
            
            # simple data cleansing for remove 第|座|Tower|Block before comparation
            pattern_stds = [
                {'from': r'[A-Za-z]', 'to': 'X'}, 
                {'from': r'[0-9]', 'to': '9'},                
            ]
            
            exit_for_i = False
            # max(len_this_rows-5, -1) ensure 1 iteration if range(0, -1, -1)
            for i in range(len_this_rows-1, max(len_this_rows-5, -1), -1):
                # standard row str
                test_row = table_dict[i]
                test_row = [ cell.replace(', ', ',') if cell is not None else '' for cell in test_row]
                this_row_org = f"{test_row}"
                this_row_std = this_row_org
                
                if (re.search(r'(第|座|Tower|Block)', this_row_std, flags=re.IGNORECASE) is not None):
                    pattern_extra = [
                        {'from': r'(第|座|Tower|Block)', 'to': ''}, 
                        {'from': r"\'(\w+)\s*(\1+)\'", 'to': "'\g<1>'"}, 
                    ]
                    for pattern in pattern_extra:
                        this_row_std = re.sub(pattern['from'], pattern['to'], this_row_std)
                
                for pattern in pattern_stds:
                    this_row_std = re.sub(pattern['from'], pattern['to'], this_row_std)
                    
                if exit_for_i:
                    break
                                    
                # use last 5 row to test
                for j in range(len_last_rows-1, max(len_last_rows-5,-1), -1):
                    last_row_org = f"{last_table_info['raw_table_dict'][j]}"
                    last_row_std = last_row_org
                    for pattern in pattern_stds:
                        last_row_std = re.sub(pattern['from'], pattern['to'], last_row_std)
                        
                    score = textdistance.cosine(this_row_std, last_row_std)        
                    self.logger.info(f'score: {score}, this_row: {this_row_std}, last_row: {last_row_std}, , this_row_org: {this_row_org}, last_row_org: {last_row_org}')
                    if score > 0.9:
                        # use previous table_str for  identification
                        if match is not None:
                            match = self.search_regex_pattern(PATTERN_TABLE_TYPE, last_table_info['raw_table_str'], dev_id=dev_id, sales_manager=sales_manager)  
                            pattern_match = (match['code'] is not None)   
                            if pattern_match:
                                if '$' in table_str:
                                    match['code'] += f'_{REGEX_VALUE_BASED_CASH}'
                                elif re.search(r"[0-9]{1,3}\,[0-9]{3}", table_str):    
                                    match['code'] += f'_{REGEX_VALUE_BASED_CASH}'                                                    
                                if  '%' in table_str:
                                    match['code'] += f'_{REGEX_VALUE_BASED_PERCENT}'
                            
                            exit_for_i = True
                            break

        if pattern_match:                    
            regex_code = match['code']
            func_list = []
            if 'field_seq' in match:
                for index, field in enumerate(match['field_seq'].split(',')):
                    if field.lower() == 'block':
                        func_list.append(parse_block_from_table)
                    elif field.lower() == 'flat':                     
                        func_list.append(parse_flat_from_table)
                    elif field.lower() == 'floor':                     
                        func_list.append(parse_floor_from_table)
                    elif field.lower() == 'cdate':                     
                        func_list.append(clean_completion_day)
                    elif field.lower() == 'earlysettle':                     
                        func_list.append(clean_early_settle_amount)
                    elif field.lower() == 'pplan':                     
                        func_list.append(clean_payment_plan)
                        
                if re.search('^(UNIT|CDATE_EARLYSETTLE)', regex_code, flags=re.IGNORECASE) :
                    len_func_list = len(func_list)
                    # prev_col_count = len(table_dict[0]) if len(table_dict) > 0 else 0
                    
                    # handle for 7465/price_list/ONE%20SOHO-3J-69294240313004PR.pdf page 13 table with none column on the end                    
                    for i, row in enumerate(table_dict):
                        if len(row) > 5:
                            for col in range(len(row)-1, -1, -1):
                                if row[col] is None:
                                    row.pop()
                                else:
                                    break                                        
                        
                        # skip header list, around 16
                        if (re.search(match['regex'], f'{row}')) is None:
                            for j, cell in enumerate(row):
                                if j < len_func_list:
                                    try:
                                        # handle strip(',') to handle string like C2, C3, C5, C12, D9,,
                                        table_dict[i][j] = func_list[j](cell.strip(',')) if not check_empty_str(cell) else (table_dict[i-1][j] if i>0 and (j<=(len(table_dict[i-1])-1)) else '')
                                    except Exception as error:
                                        self.logger.error(f'{func_name}:Error: {error}, cell: {cell}, page_index: {this_page_index}')
                                        self.logger.error(f'{func_name}:Traceback: {traceback.format_exc()}')   
                                else:
                                    try:
                                        table_dict[i][j] = cell if cell is not None else (table_dict[i-1][j] if len(table_dict[i-1]) > j else None) 
                                    except Exception as err:
                                        print(f'err is {err}')
                                        
                        else:
                            # handle for 7465/price_list/ONE%20SOHO-3J-69294240313004PR.pdf page 13 table with none column on the end
                            if len(row) > 5:
                                for col in range(len(row)-1, -1, -1):
                                    if row[col] is None:
                                        row.pop()
                                    else:
                                        break                                        
                                
                            for j, cell in enumerate(row):
                                table_dict[i][j] = cell if not check_empty_str(cell) else (table_dict[i-1][j] if i>0 else '')
                             
                else:
                    clear_cell = True
            else:
                clear_cell = True
                
            # for ARUNA_弦岸-1D-44016240817001PR.pdf page 11 with 1 table across page
            if len(table_dict) == 1 and table_dict[0] != ['樓層 Floor', '單位 Flat'] and last_table_info is not None and last_table_info['table_dict'] is not None and len(last_table_info['table_dict']) > 1:
                table_dict.insert(0, last_table_info['table_dict'][0])
                
            for i, row in enumerate(table_dict):                
                for j, cell in enumerate(row):
                    # for 6505 in 2L price list
                    if cell is not None and re.search('(SPECIFIED RESIDENTIAL PROPERTIES)', cell):
                        table_dict.pop(i)
                        continue
            
            if clear_cell:
                for i, row in enumerate(table_dict):
                    for j, cell in enumerate(row):
                        if cell is None:
                            table_dict[i][j] = ''
            
            new_table_dict = []
            for row in table_dict:
                if ',' in row[1] and '-' in row[1]:
                    ranges = row[1].split(',')
                    for r in ranges:
                        new_entry = [row[0]] + [r] + row[2:]
                        new_table_dict.append(new_entry)
            
            table_dict = new_table_dict if len(new_table_dict) > 0 else table_dict
                        
        return {
            "parse_table" : (match['code'] is not None),
            "regex_code" : match['code'],
            "table_dict" : table_dict
        }        
        
        
    def search_regex_pattern(self, patterns, values, group_index=0, search_method=0, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name
        
        result = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
        
        # print(f'regex: {patterns}, values: {values}')
        # if pass as string => change to list instead
        if isinstance(values, str):
            values = [values] 
        
        try:    
            for index, value in enumerate(values):
                for pattern in patterns:    
                    if 'not_dev_ids' in pattern:
                        if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                            continue
                    
                    if 'dev_ids' in pattern:
                        if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                            continue

                    if 'sales_managers' in pattern:
                        if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                            continue
                        
                    if 'not_sales_managers' in pattern:
                        if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                            continue
                                                
                    if 'search_flag' in pattern:
                        match = re.search(pattern['regex'], value, flags=pattern['search_flag'])
                    else:                    
                        match = re.search(pattern['regex'], value, flags=search_method)
                        
                    if (match):
                        result['code'] = pattern['code']
                        result['code_type'] = pattern['code_type'] if 'code_type' in pattern else pattern['code']
                        result['regex'] = pattern['regex']
                        result['match'] = match
                        result['value_index'] = index
                        result['value_matched'] = value
                        result['bullet_order'] = self.get_bullet_order(match.group(group_index), pattern['order_type']) if 'order_type' in pattern else -1
                        result['force'] = False
                        
                        if 'force_bullet_regex' in pattern:
                            match_force = re.search(pattern['force_bullet_regex'], value)
                            if (match_force):
                                result['force'] = True
                                return result
                            
                        pattern_fields = ['replace', 'action_field', 'regex_prev_para_text', 
                                          'this_node_bullet_text', 'force_roman_bullet', 
                                          'occurence_position', 'regex_same_bullet', 'field_seq']
                        for field in pattern_fields:
                            if field in pattern:
                                result[field] = pattern[field]
                                                
                        if not 'force_bullet_regex' in pattern:
                            return result
        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, Pattern: {pattern['regex']}, value: {value}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            
            print(f'err: {err}, regex: {patterns}, values: {values}')                            
        return result
                
    def search_page_index(self, pdf, patterns, start_page_index, end_page_index):
        srch_page_index = 0
        if start_page_index > end_page_index:
            for page_index in range(end_page_index, max(start_page_index-1,0), -1):
                page = pdf.pages[page_index]
                text = page.extract_text()
                for pattern in patterns:
                    if re.search(pattern, text, re.IGNORECASE):
                        srch_page_index = page_index
                        return srch_page_index                        

            # if cannot search end page by pattern, return end page index                    
            if page_index <= start_page_index:
                return end_page_index                 
                    
        else:            
            for page_index in range(start_page_index, end_page_index+1):
                page = pdf.pages[page_index]
                text = page.extract_text()

                for pattern in patterns:
                    if re.search(pattern, text, re.IGNORECASE):
                        srch_page_index = page_index
                        return srch_page_index

            srch_page_index = page_index                   
        return srch_page_index
                
    def open_word_file(self, file_name):
        
        if self.word_app is None:
            self.word_app = win32com.client.Dispatch("Word.Application")
            
        doc = None            
        if os.path.exists(file_name):           
            doc=self.word_app.Documents.Open(file_name)
        else:
            self.logger.error("file name: {file_name} is not found")            
        
        return doc        
                        
    def convert_pdf_to_word(self, pdf_file, word_file, visible=True, close=False):
        if self.word_app is None:
            self.word_app = win32com.client.Dispatch("Word.Application")
        
        doc = self.word_app.Documents.Open(pdf_file)
        # display in order to know word is running
        self.word_app.Visible = True
        # Save as Word document
        doc.SaveAs2(word_file, FileFormat=16)  # FileFormat 16 corresponds to .docx
        if self.word_app.Visible:
            self.word_app.Visible = False
            
        if close:            
            doc.Close()            
            doc = None
        return doc            
                         
    def get_remark_pdf_file_location(self, pdf_rec):
        return os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK, f"{pdf_rec['file_name'][:-4]}_remark.pdf")

    def get_remark_pdf_file_folder(self, pdf_rec):
        return os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK)                                 
    
    def get_remark_word_file_location(self, pdf_rec):
        return os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK, f"{pdf_rec['file_name'][:-4]}_remark.docx")
    
    def get_remark_text_file_location(self, pdf_rec, adjusted_format=False):
        file_name_return = os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK, f"{pdf_rec['file_name'][:-4]}_remark.txt")
        if adjusted_format:
            adjust_file_name = os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK, f"{pdf_rec['file_name'][:-4]}_remark_adj.txt")
            if os.path.exists(adjust_file_name):
                file_name_return = adjust_file_name
                            
        return file_name_return
    
    def extract_part3_remark_to_text(self, pdf_rec, file_name, start_page_index):
        func_name = sys._getframe().f_code.co_name

        remark3_start_page_index, remark3_end_page_index, text_file_name = start_page_index, 0, '' 

        pdf = pdfplumber.open(file_name)
        end_page_index = len(pdf.pages)         
        
        remark3_end_page_index = end_page_index
        last_table_info = {'page_index': -1, 'raw_table_str': '', 'regex_code': '', 'table_dict': []}

        self.logger.info(f"Scan page starting from page index {start_page_index} for Part 3 remark keyword")
        
        # pattern for remark 3 start/end
        patterns_remark3_start = [ 
            r'Part[ ]{1,3}3|第三部份\s*[：:︰]|第三部份\s*其他資料', 
            r'For\s*column\s*\(G\),\s*the\s*terms\s*of\s*payment\s*include\s*any\s*discount', 
            r'\(1\)\s*準買家應.{0,5}閱期數'
        ]       
        patterns_remark3_end = [ 
            r'Date & Time of update', 
            r'更新日期及時間', r'Da te & Time of update', 
            r'更新日期及', r'Date & Time of' 
        ]

        # prepare pattern to remove footer in each page        
        pattern_page_footers = [
            r'^\d+$',
            r'^Page\s*\d+\s*of\s*\d+$',
            r'Price List No\.\:{0,1}\s*[A-Z0-9]+$',
            r'Price List No\.',
            r'價單第{0,1}\s*[A-Z0-9]*\s*號$',
            r'價單編號$',
        ]
        fields = ['dev_name_en', 'dev_name_tc', 'phase_name_en', 'phase_name_tc', 'price_list_no']                
        for field in fields:
            if not check_empty_str(pdf_rec[field]):
                pattern = rf"(^{pdf_rec[field]}|{pdf_rec[field]}$|^{pdf_rec[field].replace('．', '•')}|{pdf_rec[field].replace('．', '•')}$)"
                pattern_page_footers.append(pattern)

        for field in fields:
            if not check_empty_str(pdf_rec[field]):
                pattern = rf"(\({pdf_rec[field]}\)$|\({pdf_rec[field]}|\)\s*\d+$|\({pdf_rec[field].replace('．', '•')}\)$|\({pdf_rec[field].replace('．', '•')}|\)\s*\d+$)"
                pattern_page_footers.append(pattern)
        
        
        page_texts = []
        start_capture_text, process_capture_text = False, True
        for page_index in range(start_page_index, end_page_index):
            if not process_capture_text:
                break
            
            page = pdf.pages[page_index]
            extract_text_args = {}

            # extract page x_tolerance 
            if pdf_rec['sales_manager'] in [SALES_MANAGER_HENDERSON]:
                extract_text_args = {'x_tolerance': 0.9}
            elif pdf_rec['sales_manager'] in [SALES_MANAGER_CSI]:
                extract_text_args = {'x_tolerance': 2.5}
            # elif pdf_rec['dev_id'] in [6405]:
            #     extract_text_args = {'x_tolerance': 11}            
                # print('****** x_tolerance *****')
            else:
                extract_text_args = {'x_tolerance': 1.5}

            # args = {'x_tolerance_ratio': 0.3}
            # if page_index == 8:
            #     print('hello')
            
            # fixing on repeat char of 第三部份, 付款辦法, 印花稅優惠, 停車位優惠 in 4025
            # not for SALES_MANAGERS_PAGE_NOT_DEDUPE_CHARS as these 3 sales manager not applied dedupe char during development
            flag_dedupe = False
            if (pdf_rec['dev_id'] in DEV_ID_PAGE_DEDUPE_CHARS) or (pdf_rec['sales_manager'] not in SALES_MANAGERS_PAGE_NOT_DEDUPE_CHARS):
                flag_dedupe = True
            
            if flag_dedupe:
                page_text_org = page.dedupe_chars(tolerance=1).extract_text(**extract_text_args)
            else:
                page_text_org = page.extract_text(**extract_text_args)
                                
            page_text_org_list = page_text_org.split("\n")
            page_text_list = []
            for i in range(0, len(page_text_org_list)):
                if len(page_text_org_list) == 0:
                    break
                
                line = page_text_org_list.pop(0)
                if re.search(r'^\(\d+\)$', line) is not None:                    
                    if len(page_text_org_list) > 0 and re.search(r'^\(\d+\)$', page_text_org_list[0]) is  None:
                        next_line = page_text_org_list.pop(0)
                        page_text_list.append(f'{line} {next_line}')
                    else:
                        page_text_list.append(line)
                else:
                    page_text_list.append(line)
                   
            page_text = "\n".join(page_text_list).strip("\n")                    
            
            last_pattern = None
            if not start_capture_text:
                for pattern in patterns_remark3_start:
                    if re.search(pattern, page_text, re.IGNORECASE):
                        remark3_start_page_index = page_index
                        start_capture_text = True
                        self.logger.info(f'{func_name}: Start capturing remark 3 on page {page_index+1}')                    
                        last_pattern = pattern
                        break
                    
            if start_capture_text:
                
                page_text = correct_cid_char_pattern(page_text, dev_id=pdf_rec['dev_id'], sales_manager=pdf_rec['sales_manager'])
                text_lines = page_text.split('\n')
                
                if pdf_rec['sales_manager'] not in [SALES_MANAGER_HENDERSON, SALES_MANAGER_SINO, SALES_MANAGER_WHEELOCK]:
                    page = page.filter(keep_visible_lines)
                    page_tables = page.find_tables()
                else:
                    page_tables = page.find_tables()
                                        
                # if table detected, override existing text_line extracted before
                
                # catch exception if error encouter the following => switch back to extract text mode
                # Bounding box (77.19499861892665, -240.98160108923196, 356.3339676006958, 112.00332378354516) is not fully within parent page bounding box (0, 0.0, 841.68, 595.2) for 1) 8205/price_list/MONACO MARINE_2-3R-76871231106003PR.pdf
                try:
                    if len(page_tables) > 0:
                        rows, page_text_adj = [], None
                        page_wo_tables = page                    
                        
                        # remove selected the tables in the page
                        for table in page_tables:
                            table_rows, row_text = [], ''
                            
                            extract_table_text_args = {}
                            if pdf_rec['sales_manager'] in [SALES_MANAGER_METALLURGICAL_CORPORATION]:
                                extract_table_text_args = {'x_tolerance': 1.3}
                            
                            extracted_rows = table.extract(**extract_table_text_args)
                            
                            row_text = f'{extracted_rows}'

                            # last table is not in previous page => set to None
                            if (last_table_info is not None) and ('page_index' in last_table_info) and (last_table_info['page_index'] > 0 and last_table_info['page_index']+1 < page_index):
                                last_table_info = {'page_index': -1, 'raw_table_str': '', 'regex_code': '', 'table_dict': []}

                            result = self.parse_pdf_table( page_index, extracted_rows, last_table_info, dev_id=pdf_rec['dev_id'], sales_manager=pdf_rec['sales_manager'])

                            if result['parse_table']:
                                del result['parse_table']
                                json_str = json.dumps(result, ensure_ascii=False)
                                last_table_info['page_index'] =  page_index
                                last_table_info['raw_table_str'] = row_text
                                last_table_info['regex_code'] =  result['regex_code']
                                last_table_info['table_dict'] =  copy.deepcopy(result['table_dict'])
                                last_table_info['raw_table_dict'] =  copy.deepcopy(extracted_rows)
                                
                                rows.append({'top': table.bbox[1], 'left': table.bbox[0], 'text': json_str})
                                page_wo_tables = page_wo_tables.outside_bbox(table.bbox)

                        # dedupe char when extraction by text line method
                        if (pdf_rec['dev_id'] in DEV_ID_PAGE_DEDUPE_CHARS) or (pdf_rec['sales_manager'] not in SALES_MANAGERS_PAGE_NOT_DEDUPE_CHARS):                            
                            page_text_adj = page_wo_tables.dedupe_chars(tolerance=1).extract_text_lines(**extract_text_args)
                        else:                
                            page_text_adj = page_wo_tables.extract_text_lines(**extract_text_args)

                        for row in page_text_adj:
                            rows.append({'top': row['top'], 'left': row['x0'], 'text': row['text']})
                        
                        # sort the row based on original position
                        rows = sorted(rows, key=itemgetter('top'))
                        
                        # override existing text_line extract before
                        if last_pattern is not None:
                            # remove redundant line before "Part 3 remark" keyword
                            remove_redundant_line = True
                            text_lines = []
                            for row in rows:
                                if remove_redundant_line and (re.search(last_pattern, row['text']) is not None):
                                    remove_redundant_line = False

                                if not remove_redundant_line:
                                    text_lines.append(row['text'])
                        else:
                            text_lines = [row['text'] for row in rows]                                            
                    
                except Exception as err:
                    self.logger.error(f'{func_name}: Error: {err}')
                    self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                    self.logger.warning(f'{func_name}: Use extract_text instead of table')

                # remove last line of page which is page no pattern
                last_line_idx = len(text_lines)-1

                # remove page no, property name in footer

                # 3 is buffer used
                max_len_footer = len(pdf_rec['dev_name_en'] if pdf_rec['dev_name_en'] is not None else '') + len(pdf_rec['phase_name_en'] if pdf_rec['phase_name_en'] is not None else '') + 3 
                for idx in range(last_line_idx, max(last_line_idx-4, -1), -1 ):
                    if len(text_lines[idx]) <= max(60, max_len_footer):
                        for pattern in pattern_page_footers:
                            match = re.search(pattern, text_lines[idx], flags=re.IGNORECASE)
                            if match is not None:
                                text_lines.pop(idx)
                                break

                last_line_idx = len(text_lines)-1

                pattern_page_header = [r'^表\d+\s*\(續\)$', r'^Table\s*\d+\s*\(continued\)$']
                
                fields = ['dev_name_en']                
                for field in fields:
                    if not check_empty_str(pdf_rec[field]):
                        pattern = rf"(^{pdf_rec[field]}|{pdf_rec[field]}$|^{pdf_rec[field].replace('．', '•')}|{pdf_rec[field].replace('．', '•')}$)"
                        pattern_page_header.append(pattern)
                        pattern = rf"(^{pdf_rec[field]}.{1,50}Road, Kowloon$)"
                        pattern_page_header.append(pattern)                        
                
                for idx in range(min(last_line_idx, 3), -1, -1 ):
                    for pattern in pattern_page_header:
                        match = re.search(pattern, text_lines[idx], flags=re.IGNORECASE)
                        if match is not None:
                            text_lines.pop(idx)
                            break
                    
                self.logger.info(f'{func_name}: Complete extract page {page_index+1}')                                
                page_texts.extend(text_lines)
            
            for pattern in patterns_remark3_end:
                if re.search(pattern, page_text, re.IGNORECASE):
                    remark3_end_page_index = page_index
                    start_capture_text = False
                    process_capture_text = False
                    self.logger.info(f'{func_name}: Exit capturing remark 3 on page {page_index+1}')
                    break

        dev_pdf_dir = os.path.dirname(file_name)
        def_pdf_name = os.path.basename(file_name)
        text_before_sub_file_name = os.path.join(dev_pdf_dir, DIR_REMARK, f"{def_pdf_name[:-4]}_{DIR_REMARK}_bfe_sub.txt")        
        text_file_name = os.path.join(dev_pdf_dir, DIR_REMARK, f"{def_pdf_name[:-4]}_{DIR_REMARK}.txt")
            
        page_text_adj, prev_json_dict = [], None
        for index, text in enumerate(page_texts):
            if re.search(r'^\{"regex_code"', text):
                json_dict = json.loads(text)                
                if prev_json_dict is not None:
                    if json_dict['regex_code'] == prev_json_dict['regex_code']:
                        for row in json_dict['table_dict']:
                            valid_str = f'{row}'
                            if not (re.search('(大廈|座數|Block|Tower|Wing|樓層|Floor|單位|Flat|Unit)', valid_str)):
                                prev_json_dict['table_dict'].append(row)
                    json_str = json.dumps(prev_json_dict) 
                    page_text_adj.pop()
                    page_text_adj.append(json_str)
                else:
                    page_text_adj.append(text)                        
                    prev_json_dict = json_dict                    
                
            else:
                # clear json dict at once for previous line is json dict but this line is text
                prev_json_dict = None
                page_text_adj.append(text)

        page_str = "\n".join(page_text_adj)
        page_str_before_sub = page_str
        if len(page_text_adj) > 0:
            # add back Part 3 remark sentence if not exist
            if re.search("Part[ ]{1,3}3|第三部份\s*[：:︰]|第三部份\s*其他資料", page_text_adj[0], flags=re.IGNORECASE) is None:
                page_str = '第三部份：其他資料 Part 3: Other Information\n' + page_str_before_sub                
        

        page_str = correct_cid_char_pattern(page_str, dev_id=pdf_rec["dev_id"])
        page_str = self.replace_page_text(PATTERN_PAGE_TEXT_REPLACE, page_str, dev_id=pdf_rec['dev_id'], sales_manager=pdf_rec['sales_manager'])
        page_str = self.convert_unit_str_to_table(page_str, dev_id=pdf_rec["dev_id"], sales_manager=pdf_rec["sales_manager"])
        page_str = self.replace_page_text(PATTERN_PAGE_TEXT_REPLACE_AFTER_REPHRASE, page_str, dev_id=pdf_rec['dev_id'], sales_manager=pdf_rec['sales_manager'])
        
        with open(text_before_sub_file_name, "w", encoding='utf-8') as f:
            f.write(page_str_before_sub)
            f.close()
                         
        with open(text_file_name, "w", encoding='utf-8') as f:
            f.write(page_str)
            f.close()
            
        self.logger.info(f'{func_name}: Complete to write {text_file_name}')                                
            
        return {
            'start_page_index': remark3_start_page_index,
            'end_page_index': remark3_end_page_index, 
            'remark_text_file': text_file_name
        }             
        
    def convert_unit_str_to_table_A006(self, line, last_table_info, unit_items=None, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name

        patterns = [
            {'from': '\s*&\s*', 'to': ','},
        ]
        
        if unit_items is None:
            unit_items = []
        
        for pattern in patterns:
            line = re.sub(pattern['from'], pattern['to'], line)
        
        if last_table_info is None:
            unit_items.append(['Tower', 'Floor', 'Flat'])
        else:
            unit_items.extend(last_table_info) 
                                
        # unit_str = line.replace(', ', f"\n{match.group('block')} ")
        if dev_id in [7227]:
            line = re.sub(r"(Tower \d+),", "\g<1>\n", line)
        units = line.split('\n')
        

        for unit in units:
            # transform unit from Flat A, 10-12/F,15-18/F, Tower 1 to Flat A, 10/F-12/F,15/F-18/F, Tower 1 if happened 
            # in GRAND JETÉ PHASE 1_飛揚第1期_PHASE 1-3Q-75552240903003PR.pdf
            unit = self.transform_unit_str_for_A006(unit)
            
            # pattern = r'Flat[s]*(?P<flat>(?:\s*[A-Z]\s*[,&]*)+)(?P<floor>(?:\s*\d+)\/F){0,1}\s*of\s*Tower\s*(?P<block>[A-Z0-9]+)'
            # test case
            # Flat E of 16/F, 17/F, 18/F,19/F, Tower 2
            patterns = [
                r'Flat[s]*(?P<flat>(?:\s*[A-Z]\s*[,&]*)+)(?:of|)(?P<floor>(?:\s*\d+\/F(?:,|))+){0,1}\s*(?:of|)\s*Tower\s*(?P<block>[A-Z0-9]+)', 
                r'Flat[s]*(?P<flat>(?:\s*[A-Z]\s*[,&]*)+)(?:\s*on\s*|)(?P<floor>((?:\s*\d+)\/F\s*(?:,|&|-|)\s*)*)\s*of\s*Tower\s*(?P<block>[A-Z0-9]+)',
            ]
            
            
            for pattern in patterns:
                match_unit_info = re.search(pattern, unit)
                if match_unit_info is not None:
                    break
                
            if match_unit_info is not None:
                unit_item = [ 
                    match_unit_info['block'] if match_unit_info['block'] is not None else '@', 
                    match_unit_info['floor'] if match_unit_info['floor'] is not None else '@', 
                    match_unit_info['flat'] if match_unit_info['flat'] is not None else '@']
                unit_items.append(unit_item)
            else:
                self.logger.warning(f"{func_name}: No match unit: {unit} for pattern {pattern}")

        result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
        
        return unit_items, result
        
    def explode_table_dict(self, table_dict, col_index):
        table_dict_adj = []
        if len(table_dict) > 0:
            no_of_cols = len(table_dict[0])
            if col_index < no_of_cols:
                for row in table_dict:
                    # if ',' in row[col_index]:
                    cell_split = row[col_index].split(',')
                        
                    for item in cell_split:
                        list_to_create = []
                        for col_i in range(0, no_of_cols):
                            if col_i == col_index:
                                list_to_create.append(item)
                            else:
                                list_to_create.append(row[col_i])
                        table_dict_adj.append(list_to_create)                                                
            else:
                table_dict_adj = table_dict
        else:
            table_dict_adj = table_dict
    
        return table_dict_adj
    
    def transform_unit_str_for_A006(self, unit_str):
        # transform unit from Flat A, 10-12/F,15-18/F, Tower 1 to Flat A, 10/F-12/F,15/F-18/F, Tower 1 if happened 
        # in GRAND JETÉ PHASE 1_飛揚第1期_PHASE 1-3Q-75552240903003PR.pdf
        
        pattern_floor_transforms = [
            {"from": r"([G0-9]+)(\-)([G0-9]+)(\/F)", "to": "\g<1>\g<4>\g<2>\g<3>\g<4>"}
        ]
            
        for pf in pattern_floor_transforms:
            unit_str = re.sub(pf['from'], pf['to'], unit_str)
            
        return unit_str                                
                        
    def convert_unit_str_to_table(self, page_str, dev_id, sales_manager):
        # replace unit str to json dict for Southland 7585/9000
        lines = page_str.split('\n') if page_str is not None else []
# line 33
        prev_line, last_table_info, last_table_index = '', None,  None
        for index, line in enumerate(lines):
            
            # debug statement
            # if index == 70:
            #     print('hello')
            
            # init unit_items for each case of next action case            
            unit_items = []                
            res = self.search_pattern(PATTERN_UNIT_STR_TO_LIST, line, dev_id=dev_id, sales_manager=sales_manager)
            res_exclude = self.search_pattern(PATTERN_UNIT_STR_TO_LIST_EXCLUDE, line, dev_id=dev_id, sales_manager=sales_manager)
            if res['code'] is not None and res_exclude['code'] is None:
                next_action = res['next_action']
                if res['next_action'] == 'A001':
                    prev_line_cond = (re.search('(applicable to.*designated residential properties listed.*)|applicable to:', prev_line.lower(), flags=re.IGNORECASE) is not None)

                    if prev_line_cond:
                        line = line.strip(":")
                        patterns = [
                            {'from': 'and Tower', 'to': '\nTower'}
                        ]

                        for pattern in patterns:
                            line = re.sub(pattern['from'], pattern['to'], line)

                        units = line.split('\n')

                        for unit_index, unit in enumerate(units):
                            if 'and' in unit:
                                match = re.search(r'(?P<block>Tower \d+\([A-Z0-9]+\))', unit)    
                                if match is not None:
                                    unit = unit.replace('and', f"\n{match.group('block')}")
                                units[unit_index] = unit
                                
                        units_str = "\n".join(units)
                        units = units_str.split('\n')   
                        # preprocess unit end
                        unit_items.append(['Tower', 'Floor', 'Flat'])

                        for unit in units:
                            match = re.search(r'(?P<block>Tower \d+\([A-Z0-9]+\))\s*(?P<floor>[0-9,]+)\/F\s*Unit\s(?P<flat>[A-Z0-9])', unit)
                            if match is not None:
                                unit_item = [match.group('block'), match.group('floor'), match.group('flat')]
                                unit_items.append(unit_item)                
                        
                        result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=last_table_info, dev_id=dev_id, sales_manager=sales_manager)
                        unit_dict = {'regex_code': result['regex_code']}    
                        unit_dict['table_dict'] =  result['table_dict']
                        unit_str = json.dumps(unit_dict) 
                        lines[index] = unit_str  
                    
                elif res['next_action'] in ('A002'):
                    patterns = [
                        {'from': '\s*and', 'to': ','},
                    ]
                    
                    for pattern in patterns:
                        line = re.sub(pattern['from'], pattern['to'], line)
                    
                    match = re.search(r'(?P<block>(?:Tower|Mansion) .*): ', line)    
                    if match is not None:
                        # if previous is table, no need to add table header
                        if last_table_info is None:
                            unit_items.append(['Tower', 'Floor', 'Flat'])
                        else:
                            unit_items.extend(last_table_info) 
                        
                        unit_str = line.replace(', ', f"\n{match.group('block')}: ")
                        units = unit_str.split('\n')

                        for unit in units:
                            match_unit_info = re.search(r'(?P<block>(Tower|Mansion) [A-Z0-9]+):\s*Unit\s*(?P<flat>[A-Z0-9]+)\s*(?:of|on)\s*(?P<floor>[0-9]+)\/F', unit)
                            if match_unit_info is not None:
                                unit_item = [match_unit_info['block'], match_unit_info['floor'], match_unit_info['flat']]
                                unit_items.append(unit_item)
                            else:
                                self.logger.info('match_unit_info is empty')                                    

                        result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                        
                        unit_dict = {'regex_code': result['regex_code']}    
                        unit_dict['table_dict'] =  result['table_dict']
                        unit_str = json.dumps(unit_dict) 
                        last_table_index = index if last_table_index is None else last_table_index  
                        if last_table_index < index:
                            lines[index] = ''                           
                        lines[last_table_index] = unit_str  
                elif res['next_action'] == 'A003':
                    patterns = [
                        {'from': 'or', 'to': ','},
                        {'from': ';', 'to': ''},
                    ]
                    
                    for pattern in patterns:
                        line = re.sub(pattern['from'], pattern['to'], line)
                    
                    if ',' in line:
                        match = re.search(r'(?P<flat>Flat [A-Z0-9]+),', line)    
                        if match is not None:
                            # if previous is table, no need to add table header
                            if last_table_info is None:
                                unit_items.append(['Floor', 'Flat'])
                            else:
                                unit_items.extend(last_table_info) 
                            
                            # remove comma after flast e.g. Flat A, => Flat A
                            line = re.sub(r'(Flat [A-Z0-9]+),', '\g<1>:', line)
                            unit_str = line.replace(', ', f"\n{match.group('flat')}: ")
                            units = unit_str.split('\n')

                            for unit in units:
                                pattern = r'Flat (?P<flat>[A-Z0-9]+):\s*(?P<floor>[0-9]+)\/{0,1}F'
                                match_unit_info = re.search(pattern, unit)
                                if match_unit_info is not None:
                                    unit_item = [ match_unit_info['floor'], match_unit_info['flat']]
                                else:
                                    self.logger.warning(f"No match unit: {unit} for pattern {pattern} under {next_action}")
                                unit_items.append(unit_item)

                            result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                            
                            unit_dict = {'regex_code': result['regex_code']}    
                            unit_dict['table_dict'] =  result['table_dict']
                            unit_str = json.dumps(unit_dict) 
                            last_table_index = index if last_table_index is None else last_table_index  
                            if last_table_index < index:
                                lines[index] = ''                           
                            lines[last_table_index] = unit_str  
                            # lines[index] = f'{unit_items}'
                elif res['next_action'] == 'A004':
                    patterns = [
                        {'from': '\s*(?:and|\&)', 'to': ','},
                        {'from': ',\s*,', 'to': ','},
                        {'from': ',\s*Tower', 'to': '|Tower'},
                    ]
                    
                    for pattern in patterns:
                        line = re.sub(pattern['from'], pattern['to'], line)
                    
                    split_char = '|' if 'split_char' not in res else res['split_char']
                    units = line.split(split_char)
                    unit_items.append(['Tower', 'Floor', 'Flat'])                            

                    for unit in units:
                        pattern = r'Tower\s*\d+\((?P<block>[A-Z0-9]+)\)\s*(?P<floor>[0-9/Fand, -]+)\s*Unit\s*(?P<flat>[A-Z]+)'
                        match_unit_info = re.search(pattern, unit)
                        if match_unit_info is not None:
                            unit_item = [match_unit_info['block'], match_unit_info['floor'], match_unit_info['flat']]
                            unit_items.append(unit_item)

                        else:
                            self.logger.warning(f"No match unit: {unit} for pattern {pattern} under {next_action}")

                    result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                
                    unit_dict = {'regex_code': result['regex_code']}    
                    unit_dict['table_dict'] =  result['table_dict']
                    unit_str = json.dumps(unit_dict) 
                    last_table_index = index if last_table_index is None else last_table_index  
                    if last_table_index < index:
                        lines[index] = ''                           
                    lines[last_table_index] = unit_str                     

                elif res['next_action'] in ('A005'):
                    patterns = [
                        {'from': '\s*and', 'to': ','},
                        {'from': ' ,', 'to': ', '},
                    ]
                    
                    for pattern in patterns:
                        line = re.sub(pattern['from'], pattern['to'], line)
                    
                    # if ',' in line:
                    match = re.search(r'(?P<block>(?:Mansion|Tower)\s*[A-Z0-9]+:\s*Unit\s[A-Z]\s*on\s*)(?:(?:(?:\s*\s*\d+\/F)\s*(?:,|and){0,1}){2,})', line)
                    if match is None:
                        match = re.search(r'(?P<block>(?:Tower|Mansion) .*:) ', line)
                        
                    if match is not None:
                        # if previous is table, no need to add table header
                        if last_table_info is None:
                            unit_items.append(['Tower', 'Floor', 'Flat'])
                        else:
                            unit_items.extend(last_table_info) 
                                                
                        unit_str = line.replace(', ', f"\n{match.group('block')} ")
                        units = unit_str.split('\n')

                        for unit in units:
                            pattern = r'(?P<block>(Tower|Mansion) [A-Z0-9]+):\s*Unit\s*(?P<flat>[A-Z0-9]+)\s*(?:of|on)\s*(?P<floor>[0-9]+)\/F'
                            match_unit_info = re.search(pattern, unit)
                            if match_unit_info is not None:
                                unit_item = [match_unit_info['block'], match_unit_info['floor'], match_unit_info['flat']]
                                unit_items.append(unit_item)
                            else:
                                self.logger.warning(f"No match unit: {unit} for pattern {pattern} under {next_action}")

                        result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                        
                        unit_dict = {'regex_code': result['regex_code']}    
                        unit_dict['table_dict'] =  result['table_dict']
                        unit_str = json.dumps(unit_dict) 
                        last_table_index = index if last_table_index is None else last_table_index  
                        if last_table_index < index:
                            lines[index] = ''                           
                        lines[last_table_index] = unit_str  
                elif res['next_action'] in ('A006'):

                    # for debuging use
                    # if line == 'Flat A of Tower 1; (Except Flat A, 10-18/F of Tower 1)':
                    #     print('hello')

                    # change Flat A of Tower 1; (Except Flat A, 10-18/F of Tower 1) to Flat A of Tower 1 (Except Flat A, 10-18/F of Tower 1)
                    # in GRAND JETÉ PHASE 1_飛揚第1期_PHASE 1-3Q
                    pattern_remove_invalid_break_chars = [
                        { 'from': r'(?i)(\;)(\s*\(Except)', 'to': '\g<2>'},
                    ]      
                    
                    for pattern_ribc in pattern_remove_invalid_break_chars:
                        line = re.sub(pattern_ribc['from'], pattern_ribc['to'], line)                  
                    
                    match_unit_except = re.search(r'\(Except\s*(?P<units_except>.*)\)', line, flags=re.IGNORECASE)
                    if match_unit_except is not None:
                        line_except = match_unit_except.group('units_except')
                        unit_items_except, parsed_table_except = self.convert_unit_str_to_table_A006(line_except, last_table_info=None, unit_items=None, dev_id=dev_id, sales_manager=sales_manager)
                        if unit_items_except is not None and len(unit_items_except) > 1:
                            unit_items_except.pop(0)
                    else:
                        unit_items_except, parsed_table_except = None, None
                        
                    patterns = [
                        {'from': '\s*&\s*', 'to': ','},
                    ]
                    
                    for pattern in patterns:
                        line = re.sub(pattern['from'], pattern['to'], line)
                    
                    if last_table_info is None:
                        unit_items.append(['Tower', 'Floor', 'Flat', 'Except'])
                    else:
                        unit_items.extend(last_table_info) 
                       
                    split_char_exist = False                                            
                    # unit_str = line.replace(', ', f"\n{match.group('block')} ")
                    
                    units = []
                    if sales_manager in [SALES_MANAGER_NEW_WORLD]:
                        units = re.sub(r'\)\s*(,|and)\s*', ')\n', line).split('\n')
                        split_char_exist = len(units) > 0 
                    else:
                        for split_char in ['\n', ';']:
                            if split_char in line:
                                units = line.split(split_char)
                                split_char_exist = True
                                break
                        
                    if not split_char_exist and (re.search(r'^\(Except\s*.*\)\.{0,1}$', line, flags=re.IGNORECASE) is None):
                        units = [line]
                        
                    if len(units) == 0:
                        result = {}
                        result['regex_code'] = REGEX_UNIT_BLOCK_FLOOR_FLAT_01
                        result['table_dict'] = []
                        result['table_dict'].append(["Tower", "Floor", "Flat", "Except"])
                        result['table_dict'].append(['@', '@', '@', json.dumps(parsed_table_except['table_dict']) if parsed_table_except is not None else '@'])
                    else:
                        if sales_manager in [SALES_MANAGER_NEW_WORLD, SALES_MANAGER_ASCEND_SPEED_LIMITED]:
                            unit_patterns = [
                                res['regex']
                            ]
                        else:
                                # r'Flat[s]*(?P<flat>(?:\s*[A-Z]\s*[,&]*)+)(?P<floor>(?:\s*\d+)\/F){0,1}\s*of\s*Tower\s*(?P<block>[A-Z0-9]+)',
                            unit_patterns = [
                                r'Flat[s]*(?P<flat>(?:\s*[A-Z]\s*[,&]*)+)(?:\s*on\s*|)(?P<floor>((?:\s*\d+)\/F\s*(?:,|&|-|)\s*)*)\s*of\s*Tower\s*(?P<block>[A-Z0-9]+)',
                                r'All\s*Flats (?P<flat>(?:[A-Z]|))\s*(?P<floor>(?:\s*\d+|)(?:\/F|))of\s*Tower\s*(?P<block>[A-Z0-9]+)'
                            ]                        
                        for unit in units:
                            pattern_matched = False

                            # transform unit from Flat A, 10-12/F,15-18/F, Tower 1 to Flat A, 10/F-12/F,15/F-18/F, Tower 1 if happened 
                            # in GRAND JETÉ PHASE 1_飛揚第1期_PHASE 1-3Q-75552240903003PR.pdf
                            unit = self.transform_unit_str_for_A006(unit)

                            if not check_empty_str(unit):
                                for pattern in unit_patterns:
                                    match_unit_info = re.search(pattern, unit)
                                    if match_unit_info is not None:
                                        unit_item = [ 
                                            re.sub('\s*(and)\s*', ',', match_unit_info['block']) if not check_empty_str(match_unit_info['block']) else '@', 
                                            re.sub('\s*(and)\s*', ',', match_unit_info['floor']) if not check_empty_str(match_unit_info['floor']) else '@', 
                                            re.sub('\s*(and)\s*', ',', match_unit_info['flat']) if not check_empty_str(match_unit_info['flat']) else '@',
                                            json.dumps(parsed_table_except['table_dict']) if parsed_table_except is not None else '@']
                                        unit_items.append(unit_item)
                                        pattern_matched = True
                                        break

                                if not pattern_matched:
                                    self.logger.warning(f"No match unit: {unit} for pattern {pattern} under {next_action}")
                        result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                                        
                    unit_dict = {'regex_code': result['regex_code']}    
                    
                    # explode cell with comma e.g A,C in EL FUTURO_名日‧九肚山-4ZZG
                    col_len = len(result['table_dict'][0])
                    result_adj = result['table_dict']
                    # for col_i in range(0, col_len):
                    #     result_adj = self.explode_table_dict (result_adj, col_i)
                    result_adj = self.explode_table_dict (result_adj, 2)                        
                    unit_dict['table_dict'] =  result_adj
                    
                    last_table_index = index if last_table_index is None else last_table_index  
                    # should be here after last_table_index
                    # r'($Designated .*bedroom residential property\n)'
                    last_line = lines[last_table_index-1].strip('[ ]+') if last_table_index is not None and last_table_index >= 0 else None
                    last_line = last_line if last_line is not None and re.search(PATTERN_JSON_TABLE_REF_CONDITION, last_line, flags=re.IGNORECASE) is not None else None
                    unit_dict["ref"] = last_line
                    unit_str = json.dumps(unit_dict) 

                    if last_table_index < index:
                        lines[index] = ''                           
                    lines[last_table_index] = unit_str  
                elif res['next_action'] == 'A007':
                    patterns = [
                        {'from': '\s*(?:and|\&)\s*', 'to': ','},
                        {'from': ',\s*,', 'to': ','},
                    ]
                    
                    for pattern in patterns:
                        line = re.sub(pattern['from'], pattern['to'], line)
                    
                    split_char = '|' if 'split_char' not in res else res['split_char']
                    
                    units = line.strip(split_char).split(split_char)

                    if last_table_info is None:
                        unit_items.append(['Tower', 'Floor', 'Flat', 'Except'])
                    else:
                        unit_items.extend(last_table_info) 

                    for unit in units:
                        # transform unit from Flat A, 10-12/F,15-18/F, Tower 1 to Flat A, 10/F-12/F,15/F-18/F, Tower 1 if happened 
                        # in GRAND JETÉ PHASE 1_飛揚第1期_PHASE 1-3Q-75552240903003PR.pdf
                        unit = self.transform_unit_str_for_A006(unit)                        
                        
                        pattern = res['regex']
                        match_unit_info = re.search(pattern, unit)
                        
                        if match_unit_info is not None:
                            unit_item = [match_unit_info['block'], match_unit_info['floor'], match_unit_info['flat'], '@']
                            unit_items.append(unit_item)

                        else:
                            self.logger.warning(f"No match unit: {unit} for pattern {pattern} under {next_action}")

                    result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                
                    unit_dict = {'regex_code': result['regex_code']}    
                    unit_dict['table_dict'] =  result['table_dict']
                    
                    last_table_index = index if last_table_index is None else last_table_index                      
                    last_line = lines[last_table_index-1].strip('[ ]+') if last_table_index is not None and last_table_index >= 0 else None                    
                    last_line = last_line if last_line is not None and re.search(PATTERN_JSON_TABLE_REF_CONDITION, last_line, flags=re.IGNORECASE) is not None else None
                    unit_dict["ref"] = last_line                                        
                    unit_str = json.dumps(unit_dict) 
                    
                    if last_table_index < index:
                        lines[index] = ''                           
                    lines[last_table_index] = unit_str                     
                elif res['next_action'] == 'A008':
                    
                    match_block = re.search(r'(?P<block>Tower [A-Z0-9]+)', line)    
                    if match_block is not None:
                        unit_str = line.replace(', ', f"\n{match_block.group('block')} ")
                        units = unit_str.split('\n')
                    
                    # if previous is table, no need to add table header
                    if last_table_info is None:                        
                        unit_items.append(['Tower', 'Floor', 'Flat'])
                    else:
                        unit_items.extend(last_table_info) 

                    for unit in units:
                        pattern = r'Tower (?P<block>[A-Z0-9]+) (?P<floor>\d+)(?P<flat>[A-Z])'
                        match_unit_info = re.search(pattern, unit)
                        if match_unit_info is not None:
                            unit_item = [match_unit_info['block'], match_unit_info['floor'], match_unit_info['flat']]
                            unit_items.append(unit_item)
                        else:
                            self.logger.warning(f"No match unit: {unit} for pattern {pattern} under {next_action}")

                    # result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                
                    # unit_dict = {'regex_code': result['regex_code']}    
                    # unit_dict['table_dict'] =  result['table_dict']
                    # unit_str = json.dumps(unit_dict) 
                    # last_table_index = index if last_table_index is None else last_table_index  
                    # if last_table_index < index:
                    #     lines[index] = ''                           
                    # lines[last_table_index] = unit_str 
                    last_table_index, lines = self.parse_pdf_table_n_update_contents(index, last_table_index, lines, unit_items, dev_id, sales_manager)       
                    
                elif res['next_action'] == 'A009':
                    patterns = [
                        {'from': '\s*(?:and|\&)\s*', 'to': ','},
                        {'from': ',\s*,', 'to': ','},
                        {'from': '(\d+),(\d+)', 'to': '\g<1>\g<2>'},
                        {'from': '(\d+),(\d+),(\d+)', 'to': '\g<1>\g<2>\g<3>'},
                    ]
                    
                    for pattern in patterns:
                        line = re.sub(pattern['from'], pattern['to'], line)
                    
                    match_cash = re.search(r'HK(?P<amount>\$[0-9,]+)', line)
                    if match_cash is not None:
                        amount = match_cash.group('amount')

                    split_char = ',' if 'split_char' not in res else res['split_char']
                    
                    units = line.strip(split_char).split(split_char)
                    units = list(reversed(units))
                    if last_table_info is None:
                        unit_items.append(['Tower', 'Floor', 'Flat', 'Amount'])
                    else:
                        unit_items.extend(last_table_info) 

                    for unit in units:
                        pattern = r'Unit (?P<flat>[A-Z0-9]+) of (?P<floor>(?:[A-Z0-9]+))\/F( in Tower (?P<block>\d+)){0,1}'
                        match_unit_info = re.search(pattern, unit, flags=re.IGNORECASE)
                        if match_unit_info is not None:
                            unit_item = [
                                match_unit_info['block'] if 'block' in match_unit_info.groupdict() else None, 
                                match_unit_info['floor'] if 'floor' in match_unit_info.groupdict() else None, 
                                match_unit_info['flat'] if 'flat' in match_unit_info.groupdict() else None, 
                                amount]
                            unit_items.append(unit_item)

                        else:
                            self.logger.warning(f"No match unit: {unit} for pattern {pattern} under {next_action}")

                    result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
                
                    unit_dict = {'regex_code': result['regex_code']}    
                    unit_dict['table_dict'] =  result['table_dict']
                    unit_str = json.dumps(unit_dict) 
                    last_table_index = index if last_table_index is None else last_table_index  
                    if last_table_index < index:
                        lines[index] = ''                           
                    lines[last_table_index] = unit_str                     
                    
            else:
                # reset last_table_index for A002 CASE
                last_table_index = None
                     
            # reset last_table_info if previous line is not unit table
            last_table_info = unit_items if len(unit_items) > 0 else None                         
                
            prev_line = line         
                    

        page_str = '\n'.join(lines)
        
        return page_str

    def parse_pdf_table_n_update_contents(self, line_index, last_table_index, lines, unit_items=None, dev_id=None, sales_manager=None):
        result = self.parse_pdf_table(this_page_index=-1, table_dict=unit_items, last_table_info=None, dev_id=dev_id, sales_manager=sales_manager)
    
        unit_dict = {'regex_code': result['regex_code']}    
        unit_dict['table_dict'] =  result['table_dict']
        unit_str = json.dumps(unit_dict) 
        last_table_index = line_index if last_table_index is None else last_table_index  
        if last_table_index < line_index:
            lines[line_index] = ''                           
        lines[last_table_index] = unit_str
        
        return last_table_index, lines
                     
    def extract_part_remark_pdf_page(self, pdf_rec:Dict, start_page_field='doc_part_2_last_page'):
        
        result = {'term_start_page_index': None, 'term_end_page_index': None, 'remark_word_file': None, 'remark_pdf_file': None}
        
        source_pdf_file = os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], pdf_rec['file_name'])
        remark_pdf_dir = self.get_remark_pdf_file_folder(pdf_rec)
        if not os.path.exists(remark_pdf_dir):
            os.makedirs(remark_pdf_dir)    

        remark_pdf_file = os.path.join(remark_pdf_dir, f"{pdf_rec['file_name'][:-4]}_remark.pdf")
        remark_word_file = f'{remark_pdf_file[:-4]}.docx'

        start_page_index = 0
        if pdf_rec[start_page_field] is not None:
            start_page_index = pdf_rec[start_page_field]-1 
                    
        remark3_result = self.extract_part3_remark_to_text(pdf_rec, source_pdf_file, start_page_index)
        remark3_result['remark_word_file'] = None
        remark3_result['remark_pdf_file'] = None

        if pdf_rec[start_page_field] is None:
            pdf_rec[start_page_field] = max(0, remark3_result['start_page_index'])
                
        # Only convert to word if word parser is used as ONTOLO (6205) extract blank page from p172 to p205 from ONTOLO_朗濤-07422240319001RT.pdf               
        # and create error when convert pdf to word
        if pdf_rec['remark_parser_pl'] == REMARK_PARSER_WORD:
            if self.word_app is None:
                self.word_app = win32com.client.Dispatch("Word.Application")
        
            try:
                self.logger.info(f"Extract page from {remark3_result['start_page_index']+1} to {remark3_result['end_page_index']+1} to {remark_pdf_file}")
                extract_pages_from_pdf(source_pdf_file, remark_pdf_file, remark3_result['start_page_index'], remark3_result['end_page_index'])
                self.logger.info(f'Remark file [{remark_pdf_file}] is extracted successfully.')
                # False to make convert word not done
                convert_word_succeed = False
                for word_try_count in range(0,3):
                    try:
                        # convert pdf to text too.                    
                        pdf_file = self.get_remark_pdf_file_location(pdf_rec)
                        doc = self.convert_pdf_to_word(remark_pdf_file, remark_word_file)                    
                        self.logger.info(f"Complete to generate remark word file [{remark_word_file}] from [{remark_pdf_file}]")

                        if doc is not None:
                            doc.Close()
                            doc = None
                            
                        convert_word_succeed = True
                        self.logger.info(f'Part 3 Remark word file [{remark_word_file}] is generated successfully.')
                    except Exception as err:
                        self.logger.error(f'err: {err}')
                        self.logger.error(f'trace: {traceback.format_exc()}')
                        self.logger.error(f'Error in retry count {word_try_count}')
                        
                    if convert_word_succeed:
                        break
                                            
            except Exception as err:
                self.logger.error(f'err: {err}')
                self.logger.error(f'trace: {traceback.format_exc()}')
                
            if not os.path.exists(remark_word_file):
                with open(remark_word_file[:-4] + 'no-payterm.txt', 'w') as file:
                    pass
                self.logger.error(f'No payment term word file {remark_word_file} is created.')
            else:
                self.logger.info(f'Payment term word file {remark_word_file} is created.')
                
            if not check_empty_str(remark_word_file):
                remark3_result['remark_word_file'] = remark_word_file    
                remark3_result['remark_pdf_file'] = remark_pdf_file    

        return remark3_result
    
    def read_para_text_info(self, bullet_text, para_text, line_indent_setting, paragraph=None):
        # no_of_space_for_tab kept no of space equaivalent to tab for visual debuging purpose        
        no_of_space_for_tab = 0
        result = {'no_of_space': None, 'tab_stops' : []}

        # no_of_space is for visual debuging purpose        
        if bullet_text == '':
            no_of_space = int(line_indent_setting['total'])  
        else:
            no_of_space = int(line_indent_setting['left'])

        tab_stops = []
        if paragraph is not None:
            try:
                # change range to Range
                for tab_stop in paragraph.Range.ParagraphFormat.TabStops:
                    # tab_stops.append(f"Position: {tab_stop.Position}, Alignment: {tab_stop.Alignment}")
                    tab_stops.append(tab_stop.Position)
            except Exception as err:
                self.logger.error(f'err: {err}')
                self.logger.error(f'trace: {traceback.format_exc()}')
            
            for index, char in enumerate(para_text):
                if char == '\t': 
                    if (index+1) <= len(tab_stops):
                        no_of_space_for_tab += tab_stops[index]
                    else:
                        no_of_space_for_tab += TAB_TO_SPACE_COUNT
                else:
                    break
              
        no_of_space = no_of_space + int(no_of_space_for_tab)

        result['no_of_space'] = no_of_space               
        result['tab_stops'] = tab_stops
        
        return result
    
    def decode_para_table_to_matrix(self, tables):
        table_str, row_str = '', ''
        result, tables_elem = {'matrix': None, 'table_str': None, 'row_count': None, 'col_count': None}, []
        for tbl in tables:
            rows = []
            row_str = ''
            for i in range(1, tbl.Rows.Count+1):
                row = []
                for j in range(1, tbl.Columns.Count+1):
                    cell_text = ''
                    # catch exception for vertical/hortizontal merge cell when refering the cell not exist 
                    try:
                        cell_text = tbl.Cell(i,j).Range.text
                        cell_text = cell_text.strip(TRIM_CHARS)
                        cell_text = re.sub(PATTERN_CLEAN_TABLE_STR_TO_SINGLE_SPACE, ' ', cell_text).strip()
                    except:
                        pass                        
                    row.append(cell_text)
                    row_str = ','.join([row_str, cell_text])
                rows.append(row)
            table_str = '|'.join([table_str, row_str])
            tables_elem.append(rows)
        
        result['matrix'] = tables_elem    
        result['table_str'] = table_str
        result['row_count'] = tbl.Rows.Count
        result['col_count'] = tbl.Columns.Count
        
        
        return result
    
    def resolve_bullet_a_false_para_text(self, bullet_text, para_text, dev_id, sales_manager):
        bullet_a_false = False
        search_bullet_a_false_para = self.search_regex_pattern(PATTERN_PARA_BULLET_A_FALSE_PARAS, [para_text], dev_id=dev_id, sales_manager=sales_manager)        

        search_chinese = re.search(r'^[\u4e00-\u9fff]+', para_text)
        
        if bullet_text == 'a' and (search_chinese is None):
            bullet_a_false = True
        elif bullet_text in ('A','A)') and (search_bullet_a_false_para['regex'] is not None):
            bullet_a_false = True

        if bullet_a_false:
            para_text = f'{bullet_text} {para_text.strip()}' 
            bullet_text = ''
                
        return bullet_a_false, bullet_text, para_text
    
    def detect_payment_plan_bullet(self, bullet_text, para_text, dev_id, sales_manager):
        para_text_combine = f'{bullet_text} {para_text}'.strip()
        search_p_payplan = self.search_regex_pattern(PATTERN_PARA_PAYMENT_PLAN, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)            
        search_p_payplan_except = self.search_regex_pattern(PATTERN_PARA_PAYMENT_PLAN_EXCEPT, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)            
        search_b_payplan = self.search_regex_pattern(PATTERN_PARA_BULLET_PAYMENT_PLANS, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)
        if search_p_payplan['code'] is not None and search_p_payplan_except['code'] is None and search_b_payplan['code'] is not None:
            # as bullet order = 1 make the bullet in next level but payment plan have no further characteristics
            # for dev=8906 and (srpe_dev_doc_id=7888)
            # if dev_id in [8906]:
            search_b_payplan['bullet_order'] = search_b_payplan['bullet_order'] + 10 if search_b_payplan['bullet_order'] is not None else None
            return search_b_payplan
        
        return {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
    
    def validate_next_level_for_roman_bullet(self, this_node, search_b_alpha_roman_common, search_b_roman, search_b_common_except):
        # (b)   PARA_BC_06(2)
        # (c)   PARA_BC_06(3)
        #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)
        
        return this_node.pattern['code'] == search_b_alpha_roman_common['code'] and \
            (search_b_roman['bullet_order'] == 1) and (len(this_node.children) == 0) and \
            (search_b_common_except['code'] is None)
    
    def get_para_join_text(self, texts, level, start_node: AnyNode, dev_id, sales_manager):
        para_index = 0
        try:
            for para in start_node.paragraphs:
                if (para_index == 0) and level > 1:
                    para_text = f"{start_node.bullet_text} {para['text']}"
                else:                
                    para_text = para['text']
                    
                texts.append(para_text)
                para_index += 1

            level += 1            
            if len(start_node.children) > 0:
                for child in start_node.children:
                    texts = self.get_para_join_text(texts, level, child, dev_id, sales_manager)                         
        except Exception as err:
            self.logger.error(f'Error: {err}')
            self.logger.error(f'Traceback: {traceback.format_exc()}')

        return texts

    def clean_and_update_para_bullet_id(self, root_node: AnyNode, dev_id, sales_manager, revision_date=None):
        i = 1
        w = Walker()
        node: AnyNode = None
        for pre, _, node in RenderTree(root_node):                    
            bullet_id = ""
            bullet_id_related = []
            node.bullet_text = re.sub(TRIM_BULLET, "", node.bullet_text)
            node.date_regex_code, node.date_from, node.date_to = None, None, None
            revision_date = datetime(1900, 1, 1) if revision_date is None else revision_date
            
            if hasattr(node, 'pattern'):
                if 'code' in node.pattern:
                    if node.pattern['code'] is not None and re.search('^PARA_BPP', node.pattern['code']):
                        payment_term = None
                        if len(node.paragraphs) > 0:
                            payment_plan_str = node.paragraphs[0]['text']
                            search_payment_term = self.search_pattern(PATTERN_PARA_EXTRACT_PLAN_FROM_PAYMENT_NAMES, payment_plan_str, dev_id=dev_id, sales_manager=sales_manager)
                            if search_payment_term['code'] is not None:
                               payment_term = search_payment_term['match'].group('payment_term')
                        
                        if payment_term is None:
                            if hasattr(node, 'bullet_text'):
                                payment_term = re.sub('[^A-Za-z0-9]', '', node.bullet_text)
                        
                        node.payment_term = payment_term.upper() if payment_term is not None else payment_term
            # concat the last sentence with low char length in order to let lang detection correct 
            # as lang detection fail no char length ~< 10
            for i, p_node in enumerate(PreOrderIter(node)):           
                para_lens = len(p_node.paragraphs)
                
                if para_lens > 0:
                    for i in range(0, min(2, para_lens)):
                        search_res = self.search_pattern(PATTERN_COMBINE_NODE, p_node.paragraphs[i]['text'], dev_id=dev_id, sales_manager=sales_manager)
                        if search_res['code'] is not None:
                            para_texts = []
                            for children in p_node.children:
                                for index, para in enumerate(children.paragraphs):
                                    if index == 0:
                                        para['text'] = f"{children.bullet_text} {para['text']}"
                                        para_texts.append(para)
                                    else:                                    
                                        para_texts.append(para)
                            
                            p_node.paragraphs.extend(para_texts)
                            p_node.children = []
                            # prevent next iteration after node combined
                            break
                        
                    for i in range(0, min(2, para_lens)):
                        search_res = self.search_pattern(PATTERN_PARA_JOIN, p_node.paragraphs[i]['text'], dev_id=dev_id, sales_manager=sales_manager)
                        if search_res['code'] is not None:
                            level, texts = 1, []
                            if len(p_node.children) > 0:
                                texts = self.get_para_join_text(texts, level, p_node, dev_id, sales_manager)
                                if not hasattr(p_node, 'para_join_text'):
                                    joined_text = '\n'.join(texts)
                                    for replace in search_res['replaces']:
                                        joined_text = re.sub(replace['from'], replace['to'], joined_text, flags=re.IGNORECASE)                                
                                    p_node.para_join_text = joined_text                                
                                break
                            
                # cascade specific sentence to child when condition meet
                # e.g. 7365\price_list\remark\SILVERSANDS-2K-75028240325002PR_remark_formatted.txt
                prev_para_text = ''
                flag_na_unit, flag_regex_exist, index_regex = False, False, 0
                cascade_unit_to_child, start_move_unit_section = False, False
                for index, para in enumerate(p_node.paragraphs):
                    # if 'Only applicable to the Purchaser who chooses to purchase Unit G listed in this price list.' in para['text']:
                    #     print('hello')                  
                        
                    search_res = self.search_pattern(PATTERN_CASCADE_UNIT_TO_CHILD, para['text'], dev_id=dev_id, sales_manager=sales_manager)
                    if search_res['code'] is not None:
                        cascade_unit_to_child = True
                        
                    if (cascade_unit_to_child) and ('"regex_code"' in para['text']):
                        start_move_unit_section = True
                                            
                    if start_move_unit_section:
                        for x_child in p_node.children:
                            if len(x_child.paragraphs) > 0:
                                if p_node.paragraphs[index] not in x_child.paragraphs:
                                    x_child.paragraphs.append(p_node.paragraphs[index])
                                                                    
                    # should use PARA_CASCADE_CHILD_03 & PARA_CASCADE_CHILD_04 to search value to idenfity two diff. setence by regex_code
                    # if '(Only applicable to a transaction the Preliminary Agreem' in para['text']:
                    #     print('hello')
                    search_res = self.search_pattern(PATTERN_CASCADE_CHILD, para['text'], dev_id=dev_id, sales_manager=sales_manager)
                        
                    # if 'Not applicable to “3-Bedroom Upgrading Chill Easy Payment Plan' in para['text']:
                    #     print('heloo')                    
                    if search_res['code'] is not None:
                        if 'pattern_sub' in search_res: 
                            if search_res['pattern_sub']['replace']:
                                match = re.search(search_res['pattern_sub']['match'], para['text'], flags=re.IGNORECASE)
                                match_text = match.group('match_text') if match is not None else None
                                # remove section which will be cascade to child
                                if match_text is not None:
                                    para['text'] = re.sub(match_text, '', para['text'])
                                for x_child in p_node.children:
                                    if len(x_child.paragraphs) > 0:
                                        sub_text = search_res['pattern_sub']['sub'].format(match_text=match_text)
                                        for para in x_child.paragraphs:
                                            re_text = re.sub(search_res['pattern_sub']['position'], sub_text, para['text'])
                                            para['text'] = re_text
                            
                        else:                            
                            existing_search_res = {'code': None}
                            if hasattr(p_node, 'sup_para_text'):
                                existing_search_res = self.search_pattern(PATTERN_CASCADE_CHILD, p_node.sup_para_text, dev_id=dev_id, sales_manager=sales_manager)
                            else:
                                p_node.sup_para_text = ''
                                
                            if (existing_search_res['code'] is None) or (existing_search_res['code'] is not None and search_res['code'] != existing_search_res['code']):
                                if para['text'] not in p_node.sup_para_text:
                                    child_text = [text for child in p_node.children for text in child.paragraphs]
                                    child_text_string = f'{child_text}'
                                    if re.search(r'Only applicable to Purchasers who use\(s\) the terms of payment in paragraph', 
                                                 child_text_string, flags=re.IGNORECASE):
                                        continue
                                    else:
                                        p_node.sup_para_text = f"{p_node.sup_para_text} {para['text']}"
                                        p_node.sup_para_text = p_node.sup_para_text.strip(' ')
                            
                    search_res = self.search_pattern(PATTERN_CASCADE_CHILD_WITH_TABLE, para['text'], dev_id=dev_id, sales_manager=sales_manager)
                    if search_res['code'] is not None:
                        for x_child in p_node.children:
                            if len(x_child.paragraphs) > 0:
                                if p_node.paragraphs[index] not in x_child.paragraphs:
                                    x_child.paragraphs.append(p_node.paragraphs[index])
                                    x_child.paragraphs.append(p_node.paragraphs[index+1])                                
                            else:
                                for y_child in x_child.children:                 
                                    if len(y_child.paragraphs) > 0:
                                        if p_node.paragraphs[index] not in y_child.paragraphs:
                                            y_child.paragraphs.append(p_node.paragraphs[index])
                                            y_child.paragraphs.append(p_node.paragraphs[index+1])                                

                    if not (flag_na_unit):
                        combine_para_text = f"{prev_para_text} {para['text']}"
                        search_na_unit_res = self.search_pattern(PATTERN_NOT_APPLICABLE_TO_UNITS_TABLE, combine_para_text, dev_id=dev_id, sales_manager=sales_manager)                    
                        if search_na_unit_res['code'] is not None:
                            flag_na_unit = True
                    
                    if not (flag_regex_exist):                        
                        if re.search(r'\{\"regex_code\"', para['text'], flags=re.IGNORECASE) is not None:
                            index_regex = index
                            flag_regex_exist = True
                            
                    prev_para_text = para['text']                            
                    
                if flag_na_unit and flag_regex_exist:
                    p_node.paragraphs[index_regex]['text'] = re.sub('\{', '{"na_unit": true, ', p_node.paragraphs[index_regex]['text'])
                    
                para_lens = len(p_node.paragraphs)
                        
                if para_lens > 2:
                    
                    last_text = p_node.paragraphs[para_lens-1]['text']
                    
                    if last_text is not None and len(last_text) > 0 and len(last_text) < 12 and len(p_node.paragraphs[para_lens-2]['text']) > 40:
                        # for particular text such as Remark Header not to perform combine next row
                        match_not_conv =  re.search(r'(備註|Note|Remarks)', last_text)
                        # combined line should not be list of dict in json format
                        if match_not_conv is None and '{"regex_code"' not in p_node.paragraphs[para_lens-2]['text']:
                            p_node.paragraphs[para_lens-2]['text'] += f" {p_node.paragraphs[para_lens-1]['text']}"
                            p_node.paragraphs.pop() # remove last record

                for index, text in enumerate(p_node.paragraphs):           
                    text['line_no'] = index+1
                    
            stats = self.detect_node_lang(node)

            node.lang = stats[0]['lang'] if len(stats) > 0 else None
            node.score = stats[0]['avg_score'] if len(stats) > 0 else None
            node.child_count = len(node.children)
            
            for paragraph in node.paragraphs:
                paragraph['text'] = re.sub(PATTERN_REPLACE_MULTI_SPACE_TO_SINGLE_SPACE, ' ', paragraph['text'])
                    
            exit_para_for_met = False

            prev_text, pattern = '', ''
            
            para_index = 1
            for paragraph in node.paragraphs:
                if exit_para_for_met:
                    break
                try:
                    text_extract = f"{prev_text} {paragraph['text']}"
                       
                    for pattern in PATTERN_DATE_RANGE:
                        match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                        if match is not None:
                            node.date_from = convert_full_date_format_to_datetime(match.group('date_from').strip(), pattern['date_format'])
                            node.date_to = convert_full_date_format_to_datetime(match.group('date_to').strip(), pattern['date_format'])
                            node.date_to = node.date_to if node.date_to is not None and node.date_to > revision_date else None

                            node.date_type = pattern['date_type']
                            node.date_regex_code = pattern['code']
                            exit_para_for_met = True
                            break

                    if node.date_regex_code is None:
                        for pattern in PATTERN_DATE_RANGE_INCL:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                node.date_from = convert_full_date_format_to_datetime(match.group('date_from').strip(), pattern['date_format'])
                                node.date_to = convert_full_date_format_to_datetime(match.group('date_to').strip(), pattern['date_format'])
                                node.date_to = node.date_to if node.date_to is not None and node.date_to > revision_date else None
                                
                                node.date_type = pattern['date_type']
                                node.date_regex_code = pattern['code']
                                exit_para_for_met = True
                                break                    

                    if node.date_regex_code is None:
                        for pattern in PATTERN_DATE_BEFORE:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                if not check_empty_str(match.group('date_before').strip()):
                                    node.date_to = convert_full_date_format_to_datetime(match.group('date_before').strip(), pattern['date_format']) + timedelta(days=-1)
                                    node.date_to = node.date_to if node.date_to is not None and node.date_to > revision_date else None
                                    node.date_type = pattern['date_type']                        
                                    node.date_regex_code = pattern['code']
                                    exit_para_for_met = True
                                break
                                        
                    if node.date_regex_code is None:
                        for pattern in PATTERN_DATE_BEFORE_INCL:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                node.date_to = convert_full_date_format_to_datetime(match.group('date_on_and_before').strip(), pattern['date_format'])
                                node.date_to = node.date_to if node.date_to is not None and node.date_to > revision_date else None
                                node.date_type = pattern['date_type']                        
                                node.date_regex_code = pattern['code']
                                exit_para_for_met = True
                                break
                                                                
                    if node.date_regex_code is None:
                        for pattern in PATTERN_DATE_ON_AND_AFTER:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                node.date_from = convert_full_date_format_to_datetime(match.group('date_on_and_after').strip(), pattern['date_format']) 
                                node.date_regex_code = pattern['code']
                                node.date_type = pattern['date_type']                        
                                exit_para_for_met = True
                                break
                except Exception as err:
                    self.logger.error(f'Error: {err}, text_extract: {text_extract}')
                    self.logger.error(f'Pattern: {pattern}')
                    self.logger.error(f'Traceback: {traceback.format_exc()}')
                                                
                prev_text = paragraph['text']
                    
                para_index += 1
                
            path = w.walk(root_node, node)
            for nodes in path:
                if type(nodes) is tuple:
                    for p_node in nodes:
                        # if sales_manager not in [SALES_MANAGER_HENDERSON]:
                        #     bullet_text = re.sub(r"\.", "", p_node.bullet_text)
                        # else:                            
                        bullet_text = p_node.bullet_text
                        # ^備註$ for 8085 manor hill
                        # reformat bullet according to different depth of the node
                        patterns = [
                            {"from": r"^(\d+)\.", "to": r"(\1)", "depth": 1},
                            {"from": r"^(註\s*\d+)", "to": r"(\1)", "depth": 3},
                            {"from": r"^(備註)$", "to": r"(\1)", "depth": 3},
                        ]
                        for pattern in patterns:
                            if p_node.depth == pattern['depth']:
                                bullet_text = re.sub(pattern["from"], pattern["to"], bullet_text)
                                
                        match_appx = re.search('附錄[^：]', bullet_id)
                        if match_appx is not None:
                            bullet_id = f"{bullet_id}.{bullet_text}"
                        else:                            
                            bullet_id = f"{bullet_id}{bullet_text}"
                        
                        if not check_empty_str(bullet_id):
                            bullet_id_related.append(bullet_id)                            
                elif type(nodes) is AnyNode:  
                    bullet_text = re.sub(r"\.", "", nodes.bullet_text)
                    bullet_id = f"{bullet_id}{bullet_text}"
                    if not check_empty_str(bullet_id):
                        bullet_id_related.append(bullet_id)                        
                                                                                   
            if dev_id == 8085:
                property_type_benefit_match = re.search(r'\"(.*Residential Property.*)\" listed in this price list', f'{node.paragraphs}', re.IGNORECASE)
                if property_type_benefit_match:
                   property_type_benefit_value = property_type_benefit_match.group(1)
                   for pre, _, look_up_node in RenderTree(root_node):
                       if look_up_node != node:
                           look_up_property_type_match = re.search(r'\"(.*Residential Property.*)\" mean', f'{look_up_node.paragraphs}', re.IGNORECASE)
                           if look_up_property_type_match:
                               look_up_property_type_match_value = look_up_property_type_match.group(1)
                               if property_type_benefit_value.strip() == look_up_property_type_match_value.strip():
                                   node.paragraphs.insert(0,look_up_node.paragraphs[-1])
                                   break
            
            if dev_id == 5385:
                print("hello")
                               
            node.bullet_id = bullet_id
            node.bullet_level = node.depth
            node.bullet_id_related = bullet_id_related
                    
            # print(f"{i}, {bullet_id}, {node.bullet_id}, {node.bullet_text}")
            i += 1
                    
    def field_selector(self, attrs):
        values = []
        for k, v in attrs:
            if k in ['bullet_id', 'bullet_level', 'bullet_text', 'bullet_order', 'children', 'date_from', 'date_to', 'date_type', 'date_regex_code', 'langs', 'lang', 'score', 'child_count', 'payment_term', 'sup_para_text', 'para_join_text']:
                values.append((k, v))
            elif k == 'bullet_id_related':
                remark_related_items = []
                for level, item in enumerate(v):
                    remark_related_items.append({'bullet_level': level+1, 'bullet_id': item})
                values.append(('remark_related_items', remark_related_items)) 
            elif k == 'pattern':
                values.append(('regex_code', v['code']))
            elif k =='paragraphs':                
                para_items = []
                for item in v:
                    data_type, data_type_regex_code, table_list, para_text = 'str', None, None, None
                    lang_code_1, lang_code_2, lang_score_1, lang_score_2 = None, None, None, None
                    if type(item) == dict:
                        if 'table_list' in item:
                            table_list = f"{item['table_list']}" if item['table_list'] is not None else None
                        if 'langs' in item:
                            if isinstance(item['langs'], list):
                                for i, lang in enumerate(item['langs']):
                                    if i == 0:
                                        lang_code_1, lang_score_1 = lang['lang'], lang['score']
                                    elif i == 1:
                                        lang_code_2, lang_score_2 = lang['lang'], lang['score']
                                        
                        para_text = item['text']                           
                    elif type(item) == str:
                        para_text = item
                        
                    line_no = item['line_no']

                    if para_text is not None:                        
                        match_json = re.search('"regex_code"', para_text)
                        if match_json is not None:
                            try:
                                item_text_dict = json.loads(para_text)
                                
                                if 'ref' in item_text_dict:
                                    data_type = 'json'
                                    para_text = json.dumps(item_text_dict)
                                else:                                    
                                    data_type = 'list'
                                    para_text = f"{item_text_dict['table_dict']}"
                                data_type_regex_code = item_text_dict['regex_code'] 
                                if 'na_unit' in item_text_dict:
                                    data_type_regex_code = f'{data_type_regex_code}_NA'
                            except Exception as error:
                                err_msg = error
                                err_traceback = traceback.format_exc()
                                self.logger.error(f'error: {error} for {para_text}')
                                self.logger.error(f'traceback: {traceback.format_exc()}')                                                         
                    # remove data_type_regex_code if str type as some coding mark wrongly
                    # if data_type == 'str':
                    #     data_type_regex_code = None
                    para_items.append({'line_no': line_no, 'para_text': para_text, 'table_list': table_list, 
                                       'data_type': data_type, 'data_type_regex_code': data_type_regex_code,                                       
                                       'lang_code_1': lang_code_1, 'lang_score_1': lang_score_1,
                                       'lang_code_2': lang_code_2, 'lang_score_2': lang_score_2})                                      

                values.append(('para_items', para_items))
        
        return values
                        

    def export_para_data_to_dict(self, root_node):
        # exporter = DictExporter(attriter=lambda attrs: [(k, v) for k, v in attrs if k in ['bullet_id', 'bullet_text', 'bullet_order', 'text', 'paragraphs', 'pattern']])                    

        exporter = DictExporter(attriter=lambda attrs: self.field_selector(attrs))                    
        exported_data = exporter.export(root_node)
        return exported_data
    
    def export_para_data_to_json(self, root_node):
        
        # clear object which cannot be exported
        for node in PreOrderIter(root_node):
                
            if hasattr(node, 'pattern'):
                if 'match' in node.pattern:
                    del node.pattern['match']
        
        exporter = JsonExporter()
        exported_data = exporter.export(root_node)
        return exported_data
    
    def save_para_data_json_file(self, data, file_name):
        func_name = sys._getframe().f_code.co_name
        try:
            with open(file_name, 'w', encoding="utf-8") as file:
                file.write(data)
                file.close()           
        except Exception as error:
            self.logger.error(f'{func_name}:Error: {error}')
            self.logger.error(f'{func_name}:Traceback: {traceback.format_exc()}')   
    
    def read_para_data_json_to_tree(self, file_name):
        func_name = sys._getframe().f_code.co_name
        
        root_node = None
        try:
            importer = JsonImporter()        
            file_handle = open(file_name, 'r', encoding="utf-8")
            root_node = importer.read(file_handle)
        except Exception as error:
            self.logger.error(f'{func_name}:Error: {error}')
            self.logger.error(f'{func_name}:Traceback: {traceback.format_exc()}')               
        return root_node    
            
    def search_same_bullet_pattern(self, patterns, text, root_node, this_node, dev_id, sales_manager):
        search_pattern_same_bullet = self.search_regex_pattern(patterns, [text], search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
        if search_pattern_same_bullet['code'] is not None:
            if hasattr(this_node, 'paragraphs'):            
                
                last_para_text_index = len(this_node.paragraphs)
                # if last record in this node is within same bullet with comming record => no need to pack new bullet e.g. 90% of the purchase price
                match = re.search(search_pattern_same_bullet['regex_same_bullet'], this_node.paragraphs[last_para_text_index-1]['text'])
                if match is not None:
                    return None
            
            w = Walker()
            path = w.walk(root_node, this_node)
            
                # if hasattr(node, 'paragraphs'):
            for nodes in path:
                if type(nodes) is tuple:
                    for p_node in nodes:
                        for paragraph in p_node.paragraphs:
                            match = re.search(search_pattern_same_bullet['regex_same_bullet'], paragraph['text'])
                            if match is not None:
                                return p_node
        
        return None                    
                    
    def resolve_para_structure(self, doc_type, bullet_text, para_text, table_list, line_indent_setting, root_node, parent_node, this_node, dev_id=None, sales_manager=None, custom_level=0):
        func_name = sys._getframe().f_code.co_name

        para_item, left_indent_threshold, guess_bullet_text = None, 0, ''
        para_text_combine = f"{bullet_text} {para_text}".strip()
        node_same_bullet = self.search_same_bullet_pattern(PATTERN_SAME_BULLET, para_text_combine, root_node, this_node, dev_id=dev_id, sales_manager=sales_manager)
        if node_same_bullet is not None:
            bullet_text, para_text = node_same_bullet.bullet_text, para_text_combine

        para_text_combine = f"{bullet_text} {para_text}".strip()
        
        this_first_line_indent, this_left_indent, this_indent = line_indent_setting['first_line'], line_indent_setting['left'], line_indent_setting['total']  
        search_b_payplan = self.detect_payment_plan_bullet(bullet_text, para_text, dev_id=dev_id, sales_manager=sales_manager)
        # search_b_firstlevel = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL, [bullet_text, para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_firstlevel = self.search_bullet_first_level([para_text_combine], dev_id=dev_id, sales_manager=sales_manager)
        search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)
        # add combine of bullet & paragraph text for false bullet matching
        search_b_common_except_text_combine = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [para_text_combine], search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
        
        search_b_symbol =  self.search_regex_pattern(PATTERN_PARA_BULLET_SYMBOLS, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)
        # search_bullet_a_false_para = self.search_regex_pattern(PATTERN_PARA_BULLET_A_FALSE_PARAS, para_text)
        false_bullet_result = self.resolve_bullet_a_false_para_text(bullet_text, para_text, dev_id=dev_id, sales_manager=sales_manager)     
        search_b_roman = self.search_regex_pattern(PATTERN_PARA_BULLET_ROMANS, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)
        search_b_alpha_roman_common = self.search_regex_pattern(PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)
        search_notes = self.search_regex_pattern(PATTERN_PARA_NOTES, para_text, dev_id=dev_id, sales_manager=sales_manager)

        search_reset_bullet = {'code': None, 'regex': None}        

       
        # to prevent next level generation roman bullet for specific dev_id
        # to be obsolete in future
        if f'{dev_id}' in DEV_ID_NO_ROMAN_AFTER_1ST_BULLET:
            if DEV_ID_NO_ROMAN_AFTER_1ST_BULLET[f'{dev_id}'] < len(root_node.children):
                search_b_roman = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
                
        if hasattr(this_node, 'paragraphs') and len(this_node.paragraphs) > 0:
            search_reset_bullet = self.search_regex_pattern(PATTERN_PARA_RESET_BULLET, [this_node.paragraphs[-1]['text']], re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
            # self.search_regex_pattern(PATTERN_PARA_RESET_BULLET, [para_text], re.IGNORECASE)

        if search_b_payplan['code'] is not None:
            search_b_common = search_b_payplan

        combine_para_text, clear_search = False, False
            
        # bullet Para_text   single	combine		
        # G)    XXX 	    	Y	        need reset search	can combine
        # A)	G) XXX	        Y	    Y	cannot reset search	cannot combine
        # 	    G) XXX	        Y	    Y	need reset search	can combine
        # this condition in same line and bullet_text = (a), para_text = (G)欄所指的... => don't clear search condition
        # 7. 	(a) (G)欄所指的支付條款包括售價的任何折扣
        # (G)欄 => bullet_text= '(G)', para_text='欄' or (G)欄 => bullet_text= '', para_text='(G) 欄' => clear search_common_match and combine bullet & para text 
        
         
        # if search_b_common_except['code'] is not None or search_b_common_except_text_combine['code'] is not None:
        #     clear_search = True  # e.g. (a)(G)欄 => bullet_text= '(a)', para_text='(G)欄'
        #     if search_b_common_except['code'] is not None and search_b_common_except_text_combine['code'] is not None and bullet_text.strip(TRIM_CHARS) != '' :
        #         clear_search = False    
        # 2024-02-13 testing the code for replace
        if search_b_common_except_text_combine['code'] is not None:
            clear_search = True        
                    
        # it is false bullet e.g. A 0.5 discount                
        if false_bullet_result[0]:
            clear_search = True               
                
        if clear_search:
            search_b_common = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
            search_b_roman = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
            bullet_text = ''
            para_text = para_text_combine            
                        
        next_level = False
    
        # if bullet_text == '6.':
        #     print('hello')

# *** begin version 2 ****
#         if (search_b_roman['code'] is not None):
#             if (search_b_alpha_roman_common['code'] is not None):
#             # handle next level for the line
#             # (b)   PARA_BC_06(2)
#             # (c)   PARA_BC_06(3)
#             #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)
#                 if this_node.pattern['code'] == search_b_alpha_roman_common['code'] and\
#                     this_node.bullet_order != (search_b_alpha_roman_common['bullet_order'] - 1):
#                     search_b_common = search_b_roman                   
#                     next_level = True
#             elif this_node.pattern['code'] == search_b_roman['code']:
#             # handle next level for the line
#             # (iii)   PARA_BC_04(3)
#             # (iv)    PARA_BC_04(4)
#             # (v)     PARA_BC_06(9)  & PARA_BC_04(1)
#                 search_b_common = search_b_roman
#                 next_level = False
# *** end version 2 ****
        must_next_level = False
        
        # handle for pt 6 for henderson with a, b, c of tc and a,b,c of en pattern
        search_upper_bullet = False
        if search_reset_bullet['code'] is not None and search_b_common['bullet_order'] == 1:
            search_node = this_node
            found = False
            while search_node.depth >= 1:
                # print(search_node.depth, search_node)
                if search_node.pattern['code_type'] == search_b_common['code_type']:
                    found = True
                    break
                search_node = search_node.parent
                
            if found:
                lang_stats = self.detect_node_lang(search_node.parent)
                # print(lang_stats, search_node.parent)
                if len(lang_stats) > 0:
                    if lang_stats[0]['avg_score'] > 80 and lang_stats[0]['lang'] != 'en':
                        search_upper_bullet = True
                        parent_node = search_node.parent
                        parent_changed = True            
      
        search_previous_alpha_node = None
        if (search_upper_bullet): 
            pass
        # handling for this case
        # h) 'PARA_BC_05
        #   (i)       
        #   (ii) PARA_BC_04(2)
        # i) 'PARA_BC_05(1) & PARA_BC_08(alpha)
        
        # and not
        # h) 'PARA_BC_05
        # i) 'PARA_BC_05
        elif (search_b_roman['bullet_order'] == 1) and \
            not ((this_node.pattern['code_type'] == search_b_common['code_type']) and (this_node.pattern['bullet_order'] == search_b_common['bullet_order']-1)) and\
            ((this_node.pattern['code_type'] != search_b_common['code_type'] or this_node.pattern['code_type'] != search_b_roman['code_type'])):
            match_roman, match_alpha =  False, False                               
            for i in range(1, this_node.depth-1):
                parant_node_search = this_node.parent                
                match_roman = parant_node_search.pattern['code_type'] == search_b_roman['code_type'] and parant_node_search.pattern['bullet_order']==search_b_roman['bullet_order']-1
                match_alpha = parant_node_search.pattern['code_type'] == search_b_common['code_type'] and parant_node_search.pattern['bullet_order']==search_b_common['bullet_order']-1
                if match_roman:
                    search_b_common = search_b_roman
                    must_next_level= False                                                        
                    break
                elif match_alpha:
                    must_next_level= False                                                        
                    break
            
            if not match_roman and not match_alpha:
                must_next_level= True
                next_level = True                                                        
                if search_b_roman['bullet_order'] == 1:
                    search_b_common = search_b_roman  
                                                                          
        # either search_b_common or search_b_roman is first node i.e. bullet_order=1. it must be next level        
        # or search_b_common['code_type'][:8] == 'PARA_BPP') add for 8907 Bal residence for 7d.(a)(A)
        # or  (search_b_common['code_type'] is not None and search_b_common['code_type'][:8] == 'PARA_BPP')
        elif (this_node.pattern['code_type'] != search_b_common['code_type']) \
            and (search_b_common['bullet_order'] == 1 or search_b_roman['bullet_order'] == 1 ):
            # (7)   PARA_BC_03(7)
            # (8)   PARA_BC_06(8)
            #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)
                
            next_level = True                                          
            must_next_level = True
            if search_b_roman['bullet_order'] == 1:
                search_b_common = search_b_roman      
        elif (search_b_roman['code'] is not None) and search_b_alpha_roman_common['code'] is not None:
            # handle next level for the line
            # (b)   PARA_BC_06(2)
            # (c)   PARA_BC_06(3)
            #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)
            if this_node.pattern['code'] == search_b_alpha_roman_common['code'] and\
                this_node.bullet_order != (search_b_alpha_roman_common['bullet_order'] - 1):
                search_b_common = search_b_roman                   
                next_level = True
            # handle next level for the line
            # a.   PARA_BC_07(2)
            # b.   PARA_BC_07(3)
            #     i)   PARA_BC_08(9)  & PARA_BC_05(1)
            elif this_node.pattern['code'] != search_b_alpha_roman_common['code'] and\
                (search_b_roman['bullet_order'] == 1) and (len(this_node.children) == 0):               
                search_b_common = search_b_roman
                next_level = True                              
            elif this_node.pattern['code'] == search_b_roman['code']:
                search_b_common = search_b_roman
                next_level = False
            # handle next level for the line
            # (iii)   PARA_BC_04(3)
            # (iv)    PARA_BC_04(4)
            # (v)     PARA_BC_06(9)  & PARA_BC_04(1)
        elif this_node.pattern['code'] is not None and search_b_roman['code'] is not None and this_node.pattern['code'] == search_b_roman['code']:            
            search_b_common = search_b_roman
            next_level = False                            
        # extract bullet from text
        # e.g. bullet_text = '', para_text = '(xxv) 270ġ⣑䎦慹⃒よẀ㫦妰∫ġ270-day Cash Payment Plan ĩ䄏ⓖ₡㷃6%) (6% discount from the Price)'                            
        if bullet_text.strip() == '' and search_b_common['code'] is not None:
            bullet_text = search_b_common['match'].group(0)
            para_text = para_text[search_b_common['match'].end(): ].strip()

        # (search_b_common['code'] == search_b_roman['code']) ensure this bullet is roman bullet too
        if (search_b_roman['code'] is not None) and (search_b_common['code'] == search_b_roman['code']) :
            if bullet_text[-1:] != ')' and search_b_roman['code'] in PATTERN_PARA_BULLET_ROMANS_CAN_MISS_BRACKET_CODES:
                bullet_text = f'{bullet_text})'
        # 24/2 not revolved here 
        resolve, bullet_text_new, para_text_new = self.resolve_bullet_a_false_para_text(bullet_text, para_text, dev_id=dev_id, sales_manager=sales_manager)
        if resolve:
            self.logger.info(f'False Bullet and Paragraph is resolved from {bullet_text} to {bullet_text_new} and {para_text} to {para_text_new} ')
            bullet_text = bullet_text_new 
            para_text = para_text_new
        elif (search_b_common) and (search_b_common['value_index'] == 1) and (para_item is not None):
            # handle the following case
            # [001] [(1) ]-14.75/ 17.65                 | (5)  付款辦法 - 歡迎選
            # [025] [    ] -0.50/ 17.80                 | (A1) 現金付款計劃 - 90天成交                
            next_level = True

            bullet_text = search_b_payplan['match'].group('pay_plan')
            para_text = para_text[search_b_payplan['match'].end(): ].strip()
        elif (len(this_node.children) == 0) and (self.payment_plan_bullet_count == 0) and (search_b_payplan['code'] is not None):
            self.payment_plan_bullet_count += 1
            self.payment_plan_depth = this_node.depth + 1
            next_level = True
            must_next_level = True
        elif (search_b_common['code'] is not None) and (search_b_common['bullet_order'] == 1):
            next_level = True
        elif (this_node.pattern['code']==search_b_common['code'] and ('bullet_order' in this_node.pattern) and (this_node.pattern['bullet_order']==search_b_common['bullet_order']-1)):
            next_level = True
            must_next_level = True
        # handle for after the rain 7(c)(vii) (1) to (4) but 7(c)(viii) from (5) to (8) e.g. AFTER THE RAIN (ATR)_雨後-77194240224002RT.pdf
        # this_node.parent = 7(c), this_node.parent.children[0]=7(c)(vii), this_node.parent.children[0].children[0]=7(c)(vii)(1)
        elif dev_id in PATTERN_DEV_ID_FIRST_BULLET_NOT_START_FROM_ONE_BUT_SIMILAR_WITH_PREVIOUS_NODE and\
            (this_node.depth >= 3) and ((len(this_node.parent.children)-2) >=1) and (len(this_node.parent.children[len(this_node.parent.children)-2].children) >=1) and\
            (this_node.parent.children[len(this_node.parent.children)-2].children[0].pattern['code_type'] == search_b_common['code_type']):           
            next_level = True
            must_next_level = True                
        elif (this_node.is_root):
            next_level = True
    
        if bullet_text != '':

            # move up tree to find parent if this node ident (6.4) > comming indent and this node bullet format not same with comming node               
            # e.g
            # (xxiii)	120ġ⣑䎦慹⃒よẀ㫦妰∫ġ120
            #           ....
            #  (xxv) 270ġ⣑䎦慹⃒よẀ㫦妰∫ġ270-day Cas
            # existing node indent (34.65) larger than detected (e.g. 17.3)            
            # this_node.depth >= 3 for KOKO HILLS_1-95049231201001RT_remark.docx
            # (xxix) level 3
            #   (d) level 2
            
            parent_changed = False
            
            search_upper_parent_in_tree = (this_node.depth >= 3)
            
            if  (not must_next_level) and search_upper_parent_in_tree:
                # for VICTORIA COAST (9025) for wrong generation of  7(e)(7)(f) instead of 7(f) at teh same level of 7(e) VICTORIA COAST-87960231024001RT_remark.pdf
                if (dev_id in DEV_ID_SEARCH_UPPER_BULLET_IF_NOT_SEQ) and (this_node.pattern['code_type'] == search_b_common['code_type']) and (this_node.pattern['bullet_order'] != (search_b_common['bullet_order']-1)):
                    search_node = this_node.parent
                    while (search_node.depth >= 1):
                        if (search_node.pattern['code_type'] == search_b_common['code_type']) and (search_node.pattern['bullet_order'] == (search_b_common['bullet_order']-1)) :
                            parent_node = search_node.parent
                            parent_changed = True
                            search_upper_parent_in_tree = False
                            next_level = False
                            break                                    
                        search_node = search_node.parent                                            
                elif (this_node.pattern['code_type'] != search_b_common['code_type']):
                    search_node = this_node.parent
                    for i in range(0, 9):    
                        # if none or first level i.e. 1. 2. 3. but not in same pattern e.g. 1. vs b)
                        if (search_node is None) or (search_node.depth == 1 and (search_node.pattern['code'] != search_b_common['code'])):
                            break

                        # this is for (iv) to (v)  as (v) is alpha bullet and roman bullet                            
                        # (iv)
                        #     (1)
                        #     (2)
                        #     (3)
                        # (v)                             
                        if (search_node.pattern['code'] == search_b_roman['code']) and search_b_roman['bullet_order'] > search_node.pattern['bullet_order']:
                            # correct bullet searched
                            search_b_common = search_b_roman
                            parent_node = search_node.parent
                            # prevent set parent in next comming line
                            # parent_node = this_node
                            parent_changed = True
                            search_upper_parent_in_tree = False
                            next_level = False
                            break                                    
                                                                                        
                        # indent only apply bullet_text not empty
                        if ((len(bullet_text) == 0) and (search_b_firstlevel['code'] is None)) or \
                            ((search_node.pattern is not None) and (search_node.pattern['code_type'] == search_b_common['code_type'])):
                            parent_node = search_node.parent
                            parent_changed = True
                            break

                        search_node = search_node.parent
                              
            bullet_order = search_b_common['bullet_order'] if 'bullet_order' in search_b_common else -1
            # old_bullet_text = bullet_text
            bullet_text = re.sub(TRIM_BULLET, "", bullet_text)
            # if old_bullet_text != bullet_text:
            #     print('hello')
            para_item = {
                'bullet_text': bullet_text, 
                'bullet_order': bullet_order,
                'paragraphs': [], 
                'first_line_indent': this_first_line_indent, 
                'left_ident': this_left_indent,
                'left_ident_from': this_left_indent - self.indent_threhold,
                'left_ident_to': this_left_indent + self.indent_threhold,
                'indent': this_indent,
                'pattern': search_b_common 
            }
            
            if custom_level > 0:
                search_node = root_node
                while True:
                    if search_node.depth == (custom_level-1):
                        parent_node = search_node
                        break
                    
                    if len(search_node.children) == 0:
                        break
                    last_node_index = len(search_node.children) - 1
                    search_node = search_node.children[last_node_index]                    
            elif (not parent_changed) and \
                (this_node is not None) and (this_node.pattern['code'] is not None) and (this_node.pattern['code_type'] == search_b_common['code_type']):
            #  this node : alpha -> number vs search_b_common -> alpha -> number in consective sequence               
                if this_node.bullet_order == (bullet_order-1):
                    parent_node = this_node.parent
            # pattern code between this node and previous node not the same
            # e.g. KOKO MARE_3B-15294231229001RT_remark.docx -> 6. vs b.                                
            elif (not parent_changed) and \
                ((next_level) or (not search_upper_parent_in_tree)) :
                parent_node = this_node
            # for ST. GEORGE'S MANSIONS-67206231211001RT_remark.pdf                
            # need to check 2024/01/26
            elif (search_b_symbol['code'] is not None) and (search_b_symbol['code'] != this_node.pattern['code']):
                parent_node = this_node                                    
            this_node = AnyNode(**para_item, parent=parent_node)
            # reset payment_plan_dept & bullet_count for 8907_BAL RESIDENCE
            if this_node.depth < self.payment_plan_depth:
                self.payment_plan_depth = 0
                self.payment_plan_bullet_count = 0
        # elif custom_level > 0:
        #     # repeat here for bullet_text is not empty to handel 8786 1F price list for "Any purchaser who purchases .."
        #     search_node = root_node
        #     while True:
        #         if search_node.depth == (custom_level-1):
        #             parent_node = search_node
        #             break
                
        #         if len(search_node.children) == 0:
        #             break
        #         last_node_index = len(search_node.children) - 1
        #         search_node = search_node.children[last_node_index]                              

        para_text = para_text.strip()
        if (len(para_text) > 0) or (table_list is not None):
            self.add_text_to_paragraphs(this_node, para_text, table_list, this_left_indent )
            
        elif (table_list is not None):
            self.logger.warn(f'**** tablelist is {table_list}')

        return parent_node, this_node
    
    def resolve_bullet_begin(self, p_para_text, dev_id=None, sales_manager=None):
        p_bullet_text = ''
        search_b_common_para_text_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [p_para_text], dev_id=dev_id, sales_manager=sales_manager) 
        search_b_common_para_text = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [p_para_text], dev_id=dev_id, sales_manager=sales_manager)
        if p_bullet_text.strip() == '' and search_b_common_para_text['code'] is not None and search_b_common_para_text_except['code'] is None:
            p_bullet_text = p_para_text[:search_b_common_para_text['match'].end()].strip(TRIM_CHARS)
            p_para_text = p_para_text[search_b_common_para_text['match'].end(): ].strip(TRIM_CHARS)

        return p_bullet_text, p_para_text    
    
    def resolve_bullet_inside(self, para_text, dev_id=None, sales_manager=None):
        # change bullet = (v), para = (a) 優越置業一按貸款 (「第一按揭貸款」) Supreme 
        search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_common_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_next_line = self.search_regex_pattern(PATTERN_PARA_BULLET_NEXT_LINE, [para_text], dev_id=dev_id, sales_manager=sales_manager)
        
        if search_b_common_except['code'] is not None:
            # handle for (4)	(A) 	120 天現金付款計劃 for High Park 1 (9265)
            if search_b_common_except['match'].start() > 0:
                  search_b_common_except['code'] = None
                  
        prev_para_text, bullet_text, next_para_text = '', '', ''
        # resolved bullet shold not contain except case specified
        if search_b_common['code'] is not None and search_b_common_except['code'] is None:
            bullet_text = para_text[search_b_common['match'].start(): search_b_common['match'].end()].strip(TRIM_CHARS)
            next_para_text = para_text[search_b_common['match'].end(): ].strip(TRIM_CHARS)
        elif search_b_next_line['code'] is not None:
            prev_para_text = para_text[:search_b_next_line['match'].start('bullet_text')].strip(TRIM_CHARS)
            bullet_text = para_text[search_b_next_line['match'].start('bullet_text'): search_b_next_line['match'].end('bullet_text')].strip(TRIM_CHARS)
            next_para_text = para_text[search_b_next_line['match'].end('bullet_text'): ].strip(TRIM_CHARS)
        return prev_para_text, bullet_text, next_para_text
    
    def add_text_to_paragraphs(self, node, para_text, table_list=None, left_indent=None):
        langs = self.detect_lang(para_text)
        para_row = {"text": para_text, "table_list": table_list, "left_indent": left_indent, 'langs': langs} 
        node.paragraphs.append(para_row)
        
    def search_bullet_first_level(self, texts, dev_id=None, sales_manager=None):
        search_b_firstlevel = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL, texts, dev_id=dev_id, sales_manager=sales_manager)
        search_b_firstlevel_except = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL_EXCEPT, texts, dev_id=dev_id, sales_manager=sales_manager)
        
        if search_b_firstlevel_except['code'] is not None or (not search_b_firstlevel['force']):
            search_b_firstlevel = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
            
        return search_b_firstlevel
        
    def convert_word_para_tree(self, doc, doc_type, dev_id=None, sales_manager=None, dev_doc_id=None):
        func_name = sys._getframe().f_code.co_name
        
        para_item, para_items, bullet_texts = None, [], []
        last_non_empty_para_text, para_text = '', ''
        left_indent_threshold = 0
        skip_table = False
        root_node, parent_node, this_node = None, None, None
        self.payment_plan_bullet_count = 0
        self.skip_bullet_not_expand_begin = False
        self.correct_bullet_occurences = {}
        
        self.this_table_id = 0
        try:   
            rows_to_check = [109]
            for row_index, paragraph in enumerate(doc.Paragraphs):

                if len(para_text.strip()) > 0:
                    last_non_empty_para_text = para_text.strip()
                    
                bullet_text = (paragraph.Range.ListFormat.ListString).strip()
                para_text = (paragraph.Range.Text).strip()
                table_info = {'matrix': None}

                # skip the line if many cid char exist
                # if para_text.count('@') > 3:
                #     continue               

                # for debuging use
                # if row_index in rows_to_check:
                #     print('hello')
                    
                # for The vertex 6505 price list=2L                    
                search_insert_prev_level_bullet = self.search_regex_pattern(PATTERN_INSERT_PREV_LEVEL_BULLET, f"{bullet_text} {para_text}".strip(), dev_id=dev_id, sales_manager=sales_manager)
                if search_insert_prev_level_bullet['code'] is not None:
                    if this_node is not None and this_node.pattern['code'] is not None and hasattr(this_node, 'parent') and hasattr(this_node.parent, 'bullet_text'):
                        if (re.search(r'^\(ivx\)+', this_node.bullet_text) or (this_node.depth >= 3)) \
                            and hasattr(this_node.parent, 'bullet_text'):
                            bullet_text = this_node.parent.bullet_text
                            
                para_text = self.substitute_pattern(PATTERN_LINE_SUB, para_text, dev_id=dev_id, sales_manager=sales_manager)
                # proceed_replace logic to handle replace wrong pattern for same pattern e.g. 360 先住後付付款計劃 F: 依照售價加5.5% (照售價的105.5%) in AFTER THE RAIN (ATR)_雨後-77194240224002RT.pdf                   
                # only record first match only in this case
                search_pattern_replace = self.search_regex_pattern(PATTERN_REPLACE_WRONG_PARA_TEXT_BULLET, para_text, search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
                proceed_replace = True
                if 'occurence_position' in search_pattern_replace:
                    self.correct_bullet_occurences[ search_pattern_replace['code'] ] = self.correct_bullet_occurences[ search_pattern_replace['code'] ] + 1 if search_pattern_replace['code'] in self.correct_bullet_occurences else 1
                    if self.correct_bullet_occurences[ search_pattern_replace['code'] ] != search_pattern_replace['occurence_position']:
                        proceed_replace = False
                if (proceed_replace) and (search_pattern_replace['code'] is not None):
                    if search_pattern_replace['action_field'] == ACTION_FIELD_PARA_TEXT:
                        para_text = f"{para_text[:search_pattern_replace['match'].start()]}{search_pattern_replace['replace']}{para_text[search_pattern_replace['match'].end():]}"
                    elif search_pattern_replace['action_field'] == ACTION_FIELD_BULLET_TEXT:
                        bullet_text = search_pattern_replace['replace']
                    elif search_pattern_replace['action_field'] == ACTION_RESET_BULLET:
                        reset_bullet = False
                        if 'regex_prev_para_text' in search_pattern_replace:
                            match = re.search(search_pattern_replace['regex_prev_para_text'], last_non_empty_para_text)
                            if match is not None:  # retry twice as first execution without event
                                reset_bullet = True
                        if 'this_node_bullet_text' in search_pattern_replace:
                            match = re.search(search_pattern_replace['this_node_bullet_text'], this_node.bullet_text)
                            if match is not None:  # retry twice as first execution without event
                                reset_bullet = True
                            
                        if reset_bullet:
                            # need to apply twice to work                                
                            paragraph.Range.ListFormat.ApplyListTemplate(paragraph.Range.ListFormat.ListTemplate, False)
                            paragraph.Range.ListFormat.ApplyListTemplate(paragraph.Range.ListFormat.ListTemplate, False)
                            # read bullet text again
                            bullet_text = (paragraph.Range.ListFormat.ListString).strip()

                line_indent_setting = {}
                line_indent_setting['first_line'] = round(paragraph.FirstLineIndent, 2)
                line_indent_setting['left'] = round(paragraph.LeftIndent, 2)                
                line_indent_setting['total'] = round(paragraph.FirstLineIndent+paragraph.LeftIndent, 2)
                        
                this_first_line_indent, this_left_indent, this_indent = \
                    line_indent_setting['first_line'], line_indent_setting['left'], line_indent_setting['total']

                if row_index == 0:
                    # normally start with Part 3 : Remarks without bullet
                    if bullet_text == '':
                        root_item = { 
                                'bullet_order': -1,
                                'bullet_text': bullet_text, 'paragraphs': [{'text': para_text, 'table_list': None}], \
                                'first_line_indent':this_first_line_indent, 'left_indent': this_left_indent, 'indent': this_indent, \
                                'pattern': {'code': None, 'code_type': None, 'bullet_order': -1}
                            }
                        root_node = AnyNode(**root_item)
                        parent_node = root_node
                        this_node = root_node
                        continue
                    else:
                        # IN ONE_瑜一_PHASE IB-82100230529001RT_remark.docx with Part 3 Remark and pt 1-6
                        # Dummy create Part 3: Remark as Root and proceed pt 7 handling
                        root_item = { 
                                'bullet_order': -1,
                                'bullet_text': '', 'paragraphs': [{'text': PARA_PART3_REMARK, 'table_list': None}], \
                                'first_line_indent':this_first_line_indent, 'left_indent': this_left_indent, 'indent': this_indent, \
                                'pattern': {'code': None, 'code_type': None, 'bullet_order': -1}
                            }
                        root_node = AnyNode(**root_item)
                        parent_node = root_node
                        this_node = root_node
                # else:


                if check_empty_str(bullet_text) and check_empty_str(para_text):
                    continue
                 
                para_info = self.read_para_text_info(bullet_text, para_text, line_indent_setting, paragraph)
                is_table_w_term = False
                tables = paragraph.Range.Tables
                if tables.Count > 0: # not sure how to reference is changed fromn one tble to two table
                    is_table_wo_term = True
                    if tables[0].id is not None:
                        # as tables[0].id is string , convert to string for comparation
                        if tables[0].id == str(self.this_table_id):
                            continue
                        else:
                            self.this_table_id += 1
                            tables[0].id = self.this_table_id
                            table_info = self.decode_para_table_to_matrix(tables)
                            self.previous_table_info = table_info
                        
                    # as the first line of table may not contain bullet, check next 2 cell have bullet pattern
                    if len(table_info['matrix'][0]) > 1 and len(table_info['matrix'][0][0]) > 1:
                        for i in range(0, min(table_info['row_count'], 10)):
                            guess_bullet_text = table_info['matrix'][0][i][0]
                            guess_para_text = table_info['matrix'][0][i][1]
                            
                            search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [guess_bullet_text, guess_para_text], dev_id=dev_id, sales_manager=sales_manager)
                            search_b_common_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [guess_bullet_text, guess_para_text], dev_id=dev_id, sales_manager=sales_manager)
                            if search_b_common['code'] is not None and search_b_common_except['code'] is None:
                                is_table_w_term = True
                                self.previous_table_info = table_info
                                break
                    else:
                        self.previous_table_info = table_info                        
                        continue
                    
                    self.previous_table_info = table_info                   
                else:
                    self.previous_table_info = None
                    
                if tables.Count == 0:
                    self.log_msg(f"[{str(row_index).zfill(3)}] [{str(bullet_text + '    ')[:-3]}]{'   {0:.2f}'.format(line_indent_setting['first_line'])[-6:]}/{'    {0:.2f}'.format(line_indent_setting['left'])[-6:]}{' '*para_info['no_of_space']}| {bullet_text + ' ' if bullet_text != '' else bullet_text}{para_text.strip()}")
                else:
                    self.log_msg(f"[{str(row_index).zfill(3)}] [{str(bullet_text + '    ')[:-3]}]{'   {0:.2f}'.format(line_indent_setting['first_line'])[-6:]}/{'    {0:.2f}'.format(line_indent_setting['left'])[-6:]}{' '*para_info['no_of_space']}| {bullet_text + ' ' if bullet_text != '' else bullet_text}")
                    self.log_msg(table_info['matrix'], level='table')
                
                process_items = []
                if (tables.Count > 0 )and (not is_table_w_term):
                    process_item = {'bullet_text': '', 'para_text': table_info['table_str'], 'table_list': table_info['matrix']}
                    process_items.append(process_item)

                elif is_table_w_term:
                    for table in table_info['matrix']:
                        for row in table:
                            if len(row) > 2 or len(row[0]) >= 5:
                                bullet_text = ""
                                para_text = "\t".join([re.sub("[\x07 ]+", " ", row[i]) for i in range(0, len(row))])    
                            else:                                
                                bullet_text = row[0]
                                bullet_text= re.sub("[\r\x07]", "", bullet_text)
                                para_text = " ".join([row[i] for i in range(1, len(row))])
                                
                            process_item = {'bullet_text': bullet_text, 'para_text': para_text}
                            process_items.append(process_item)
                    # clear table_info as information already parsed and no need keep in db for storage issue                             
                    table_info = {'matrix': None}
                else:
                    bullet_text= re.sub("[\r\x07]", "", bullet_text)
                    process_item = {'bullet_text': bullet_text, 'para_text': para_text}
                    process_items.append(process_item) 
                               
                if len(process_items) > 0:
                    for process_item in process_items:
                        p_para_text, p_bullet_text = process_item['para_text'], process_item['bullet_text']
                            
                        p_table_list = process_item['table_list'] if 'table_list' in process_item else None
                        is_false_bullet, bullet_text_new, para_text_new = self.resolve_bullet_a_false_para_text(p_bullet_text, p_para_text, dev_id=dev_id, sales_manager=sales_manager)
                        if is_false_bullet:
                            self.logger.info(f'False Bullet and Paragraph is resolved from {p_bullet_text} to {bullet_text_new} and {p_para_text} to {para_text_new} ')
                            p_bullet_text = bullet_text_new 
                            p_para_text = para_text_new
                        
                        # ? return this node ? parent node
                        # search_b_firstlevel = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL, [p_bullet_text, p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                        p_text_combine = f"{p_bullet_text} {p_para_text}".strip()
                        search_b_firstlevel = self.search_bullet_first_level([p_text_combine], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [p_text_combine], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_common_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [p_text_combine], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_alpha_roman_common = self.search_regex_pattern(PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS, [p_text_combine], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_roman = self.search_regex_pattern(PATTERN_PARA_BULLET_ROMANS, [p_text_combine], dev_id=dev_id, sales_manager=sales_manager)
                        # handle first level here for 1. 2. 3. and etc here only
                        if search_b_firstlevel['code'] is not None:
                            no_of_children_in_root_node = len(root_node.children)
                            if no_of_children_in_root_node > 0:
                                last_bfl_node = root_node.children[no_of_children_in_root_node-1]
                                # for same first bullet order (for dev_id 6365 Gran Hoom) and next bullet order
                                if ((search_b_common['code_type'] == last_bfl_node.pattern['code_type']) and (int((search_b_firstlevel['bullet_order']-last_bfl_node.pattern['bullet_order'])) in (0, 1))) or\
                                    (search_b_firstlevel['code'][-4:] in ('APPX', 'BENE')):
                                # 2024/2/8 kenneth lo code code to code_type for 6365 case of 1. and 7 are same bullet code type
                                # if (search_b_firstlevel['code'] is not None) and (search_b_common['code'] == last_bfl_node.pattern['code']) and (last_bfl_node.pattern['bullet_order'] == (search_b_firstlevel['bullet_order']-1)):
                                    # if p_bullet_text is empty str, search_b_firstlevel come from p_para_text
                                    if len(p_bullet_text.strip()) == 0:
                                        p_bullet_text = search_b_firstlevel['match'].group(0)
                                        p_para_text = p_para_text[search_b_firstlevel['match'].end(0):].strip()

                                    
                                    bullet_order = search_b_common['bullet_order'] if 'bullet_order' in search_b_common else None
                                    para_item = {
                                        'bullet_text': p_bullet_text, 
                                        'bullet_order': bullet_order,
                                        'paragraphs': [], 
                                        'first_line_indent': this_first_line_indent, 
                                        'left_ident': this_left_indent,
                                        'left_ident_from': this_left_indent - self.indent_threhold,
                                        'left_ident_to': this_left_indent + self.indent_threhold,
                                        'indent': this_indent,
                                        'pattern': search_b_common 
                                    }
                                    parent_node = root_node
                                    this_node = AnyNode(**para_item, parent=parent_node)
                                    p_bullet_text = ''
                        
                        if p_bullet_text.strip() == '' and not is_false_bullet:
                            p_bullet_text, p_para_text = self.resolve_bullet_begin(p_para_text, dev_id=dev_id, sales_manager=sales_manager)

                        search_p_bullet_a_true =  self.search_regex_pattern(PATTERN_PARA_CHECK_BULLET_INSIDE_RESOLVE_PARA, [p_para_text], 1, dev_id=dev_id, sales_manager=sales_manager)
                        para_dicts = []
                        search_bullet = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
                        if (search_b_common_except['code'] is None):
                            if this_node.pattern['code'] in PATTERN_PARA_BULLET_ROMANS_INSIDE_CODES:
                                search_bullet = self.search_regex_pattern(PATTERN_PARA_BULLET_ROMANS_INSIDE, [p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                            elif not is_false_bullet:                            
                                # search_bullet = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
                                search_bullet = self.search_regex_pattern(PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS_INSIDE, [p_para_text], dev_id=dev_id, sales_manager=sales_manager)                            

                        if search_p_bullet_a_true['code'] is not None:
                            para_dict = {'bullet_text': p_bullet_text, 'para_text': ''}
                            para_dict['para_text'] = p_para_text[ :search_p_bullet_a_true['match'].start(1)]
                            para_dicts.append(para_dict)
                            para_dict = {'bullet_text': '', 'para_text': ''}
                            para_dict['bullet_text'] = p_para_text[search_p_bullet_a_true['match'].start(1):search_p_bullet_a_true['match'].end(1)]                        
                            para_dict['para_text'] = p_para_text[search_p_bullet_a_true['match'].end(1):]                        
                            para_dicts.append(para_dict)
                        elif is_false_bullet:
                            para_dict = {'bullet_text': p_bullet_text, 'para_text': p_para_text}
                            para_dicts.append(para_dict)                                                        
                        else:
                            
                            # handle the following case
                            #  (c)
                            #      (i)(A)
                            next_level_for_roman_bullet = self.validate_next_level_for_roman_bullet(this_node, search_b_alpha_roman_common, search_b_roman, search_b_common_except)                           
                            if next_level_for_roman_bullet:
                                # if (i) is not resolved in bullet, extract it to p_bullet_text
                                if len(p_bullet_text.strip(TRIM_CHARS)) == 0 and search_b_roman['bullet_order'] == 1:
                                    p_bullet_text = p_para_text[:search_b_roman['match'].end()]  
                                    p_para_text = p_para_text[search_b_roman['match'].end(): ].strip(TRIM_CHARS)                            
                            
                            prev_para_text, next_bullet_text, next_para_text = self.resolve_bullet_inside(p_para_text, dev_id=dev_id, sales_manager=sales_manager)
                            # resolve duplicate bullet issue in Bal Residence (dev_id : 8907)
                            if prev_para_text == '' and re.sub(r'[\(\)]+', '', next_bullet_text) in p_bullet_text:
                                next_bullet_text, next_para_text = '', ''
                            
                            if (len(p_bullet_text) > 0 and len(next_bullet_text) > 0) or (len(prev_para_text) > 0 and len(next_para_text) > 0):
# (len(prev_para_text) > 0 and len(next_para_text) > 0) for sino (Grand Victoria)
#  p_bullet_text=''   p_bullet_text='90% of Transaction Price being balance of Transaction Price shall be paid within 14 days after the date of written notification to the Purchaser that the Vendor is in a position validly to assign the residential property in the Phase to the Purchaser. (C)建築期付款計劃 Stage Payment Plan   (照售價減3.5%) (3.5% discount on the Price) (Applicable to PASP dated  on or after 13 March 2022) (只適用於臨時買賣合約日期為2022年3月13日當日或之後)'                             
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': prev_para_text}                                                                
                                para_dicts.append(para_dict)
                                para_dict = {'bullet_text': next_bullet_text, 'para_text': next_para_text}
                                para_dicts.append(para_dict)
                            elif next_level_for_roman_bullet:
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': ''}
                                para_dicts.append(para_dict)
                                para_dict = {'bullet_text': '', 'para_text': p_para_text}
                                para_dicts.append(para_dict)                                
                            elif (search_bullet['code'] is not None) and ('bullet_order' in this_node.pattern) and (search_bullet['code'] == this_node.pattern['code']) and (search_bullet['bullet_order'] - 1 == this_node.pattern['bullet_order']):
                            # handle point 6 in henderson
                            # (b)	where that vendor is an individual, the person is  	(i)	a parent, spouse or child of that vendor; or                                
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': p_para_text[: search_bullet['match'].start()].strip()}
                                para_dicts.append(para_dict)
                                para_dict = {'bullet_text': p_para_text[search_bullet['match'].start(): search_bullet['match'].end()].strip(),
                                                'para_text': p_para_text[search_bullet['match'].end(): ].strip()}                                
                                para_dicts.append(para_dict)                            
                            else:        
                            # no bullet in the first of para_text, add directly e.g
                            #   bullet = '1.', para = 關於臨時買賣合約的資料(即(A), (
                            #   bullet = '', para = Information on the PASPs (i.e. columns (A), (D),                                                         
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': p_para_text }                            
                                para_dicts.append(para_dict)            
                            
                        for para_dict in para_dicts:
                            para_dict['table_list'] = table_info['matrix'] if table_info['matrix'] is not None else None
                            
                            custom_next_level, force_roman_bullet = False, False

                            # for debuging use
                            # if row_index in rows_to_check:
                            #     print('hello')
                                    
                            # handle for  PHASE 2 OF ONE INNOVALE_ONE INNOVALE (8786)  優惠提供(C) Any purchaser who purchases..                            
                            custom_level, parent_bullet_text = self.search_custom_level_pattern(PATTERN_CUSTOM_LEVEL, f"{para_dict['bullet_text']} {para_dict['para_text']}".strip(), dev_id=dev_id, sales_manager=sales_manager)                                
                            if parent_bullet_text is not None:
                                if this_node.parent.bullet_text != parent_bullet_text:
                                    custom_level = None
                                    
                            parent_node, this_node = self.resolve_para_structure(doc_type, para_dict['bullet_text'], para_dict['para_text'], para_dict['table_list'], line_indent_setting, 
                                    root_node, parent_node, this_node, dev_id=dev_id, sales_manager=sales_manager, custom_level=custom_level)
                                                    
                else:
                    search_node = this_node.parent                    

                    # 4 is search up no of level max
                    for i in range(0, 4):
                        if (search_node is None):
                            break 
                        
                        if search_node.pattern['code'][0:3] == 'BPP':
                            parent_node = search_node
                            break
                        
                        search_node = this_node.parent

                    para_item = {'bullet_text': '', 'paragraphs': [], 'tables': table_info['matrix'] if tables.Count > 0 else None,
                            'first_line_indent': this_first_line_indent, 
                            'left_ident': this_left_indent,
                            'left_ident_from': round(this_left_indent - self.indent_threhold,2),
                            'left_ident_to': round(this_left_indent + self.indent_threhold, 2),
                            'indent': this_indent,
                            'pattern': None 
                    }                
                    this_node = AnyNode(**para_item, parent=parent_node)                
                        
            # self.logger.info(f'\n{RenderTree(root_node)}')

        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            self.logger.info(f'\n{RenderTree(root_node)}')     
        return root_node
    
    def update_conv_status_to_db(self, pdf_rec, conv_result):
        file_conv_status_part3 = FILE_CONV_STATUS_ERROR
        if (pdf_rec['remark_parser_pl'] == REMARK_PARSER_WORD and conv_result['remark_word_file'] is not None):
            if os.path.exists(conv_result['remark_word_file']):
                file_conv_status_part3 = FILE_CONV_STATUS_COMPLETE
        elif (pdf_rec['remark_parser_pl'] == REMARK_PARSER_TEXT and conv_result['remark_text_file'] is not None):
            if os.path.exists(conv_result['remark_text_file']):
                file_conv_status_part3 = FILE_CONV_STATUS_COMPLETE

        self.logger.info(f"Update pid: {pdf_rec['pid']} of {pdf_rec['file_name']} of file converson status '{file_conv_status_part3}' to SrpeBatchDevDoc")
        items = [{'srpe_dev_doc_id': pdf_rec['srpe_dev_doc_id'], 'file_conv_status_part3': file_conv_status_part3}]

        update_items = self.db_service.create_and_update_objects(items, SrpeDevDoc, ['srpe_dev_doc_id'])
        
    
    def extract_word_remark_to_db(self, doc, pdf_rec):
    
        doc_type, dev_doc_id, dev_id, sales_manager, revision_date = pdf_rec['doc_type'], pdf_rec['srpe_dev_doc_id'], pdf_rec['dev_id'], pdf_rec['sales_manager'], pdf_rec['revision_date']
        self.logger.info('Parse paragraph by microsoft word')                  
        para_root_node = self.convert_word_para_tree(doc, doc_type, dev_id, sales_manager)
        self.logger.info('Clean and update bullet data')          
        self.clean_and_update_para_bullet_id(para_root_node, dev_id, sales_manager, revision_date)
        self.logger.info('Generate formatted document')          
        text_parser = SrpeTextParser()
        file_name = f"{self.get_remark_text_file_location(pdf_rec)[:-4]}_formatted.txt"
        text_parser.generate_formatted_doc(para_root_node, file_name, pdf_rec)
        self.logger.info('Extract data from document tree')        
        exported_data = self.export_para_data_to_dict(para_root_node)
        # update database
        self.logger.info('Update remark data to database')
        self.db_service.update_dev_doc_remark(exported_data, dev_doc_id)
        self.logger.info('Parsing remark completes')
        
        return para_root_node
        
    def convert_word_remark_to_db(self, pdf_rec):
        # GRAND HOMM
        temp_path, remark_docx = None, ''
        if pdf_rec['remark_parser_pl'] == REMARK_PARSER_TEXT: 
            # pdf_file = self.get_remark_pdf_file_location(pdf_rec)
            text_parser = SrpeTextParser()
            # get adjust remark if user modifies it before e.g add dummy payment plan e.g 3 PLUNKETT’S ROAD (128/1365)
            text_file = self.get_remark_text_file_location(pdf_rec, adjusted_format=True)
            doc = text_parser.convert_text_to_pseudo_word(text_file)
        else:            
            remark_docx = self.get_remark_word_file_location(pdf_rec)
            temp_path = tempfile.mkdtemp(prefix = 'srpe_documents_')
            temp_docx = os.path.join(temp_path, os.path.basename(remark_docx))
            shutil.copy(remark_docx, temp_docx)
            self.logger.info(f'copy file {remark_docx} to temp file {temp_docx} for processing')
            doc= self.open_word_file(temp_docx)
            
        if doc is not None and len(doc.Paragraphs) > 0 :
            # para_root_node = self.extract_word_remark_to_db(doc, pdf_rec['doc_type'], pdf_rec['srpe_dev_doc_id'], pdf_rec['dev_id'], pdf_rec['sales_manager'])
            para_root_node = self.extract_word_remark_to_db(doc, pdf_rec)
            
            # control to write document tree for debugging purpose
            if self.write_doc_tree_file:
                if not os.path.exists(self.doc_tree_folder):
                    os.makedirs(self.doc_tree_folder)
                    
                result_file_name = os.path.join(self.doc_tree_folder, f"{pdf_rec['dev_id']}_{pdf_rec['file_name'][:-4]}.txt")
                result_file_name_json = os.path.join(self.doc_tree_folder, f"{pdf_rec['dev_id']}_{pdf_rec['file_name'][:-4]}.json")
                with open(result_file_name, 'w', encoding="utf-8") as file:
                    file.write(f'{remark_docx}\n')
                    content = f'{RenderTree(para_root_node)}'
                    file.write(content)
                    file.close()
            
            if doc is not None:
                doc.Close()
                doc = None
            
            # time to proceed delete if necessary
            if temp_path is not None:
                for _ in range(0, 3):                
                    try:
                        shutil.rmtree(temp_path)  
                        self.logger.info(f'delete temp folder {temp_path} for word parsing.')                                              
                        break
                        time.sleep(1)                
                    except Exception as error:
                        err_msg = error
                        err_traceback = traceback.format_exc()
                        self.logger.error(f'error: {error} for delete {temp_path}')
                        self.logger.error(f'traceback: {traceback.format_exc()}')

    def aggreate_info_into_payment_term(self, df_info, df_payterm, mappings):

        df_payterm_remark_processed, df_payterm_ops_processed = None, None
        
        df_info_filter = df_info.filter((pl.col('unit_count')==0) & (~pl.col('info_sup_text').fill_null('').str.ends_with('plan')) & (pl.col('srpe_dev_doc_remark_info_ops_id')> 0))
        # df_info_filter = df_info_filter.with_columns(pl.concat_str([pl.col('srpe_dev_doc_remark_info_ops_id'), pl.col('srpe_dev_doc_remark_id')], separator="-").alias('ops_group'))
        ops_ids = df_info_filter['srpe_dev_doc_remark_info_ops_id'].unique().to_list()
        
        for ops_id in ops_ids:
            df_info_filter_ops = df_info_filter.filter(df_info_filter['srpe_dev_doc_remark_info_ops_id']==ops_id)                    
            remark_ids = df_info_filter['srpe_dev_doc_remark_id'].unique().to_list()
            for x, remark_id in enumerate(remark_ids):
                df_info_filter_ops_remark = df_info_filter_ops.filter(df_info_filter_ops['srpe_dev_doc_remark_id']==remark_id)                    
                info_filter_ops_remark_len = len(df_info_filter_ops_remark)

                # if x == 0:
                if df_payterm_ops_processed is None:
                    df_payterm_temp = df_payterm.clone()               
                else:
                    df_payterm_temp = df_payterm_ops_processed.clone()                                 
                    
                for index, row_info in enumerate(df_info_filter_ops_remark.rows(named = True)):
                        
                    item = mappings[row_info['info_id_ex']]                
                    if row_info['date_to'] is None or ('period_validate' in item and item['period_validate']):                                                
                        if 'data_type' in item and item['data_type'] == 'str_bool':
                            df_payterm_temp = df_payterm_temp.with_columns(
                                                    pl.lit('Y').alias(item['map_field'])
                                                )
                        # fill the data once only                                                        
                        elif ('fill_type' in item) and (item['fill_type'] == 'once'):
                            df_payterm_temp = df_payterm_temp.with_columns(
                                                pl.when((pl.col(item['map_field']).fill_null(0) == 0))
                                                    .then(pl.col(item['map_field']).fill_null(0)+float(row_info['info_value']))
                                                    .otherwise(pl.col(item['map_field']))
                                                    .alias(item['map_field'])
                                                )
                        # cumulative sum                            
                        else:
                            df_payterm_temp = df_payterm_temp.with_columns(
                                                    (pl.col(item['map_field']).fill_null(0)+float(row_info['info_value'])).alias(item['map_field'])
                                                )
                    else:
                        if not 'map_limited_field' in item:
                            item['map_limited_field'] = item['map_field']
                        
                        if 'data_type' in item and item['data_type'] == 'str_bool':
                            df_payterm_temp = df_payterm_temp.with_columns(
                                                pl.lit('Y').alias(item['map_limited_field'])
                                                )
                        # fill the data once only                            
                        elif ('fill_type' in item) and (item['fill_type'] == 'once'):
                            df_payterm_temp = df_payterm_temp.with_columns(
                                                pl.when(pl.col(item['map_field']).fill_null(0) == 0)
                                                    .then(pl.col(item['map_limited_field']).fill_null(0)+float(row_info['info_value']))
                                                    .otherwise(pl.col(item['map_limited_field']))
                                                    .alias(item['map_limited_field'])
                                                )                            
                        # cumulative sum
                        else:
                            df_payterm_temp = df_payterm_temp.with_columns(
                                                (pl.col(item['map_limited_field']).fill_null(0)+float(row_info['info_value'])).alias(item['map_limited_field'])
                                            ) 
                            
                        if 'map_limited_by_field' in item:
                            df_payterm_temp = df_payterm_temp.with_columns(
                                pl.when(
                                        pl.lit(row_info['date_to'])<(pl.col(item['map_limited_by_field']).fill_null(self.default_empty_date)) 
                                    )
                                    .then(pl.lit(row_info['date_to']))                                     
                                    .otherwise(pl.col(item['map_limited_by_field']))
                                    .alias(item['map_limited_by_field'])
                            )

                    supplement_fields = [
                            {'from': 'price_deduct_factor', 'to_ref': 'map_price_deduct_field'}, 
                            {'from': 'price_based', 'to_ref': 'map_price_based_field'}  
                        ]                          
                    for sup in supplement_fields:
                        if row_info[sup['from']] is not None:
                            if sup['to_ref'] in item:
                                df_payterm_temp = df_payterm_temp.with_columns(
                                    pl.lit(row_info[sup['from']]).alias(item[sup['to_ref']])
                            )       

                    field_furniture_subsidy = 'furniture_subsidy'                            
                    if row_info['info_sup_text'] is not None and field_furniture_subsidy in row_info['info_sup_text'].lower():
                        df_payterm_temp = df_payterm_temp.with_columns(
                            pl.lit('Y').alias(field_furniture_subsidy)
                        )
                                                    
                    if 'map_other_field_to_value' in item:       
                        df_payterm_temp = df_payterm_temp.with_columns(
                            pl.lit(item['map_other_field_to_value']).alias(item['map_other_field_to'])
                        )

                if df_payterm_remark_processed is None:        
                    df_payterm_remark_processed = df_payterm_temp.clone()
                else:
                    df_payterm_remark_processed = pl.concat([df_payterm_remark_processed, df_payterm_temp])                                                    
            
            # build next basic records for next ops_id
            # additional 2 (1 ops_id) -> 4 (2 ops_id) -> 8 (3 opis) times will be created
            if df_payterm_ops_processed is None:        
                df_payterm_ops_processed = df_payterm_remark_processed.clone()
            else:
                df_payterm_ops_processed = pl.concat([df_payterm_ops_processed, df_payterm_remark_processed])                                                    
                
        return df_payterm_ops_processed.unique() if df_payterm_ops_processed is not None else df_payterm
    
    def aggreate_info_with_plan_into_payment_term(self, df_info, df_payterm, plan_mappings):
        df_info = df_info.with_columns(pl.col("info_sup_text").fill_null(""))
        df_info_filter = df_info.filter(pl.col('info_sup_text').str.ends_with('plan') & (pl.col('unit_count')==0))
        ops_ids = df_info_filter['srpe_dev_doc_remark_info_ops_id'].unique().to_list()
        prev_remark_id, prev_ops_id = -1, -1
        df_payterm_remark_processed, df_payterm_ops_processed = None, None                       
        
        if df_info_filter.shape[0] > 0:
            df_payterm = df_payterm.with_columns(pl.col('early_settlement_percent').fill_null(0))
            df_payterm = df_payterm.with_columns(pl.col('mortgage_rebate_percent').fill_null(0))
        
        for ops_id in ops_ids:
            df_info_filter_ops = df_info_filter.filter(df_info_filter['srpe_dev_doc_remark_info_ops_id']==ops_id)                    
            if ops_id > 0:
                remark_ids = df_info_filter_ops['srpe_dev_doc_remark_id'].unique().to_list()                    
            else:
                # no filter on remark ids as ops_id=0 without any group
                # sample : select * from srpe_dev_doc_remark_info_agg_desc_for_payterm_v where srpe_dev_doc_id=1530 order by nvl(srpe_dev_doc_remark_info_ops_id, 0), srpe_dev_doc_remark_info_id
                remark_ids = [-1]
                                                
            for x, remark_id in enumerate(remark_ids):
                if remark_id == -1:
                    df_info_filter_ops_remark = df_info_filter_ops.clone()
                else:
                    df_info_filter_ops_remark = df_info_filter_ops.filter(df_info_filter_ops['srpe_dev_doc_remark_id']==remark_id)                    

                if df_payterm_ops_processed is None:
                    df_payterm_temp = df_payterm.clone()               
                else:
                    df_payterm_temp = df_payterm_ops_processed.clone()                                 
                        
                for index, row_info in enumerate(df_info_filter_ops_remark.rows(named = True)):
                    
                    # if row_info['info_id_ex'] == 'cash_rebate_early_settlement_percent':
                    # if row_info['info_id_ex'] == 'other_im_discount_early_occupation_plan':
                    # if row_info['info_id_ex'] in  ('occupation_start_date_plan'):
                    #     print('hello')
                
                    values = []
                    
                    # clearing for plan
                    if row_info['info_id_ex'] in plan_mappings and row_info['unit_count'] == 0:
                        plans_str = row_info['info_value_text']
                        # plans = ast.literal_eval(row_info['info_value_text'])
                        try:
                            if re.search(r'[\[\]]', plans_str) is None:
                                plans = [plans_str]                                 
                            else:                        
                                plans_str = re.sub(r'\)\s*or\s*\(', '","', plans_str)
                                plans, values = self.decode_plan(plans_str)
                                
                            for i in range(len(plans)-1, -1, -1):
                                if check_empty_str(plans[i]):
                                    plans.pop(i)
                        except Exception as err:
                            self.logger.error(f'Error: {err}: row_info: {row_info}')
                            self.logger.error(f'Traceback: {traceback.format_exc()}')
                            
                        # polar cannot evaluate if value is None so assign empty str instead    
                        row_info['payment_term'] = '' if row_info['payment_term'] is None else row_info['payment_term']
                            
                        item = plan_mappings[row_info['info_id_ex']]                
                        # later figure out use 'Y' instead of .then(pl.lit(row_info['info_value'] if (row_info['info_value'] is not None or row_info['info_value_text'] is not None) else 'Y' ))
                                                    # .then(pl.lit(row_info['info_value'] if (row_info['info_value'] is not None or row_info['info_value_text'] is not None) else 'Y' ))
                                                    
                        if row_info['date_to'] is None or ('period_validate' in item and item['period_validate']):                                                
                            if 'data_type' in item and item['data_type'] == 'str_bool':
                                df_payterm_temp = df_payterm_temp.with_columns(
                                                    pl.when(pl.col('payment_term').is_in(plans))
                                                        .then(pl.lit('Y'))
                                                        .otherwise(pl.col(item['map_field']))
                                                        .alias(item['map_field'])
                                                    )
                            elif 'data_type' in item and item['data_type'] == 'list':
                                # catch exception if happen temporily
                                try:
                                    value_text = row_info['info_value_list'][item['list_index']][0]
                                    df_payterm_temp = df_payterm_temp.with_columns(
                                                        pl.when(pl.col('payment_term').is_in(plans))
                                                            .then(pl.lit(value_text))
                                                            .otherwise(pl.col(item['map_field']))
                                                            .alias(item['map_field'])
                                                        )
                                except Exception as err:
                                    self.logger.error(f'Error: {err}: row_info: {row_info}')
                                    self.logger.error(f'Traceback: {traceback.format_exc()}')
                                    
                            # fill the data once only                                                        
                            elif ('fill_type' in item) and (item['fill_type'] == 'once'):
                                df_payterm_temp = df_payterm_temp.with_columns(
                                                    pl.when(pl.col('payment_term').is_in(plans) & (pl.col(item['map_field']).fill_null(0) == 0))
                                                        .then(pl.col(item['map_field']).fill_null(0)+float(row_info['info_value']))
                                                        .otherwise(pl.col(item['map_field']))
                                                        .alias(item['map_field'])
                                                    )
                            # cumulative sum                            
                            else:
                                df_payterm_temp = df_payterm_temp.with_columns(
                                                    pl.when(pl.col('payment_term').is_in(plans))
                                                        .then(pl.col(item['map_field']).fill_null(0)+float(row_info['info_value']))
                                                        .otherwise(pl.col(item['map_field']))
                                                        .alias(item['map_field'])
                                                    )
                        else:
                            if not 'map_limited_field' in item:
                                item['map_limited_field'] = item['map_field']
                            
                            if 'data_type' in item and item['data_type'] == 'str_bool':
                                df_payterm_temp = df_payterm_temp.with_columns(
                                                    pl.when(pl.col('payment_term').is_in(plans))
                                                        .then(pl.lit('Y'))
                                                        .otherwise(pl.col(item['map_limited_field']))
                                                        .alias(item['map_limited_field'])
                                                    )
                            # fill the data once only                            
                            elif ('fill_type' in item) and (item['fill_type'] == 'once'):
                                df_payterm_temp = df_payterm_temp.with_columns(
                                                    pl.when(pl.col('payment_term').is_in(plans) & (pl.col(item['map_field']).fill_null(0) == 0))
                                                        .then(pl.col(item['map_limited_field']).fill_null(0)+float(row_info['info_value']))
                                                        .otherwise(pl.col(item['map_limited_field']))
                                                        .alias(item['map_limited_field'])
                                                    )                            
                            # cumulative sum
                            else:
                                df_payterm_temp = df_payterm_temp.with_columns(
                                                    pl.when(pl.col('payment_term').is_in(plans))
                                                        .then(pl.col(item['map_limited_field']).fill_null(0)+float(row_info['info_value']))
                                                        .otherwise(pl.col(item['map_limited_field']))
                                                        .alias(item['map_limited_field'])
                                                    ) 
                                
                            # (pl.col('payment_term') == row_info['payment_term']) |                             
                            if 'map_limited_by_field' in item:
                                df_payterm_temp = df_payterm_temp.with_columns(
                                    ( pl.when(
                                            (pl.lit(row_info['date_to'])<(pl.col(item['map_limited_by_field']).fill_null(self.default_empty_date))) & 
                                            (pl.col('payment_term').is_in(plans))
                                        )
                                        .then(pl.lit(row_info['date_to']))                                     
                                        .otherwise(pl.col(item['map_limited_by_field']))
                                        .alias(item['map_limited_by_field'])
                                    )
                                )

                        # debug statement                    
                        # if row_info['info_id_ex'] == 'mortgage_ref_date_plan':
                        #     print('hello')
                            
                        supplement_fields = [
                                {'from': 'price_deduct_factor', 'to_ref': 'map_price_deduct_field'}, 
                                {'from': 'price_based', 'to_ref': 'map_price_based_field'}  
                            ]                          
                        for sup in supplement_fields:
                            if row_info[sup['from']] is not None:
                                if sup['to_ref'] in item:
                                    df_payterm_temp = df_payterm_temp.with_columns(
                                        pl.when(pl.col('payment_term').is_in(plans))
                                            .then(pl.lit(row_info[sup['from']]))
                                            .otherwise(pl.col(item[sup['to_ref']]))
                                            .alias(item[sup['to_ref']])
                                )                            
                                
                        field_furniture_subsidy = 'furniture_subsidy'                            
                        if row_info['info_sup_text'] is not None and field_furniture_subsidy in row_info['info_sup_text'].lower():
                            item['map_plan'] = True
                            # if furnture subsidy exist
                                # if map_plan and plan matched then 'Y'
                                # if map_plan and not plan matched then existing field value
                                # if not map_plan and alway Y                            
                            try:                            
                                df_payterm_temp = df_payterm_temp.with_columns(
                                    ( pl.when(item['map_plan'] & ((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(plans))))
                                        .then(pl.lit('Y'))
                                        .when(item['map_plan'] & (((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(plans))).not_()))
                                        .then(pl.col(field_furniture_subsidy))
                                        .otherwise(pl.lit('Y'))
                                        .alias(field_furniture_subsidy)
                                    )
                                )                            
                            except Exception as err:
                                self.logger.error(f'err : {err}, row_info={row_info}, item={item}')
                                
                                
                        if 'map_other_field_to_value' in item:       
                            if item['map_plan']:    
                                df_payterm_temp = df_payterm_temp.with_columns(
                                    ( pl.when((pl.col('payment_term').is_in(plans)))
                                        .then(pl.lit(item['map_other_field_to_value']))
                                        .otherwise(pl.col(item['map_other_field_to']))
                                        .alias(item['map_other_field_to'])
                                    )
                                )
                            else:
                                df_payterm_temp = df_payterm_temp.with_columns(
                                        ( pl.lit(item['map_other_field_to_value']) ).alias(item['map_other_field_to']
                                    )
                                )  
                # under the scope of same remark id
                if df_payterm_remark_processed is None or (prev_remark_id == -1):        
                    df_payterm_remark_processed = df_payterm_temp.clone()
                else:
                    df_payterm_remark_processed = pl.concat([df_payterm_remark_processed, df_payterm_temp])
                # reset remark not = -1 for first ops > 0
                prev_remark_id = remark_id                                                    

            # build next basic records for next ops_id
            # additional 2 (1 ops_id) -> 4 (2 ops_id) -> 8 (3 opis) times will be created
            # ops_id = 0 (i.e. no or-case as template to fill or-case so that no clone to df_payterm_ops_processed)
            if df_payterm_remark_processed is not None:
                if df_payterm_ops_processed is None or (prev_ops_id <= 0):        
                    df_payterm_ops_processed = df_payterm_remark_processed.clone()
                else:
                    df_payterm_ops_processed = pl.concat([df_payterm_ops_processed, df_payterm_remark_processed])                                                    
            prev_ops_id = ops_id

        return df_payterm_ops_processed.unique() if df_payterm_ops_processed is not None else df_payterm

    def decode_plan(self, plans_str):
        plans, values = [], []
        if re.search(r'\[}', plans_str) is not None:
            plans_str = re.sub(')or(', '","', plans_str)

        # handle not fixed issue on THE UPPLAND_意嵐_PHASE 1-1-84573240708001PO.pdf on 4)(iii)(c) on info_value_text
        if re.search(r'\["[A-Z ]+and', plans_str) is not None:
            plans_str = re.sub('\s*(and)\s*', '","', plans_str)
        
        if re.search(r'\[{2}', plans_str) is not None:
            info_dict = json.loads(plans_str)                            
            if isinstance(info_dict[0], list):
                for index, item in enumerate(info_dict):
                    if (index == 0):
                        plans = item
                    else:
                        values.append(item)                        
            else:
                plans = info_dict
        elif re.search(r'\[\"[A-Z0-9]+\",\s*\[{', plans_str) is not None:
            # check belonging to this
            # ["C1", [{"payment_plan": null,...
            info_dict = json.loads(plans_str)                            
            plans = [info_dict[0]]
            values = info_dict[1]
        # treat as no plan for the following cases
        # 1. list of dict for first element e.g [{"payment_plan": null...
        # 2. first element is not e.g ["not", {"payment_...
        
        elif re.search(r'^^\[(\{|\"not\")', plans_str) is not None:                
            plans = []
        else:
            try:
                plans = ast.literal_eval(plans_str)        
            except Exception as err:
                self.logger.error(f'Error: {err}: plans_str: {plans_str}')
                self.logger.error(f'Traceback: {traceback.format_exc()}')
        
        
        if plans is not None and isinstance(plans, list):
            # add upper case of plan for comparsion
            plans_upper = []
            for plan in plans:
                plans_upper.append(plan.upper())
            plans.extend(plans_upper)                
            plans = list(set(plans))            
        return plans, values    
    
    def fill_in_unit_plan_info_data(self, srpe_dev_doc_id, operation_mappings, df_info_id_group, df_info, df_payterm, df_payterm_all):
        
        df_info_filter_all = df_info.filter(pl.col('unit_count') > 0)        
        # df_payterm_temp_base, df_payterm_temp_base_process = None, None
        
        for row_group in df_info_id_group.rows(named=True):
            prev_remark_id, prev_ops_id = -1, -1
            df_payterm_remark_processed, df_payterm_ops_processed = None, None                       
            info_ids_list = [int(x) for x in row_group['info_ids'].split(',')]
            df_info_filter = df_info_filter_all.filter(pl.col('srpe_dev_doc_remark_info_id').is_in(info_ids_list))              
            ops_ids = df_info_filter['srpe_dev_doc_remark_info_ops_id'].unique().to_list()
            for ops_id in ops_ids:
                df_info_filter_ops = df_info_filter.filter(df_info_filter['srpe_dev_doc_remark_info_ops_id']==ops_id)                    
                if ops_id > 0:
                    remark_ids = df_info_filter_ops['srpe_dev_doc_remark_id'].unique().to_list()                    
                else:
                    # no filter on remark ids as ops_id=0 without any group
                    # sample : select * from srpe_dev_doc_remark_info_agg_desc_for_payterm_v where srpe_dev_doc_id=1530 order by nvl(srpe_dev_doc_remark_info_ops_id, 0), srpe_dev_doc_remark_info_id
                    remark_ids = [-1]
                    
                for x, remark_id in enumerate(remark_ids):
                    if remark_id == -1:
                        df_info_filter_ops_remark = df_info_filter_ops.clone()
                    else:
                        df_info_filter_ops_remark = df_info_filter_ops.filter(df_info_filter_ops['srpe_dev_doc_remark_id']==remark_id)                    

                    if df_payterm_ops_processed is None:
                        df_payterm_temp = df_payterm.clone()               
                    else:
                        df_payterm_temp = df_payterm_ops_processed.clone()   

                    for index, row_info in enumerate(df_info_filter_ops_remark.rows(named = True)):
                            
                        # update unit_gp_id column
                        # for each row_group e.g. 536_5M_1                                    
                        df_payterm_temp = df_payterm_temp.with_columns( pl.lit(row_group['unit_gp_id']).alias('unit_gp_id') )
                            
                        if row_info['info_id_ex'] in operation_mappings:
                            item = operation_mappings[row_info['info_id_ex']]
                                
                            payment_terms = []
                            if not check_empty_str(row_info['info_value_text']) and '[' in row_info['info_value_text'] and item['map_plan']:
                                # change to list of list
                                payment_terms, values = self.decode_plan(row_info['info_value_text'])

                            # polar cannot evaluate if value is None so assign empty str instead    
                            row_info['payment_term'] = '' if row_info['payment_term'] is None else row_info['payment_term']
                                                            
                            # not applicable for payment_discount with period e.g. apply_period exist and value = False
                            if row_info['date_to'] is None or ('period_validate' in item and item['period_validate']):

                                if 'data_type' in item and item['data_type'] == 'str_bool':
                                    if (item['map_plan']):
                                        df_payterm_temp = df_payterm_temp.with_columns(
                                                            pl.when(pl.col('payment_term').is_in(payment_terms))
                                                            .then(pl.lit('Y'))
                                                            .otherwise(pl.col(item['map_field']))
                                                            .alias(item['map_field'])
                                                            )
                                    else:
                                        # not map plan and assign 'Y' to all payment term 
                                        df_payterm_temp = df_payterm_temp.with_columns(pl.lit('Y')).alias(item['map_field'])                                
                                elif ('fill_type' in item) and (item['fill_type'] == 'once') and (item['map_plan']):
                                    df_payterm_temp = df_payterm_temp.with_columns(
                                                        pl.when(pl.col('payment_term').is_in(payment_terms) & (pl.col(item['map_field']).fill_null(0) == 0))
                                                            .then(pl.col(item['map_field']).fill_null(0)+float(row_info['info_value']))
                                                            .otherwise(pl.col(item['map_field']))
                                                            .alias(item['map_field'])
                                                        )                                    
                                elif ('fill_type' in item) and (item['fill_type'] == 'once') and (not item['map_plan']):
                                    df_payterm_temp = df_payterm_temp.with_columns(
                                                        pl.when((pl.col(item['map_field']).fill_null(0) == 0))
                                                            .then(pl.col(item['map_field']).fill_null(0)+float(row_info['info_value']))
                                                            .otherwise(pl.col(item['map_field']))
                                                            .alias(item['map_field'])
                                                        )                                    
                                else:
                                    df_payterm_temp = df_payterm_temp.with_columns(
                                        ( pl.when(item['map_plan'] & ((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))))
                                            .then(pl.col(item['map_field']).fill_null(0) + float(row_info['info_value']))
                                            .when(item['map_plan'] & (((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))).not_()))
                                            .then(pl.col(item['map_field']))
                                            .otherwise(pl.col(item['map_field']).fill_null(0) + float(row_info['info_value']))
                                            .alias(item['map_field'])
                                        )
                                    )
                                    
                                # make sure row_info['payment_term'])
                                field_furniture_subsidy = 'furniture_subsidy'
                                if row_info['info_sup_text'] is not None and field_furniture_subsidy in row_info['info_sup_text'].lower():
                                    # if furnture subsidy exist
                                        # if map_plan and plan matched then 'Y'
                                        # if map_plan and not plan matched then existing field value
                                        # if not map_plan and alway Y
                                    df_payterm_temp = df_payterm_temp.with_columns(
                                        ( pl.when(item['map_plan'] & ((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))))
                                            .then(pl.lit('Y'))
                                            .when(item['map_plan'] & (((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))).not_()))
                                            .then(pl.col(field_furniture_subsidy))
                                            .otherwise(pl.lit('Y'))
                                            .alias(field_furniture_subsidy)
                                        )
                                    )
                                    
                                #### implmene benefit discount
                                if 'map_other_field_to_value' in item:                 
                                    df_payterm_temp = df_payterm_temp.with_columns(
                                        ( pl.when(item['map_plan'] & ((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))))
                                            .then(pl.lit(item['map_other_field_to_value']))
                                            .when(item['map_plan'] & (((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))).not_()))
                                            .then(pl.col(item['map_field']))
                                            .otherwise(pl.lit(item['map_other_field_to_value']))
                                            .alias(item['map_other_field_to'])
                                        )
                                    )
                            else:
                                try:
                                    # debug statement
                                    # if item['map_limited_field'] == 'limited_time_discount':
                                    #     print('hello')
                                    
                                    if not 'map_limited_field' in item:
                                        item['map_limited_field'] = item['map_field']
                                    
                                    if item['map_plan']:
                                        df_payterm_temp = df_payterm_temp.with_columns(
                                            ( pl.when( ((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))))
                                                .then(pl.col(item['map_limited_field']).fill_null(0) + float(row_info['info_value']))
                                                .otherwise(pl.col(item['map_limited_field']))
                                                .alias(item['map_limited_field'])
                                            )
                                        )                                
                                    else:
                                        df_payterm_temp = df_payterm_temp.with_columns(
                                                (
                                                    pl.col(item['map_limited_field']).fill_null(0) + float(row_info['info_value'])
                                                ).alias(item['map_limited_field'])
                                            )
                                        
                                    if ('map_limited_by_field' in item):
                                        if item['map_plan']:
                                            df_payterm_temp = df_payterm_temp.with_columns(
                                            # df_test = df_payterm_temp.with_columns(
                                                ( pl.when(
                                                        (pl.lit(row_info['date_to'])<(pl.col(item['map_limited_by_field']).fill_null(self.default_empty_date))) & 
                                                        ((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms)))
                                                    )
                                                    .then(pl.lit(row_info['date_to']))                                     
                                                    .otherwise(pl.col(item['map_limited_by_field']))
                                                    .alias(item['map_limited_by_field'])
                                                )
                                            )
                                        else:
                                            df_payterm_temp = df_payterm_temp.with_columns(
                                            # df_test = df_payterm_temp.with_columns(
                                                ( pl.when(
                                                        (pl.lit(row_info['date_to'])<(pl.col(item['map_limited_by_field']).fill_null(self.default_empty_date))) 
                                                    )
                                                    .then(pl.lit(row_info['date_to']))                                     
                                                    .otherwise(pl.col(item['map_limited_by_field']))
                                                    .alias(item['map_limited_by_field'])
                                                )
                                            )                                    
                                except Exception as err:
                                    self.logger.error(f'Error: {err}: srpe_dev_doc_id: {srpe_dev_doc_id}')
                                    self.logger.error(f'Traceback: {traceback.format_exc()}')

                            supplement_fields = [
                                {'from': 'price_deduct_factor', 'to_ref': 'map_price_deduct_field'}, 
                                {'from': 'price_based', 'to_ref': 'map_price_based_field'}  
                            ]    
                            for sup in supplement_fields:
                                if row_info[sup['from']] is not None:
                                    if sup['to_ref'] in item:
                                        df_payterm_temp = df_payterm_temp.with_columns(
                                            ( pl.when(item['map_plan'] & ((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))))
                                                .then(pl.lit(row_info[sup['from']]))
                                                .when(item['map_plan'] & (((pl.col('payment_term') == row_info['payment_term']) | (pl.col('payment_term').is_in(payment_terms))).not_()))
                                                .then(pl.col(item[sup['to_ref'] ]))
                                                .when(pl.col(item[sup['to_ref'] ]).is_null())
                                                .then(pl.lit(row_info[sup['from']]))
                                                .otherwise(pl.col(item[sup['to_ref'] ]))
                                                .alias(item[sup['to_ref']])
                                            )
                                        )

                    # under the scope of same remark id
                    if df_payterm_remark_processed is None or (prev_remark_id == -1):        
                        df_payterm_remark_processed = df_payterm_temp.clone()
                    else:
                        df_payterm_remark_processed = pl.concat([df_payterm_remark_processed, df_payterm_temp])
                    # reset remark not = -1 for first ops > 0
                    prev_remark_id = remark_id                                                    

                # build next basic records for next ops_id
                # additional 2 (1 ops_id) -> 4 (2 ops_id) -> 8 (3 opis) times will be created
                # ops_id = 0 (i.e. no or-case as template to fill or-case so that no clone to df_payterm_ops_processed)
                if df_payterm_remark_processed is not None:
                    if df_payterm_ops_processed is None or (prev_ops_id <= 0):        
                        df_payterm_ops_processed = df_payterm_remark_processed.clone()
                    else:
                        df_payterm_ops_processed = pl.concat([df_payterm_ops_processed, df_payterm_remark_processed])                                                    
                prev_ops_id = ops_id

            df_payterm_all = pl.concat([df_payterm_all, df_payterm_ops_processed])
        
        df_info_id_group = df_info_id_group.with_columns( pl.lit(srpe_dev_doc_id).alias('srpe_dev_doc_id') )
        df_payment_plan_info = df_info_id_group.with_columns(pl.col('info_ids').str.split(',').alias('info_ids')).drop(['remark_ids']).explode('info_ids')
        df_payment_plan_info = df_payment_plan_info.rename({'info_ids': 'srpe_dev_doc_remark_info_id'})
        
        return df_info_id_group, df_payment_plan_info, df_payterm_all.unique()
         
    def prepare_price_list_payment_term(self, srpe_dev_doc_id, pid, price_list_no, payterm_recs:dict, info_recs:dict, info_mr_loan_recs:dict, info_unit_recs:dict):
        # init_unit_rec
        func_name = sys._getframe().f_code.co_name

        payment_plans, payment_plan_infos, dev_id, sales_manager = None, None, None, None
        # default_empty_date = datetime.strptime('2100/01/01', '%Y/%m/%d')
        df_info_unit, df_info_id_group, df_payment_plan_info = None, None, None
        df_payterm = pl.DataFrame(payterm_recs) if len(payterm_recs) > 0 else None
        
        if len(payterm_recs) > 0:
            dev_id, sales_manager = payterm_recs[0]['dev_id'], payterm_recs[0]['sales_manager']

        if len(payterm_recs) > 0:
            payterm_name_plan_map = {}
            for rec in payterm_recs:
                payment_name = rec['payment_name'].lower().strip() if rec['payment_name'] is not None else None
                if not check_empty_str(payment_name):
                    payterm_name_plan_map[rec['payment_name'].lower().strip()] = rec['payment_term']
                else:
                    self.logger.info(f'Error: Payment Name is empty, srpe_dev_doc_id = {srpe_dev_doc_id}')                    
                 
            for rec in info_recs:
                if rec['info_sup_text'] is not None and rec['info_sup_text'].endswith('plan') and rec['info_value_text'] is not None:
                    if re.search(r'[\[\]]',  rec['info_value_text']) is not None:
                        # plans = ast.literal_eval(rec['info_value_text'])
                        # change to list of list
                        plans, values = self.decode_plan(rec['info_value_text'])
                            
                        for j, plan in enumerate(plans):
                            plan_code = payterm_name_plan_map.get(plan.lower().strip())
                            
                            if plan_code is not None:
                                plans[j] = plan_code
                    
                        rec['info_value_text'] = f'{plans}'
                        rec['info_value_list'] = values
                                    
        df_info = pl.DataFrame(info_recs) if len(info_recs) > 0 else None
        df_info_mr_loan = pl.DataFrame(info_mr_loan_recs) if len(info_mr_loan_recs) > 0 else None
        
                                 
        if len(info_unit_recs) > 0:
            df_info_unit = pl.DataFrame(info_unit_recs)       
            df_info_id_group = df_info_unit.select('info_ids','remark_ids').unique().sort('info_ids')
            df_info_id_group = df_info_id_group.with_columns(unit_gp_id=pl.Series([f'{pid}_{price_list_no}_{(i+1)}' for i in range(len(df_info_id_group))]))

        # explictly cast column to correct data type for dataframe concat
        col_data_types = {
            "str": ['payment_term', 'payment_name', 'type', 'unit_gp_id', 'first_mortgage', 'second_mortgage', 'stamp_duty_subsidy',
                    'ssd_base2', 'oth_disc_offer_bef_discount', 'mortgage_rebate', 'early_occupation', 'rebate_full_deduct',
                    'furniture_subsidy', 'stamp_duty_ad_valorem', 'mortgage_base', 'settlement_base'],
            "float": ['discount', 'stamp_duty_offer', 'club_offer_percent', 'club_offer', 
                        'limited_time_club_offer_per', 'limited_time_club_offer'
                        'oth_discount', 'stamp_duty_offer_percent', 'stamp_duty_offer',
                        'oth_discount', 'limited_time_discount', 'oth_disc_offer', 'cash_rebate_percent', 'limited_time_rebate_per', 
                        'furniture_subsidy_disc', 'furniture_subsidy_disc_per',
                        'cash_rebate', 'limited_time_rebate', 'mortgage_rebate_percent', 'early_settlement_percent',
                        'settlement_period_start', 'settlement_period_end', 'last_repay_per'],
            "int": ['no_of_date', 'occupation_start_days', 'mortgage_no_of_days'],
            "datetime": ['stamp_duty_period_end', 'limited_disc_period_end', 
                        'limited_club_per_period_end', 'limited_club_offer_period_end',
                        'oth_disc_offer_period_end', 'limited_rebate_per_period_end', 'limited_time_rebate_period_end']
        }
        # 
        for key, fields in col_data_types.items():
            if key == 'str':
                for field in fields:
                    if field in df_payterm.columns:
                        df_payterm = df_payterm.with_columns(
                            pl.col(field).cast(pl.String).alias(field)
                        )
            elif key == 'float':
                for field in fields:
                    if field in df_payterm.columns:
                        df_payterm = df_payterm.with_columns(
                            pl.col(field).cast(pl.Float64).alias(field)
                        )
            elif key == 'int':
                for field in fields:
                    if field in df_payterm.columns:
                        df_payterm = df_payterm.with_columns(
                            pl.col(field).cast(pl.Int64).alias(field)
                        )
            elif key == 'datetime':
                for field in fields:
                    if field in df_payterm.columns:
                        df_payterm = df_payterm.with_columns(
                            pl.col(field).cast(pl.Datetime).alias(field)
                        )

        # temporary cash rebate furniture subsidy       
            # 'cash_rebate_furniture_subsidy_percent': {'map_field': 'cash_rebate_percent'},
        
        mappings = {
            'cash_rebate_percent': {
                'map_field': 'cash_rebate_percent',
                'map_limited_field': 'limited_time_rebate_per', 
                'map_limited_by_field': 'limited_rebate_per_period_end',                                             
            },
            'other_im_discount_percent': {
                'map_field': 'oth_discount', 
                'map_limited_field': 'limited_time_discount', 
                'map_limited_by_field': 'limited_disc_period_end'
            },            
            'stamp_duty_percent': {
                'map_field': 'stamp_duty_offer_percent', 
                'map_price_deduct_field': 'stamp_duty_subsidy'
            },    
            'cash_rebate_early_settlement_percent': {
                'map_field': 'early_settlement_percent', 
                'map_price_based_field': 'settlement_base'
            },
            'settlement_period_start' : {
                'map_field': 'settlement_period_start',  
                'map_limited_field': 'settlement_period_start', 
                'fill_type': 'once', 'period_validate': False
            },
            'settlement_period_end' : {
                'map_field': 'settlement_period_end',  
                'map_limited_field': 'settlement_period_end', 
                'fill_type': 'once', 'period_validate': False
            },
            'occupation_start_date' : {
                'map_field': 'occupation_start_days',  
                'map_limited_field': 'occupation_start_days', 
                'fill_type': 'once', 'period_validate': False
            },                    
        }
        
        # dummy mortgage_rebate_plan will be removed later after ryan add percent in value_based
        plan_mappings = {
            'cash_rebate_early_settlement_percent': {'map_field': 'early_settlement_percent', 'map_price_based_field': 'settlement_base'},
            'cash_rebate_early_settlement_plan_percent': {'map_field': 'early_settlement_percent', 'map_price_based_field': 'settlement_base'},            
            
            'mortgage_rebate_plan':
                {'map_field': 'mortgage_rebate_percent', 'map_price_based_field': 'mortgage_base',
                 'map_price_deduct_field': 'mortgage_rebate'},            
            'mortgage_rebate_plan_percent':
                {'map_field': 'mortgage_rebate_percent', 'map_price_based_field': 'mortgage_base',
                 'map_price_deduct_field': 'mortgage_rebate'},            
                
            'other_im_discount_plan_percent': {'map_field': 'oth_discount',
                 'map_limited_field': 'limited_time_discount', 
                 'map_limited_by_field': 'limited_disc_period_end'},
            'other_im_discount_un_plan_percent': {'map_field': 'oth_discount',
                 'map_limited_field': 'limited_time_discount', 
                 'map_limited_by_field': 'limited_disc_period_end'},
            'other_im_discount_plan_cash': 
                {'map_field': 'oth_disc_offer', 
                 'map_limited_field': 'oth_disc_offer', 
                 'map_limited_by_field': 'oth_disc_offer_period_end'},                 
            
            'other_im_discount_furniture_subsidy_plan_percent': {'map_field': 'furniture_subsidy_disc_per'},            
            'other_im_discount_furniture_subsidy_plan_cash': {'map_field': 'furniture_subsidy_disc'},            
            'oth_disc_offer_furniture_subsidy_plan_cash': {'map_field': 'furniture_subsidy_disc'},            
            'oth_disc_offer_bef_discount_plan': 
                {'map_field': 'oth_disc_offer_bef_discount', 'data_type': 'str_bool'},                            
            'oth_disc_offer_plan_cash': 
                {'map_field': 'oth_disc_offer', 
                 'map_limited_field': 'oth_disc_offer', 
                 'map_limited_by_field': 'oth_disc_offer_period_end'},     
                            
            'other_im_discount_club_plan_percent': {'map_field': 'club_offer_percent'},
                        
            'cash_rebate_plan_percent': {
                    'map_field': 'cash_rebate_percent',
                    'map_limited_field': 'limited_time_rebate_per', 
                    'map_limited_by_field': 'limited_rebate_per_period_end',                                             
                },
            'cash_rebate_plan_cash': {
                    'map_field': 'cash_rebate', 
                    'map_limited_field': 'limited_time_rebate', 
                    'map_limited_by_field': 'limited_time_rebate_period_end'},            
                
            'cash_rebate_furniture_subsidy_plan_cash':                
                {'map_field': 'furniture_subsidy_disc', 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                 

            'cash_rebate_furniture_subsidy_plan_percent': 
                {'map_field': 'cash_rebate_furniture_subsidy_percent', 
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},                
                
            'stamp_duty_plan_percent': {'map_field': 'stamp_duty_offer_percent', 'map_price_deduct_field': 'stamp_duty_subsidy'},
            'stamp_duty_avd2_plan_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'map_plan': True, 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy',                                 
                 'map_other_field_to_value': 'AVD2', 'map_other_field_to': 'ssd_base2'},                                        
            
            'fst_mr_loan_plan': {'map_field': 'first_mortgage', 'data_type': 'str_bool'},
            'snd_mr_loan_plan': {'map_field': 'second_mortgage', 'data_type': 'str_bool'},
            'other_im_discount_early_occupation_plan': {'map_field': 'early_occupation', 'data_type': 'str_bool'},
            'settlement_period_start_plan' : {'map_field': 'settlement_period_start',  'map_limited_field': 'settlement_period_start', 'fill_type': 'once', 'period_validate': False},
            'settlement_period_end_plan' : {'map_field': 'settlement_period_end',  'map_limited_field': 'settlement_period_end', 'fill_type': 'once', 'period_validate': False},
            'occupation_start_date_plan' : {'map_field': 'occupation_start_days',  'map_limited_field': 'occupation_start_days', 'fill_type': 'once', 'period_validate': False},            
            'mortgage_ref_date_plan' : {'map_field': 'mortgage_ref_date',  'map_limited_field': 'mortgage_ref_date', 'data_type': 'list', 'list_index': 0, 'period_validate': False},            
            'mortgage_no_of_days_plan' : {'map_field': 'mortgage_no_of_days',  'map_limited_field': 'mortgage_no_of_days', 'period_validate': False},
        }
        
        if df_info is not None:
            df_info = df_info.with_columns(pl.col('srpe_dev_doc_remark_info_ops_id').fill_null(0).alias('srpe_dev_doc_remark_info_ops_id'))
        
            df_payterm = self.aggreate_info_into_payment_term(df_info, df_payterm, mappings)           
            df_payterm = self.aggreate_info_with_plan_into_payment_term(df_info, df_payterm, plan_mappings)
        # apply info_value from df_info to df_payterm if there is specific condition on payment plan and info exists
        # comment the following to rely on 1st/2nd mortgage loan keyword under payment plan
        # 
        # either column first/ second mortgage without value, check other section with payment plan
        # if sales_manager in SALES_MANAGERS_TO_DETECT_MORT_LOAN:
        # if (len(df_payterm.filter( ~pl.col('first_mortgage').is_null())) == 0) or (len(df_payterm.filter( ~pl.col('second_mortgage').is_null()))):
        if df_info_mr_loan is not None:
            df_info_mr_loan = df_info_mr_loan.with_columns(pl.col('srpe_dev_doc_remark_info_ops_id').fill_null(0).alias('srpe_dev_doc_remark_info_ops_id'))
            df_payterm = self.aggreate_info_with_plan_into_payment_term(df_info_mr_loan, df_payterm, plan_mappings)
                            
        # clone the dataframe if basic plan complete
        df_payterm_all = df_payterm.clone()

        # remove furniture subsidy for rebate
            # 'cash_rebate_unit_furniture_percent': 
            #     {'map_field': 'cash_rebate_percent', 'data_type': 'num', 'map_plan': False,
            #      'map_limited_field': 'limited_time_rebate_per', 
            #      'map_limited_by_field': 'limited_rebate_per_period_end'},
            # 'cash_rebate_unit_furniture_subsidy_percent': 
            #     {'map_field': 'cash_rebate_percent', 'data_type': 'num', 'map_plan': False,
            #      'map_limited_field': 'limited_time_rebate_per', 
            #      'map_limited_by_field': 'limited_rebate_per_period_end'},
            # 'other_im_discount_un_furniture_percent': 
            #     {'map_field': 'furniture_subsidy_disc_per', 'data_type': 'num', 'map_plan': False},
            
        # payment_discount_* should use map_plan=True as the bullet always under payment plan paragraph with further specification                        
        # e.g. After the Rain
        operation_mappings = {
            'other_im_discount_percent': 
                {'map_field': 'oth_discount', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_discount', 
                 'map_limited_by_field': 'limited_disc_period_end'},
            'other_im_discount_plan_percent': 
                {'map_field': 'oth_discount', 'data_type': 'num', 'map_plan': True,
                 'map_limited_field': 'limited_time_discount', 
                 'map_limited_by_field': 'limited_disc_period_end'},
                
            'other_im_discount_un_percent': 
                {'map_field': 'oth_discount', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_discount', 
                 'map_limited_by_field': 'limited_disc_period_end'},
            'other_im_discount_un_plan_percent': 
                {'map_field': 'oth_discount', 'data_type': 'num', 'map_plan': True,
                 'map_limited_field': 'limited_time_discount', 
                 'map_limited_by_field': 'limited_disc_period_end'},
                
            'cash_rebate_percent': 
                {'map_field': 'cash_rebate_percent', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},                
            'cash_rebate_plan_percent': 
                {'map_field': 'cash_rebate_percent', 'data_type': 'num', 'map_plan': True,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},                
                
            'cash_rebate_unit_percent': 
                {'map_field': 'cash_rebate_percent', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},
            'cash_rebate_unit_plan_percent': 
                {'map_field': 'cash_rebate_percent', 'data_type': 'num', 'map_plan': True,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},
                
            'cash_rebate_cash': 
                {'map_field': 'cash_rebate', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_rebate', 
                 'map_limited_by_field': 'limited_time_rebate_period_end'},                
            'cash_rebate_plan_cash': 
                {'map_field': 'cash_rebate', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_rebate', 
                 'map_limited_by_field': 'limited_time_rebate_period_end'},                
                
            'cash_rebate_unit_cash': 
                {'map_field': 'cash_rebate', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_rebate', 
                 'map_limited_by_field': 'limited_time_rebate_period_end'},
            'cash_rebate_unit_plan_cash': 
                {'map_field': 'cash_rebate', 'data_type': 'num', 'map_plan': True,
                 'map_limited_field': 'limited_time_rebate', 
                 'map_limited_by_field': 'limited_time_rebate_period_end'},
                
            'cash_rebate_unit_early_settlement_percent': 
                {'map_field': 'early_settlement_percent', 'map_price_based_field': 'settlement_base', 'data_type': 'num', 'map_plan': False},

            'cash_rebate_furniture_subsidy_cash':                
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                 
            'cash_rebate_furniture_subsidy_plan_cash':                
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                 
            'cash_rebate_unit_furniture_subsidy_cash':                
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                  
            'cash_rebate_unit_furniture_subsidy_plan_cash':                
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                  

            'cash_rebate_furniture_subsidy_percent': 
                {'map_field': 'cash_rebate_furniture_subsidy_percent', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},                
            'cash_rebate_furniture_subsidy_plan_percent': 
                {'map_field': 'cash_rebate_furniture_subsidy_percent', 'data_type': 'num', 'map_plan': True,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},                
                
            'cash_rebate_furniture_subsidy_unit_percent': 
                {'map_field': 'cash_rebate_furniture_subsidy_percent', 'data_type': 'num', 'map_plan': False,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},
            'cash_rebate_furniture_subsidy_unit_plan_percent': 
                {'map_field': 'cash_rebate_furniture_subsidy_percent', 'data_type': 'num', 'map_plan': True,
                 'map_limited_field': 'limited_time_rebate_per', 
                 'map_limited_by_field': 'limited_rebate_per_period_end'},
                
            'oth_disc_offer_cash': 
                {'map_field': 'oth_disc_offer', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'oth_disc_offer', 
                 'map_limited_by_field': 'oth_disc_offer_period_end'},                                 
            'oth_disc_offer_unit_cash': 
                {'map_field': 'oth_disc_offer', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'oth_disc_offer', 
                 'map_limited_by_field': 'oth_disc_offer_period_end'},                                                 
            'oth_disc_offer_unit_plan_cash': 
                {'map_field': 'oth_disc_offer', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'oth_disc_offer', 
                 'map_limited_by_field': 'oth_disc_offer_period_end'},                                                 
                
            'other_im_discount_un_furniture_subsidy_percent': 
                {'map_field': 'furniture_subsidy_disc_per', 'data_type': 'num', 'map_plan': False},                                
            'other_im_discount_un_furniture_subsidy_plan_percent': 
                {'map_field': 'furniture_subsidy_disc_per', 'data_type': 'num', 'map_plan': True},                                
                                
            'oth_disc_offer_furniture_subsidy_cash':                
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                 
            'oth_disc_offer_unit_furniture_subsidy_cash':                
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                  
            'oth_disc_offer_unit_furniture_subsidy_plan_cash':                
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                  

            'other_im_discount_furniture_subsidy_cash': 
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                                  
            'other_im_discount_un_furniture_subsidy_cash': 
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                  
            'other_im_discount_un_furniture_subsidy_plan_cash': 
                {'map_field': 'furniture_subsidy_disc', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'furniture_subsidy_disc', 'period_validate': False},                                  
                
            'other_im_discount_cash': 
                {'map_field': 'oth_disc_offer', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'oth_disc_offer', 
                 'map_limited_by_field': 'oth_disc_offer_period_end'},                 
            'other_im_discount_plan_cash': 
                {'map_field': 'oth_disc_offer', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'oth_disc_offer', 
                 'map_limited_by_field': 'oth_disc_offer_period_end'},                 
            'stamp_duty_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'stamp_duty_offer_percent', 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy'},                
            'stamp_duty_unit_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_field': 'stamp_duty_offer_percent', 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy'},                                
            'stamp_duty_unit_plan_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'stamp_duty_offer_percent', 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy'},                                
                
            'stamp_duty_avd2_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy',                                 
                 'map_other_field_to_value': 'AVD2', 'map_other_field_to': 'ssd_base2'},                                        
            'stamp_duty_avd2_plan_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy',                                 
                 'map_other_field_to_value': 'AVD2', 'map_other_field_to': 'ssd_base2'},                                                        

            'stamp_duty_unit_avd2_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'data_type': 'num', 'map_plan': False, 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy',                                 
                 'map_other_field_to_value': 'AVD2', 'map_other_field_to': 'ssd_base2'},                                        
            'stamp_duty_unit_avd2_plan_percent': 
                {'map_field': 'stamp_duty_offer_percent', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_by_field': 'stamp_duty_period_end', 'map_price_deduct_field': 'stamp_duty_subsidy',                                 
                 'map_other_field_to_value': 'AVD2', 'map_other_field_to': 'ssd_base2'},                                        
                
            'cash_rebate_early_settlement_plan_percent': 
                {'map_field': 'early_settlement_percent', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'early_settlement_percent', 'map_price_based_field': 'settlement_base', 'period_validate': False},
            'cash_rebate_unit_early_settlement_plan_percent': 
                {'map_field': 'early_settlement_percent', 'data_type': 'num', 'map_plan': True, 
                 'map_limited_field': 'early_settlement_percent', 'map_price_based_field': 'settlement_base', 'period_validate': False},
            'oth_disc_offer_bef_discount_unit': 
                {'map_field': 'oth_disc_offer_bef_discount', 'data_type': 'str_bool', 'map_plan': False, 'period_validate': False},                

            'oth_disc_offer_bef_discount_unit_plan': 
                {'map_field': 'oth_disc_offer_bef_discount', 'data_type': 'str_bool', 'map_plan': True, 'period_validate': False},
                                
            # map_plan = True should for payment discount as it may depend payment_term
            'payment_discount': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': False},
            'payment_discount_early_occupation': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            'payment_discount_plan': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            'payment_discount_early_occupation_plan': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            
            # payment_discount_unit.* should be map_plan: True as it contains plan in info_value_text here
            'payment_discount_unit': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': False},
            'payment_discount_unit_early_occupation': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},            
            'payment_discount_unit_plan': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            'payment_discount_unit_early_occupation_plan': {'map_field': 'discount', 'map_limited_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},

            'payment_discount_percent': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': False},
            'payment_discount_early_occupation_percent': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            'payment_discount_plan_percent': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            'payment_discount_early_occupation_plan_percent': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            
            'payment_discount_unit': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': False},
            'payment_discount_unit_early_occupation': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},            
            'payment_discount_unit_plan': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},
            'payment_discount_unit_early_occupation_plan': {'map_field': 'discount', 'data_type': 'num', 'map_plan': True, 'period_validate': True},

            'mortgage_rebate_unit_percent': {'map_field': 'mortgage_rebate_percent', 'map_price_deduct_field': 'mortgage_rebate',
                                        'map_price_based_field': 'mortgage_base',
                                        'data_type': 'num', 'map_plan': False, 'period_validate': False},                                
            'mortgage_rebate_unit_plan_percent': {'map_field': 'mortgage_rebate_percent','map_price_deduct_field': 'mortgage_rebate',
                                        'map_price_based_field': 'mortgage_base',                                                  
                                        'data_type': 'num', 'map_plan': True, 'period_validate': False},
            'settlement_period_start_unit' : {'map_field': 'settlement_period_start',  'map_limited_field': 'settlement_period_start', 'map_plan': False, 'fill_type': 'once', 'period_validate': False},
            'settlement_period_end_unit' : {'map_field': 'settlement_period_end',  'map_limited_field': 'settlement_period_end', 'map_plan': False, 'fill_type': 'once', 'period_validate': False},
            'settlement_period_start_unit_plan' : {'map_field': 'settlement_period_start',  'map_limited_field': 'settlement_period_start', 'map_plan': True, 'fill_type': 'once', 'period_validate': False},
            'settlement_period_end_unit_plan' : {'map_field': 'settlement_period_end',  'map_limited_field': 'settlement_period_end', 'map_plan': True, 'fill_type': 'once', 'period_validate': False},
        }

        # fill null to 0 for further filtering
        if df_info is not None:
            df_info = df_info.with_columns(pl.col('srpe_dev_doc_remark_info_ops_id').fill_null(0).alias('srpe_dev_doc_remark_info_ops_id'))
        if df_info_id_group is not None:
            df_info_id_group, df_payment_plan_info, df_payterm_all = self.fill_in_unit_plan_info_data( srpe_dev_doc_id, operation_mappings, df_info_id_group, df_info, df_payterm, df_payterm_all)

        for key, fields in col_data_types.items():
            if key in ['float', 'int']:
                for field_name in fields:
                    if field_name not in ('occupation_start_days') and (field_name in df_payterm_all.columns):
                        df_payterm_all = df_payterm_all.with_columns(
                            pl.when(~pl.col(field_name).is_null())
                            .then( pl.col(field_name).replace(0, None) )
                            .alias(field_name)
                        )

        df_payterm_all = df_payterm_all.drop(['dev_id', 'dev_phase_name_en', 'sales_manager', 'pid', 'price_list_no', 'issue_date'])
        
        df_payterm_all = df_payterm_all.with_columns(
            (
                pl.when(~pl.col('occupation_start_days').is_null())
                    .then(pl.lit('Y'))
                    .otherwise(pl.col('early_occupation'))
                    .alias('early_occupation')
            )
        )
        
        fields_set_null_if_zero = ['early_settlement_percent']
        for field in fields_set_null_if_zero:
            try:
                df_payterm_all = df_payterm_all.with_columns(
                    pl.when(~pl.col(field).is_null())
                        .then( pl.col(field).replace(0, None) )
                        .alias(field)
                )
            except Exception as err:
                self.logger.error(f'{func_name}: Error: {err}')
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')

        if df_info_unit is not None:
            df_info_unit = df_info_unit.with_columns( pl.concat_str([pl.lit(pid), pl.col("block").fill_null(''), pl.col("flat").fill_null(''), pl.col("floor").fill_null('')], separator="_").alias("unit_full_key") )
        
            # change df_info_unit [block,flat,floor,remark_ids,info_ids] to [block,flat,floor,unit_gp_id]
            df_info_unit = df_info_unit.join(df_info_id_group, left_on='info_ids', right_on='info_ids' ).drop(['remark_ids','info_ids', 'remark_ids_right'])

        payment_plans = df_payterm_all.to_dicts() if df_payterm_all is not None else []
        payment_plan_groups = df_info_id_group.to_dicts() if df_info_id_group is not None else []
        payment_plan_group_units = df_info_unit.to_dicts() if df_info_unit is not None else []
        payment_plan_group_infos = df_payment_plan_info.to_dicts() if df_payment_plan_info is not None else []
        
        return payment_plans, payment_plan_groups, payment_plan_group_units, payment_plan_group_infos
        