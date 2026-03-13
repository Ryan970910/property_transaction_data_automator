import re
import json
from providers import RtDbConnector
import logging
import utils.logging_setup as logging_setup
import sys
import ast
import traceback
import itertools
from providers.srpe_orm import *
from providers.constants import *
from utils.others import *
from utils.data_input_validation import *
from dateutil import parser
from utils.date_formatter import *
from collections import defaultdict
from datetime import timedelta
import math

### Payment Discount
RM_PD_01 = {"regex":r'Payment (?:Plan|Method)\s?\((?P<payment_discount>[0-9\.]{1,}%)\ discount (?:on|from) (?:the|) (?:price|p|pric|pri)\s?(?:\)|\()', "regex_code":'RM_PD_01'}
RM_PD_02 = {"regex":r'(?:-|:) (?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from) (?:the|) price', "regex_code":'RM_PD_02'}
RM_PD_03 = {"regex": r'Payment Plan (?:[a-zA-Z]+\d+|\d+[a-zA-Z]+|[a-zA-Z]+|\d+(?!%)) \(.*?\) (?P<payment_discount>[0-9\.]{1,}%)', "regex_code": 'RM_PD_03'}
RM_PD_04 = {"regex": r'(?P<payment_discount>[0-9\.]{1,})% discount from the price for (?P<unit_type>.*?)unit', "regex_code": 'RM_PD_04'}
RM_PD_05 = {"regex": r'Payment (?:Plan|Method)\s?\(.*?[0-9\.]{1,}%\)\s?\((?P<payment_discount>[0-9\.]{1,}%)\ discount (?:on|from) (?:the|) price', "regex_code":'RM_PD_05'}


class PlRemarkParser():
    def __init__(self, rt_db_connector:RtDbConnector, regexs, remark_value_to_parse):
        logging_setup.setup_logging()
        self.logger = logging.getLogger(__name__)
        self.rt_db_connector = rt_db_connector
        self.regexs = regexs
        self.remark_value_to_parse = remark_value_to_parse
        
            
    def run_parser(self):
        func_name = sys._getframe().f_code.co_name
        try:
            self.rm_parser(self.regexs, self.remark_value_to_parse)

        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()
    
            self.logger.error(f'{func_name}: Error: {err_msg}')
            self.logger.error(f'{func_name}: Traceback: {err_traceback}')
            
            

    def rm_parser(self, regexs, remark_value_to_parse):      
        result_list = []
        for value_index, value_pair in enumerate(remark_value_to_parse):
            parsed_result_temp = {"info_id":None,
                            "info_text":None,
                            "info_value":None,
                            "info_value_text":None,
                            "info_sup_text":None,
                            "value_based":None,
                            "price_based":None,
                            "price_deduct_factor":None,
                            "regex_code":None,
                            "srpe_dev_doc_remark_id":None,
                            "cond_id":None,
                            "payment_term":None,
                            "operation_pair_id":None,
                            "srpe_dev_doc_remark_info_ops_id":None,
                            "parent_srpe_dev_doc_remark_id":None}
            
            condition_field_temp = {'payment_plan':None,
                            'symbol':None,
                            'unit':None,
                            'floor':None,
                            'tower':None,
                            'unit_type':None,
                            'area':None}
            
            unit_type_pair = {
                'studio':[0],
                'one-bedroom':[1],
                '1 bedroom':[1],
                'two-bedroom':[2],
                '2 bedrooms':[2],
                'three-bedroom':[3],
                '3 bedrooms':[3],
                '3-bedroom':[3],
                'studio and one-bedroom':[0,1],
                'studio & 1 bedroom':[0,1],
                'studio and 1 bedroom':[0,1],
                'one-bedroom with store room, two-bedroom and two-bedroom with store room':[[1, -1], [2], [2, -1]],
                'one-bedroom with store room and two-bedroom': [[1, -1], [2]],
                'one-bedroom with store room': [[1, -1]],
                '2 bedroom and 2 bedroom with store': [[2], [2, -1]],
                '3 bedroom and 3 bedroom with store': [[3], [3, -1]]
            }
            input_value = value_pair['para_join_text'].replace('\n',' ') if value_pair['para_join_text'] else value_pair['para_text']
            input_value = input_value.replace('（','(').replace('）',')').replace('“', '"').replace('”','"')
            input_value = input_value.replace('\\n', ' ') if value_pair['data_type_regex_code'] == 'FLAT_TYPE_01_CASH' else input_value
            parent_remark_id = value_pair['parent_srpe_dev_doc_remark_id']
            dev_id = value_pair['dev_id']
            sales_manager = value_pair['sales_manager'] if value_pair['sales_manager'] else ''
            doc_id = value_pair['srpe_dev_doc_id']
            revision_date = value_pair['revision_date']
            regex_codes_cash = ['RM_TP_CP01','RM_TP_CP02', 'RM_TP_CP03']
            regex_codes_stage = ['RM_TP_SP01']
            regex_codes_sc = ['RM_SC_AND_01','RM_SC_OR_01','RM_SC_01','RM_SC_OR_02', 'RM_SC_OR_03', 'RM_SC_02', 'RM_SC_OR_04', 
                              'RM_SC_03','RM_SC_AND_02', 'RM_SC_04', 'RM_SC_08', 'RM_SC_11', 'RM_SC_13', 
                              'RM_SC_15', 'RM_SC_16', 'RM_SC_17', 'RM_SC_18', 'RM_SC_19', 'RM_SC_OR_06', 'RM_SC_20', 'RM_SC_21',
                              'RM_SC_22', 'RM_SC_23', 'RM_SC_24', 'RM_SC_25', 'RM_SC_26', 'RM_SC_27', 'RM_SC_29',
                              'RM_SC_31', 'RM_SC_32', 'RM_SC_33', 'RM_SC_OR_07', 'RM_SC_34',
                              'RM_SC_OR_08','RM_SC_AND_04', 'RM_SC_AND_05', 'RM_SC_38', 'RM_SC_39', 'RM_SC_41', 'RM_SC_42',
                              'RM_SC_OR_09', 'RM_SC_AND_06', 'RM_SC_43', 'RM_SC_44', 'RM_SC_45', 'RM_SC_46', 'RM_SC_OR_10',
                              'RM_SC_47', 'RM_SC_AND_07', 'RM_SC_48', 'RM_SC_49', 'RM_SC_50', 'RM_SC_51', 'RM_SC_52', 'RM_SC_53',
                              'RM_SC_54']
            regex_codes_sc_na = ['RM_SC_NA_01', 'RM_SC_NA_02', 'RM_SC_NA_03', 'RM_SC_NA_04']
            regex_codes_to_skip = ['RM_PD_04', 'RM_PP_01', 'RM_PP_02', 'RM_CR_12', 'RM_CR_15', 'RM_ID_11', 'RM_ID_12', 'RM_ID_13', 
                                   'RM_ID_14', 'RM_ID_15', 'RM_ID_16', 'RM_ID_17', 'RM_ID_19', 'RM_ID_20', 'RM_CR_13', 
                                   'RM_CR_16', 'RM_CR_17', 'RM_CR_18', 'RM_CR_20', 'RM_CR_21', 'RM_CR_22', 'RM_CR_23', 'RM_CR_24','RM_CR_25', 
                                   'RM_CR_27', 'RM_CR_28', 'RM_OD_01', 'RM_OD_02', 'RM_OD_03', 'RM_OD_04', 'RM_PD_16', 'RM_CR_30', 'RM_CR_31',
                                   'RM_ID_24', 'RM_ID_25', 'RM_OD_05', 'RM_ID_27', 'RM_ID_28', 'RM_CR_33', 'RM_OD_09', 'RM_CR_35', 
                                   'RM_OD_06', 'RM_CR_36', 'RM_OD_07', 'RM_CR_37', 'RM_ID_30', 'RM_ID_31', 'RM_OD_08', 'RM_ID_33',
                                   'RM_CR_39', 'RM_CR_40', 'RM_ID_34', 'RM_ID_36', 'RM_CR_43', 'RM_ID_37', 'RM_CR_46', 'RM_CR_47', 'RM_CR_48',
                                   'RM_CR_49', 'RM_CR_50', 'RM_CR_51', 'RM_ID_38', 'RM_ID_39', 'RM_ID_40', 'RM_ID_41', 'RM_CR_52', 'RM_CR_53',
                                   'RM_CR_54', 'RM_CR_55', 'RM_CR_56', 'RM_OD_10', 'RM_CR_57', 'RM_CR_58', 'RM_PD_18', 'RM_ID_42', 'RM_CR_59',
                                   'RM_PD_19', 'RM_CR_60', 'RM_CR_61', 'RM_CR_62', 'RM_PP_03', 'RM_ID_43', 'RM_ID_44', 'RM_ID_45', 'RM_ID_46',
                                   'RM_ID_47', 'RM_ID_50', 'RM_ID_53', 'RM_ML_01', 'RM_ML_02', 'RM_ID_55', 'RM_CR_65', 'RM_PD_21', 'RM_ID_57',
                                   'RM_ID_58'
                                   ]
            regex_codes_mort_rebate = ['RM_CR_52', 'RM_CR_53', 'RM_CR_54', 'RM_CR_65']
            regex_codes_early_occup = ['RM_ID_38', 'RM_ID_39', 'RM_ID_40', 'RM_ID_41', 'RM_ID_42', 'RM_ID_50', 'RM_ID_53', 'RM_ID_58']
            regex_codes_negative_pd = ['RM_PD_06','RM_PD_07','RM_PD_08','RM_PD_09', 'RM_PD_10', 'RM_PD_11', 'RM_PD_17']
            regex_codes_sc_pp = ['RM_SC_OR_04','RM_SC_02','RM_SC_OR_01','RM_SC_OR_02','RM_SC_OR_03',
                                 'RM_SC_11','RM_SC_OR_06', 'RM_SC_20', 'RM_SC_21', 'RM_SC_23', 'RM_SC_24', 
                                 'RM_SC_26', 'RM_SC_27', "RM_SC_29", "RM_SC_31", 'RM_SC_33', 'RM_SC_OR_07', 
                                 'RM_SC_OR_08','RM_SC_38', 'RM_SC_41', 'RM_SC_42', 'RM_SC_OR_09', 'RM_SC_AND_06',
                                 'RM_SC_43', 'RM_SC_44', 'RM_SC_45', 'RM_SC_46', 'RM_SC_OR_10', 'RM_SC_47',
                                 'RM_SC_AND_07', 'RM_SC_48', 'RM_SC_49', 'RM_SC_50', 'RM_SC_51','RM_SC_52',
                                 'RM_SC_53', 'RM_SC_54']
            regex_codes_sc_pp_sym = ['RM_SC_AND_01']
            regex_codes_sc_sym_pp = ['RM_SC_AND_05']
            regex_codes_sc_pp_unit = ['RM_SC_17', 'RM_SC_32']
            regex_codes_sc_sym = ['RM_SC_01', 'RM_SC_22'] 
            regex_codes_sc_floor = ['RM_SC_AND_02']
            regex_codes_sc_unit = ['RM_SC_25', 'RM_SC_34', 'RM_SC_39']
            regex_codes_sc_unit_floor = ['RM_SC_03']
            regex_codes_sc_unit_floor_tower = ['RM_SC_04', 'RM_SC_08', 'RM_SC_19']
            regex_codes_sc_na_unit_floor_tower = ['RM_SC_NA_01', 'RM_SC_NA_02']
            regex_codes_sc_na_unit_floor = ['RM_SC_NA_04']
            regex_codes_sc_na_plan = ['RM_SC_NA_03']
            regex_codes_sc_tower_floor_unit = ['RM_SC_16']
            regex_codes_sc_unit_tower = ['RM_SC_15']
            regex_codes_sc_unit_type = ['RM_SC_18']
            regex_codes_sc_area_plan = ['RM_SC_AND_04']
            regex_club_pattern = r'(club|會員折扣|all star developer fans|member.{0,5}benefit)'
            printable_char = r"[!@#$%^&*]" 
            table_pattern = r'within \d+ days.*?\d+% of the purchase price'
            last_pay_percent_threshold = 60.0
            is_table = re.findall(table_pattern, input_value.lower(), re.IGNORECASE)
            sd_regex = [d for d in regexs if d.get('info_id') in ["stamp_duty", 
                                                                   "specific_condition", 
                                                                   "stamp_duty_unit", 
                                                                   "specific_condition_na"]]
            non_sd_regex = [d for d in regexs if d.get('info_id') != "stamp_duty" and d.get('info_id') != 'stamp_duty_unit']
            non_sd_regex_dict = {} 
            for key, gp in itertools.groupby(non_sd_regex, key=lambda x:x['info_id']):
                non_sd_regex_dict[key] = list(gp)
            
            if ("stamp duty" not in input_value.lower() or "stamp duty ordinance" in input_value.lower() or
                "stamp duty adjudication fee" in input_value.lower() or "after the subsidy of stamp duty benefit" in input_value.lower() or
                "payment method" in input_value.lower() or 'early completion' in input_value.lower() or 
                'early occupancy' in input_value.lower() or 'occupation before completion' in input_value.lower() or 
                'easy mortgage loan' in input_value.lower() or ("payment plan" in input_value.lower() and (not re.search("only applicable.*?payment plan", input_value.lower()) and not re.search("chooses \(.*?\).*?payment plan", input_value.lower())))):
                for group, regs in non_sd_regex_dict.items():
                    for sub_regs in regs:
                        try:
                            parsed_result = FrozenDict(parsed_result_temp)
                            char_string = re.findall(r'(?:[A-Z],\s?[A-Z]|[A-Z]\d,\s?[A-Z]\d)', input_value, re.IGNORECASE)
                            char_string_2 = re.findall(r'(?:\(((?:[A-Z][0-9]|[A-Z]))\).*? or .*?\(((?:[A-Z][0-9]|[A-Z]))\).* or .*?\(((?:[A-Z][0-9]|[A-Z]))\)|\(((?:[A-Z][0-9]|[A-Z]))\).*? or .*?\(((?:[A-Z][0-9]|[A-Z]))\))', input_value)
                            match = []
                            #below if-elif block used to parse the table
                            if (sub_regs['dev_id'] is not None and str(dev_id) not in sub_regs['dev_id']) or\
                                (sub_regs['sales_manager'] is not None and sales_manager not in sub_regs['sales_manager']):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_AND_04' and ('unit' in input_value.lower() or 'saleable area' not in input_value.lower() or value_pair['regex_code'].startswith('PARA_BPP')):
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_CR_04' and (len(is_table)!=0 or any(keyword.lower() in input_value.lower() for keyword in ['furniture allowance cash rebate', 'furniture support cash rebate', 'residential property', 'rental return subsidy benefit', 'mortgage cash rebate', 'special set-off rebate', 'early settlement', 'early completion','mortgage loan cash rebate', 'mortgage subsidy rebate', 'atr fans cash rebate', 'date of settlement', 'subject to satisfaction of the following conditions', 'the following conditions have been satisfied','shall pay to the vendor not less than'])):
                                if 'residential property' in input_value.lower() and value_pair['data_type'] != 'list' and 'shall pay to the vendor not less than' not in input_value.lower() and dev_id in [5385,4025,7605,6527]:
                                    match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                                else:
                                    match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ML_01' and 'mortgage loan payment plan set out' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_PP_01' and not value_pair['regex_code'].startswith('PARA_BPP') :
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_PD_04' and not value_pair['regex_code'].startswith('PARA_BPP'):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_PD_01' and ('saleable area' in input_value.lower() or
                                                                          'marked with a' in input_value.lower()):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_PD_02' and 'purchaser of unit' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_01' and re.search(r'\b(or|and)\b', input_value):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_OR_09' and 'with saleable area' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_03' and 'tower' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_04' and 'designated residential property' not in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_ID_02' and 'not applicable to' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_03' and 'qualified person of wheelock group' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_06' and 'purchase two or more residential properties' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_09' and 'any of the units listed below' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_ID_11' and value_pair['data_type_regex_code'] is None:
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_12' and 'floor' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_ID_13' and 'tower' in input_value.lower():
                                match = []
                           
                            elif sub_regs['regex_code'] == 'RM_ID_14' and ('each specified residential' not in input_value.lower() or len(char_string) != 0 or
                                                                           'discount on the price' not in input_value.lower()):
                                match = []
                                                                
                            elif sub_regs['regex_code'] == 'RM_ID_15':
                                if 'tower' not in input_value.lower() and 'unit' not in input_value.lower():
                                    match = []
                                elif 'tower' in input_value.lower() and 'unit' in input_value.lower() and 'discount from the price' not in input_value.lower():
                                    match = []
                                else:
                                    match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                            
                            elif sub_regs['regex_code'] == 'RM_ID_16' and ('each specified residential' not in input_value.lower() or 'an extra' not in input_value.lower()):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_45' and re.search(r'\([a-z]\) an extra.*?\([a-z]\)', input_value.lower()):
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_ID_19' and 'cash rebate' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_20' and 'cash rebate' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_CR_03' and '"not utilized mortgage loan" cash rebate' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] in ['RM_CR_12','RM_CR_29'] and  'early settlement' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_CR_13' and 'tower' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_ID_32' and ('purchaser of unit' in input_value.lower() or
                                                                           'bedroom units' in input_value.lower()):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_CR_05' and 'only applicable to' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_CR_09' and 'only applicable to' in input_value.lower():
                                match = []
                                                           
                            elif sub_regs['regex_code'] == 'RM_CR_15' and ('furniture' not in input_value.lower() or 
                                                                           'rebate' not in input_value.lower()):
                                match = []
                                
                            elif sub_regs['regex_code'] in ['RM_CR_49', 'RM_CR_50', 'RM_CR_51', 'RM_CR_55', 'RM_CR_56'] and\
                            (('early settlement' not in input_value.lower() and 'early completion' not in input_value.lower() and 'completion benefit' not in input_value.lower() and 'date of settlement' not in input_value.lower()) 
                             or 'with saleable area' in input_value.lower() or re.search(r'unit ([A-Z]{1,2}) of (\d+)\/F of Tower ((?:\d+[A-Z]|\d+))', input_value, re.IGNORECASE) or 'occupation before completion' in input_value.lower()):
                                match = [] 
                            
                            elif sub_regs['regex_code'] in ['RM_CR_59', 'RM_CR_60', 'RM_CR_62'] and\
                            (('early settlement' not in input_value.lower() and 'early completion' not in input_value.lower())):
                                match = [] 
                                
                            elif sub_regs['regex_code'] in ['RM_ID_38', 'RM_ID_39', 'RM_ID_40', 'RM_ID_41'] and len(re.findall(r'((?:occupation before completion|early move-in offer|occupy-then-pay|purpose of early occupancy|early occupation benefit))', input_value.lower(), re.IGNORECASE)) == 0:
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_SC_14' and value_pair['data_type_regex_code'] != 'UNIT_FLOOR_FLAT_01':
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_17' and 'purchasers of unit' not in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_01' and ('area of' in input_value.lower() or 
                                                                           'for each specified residential property' in input_value.lower() or
                                                                           'applicable to' in input_value.lower() or
                                                                           'purchase specified residential property' in input_value.lower() or
                                                                           '"staff purchasing"' in input_value.lower() or
                                                                           '"flat", "except"' in input_value.lower()):
                                # 9066 for capture (3)(ii)(e) 特選客戶折扣 Premier Clients Discount
                                if dev_id in (7585, 7787, 9066, 7306, 7465, 8505, 9385, 9445):
                                    match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                                else:
                                    match = []
                            
                            elif sub_regs['regex_code'] == 'RM_ID_05' and ('applicable to' in input_value.lower() or 
                                                                           'of unit' in input_value.lower() or 
                                                                           'of tower' in input_value.lower() or
                                                                           'staff purchasing' in input_value.lower() or
                                                                           'an immediate family member' in input_value.lower() or
                                                                           'bedroom residential property' in input_value.lower() or
                                                                           'flat' in input_value.lower() or
                                                                           'qualified person of wheelock group' in input_value.lower()):
                                if 'applicable to' in input_value.lower() and 'terms of payment' in input_value.lower():
                                    match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                                else:
                                    match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_20' and 'marked with' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_CR_02' and ('marked with an' in input_value.lower() or 
                                                                           'at the price of ' in input_value.lower() or 
                                                                           'bedroom' in input_value.lower() or 
                                                                           'carpark' in input_value.lower() or 
                                                                           'flats' in input_value.lower()):
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_CR_19' and 'only applicable' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_CR_25' and ('for each residential unit' not in input_value.lower() or len(char_string) != 0 or '/f' in input_value.lower()):
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_CR_27' and ('cash rebate' not in input_value.lower() or 
                                                                           'of the transaction price' not in input_value.lower() or 
                                                                           'early settlement cash rebate' in input_value.lower() or
                                                                           'unit' not in input_value.lower()):
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_CR_28' and (len(char_string) == 0 or 'for each residential' not in input_value.lower()):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_CR_29' and ('of the transaction price after deducting' in input_value.lower() or 
                                                                           'balance of transaction price' in input_value.lower() or 
                                                                           'specified residential property' in input_value.lower()):
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_CR_30' and 'for each residential' not in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_SC_47' and re.search('".*?" or ".*?"', input_value, re.IGNORECASE):
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_SC_AND_02' and 'change the payment plan' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_OR_02' and 'marked with a' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_SC_22' and 'chooses terms of payment' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] == 'RM_PP_01' and "purchase price" in input_value.lower():
                                if value_pair['regex_code'].startswith('PARA_BPP'):
                                    match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                                else:
                                    match = []
                                                               
                            elif sub_regs['regex_code'] == 'RM_OD_05' and "deduction on the price" not in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_CR_64' and 'with a saleable area' in input_value.lower():
                                match = []
                            
                            elif sub_regs['regex_code'] == 'RM_OD_07' and 'cash rebate' in input_value.lower():
                                match = []
                                
                            elif sub_regs['regex_code'] in regex_codes_mort_rebate and 'mortgage loan cash rebate' not in input_value.lower() and\
                                                                                        'mortgage cash rebate' not in input_value.lower() and\
                                                                                        'mortgage subsidy rebate' not in input_value.lower() and\
                                                                                        '"not utilized mortgage loan" cash rebate' not in input_value.lower() and\
                                                                                        'early repayment of the specified mortgage loan' not in input_value.lower():
                                match = []
                                 
                            elif sub_regs['regex_code'] in regex_codes_cash or sub_regs['regex_code'] in regex_codes_stage:
                                pattern_percent = r'(\d+(?:\.\d+)?%)'
                                percent_matches = re.findall(pattern_percent, input_value)
                                if len(percent_matches) != 0:
                                    largest_percentage = max(percent_matches, key=lambda x: float(x.strip('%')))
                                    index = percent_matches.index(largest_percentage)
                                    indices = [index for index, element in enumerate(percent_matches) if element == largest_percentage]
                                    for index in indices:  
                                        input_value_edited = re.search(r'({} of.*?)[.;]'.format(largest_percentage), input_value.replace('(i.e.','').replace('earlier','earlier.'))
                                        if input_value_edited is not None:
                                            input_value_edited = input_value_edited.group(1).strip()                                        
                                            match = re.findall(sub_regs['regex'], input_value_edited, re.IGNORECASE)
                                    
                                        if len(match) != 0 and sub_regs['regex_code'] in regex_codes_cash and float(match[-1][0]) >= last_pay_percent_threshold:
                                            break
                                        
                                        elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_stage and float(match[-1]) >= last_pay_percent_threshold:
                                            break
                                        
                                        else:
                                            match = []
                            
                            # elif sub_regs['regex_code'] in regex_codes_sc and dev_id == 9406:
                            #     pattern = r'Only applicable.*?who.*?in paragraph \(.*?\)\(.*?\)'
                            #     skip_merge = re.findall(pattern, input_value, re.IGNORECASE)
                            #     if len(skip_merge) != 0:
                            #         input_value_edited = ' '.join(skip_merge)
                            #         if sub_regs['regex_code'] == 'RM_SC_02' and re.search(r'\b(or|and)\b', input_value_edited):
                            #             match = []
                            #         else:
                            #             match = re.findall(sub_regs['regex'], input_value_edited, re.IGNORECASE)
                                                                
                            else:
                                match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)                                    
                                if len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc_sym:
                                    match_char = re.findall(printable_char, match[-1])
                                    if len(match_char) == 0:
                                        match = []
                                elif len(match) != 0 and sub_regs['regex_code'] == 'RM_SC_OR_03':
                                    if match[-1] == 'a':
                                        match = []
                                
                                elif len(match) != 0 and sub_regs['regex_code'] == 'RM_SC_OR_01':
                                    if any('a' in elem for elem in match[-1]) or any(elem.isdigit() for elem in match[-1]):
                                        match = []
                                
                                elif len(match) != 0 and sub_regs['regex_code'] == 'RM_SC_20':
                                    target_string_pattern = r'\([A-Z][1-2]\) or \([A-Z][1-2]\) Payment Plan|\([A-Z][1-2]\).*?or\([A-Z][1-2]\)'
                                    target_string_match = re.search(target_string_pattern, input_value, re.IGNORECASE)
                                    if target_string_match:
                                        match = []
                                    if len(char_string_2) != 0:
                                        match = []
                                        
                                elif len(match) != 0 and sub_regs['regex_code'] in ['RM_CR_02','RM_CR_28']:
                                    if 'at a discounted price' in input_value.lower():
                                        match = []
                                
                                elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_early_occup:
                                    if len(re.findall(r'only applicable to.*?\(.*?occupy-then-pay.*?\)', input_value.lower())) != 0:
                                        match = []

                                # self.logger.info(f"Matched Result Info: bullet_id: {value_pair['bullet_id']}, matched_regex_code: {sub_regs['regex_code']}")
                                
                            if len(match) != 0 and all(str(x).lower() == str(match[0]).lower() for x in match) and sub_regs['regex_code'] not in set(regex_codes_cash + regex_codes_stage + regex_codes_to_skip + regex_codes_sc + regex_codes_sc_na):
                                try:
                                    replacements = {'%': '', ',':'','First':'1', 'Second':'2', 'first':'1', 'second':'2', '1st':'1', '2nd':'2'}
                                    for old, new in replacements.items():
                                        match[-1] = match[-1].replace(old, new)
                                    
                                except Exception as error:
                                    pass
                                
                                if sub_regs['regex_code'] in regex_codes_negative_pd:
                                    if sub_regs['regex_code'] != 'RM_PD_17':                                        
                                        parsed_result['info_value'] = float(match[-1])*(-1)
                                    else:
                                        condition_field = FrozenDict(condition_field_temp)
                                        condition_field['symbol'] = match[-1][1]
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        parsed_result['info_value'] = float(match[-1][0])*(-1)
                                        
                                elif sub_regs['regex_code'] == 'RM_ID_02' or sub_regs['regex_code'] == 'RM_ID_05':
                                    match[-1] = tuple(element for element in match[-1] if element != '')
                                    parsed_result['info_value'] = float(match[-1][0])
                                    if 'operation_pair_id' in value_pair:
                                        parsed_result['operation_pair_id'] = value_pair['operation_pair_id']

                                    if len(match[-1]) == 2:
                                        date = parser.parse(match[-1][-1], dayfirst=True)
                                        date = date.strftime('%d/%m/%Y')
                                        parsed_result['info_value_text'] = json.dumps([date])
                                
                                elif sub_regs['regex_code'] == 'RM_ID_09':
                                    match[-1] = tuple(element for element in match[-1] if element != '')
                                    parsed_result['info_value'] = float(match[-1][-1])
                                    if len(match[-1]) == 2:
                                        date = parser.parse(match[-1][0], dayfirst=True)
                                        date = date.strftime('%d/%m/%Y')
                                        parsed_result['info_value_text'] = json.dumps([date])
                                        
                                elif sub_regs['regex_code'] == 'RM_ID_01':
                                    match[-1] = tuple(element for element in match[-1] if element != '')
                                    parsed_result['info_value'] = float(match[-1][-1])
                                    if 'operation_pair_id' in value_pair:
                                        parsed_result['operation_pair_id'] = value_pair['operation_pair_id']
                         
                                    if len(match[-1]) == 2:
                                        date = parser.parse(match[-1][0], dayfirst=True)
                                        date = date.strftime('%d/%m/%Y')
                                        parsed_result['info_value_text'] = json.dumps([date])
                                       
                                        

                                    prop_pattern = r'([ ]{1}.*? Property)\s?Benefit'
                                    prop_name = re.findall(prop_pattern, input_value, re.IGNORECASE)
                                    if len(prop_name) != 0:
                                        parsed_result['info_value_text'] = prop_name[-1]
                                    
                                    # member recognition
                                    if (input_value is not None and re.search(regex_club_pattern, input_value, flags = re.IGNORECASE) is not None) and not sub_regs['info_id'].startswith('cash_rebate'):    
                                        parsed_result['info_sup_text'] = "club"
                                
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                    
                                    break
                                                                               
                                else:
                                    parsed_result['info_value'] = float(match[-1].replace(',',''))  
                                    if 'operation_pair_id' in value_pair:
                                        parsed_result['operation_pair_id'] = value_pair['operation_pair_id']
                                    
                                # member recognition                                    
                                if (input_value is not None and re.search(regex_club_pattern, input_value, flags = re.IGNORECASE) is not None) and sub_regs['regex_code'] not in ['RM_CR_11','RM_ID_10'] and not sub_regs['info_id'].startswith('cash_rebate'):
                                    parsed_result["info_sup_text"] = "club"
                                    
                                if sub_regs['regex_code'] == 'RM_ID_10':
                                    parsed_result['info_sup_text'] = 'management_fees'
                                
                                if any(keyword.lower() in input_value.lower() for keyword in ['chooses the furniture subsidy discount', 'does not choose the free furniture', 'chooses the furniture discount offer', 'chooses "furniture voucher benefit"']):
                                    parsed_result['info_sup_text'] = 'furniture_subsidy'
                                
                                if "shall first be deducted from the price, before all other discount benefits" in input_value.lower():
                                    parsed_result['info_sup_text'] = 'oth_disc_offer_bef_discount'
                                    
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['value_based'] = sub_regs['value_based']

                                if ("this payment plan is only applicable" in input_value.lower() or 'only applicable to unit' in input_value.lower()) and sub_regs['info_id'] == 'payment_discount':
                                    parsed_result['info_id'] = 'payment_discount_unit'
                                elif 'payment plan benefit' in input_value.lower() and sub_regs['regex_code'] == 'RM_ID_05' and dev_id == 9265:
                                    parsed_result['info_id'] = 'payment_discount'
                                elif 'who chooses to purchase unit' in input_value.lower() and sub_regs['regex_code'] == 'RM_ID_05' and dev_id == 9205:
                                    parsed_result['info_id'] = 'other_im_discount_un'
                                else:
                                    parsed_result['info_id'] = sub_regs['info_id']   
                                    
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                if sub_regs['regex_code'] in ['RM_ML_01', 'RM_ML_02', 'RM_ML_03', 'RM_ML_04', 'RM_ML_05']:
                                    parsed_result['parent_srpe_dev_doc_remark_id'] = parent_remark_id
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and not all(x == match[0] for x in match) and sub_regs['regex_code'] not in set(regex_codes_cash + regex_codes_stage + regex_codes_to_skip + regex_codes_sc + regex_codes_sc_na):
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    
                                    try:
                                        replacements = {'%': '', ',':'','First':'1', 'Second':'2', 'first':'1', 'second':'2', '1st':'1', '2nd':'2'}
                                        for old, new in replacements.items():
                                            result = result.replace(old, new)
                                        
                                    except Exception as error:
                                        pass
                                    
                                    if sub_regs['regex_code'] in regex_codes_negative_pd:
                                        if sub_regs['regex_code'] != 'RM_PD_17':                                        
                                            parsed_result['info_value'] = float(match[-1])*(-1)
                                        else:
                                            condition_field = FrozenDict(condition_field_temp)
                                            condition_field['symbol'] = match[-1][1]
                                            parsed_result['info_value_text'] = json.dumps([condition_field])
                                            parsed_result['info_value'] = float(match[-1][0])*(-1)
                                            
                                    elif sub_regs['regex_code'] == 'RM_ID_02' or sub_regs['regex_code'] == 'RM_ID_05':
                                        result = tuple(element for element in result if element != '')
                                        parsed_result['info_value'] = float(result[0])
                                        if 'operation_pair_id' in value_pair:
                                            parsed_result['operation_pair_id'] = value_pair['operation_pair_id']
                                        if len(result) == 2:
                                            date = parser.parse(result[-1], dayfirst=True)
                                            date = date.strftime('%d/%m/%Y')
                                            parsed_result['info_value_text'] = json.dumps([date])
                                            
                                    elif sub_regs['regex_code'] == 'RM_ID_09':
                                        result = tuple(element for element in result if element != '')
                                        parsed_result['info_value'] = float(result[1])
                                        if len(result) == 2:
                                            date = parser.parse(result[0], dayfirst=True)
                                            date = date.strftime('%d/%m/%Y')
                                            parsed_result['info_value_text'] = json.dumps([date])
                                            
                                    elif sub_regs['regex_code'] == 'RM_ID_01':
                                        match[-1] = tuple(element for element in match[-1] if element != '')
                                        parsed_result['info_value'] = float(match[-1][-1])
                                        parsed_result['operation_pair_id'] = value_pair['operation_pair_id'] if 'operation_pair_id' in value_pair and \
                                                                             value_pair['operation_pair_id'] else None
                                        if len(match[-1]) == 2:
                                            date = parser.parse(match[-1][0], dayfirst=True)
                                            date = date.strftime('%d/%m/%Y')
                                            parsed_result['info_value_text'] = json.dumps([date])
                                    
                                    elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc_area_plan:
                                        match[-1] = tuple(element for element in match[-1] if element != '')
                                        condition_field = FrozenDict(condition_field_temp)
                                        parsed_result = FrozenDict(parsed_result_temp)
                                        if 'or below' in match[0][0]:
                                            condition_field['area'] = '<=' + match[0][0].split()[0]
                                            
                                        elif 'or above' in match[0][0]:
                                            condition_field['area'] = '>=' + match[0][0].split()[0]
                                            
                                        elif 'not less than' in match[0][0]:
                                            condition_field['area'] = '>=' + match[0][0].split()[-3]
                                            
                                        elif 'not greater than' in match[0][0]:
                                            condition_field['area'] = '<=' + match[0][0].split()[-3]
                                            
                                        condition_field['payment_plan'] = match[-1][1]
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        parsed_result['info_text'] = value_pair['bullet_id']
                                        parsed_result['value_based'] = sub_regs['value_based']
                                        parsed_result['info_id'] = sub_regs['info_id']   
                                        parsed_result['price_based'] = sub_regs['price_based']
                                        parsed_result['regex_code'] = sub_regs['regex_code']
                                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                        parsed_result['payment_term'] = value_pair['payment_term']
                                        result_list.append(parsed_result)
        
                                        break
                                    
                                    else:
                                        parsed_result['info_value'] = float(result)
                                        if 'operation_pair_id' in value_pair:
                                            parsed_result['operation_pair_id'] = value_pair['operation_pair_id']
                                    
                                    # member recognition                                    
                                    if (input_value is not None and re.search(regex_club_pattern, input_value, flags = re.IGNORECASE) is not None) and sub_regs['regex_code'] != 'RM_ID_10' and not sub_regs['info_id'].startswith('cash_rebate'):
                                        parsed_result["info_sup_text"] = "club"
                                    
                                    if sub_regs['regex_code'] == 'RM_ID_10':
                                        parsed_result['info_sup_text'] = 'management_fees'
                                    
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['info_id'] = sub_regs['info_id']   
                                    if ("this payment plan is only applicable" in input_value.lower() or 'only applicable to unit' in input_value.lower()) and sub_regs['info_id'] == 'payment_discount':
                                        parsed_result['info_id'] = 'payment_discount_unit'
                                    parsed_result['price_based'] = sub_regs['price_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    if sub_regs['regex_code'] in ['RM_ML_01', 'RM_ML_02', 'RM_ML_03', 'RM_ML_04', 'RM_ML_05']:
                                        parsed_result['parent_srpe_dev_doc_remark_id'] = parent_remark_id
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and (sub_regs['regex_code'] in regex_codes_cash or sub_regs['regex_code'] in regex_codes_stage):   
                                if sub_regs['regex_code'] in regex_codes_cash:
                                    if sub_regs['regex_code'] != 'RM_TP_CP02':
                                        update_info = [
                                            {'info_id': 'payment_type', 'info_value_text': 'c','regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                            {'info_id': 'payday_within', 'info_value': int(match[-1][-1]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                            {'info_id': 'last_pay_percent', 'info_value': float(match[-1][0]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']}
                                        ]

                                        for update in update_info:
                                            sub_parsed_result = FrozenDict(parsed_result_temp)
                                            sub_parsed_result.update(update)
                                            result_list.append(sub_parsed_result)
                                    else:
                                        match[-1] = tuple(element for element in match[-1] if element != '')
                                        ordinal_indicators = ['th', 'st', 'nd', 'rd']
                                        if any(indicator in match[-1][-1] for indicator in ordinal_indicators) or datetime.strptime(match[-1][-1], '%d %B %Y'):
                                            date = parser.parse(match[-1][-1], dayfirst=True)
                                            date = date.strftime('%d/%m/%Y')
                                        else:
                                            date = match[-1][-1]
                                            
                                        update_info = [
                                            {'info_id': 'payment_type', 'info_value_text': 'c','regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                            {'info_id': 'payday_by', 'info_value_text': json.dumps([date]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                            {'info_id': 'last_pay_percent', 'info_value': float(match[-1][0]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']}
                                        ]

                                        for update in update_info:
                                            sub_parsed_result = FrozenDict(parsed_result_temp)
                                            sub_parsed_result.update(update)
                                            result_list.append(sub_parsed_result)
                                
                                elif sub_regs['regex_code'] in regex_codes_stage:
                                    update_info = [
                                        {'info_id': 'payment_type', 'info_value_text': 's','regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                        {'info_id': 'last_pay_percent', 'info_value': float(match[-1]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']}
                                    ]
                                    
                                    for update in update_info:
                                        sub_parsed_result = FrozenDict(parsed_result_temp)
                                        sub_parsed_result.update(update)
                                        result_list.append(sub_parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PD_04': 
                                for result in match:
                                    sub_parsed_result = FrozenDict(parsed_result_temp)
                                    sub_parsed_result['info_id'] = sub_regs['info_id']
                                    sub_parsed_result['info_text'] = value_pair['bullet_id']
                                    sub_parsed_result['info_value'] = float(result[0])
                                    sub_parsed_result['info_value_text'] = result[-1]
                                    sub_parsed_result['value_based'] = sub_regs['value_based']
                                    sub_parsed_result['price_based'] = sub_regs['price_based']
                                    sub_parsed_result['regex_code'] = sub_regs['regex_code']
                                    sub_parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    result_list.append(sub_parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PP_01':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_text'] = value_pair['bullet_id']
                                str1 = re.sub('\)\s?','\)\n', match[-1])
                                str2 = str1.split('\n')
                                match[-1] = str2[-1]
                                parsed_result['info_value_text'] = match[-1].strip()
                                parsed_result['value_based'] = sub_regs['value_based']
                                if 'marked with a' in input_value.lower() and 'discount from the price' not in input_value.lower():
                                    parsed_result['info_id'] = sub_regs['info_id'] + '_unit'
                                else:
                                    parsed_result['info_id'] = sub_regs['info_id']   
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                parsed_result['price_deduct_factor'] = sub_regs['price_deduct_factor']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PP_02':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_value_text'] = match[-1]
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['info_id'] = sub_regs['info_id']   
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                parsed_result['price_deduct_factor'] = sub_regs['price_deduct_factor']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PP_03':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_value_text'] = match[-1]
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['info_id'] = sub_regs['info_id']   
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                parsed_result['price_deduct_factor'] = sub_regs['price_deduct_factor']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc:
                                condition_field = FrozenDict(condition_field_temp)
                                regex_code_skip_1 = ['RM_SC_11', 'RM_SC_17', 
                                                   'RM_SC_31', 'RM_SC_32', 'RM_SC_34', 
                                                   'RM_SC_OR_07', 'RM_SC_OR_08', 'RM_SC_39',
                                                   'RM_SC_42', 'RM_SC_OR_09', 'RM_SC_45',
                                                   'RM_SC_46', 'RM_SC_47', 'RM_SC_53',
                                                   'RM_SC_54']
                                regex_code_skip_2 = ['RM_SC_38', 'RM_SC_32', 'RM_SC_53', 'RM_SC_54']
                                if not isinstance(match[-1], tuple) and len(match) == 1 and sub_regs['regex_code'] not in regex_code_skip_1:
                                    match = [tuple(element.replace('“', '').replace('”', '').replace(' ','').replace('"','').replace('&',',').strip() for item in match for element in item.split('&'))]
                                elif isinstance(match[-1], tuple) and len(match) == 1 and sub_regs['regex_code'] not in regex_code_skip_2:
                                    match = [tuple(element.replace(')','').replace('(','') for item in match[-1] for element in item.split(', '))]
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_text'] = value_pair['bullet_id']
                                
                                if sub_regs['regex_code'] in regex_codes_sc_pp:
                                    if sub_regs['regex_code'] == 'RM_SC_02':
                                        match = [part.replace('(', '').replace(')', '') for item in match for part in item[0].replace('or',',').split(',')]
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    elif sub_regs['regex_code'] == 'RM_SC_24':
                                        if match[-1][0].lower() == 'not':
                                            condition_field['payment_plan'] = ['not'+match[-1][1]]
                                            parsed_result['info_value_text'] = json.dumps([condition_field])
                                        else:
                                            condition_field['payment_plan'] = [match[-1][1]]
                                            parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_OR_02':
                                        match = [part for item in match[-1] for part in item.split(',')]
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_29':
                                        match = [part.replace('(', '').replace(')', '') for item in match for part in item[0].split(')or(')]
                                        match = [part for item in match for part in item.split(',')]
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_31':
                                        condition_field['payment_plan'] = [match[-1]]
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_53':
                                        match = re.split(r',|\band\b', match[-1])
                                        match = [item.replace('"','').strip() for item in match]
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text']= json.dumps([condition_field])
                                        
                                    elif (sub_regs['regex_code'] == 'RM_SC_02' or sub_regs['regex_code'] == 'RM_SC_23') and re.search(r'\b(or|and)\b', str(match)):
                                        continue
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_AND_06':
                                        match = [item.strip() for t in match for item in t[0].replace('and', ',').split(',')]
                                        related_pp_name_list = []
                                        plans = [re.search(r'\((\w+)\)', item).group(1) for item in match]
                                        for plan in plans:
                                            plan_name = [d['info_value_text'].strip() for d in result_list if d['info_id'] == 'payment_plan' and 
                                                         re.search(r'\((\w+)\)$', d['info_text']).group(1) == plan]
                                            related_pp_name_list.extend(plan_name)
                                        condition_field['payment_plan'] = related_pp_name_list
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                        
                                    elif sub_regs['regex_code'] == 'RM_SC_OR_07':
                                        match = re.split(r', |\band\b', match[-1])
                                        match = [item.strip() for item in match]
                                        if 'or' in match[-1]:
                                            match = match[-1].split(' or ')
                                        condition_field['payment_plan'] = match 
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_OR_08':
                                        match = [part.strip().replace('(','').replace(')','') for part in re.findall(r'[^, ]+', match[-1]) if part.strip() != 'or']                           
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_OR_09':
                                        match = [part.strip().replace('(','').replace(')','') for part in re.findall(r'[^, ]+', match[-1]) if part.strip() != 'or']                           
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_38':
                                        related_pp_name_list = []
                                        match = [item.strip() for t in match for item in t[0].replace('or', ',').split(',')]
                                        for result in match:
                                            related_pp_name = [d['info_value_text'].strip() for d in result_list if d['info_text'] == result and d['info_id'] == 'payment_plan']
                                            related_pp_name_list.extend(related_pp_name)
                                        condition_field['payment_plan'] = related_pp_name_list
                                        parsed_result['info_value_text'] = json.dumps([condition_field]) 
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_41':
                                        related_pp_name_list = []
                                        match = [item.strip() for t in match for item in t[0].replace('or', ',').split(',')]
                                        for result in match:
                                            related_pp_name = [d['info_value_text'].strip() for d in result_list if d['info_text'] == result and d['info_id'] == 'payment_plan']
                                            related_pp_name_list.extend(related_pp_name)
                                        condition_field['payment_plan'] = related_pp_name_list
                                        parsed_result['info_value_text'] = json.dumps([condition_field]) 
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_42':
                                        match = match[0].split(' or ')
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        
                                    elif sub_regs['regex_code'] == 'RM_SC_43':
                                        match = re.findall(r'\(([A-Z])\)', match[0][0], re.IGNORECASE)
                                        condition_field['payment_plan'] = match
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    elif sub_regs['regex_code'] == 'RM_SC_OR_04':
                                        condition_field['payment_plan'] = match[0] 
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                                                            
                                    else:       
                                        if len(match) == 1:
                                            if len(match[-1]) < 4:
                                                condition_field['payment_plan'] = list(match[-1])
                                            else:
                                                condition_field['payment_plan'] = [match[-1]]
                                                
                                            parsed_result['info_value_text'] = json.dumps([condition_field])
                                        else:
                                            condition_field['payment_plan'] = match
                                            parsed_result['info_value_text'] = json.dumps([condition_field]) 
                                    
                                elif sub_regs['regex_code'] in regex_codes_sc_pp_sym:
                                    for index, ele in enumerate(match[-1]):
                                        match_char = re.findall(printable_char,ele)
                                        if len(match_char) != 0:
                                            condition_field['symbol'] = ele.replace(' ','').replace('“','').replace('”','')
                                        else:
                                            condition_field['payment_plan'] = [ele]
                                            parsed_result['info_value_text'] = json.dumps([condition_field])
                                
                                elif sub_regs['regex_code'] in regex_codes_sc_sym_pp:
                                    for result in match:
                                        condition_field = FrozenDict(condition_field_temp) 
                                        condition_field['symbol'] = result[0].replace('“','').replace('”','')
                                        condition_field['payment_plan'] = result[1].split(' or ') 
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        
                                elif sub_regs['regex_code'] in regex_codes_sc_sym:     
                                    condition_field['symbol'] = match[-1] 
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                elif sub_regs['regex_code'] in regex_codes_sc_unit_floor:
                                    condition_field['unit'] = [match[-1][0]]
                                    condition_field['floor'] = [match[-1][-1]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                elif sub_regs['regex_code'] in regex_codes_sc_floor:
                                    if match[-1][0] == 'only':
                                        condition_field['floor'] = ('only',match[-1][1:])
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    elif match[-1][0] == 'not':
                                        condition_field['floor'] = ('not',match[-1][1:])
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                elif sub_regs['regex_code'] in regex_codes_sc_unit_floor_tower:
                                    if sub_regs['regex_code'] == 'RM_SC_04':
                                        condition_field['tower'] = match[-1][0]
                                        condition_field['floor'] = [match[-1][1]]
                                        condition_field['unit'] = [match[-1][2]]
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    elif sub_regs['regex_code'] == 'RM_SC_08':
                                        condition_field_list = []
                                        target_amount_position = [i for i in range(1, len(match)) if match[i][4]]
                                        new_match = []

                                        for index,value in enumerate(target_amount_position):
                                            if len(target_amount_position) > 1:
                                                if index == 0:
                                                    last_index = value
                                                    sub_match = list(match[:value])
                                                    sub_match = [(*tup[:2], match[value][-1]) for tup in sub_match]
                                                    new_match.extend(sub_match)

                                                else:
                                                    sub_match = list(match[last_index+1:value])
                                                    sub_match = [(*tup[:2], match[value][-1]) for tup in sub_match]
                                                    new_match.extend(sub_match)
                                            
                                            elif len(target_amount_position) == 1:
                                                sub_match = list(match[:value])
                                                sub_match = [(*tup[:4], match[value][-1]) for tup in sub_match]
                                                new_match.extend(sub_match)

                                        grouped_data = {key: [item for item in new_match if item[-1] == key] for key in set(item[-1] for item in new_match)}
                                        for key, value in grouped_data.items():
                                            value = [tuple(filter(None, ele)) for ele in value]
                                            condition_field = FrozenDict(condition_field_temp)
                                            condition_field['amount'] = float(key.replace(',',''))
                                            group_unit = [item[0] for item in value if item[0]]
                                            group_floor = [item[1] for item in value if item[1]]
                                            group_tower = [item[2] for item in value if item[2]]
                                            condition_field['unit'] = group_unit
                                            condition_field['floor'] = group_floor
                                            condition_field['tower'] = group_tower
                                            condition_field_list.append(condition_field)
                                        
                                        parsed_result['info_value_text'] = json.dumps(condition_field_list)
                                                                                                                 
                                elif sub_regs['regex_code'] in regex_codes_sc_unit_tower:                                       
                                    if sub_regs['regex_code'] == 'RM_SC_15':
                                        match = [(tpl[0].replace(' and ', ', '), tpl[1]) for tpl in match]  
                                        condition_field = FrozenDict(condition_field_temp) 
                                        group_unit = [item[0] for item in match if item[0]]
                                        group_tower = [item[1] for item in match if item[1]]
                                        condition_field['unit'] = group_unit
                                        condition_field['tower'] = group_tower
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    else:
                                        condition_field = FrozenDict(condition_field_temp)
                                        condition_field['unit'] = [match[-1][0]]
                                        condition_field['tower'] = [match[-1][1]]
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                                                
                                elif sub_regs['regex_code'] in regex_codes_sc_tower_floor_unit:
                                    if len(match) == 1:
                                        condition_field = FrozenDict(condition_field_temp)
                                        condition_field['tower'] = [match[-1][0]]
                                        condition_field['floor'] = [match[-1][1]]
                                        condition_field['unit'] = [match[-1][2]]
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                
                                    else:                          
                                        condition_field = FrozenDict(condition_field_temp)
                                        group_tower = [item[0] for item in match if item[0]]
                                        group_floor = [item[1] for item in match if item[1]]
                                        group_unit = [item[2] for item in match if item[2]]
                                        condition_field['tower'] = group_tower
                                        condition_field['floor'] = group_floor
                                        condition_field['unit'] = group_unit
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                                                                                                      
                                elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc_unit_type:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit_type'] = unit_type_pair.get(match[-1][0].lower())
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                
                                elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc_pp_unit:
                                    match = merge_tuple_type_2(match)
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['payment_plan'] = [match[0][0]]
                                    group_unit = re.findall(r'unit ([A-Z])', match[0][1][0] if isinstance(match[0][1],list) else match[0][1], re.IGNORECASE)
                                    condition_field['unit'] = group_unit if len(group_unit) != 0 else None
                                    condition_field['floor'] = [match[0][2]] if len(match[0]) == 4 and match[0][2] else None
                                    condition_field['tower'] = match[0][3] if len(match[0]) == 4 and match[0][3] else None
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                                          
                                elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc_unit:
                                    if sub_regs['regex_code'] == 'RM_SC_34':
                                        condition_field = FrozenDict(condition_field_temp)
                                        pattern = r'unit ([A-Z]{1,2})'
                                        group_unit = re.findall(pattern, match[-1], re.IGNORECASE)
                                        condition_field['unit'] = group_unit
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    else:
                                        match = tuple(element for element in match[-1] if element != '')
                                        condition_field = FrozenDict(condition_field_temp)
                                        condition_field['unit'] = list(match)
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                
                                elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc_area_plan:
                                    match = [tuple(filter(None, element)) for element in match]
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    if 'or below' in match[0][0]:
                                        condition_field['area'] = '<=' + match[0][0].split()[0]
                                        
                                    elif 'or above' in match[0][0]:
                                        condition_field['area'] = '>=' + match[0][0].split()[0]
                                        
                                    elif 'not less than' in match[0][0]:
                                        condition_field['area'] = '>=' + match[0][0].split()[-3]
                                        
                                    elif 'not greater than' in match[0][0]:
                                        condition_field['area'] = '<=' + match[0][0].split()[-3]
                                        
                                    condition_field['payment_plan'] = match[1][0]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                parsed_result['info_text'] = value_pair['bullet_id']                                      
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['info_id'] = sub_regs['info_id']   
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                parsed_result['price_deduct_factor'] = sub_regs['price_deduct_factor']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_sc_na:
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                if sub_regs['regex_code'] in regex_codes_sc_na_unit_floor_tower:
                                    if sub_regs['regex_code'] == 'RM_SC_NA_01':
                                        condition_field['unit'] = [match[-1][0]]
                                        condition_field['floor'] =  [match[-1][1]]
                                        condition_field['tower'] = [match[-1][2]]
                                        parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                    elif sub_regs['regex_code'] == 'RM_SC_NA_02':
                                        condition_field['unit'] = [match[-1][0]]
                                        condition_field['floor'] = match[-1][1:3]
                                        condition_field['tower'] = [match[-1][3]]
                                        parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                
                                elif sub_regs['regex_code'] in regex_codes_sc_na_plan:
                                    payment_term = [d['payment_term'] for d in result_list if d['info_id'] == 'payment_plan' and d['info_value_text'] == match[0]]
                                    condition_field['payment_plan'] = ['not'+payment_term[0]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                
                                elif sub_regs['regex_code'] in regex_codes_sc_na_unit_floor:
                                    condition_field['unit'] = [match[-1][0]]
                                    condition_field['floor'] = [match[-1][1]]
                                    parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                        
                                parsed_result['info_text'] = value_pair['bullet_id']                                
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['info_id'] = sub_regs['info_id']   
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                parsed_result['price_deduct_factor'] = sub_regs['price_deduct_factor']
                                result_list.append(parsed_result)
                                break
                                
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_12':
                                parsed_result = FrozenDict(parsed_result_temp)
                                match[-1] = tuple(element for element in match[-1] if element != '')
                                ordinal_indicators = ['th', 'st', 'nd', 'rd']
                                if len(match[-1]) == 2:
                                    if any(indicator in match[-1][-1] for indicator in ordinal_indicators) or datetime.strptime(match[-1][-1], '%d %B %Y'):
                                        date = parser.parse(match[-1][-1], dayfirst=True)
                                        date = date.strftime('%d/%m/%Y')
                                    else:
                                        date = match[-1][-1]
                                    parsed_result['info_value_text'] = json.dumps([date])
                                    
                                if 'operation_pair_id' in value_pair:
                                    parsed_result['operation_pair_id'] = value_pair['operation_pair_id']

                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_value'] = float(match[-1][0])
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['info_id'] = sub_regs['info_id']   
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                parsed_result['price_deduct_factor'] = sub_regs['price_deduct_factor']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_15':
                                match = [tuple(filter(None, item)) for item in match]
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit_type'] = unit_type_pair.get(result[0].lower())
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_value'] = float(result[-1])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                                    
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_16':
                                match = [tuple(filter(None, item)) for item in match]
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field = FrozenDict(condition_field_temp)
                                    condition_field['unit_type'] = unit_type_pair.get(result[0].lower())
                                    parsed_result['info_value'] = float(result[1].replace(',',''))
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)  
                                break  
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_17':
                                match = [tuple(filter(None, item)) for item in match]
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field = FrozenDict(condition_field_temp)
                                    condition_field['unit_type'] = unit_type_pair.get(result[0].lower())
                                    parsed_result['info_value'] = float(result[1].replace(',',''))
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    if  'reflected in the transaction price directly' in input_value.lower():
                                        parsed_result['info_id'] = 'oth_disc_offer'
                                    else:    
                                        parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)  
                                break
                            
                            # elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_18':
                            #     match = 
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_20':
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit_type'] = [int(match[-1][0])]
                                    parsed_result['info_value'] = float(match[-1][1])
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)  
                                    break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_21':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['area'] = operator_converter(match[-1][-1])
                                parsed_result['info_value'] = float(match[-1][0].replace(',',''))
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)  
                                break
                                
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_22':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = [match[-1][1]]
                                condition_field['floor'] = [match[-1][2]]
                                condition_field['tower'] = [match[-1][3]]
                                parsed_result['info_value'] = float(match[-1][0].replace(',',''))
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)  
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_25':
                                match = merge_tuple(match)
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit'] = result[0]
                                    condition_field['tower'] = result[1]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_value'] = float(result[2].replace(',',''))
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)  
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_01':
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result[0].replace(',',''))
                                    condition_field['unit'] = [result[1]]
                                    condition_field['floor'] = [result[2]]
                                    condition_field['tower'] = [result[3]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_02':
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit'] = [result[0]]
                                    condition_field['floor'] = [result[1]]
                                    condition_field['tower'] = [result[2]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_value'] = float(result[3].replace(',',''))
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_03':
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result.replace(',',''))
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_04':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['symbol'] = match[0][0]
                                parsed_result['info_value'] = float(match[0][1].replace(',',''))
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)   
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_05':
                                match = merge_tuple(match)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = match[0][0] if match[0][0] else None
                                condition_field['floor'] = match[0][1] if match[0][1] else None
                                parsed_result['info_value'] = float(match[0][2].replace(',',''))
                                if condition_field['unit'] and condition_field['floor']:
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_sup_text'] = 'furniture_subsidy'
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_27':
                                updated_match_wo_floor = re.findall(r'unit ([A-Z]) of tower (\d+[A-Z])', match[0][0], re.IGNORECASE)
                                updated_match_w_floor = re.findall(r'unit ([A-Z]) on (.*?) of tower (\d+[A-Z])', match[0][0], re.IGNORECASE)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                if len(updated_match_wo_floor) != 0:
                                    group_unit = [ele[0] for ele in updated_match_wo_floor if ele[0]]
                                    group_tower = [ele[1] for ele in updated_match_wo_floor if ele[1]]
                                    condition_field['unit'] = group_unit
                                    condition_field['tower'] = group_tower
                                    parsed_result['info_value'] = float(match[0][1])
                                elif len(updated_match_w_floor) != 0:
                                    group_floor = re.findall(r'(\d+)\/F', updated_match_w_floor[0][1])
                                    group_unit = [ele[0] for ele in updated_match_w_floor if ele[0]]
                                    group_tower = [ele[2] for ele in updated_match_w_floor if ele[2]]
                                    condition_field['unit'] = group_unit
                                    condition_field['floor'] = [', '.join(group_floor)]
                                    condition_field['tower'] = group_tower
                                    parsed_result['info_value'] = float(match[0][1])
                                    
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                        
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_28':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = [match[0][0]]
                                condition_field['floor'] = match[0][1:3]
                                condition_field['tower'] = [match[0][3]]
                                parsed_result['info_value'] = float(match[0][4])
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_30':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = match[0][1:]
                                parsed_result['info_value'] = float(match[0][0].replace(',',''))
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_sup_text'] = 'furniture_subsidy'
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_31':
                                match = [tuple(filter(None, element)) for element in match]
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field = FrozenDict(condition_field_temp)
                                    related_pp_name_list = []
                                    plan_name = [item.strip() for item in result[2].replace('or',',').split(',')]
                                    for name in plan_name:
                                        related_pp_name = [d['info_value_text'].strip() for d in result_list if d['info_text'] == name and 
                                                        d['info_id'] == 'payment_plan']
                                        related_pp_name_list.extend(related_pp_name)
                                    parsed_result['info_value'] = float(result[1].replace(',',''))
                                    # parsed_result['info_sup_text'] = 'furniture_subsidy'
                                    unit_details = extract_units(result[0])
                                    condition_field['unit'] = unit_details['unit']
                                    condition_field['floor'] = unit_details['floor']
                                    if len(related_pp_name_list) != 0:
                                        parsed_result['info_value_text'] = json.dumps([related_pp_name_list,[condition_field]])
                                        parsed_result['info_sup_text'] = 'furniture_subsidy_plan'
                                    else:
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']                                        
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']    
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    
                                    result_list.append(parsed_result)
                                    
                                    if 'shall first be deducted from the price' in input_value.lower():
                                        parsed_result = FrozenDict(parsed_result_temp)
                                        parsed_result['info_text'] = value_pair['bullet_id']
                                        parsed_result['regex_code'] = sub_regs['regex_code']
                                        if len(related_pp_name_list) != 0:
                                            parsed_result['info_value_text'] = json.dumps([related_pp_name_list,[condition_field]])
                                            parsed_result['info_sup_text'] = 'plan'
                                        else:
                                            parsed_result['info_value_text'] = json.dumps([condition_field])
                                        parsed_result['info_id'] = 'oth_disc_offer_bef_discount_unit'
                                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                        parsed_result['payment_term'] = value_pair['payment_term']
                                        result_list.append(parsed_result)
                                    
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_33':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                if 'or below' in match[-1][0]:
                                    condition_field['area'] = '<=' + match[-1][0].split()[0]
                                elif 'or above' in match[-1][0]:
                                    condition_field['area'] = '>=' + match[-1][0].split()[0]
                                elif 'not less than' in match[-1][0]:
                                    condition_field['area'] = '>=' + match[-1][0].split()[-3]
                                elif 'not greater than' in match[-1][0]:
                                    condition_field['area'] = '<=' + match[-1][0].split()[-3]
                                
                                condition_field['unit'] = match[-1][1]
                                condition_field['floor'] = [match[-1][2]]
                                condition_field['tower'] = match[-1][3]
                                parsed_result['info_value'] = float(match[-1][4])
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_34':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                group_floor = re.findall(r'(\d+)', match[-1][0])
                                group_unit = re.findall(r'([A-Z])', match[-1][0])
                                condition_field['floor'] = group_floor
                                condition_field['unit'] = group_unit
                                parsed_result['info_value'] = float(match[-1][1])
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_36':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = match[-1][1]
                                parsed_result['info_value'] = float(match[-1][0].replace(',',''))
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_sup_text'] = 'furniture_subsidy'
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_43':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[-1].replace(',',''))
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] in ['RM_ID_37']:
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result[0])
                                    parsed_result['info_value_text'] = result[1]
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                    
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_early_occup:
                                parsed_result = FrozenDict(parsed_result_temp)
                                if sub_regs['regex_code'] not in ['RM_ID_42', 'RM_ID_50', 'RM_ID_53', 'RM_ID_58']:
                                    parsed_result['info_value'] = float(match[0])
                                elif sub_regs['regex_code'] in ['RM_ID_42']:
                                    parsed_result['info_value'] = float(30)
                                else:
                                    parsed_result['info_value'] = float(0)
                                
                                parsed_result['info_id'] = 'occupation_start_date'
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                    
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_43':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[-1][1])
                                condition_field['symbol'] = match[-1][0].replace(' ','')
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)

                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_44':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[-1][1])
                                condition_field['unit_type'] = unit_type_pair.get(match[-1][0])
                                parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_45':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[-1][0])
                                unit_info = json.loads(match[0][1])['table_dict']
                                unit_info.pop(0)
                                except_present = all(sublist == '@' for sublist in unit_info[0][:3])
                                if not except_present:
                                    group_tower = [d[0] for d in unit_info]
                                    group_floor = [d[1] for d in unit_info]
                                    group_unit = [d[2] for d in unit_info]
                                else:
                                    na_unit_info = ast.literal_eval(unit_info[0][-1])
                                    group_tower = [d[0] for d in na_unit_info]
                                    group_floor = [d[1] for d in na_unit_info]
                                    group_unit = [d[2] for d in na_unit_info]
                                    
                                condition_field['tower'] = group_tower
                                condition_field['floor'] = group_floor
                                condition_field['unit'] = group_unit  
                                
                                if except_present:
                                    parsed_result['info_value_text'] = json.dumps(['not']+[condition_field]) 
                                else:
                                    parsed_result['info_value_text'] = json.dumps([condition_field])  
                                     
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                if 'operation_pair_id' in value_pair:
                                    parsed_result['operation_pair_id'] = value_pair['operation_pair_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break   
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_46':     
                                parsed_result['info_value'] = float(match[-1])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)  
                                
                                break          
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_47':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[-1][2])
                                condition_field['unit'] = [match[-1][0]]
                                condition_field['tower'] = [match[-1][1]]
                                parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)  
                                
                                break  

                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_46':
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result[0].replace(',',''))
                                    parsed_result['info_value_text'] = result[1]
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                    
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_47':
                                match = ((match[0][0], match[0][2]), (match[0][1], match[0][3]))
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value_text'] = result[0].lower()
                                    parsed_result['info_value'] = float(result[1].replace(',',''))
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                    
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_48':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[0][0])
                                condition_field['symbol'] = match[0][1]
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_49':
                                for result in match:
                                    for index, item in enumerate(result):
                                        parsed_result = FrozenDict(parsed_result_temp)
                                        parsed_result['info_value'] = float(item)
                                        parsed_result['info_text'] = value_pair['bullet_id']
                                        if index == 0:
                                            parsed_result['info_id'] = 'settlement_period_end'
                                        else:
                                            parsed_result['info_id'] = sub_regs['info_id']
                                            parsed_result['value_based'] = sub_regs['value_based']
                                            parsed_result['info_sup_text'] = 'early_settlement'
                                            parsed_result['price_based'] = sub_regs['price_based']
                                        parsed_result['regex_code'] = sub_regs['regex_code']
                                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                        parsed_result['payment_term'] = value_pair['payment_term']
                                        result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ML_01':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = 1
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ML_02':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = 2
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_55':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[-1][0])
                                condition_field['unit_type'] = unit_type_pair.get(match[-1][1].lower())
                                
                                if 'or below' in match[-1][2]:
                                    condition_field['area'] = '<=' + match[-1][2].split()[0]
                                elif 'or above' in match[-1][2]:
                                    condition_field['area'] = '>=' + match[-1][2].split()[0]
                                elif 'not less than' in match[-1][2]:
                                    condition_field['area'] = '>=' + match[-1][2].split()[-3]
                                elif 'not greater than' in match[-1][2]:
                                    condition_field['area'] = '<=' + match[-1][2].split()[-3]
                                elif 'larger than' in match[-1][2]:
                                    condition_field['area'] = '>' + match[-1][2].split()[-3]
                                
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PD_21':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[-1][0])
                                unit_details = match[-1][2]
                                flat_info = re.findall(r'unit ([A-Z])', unit_details, re.IGNORECASE)
                                floor_info = re.findall(r'(\d+)\/F', unit_details, re.IGNORECASE)
                                condition_field['unit'] = flat_info
                                condition_field['floor'] = floor_info
                                if match[-1][1] == 'not':
                                    parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                else:
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_57':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[-1][0])
                                condition_field['floor'] = [match[-1][1]]
                                condition_field['unit'] = [match[-1][2]]
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break

                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_50':
                                for result in match:
                                    for index, item in enumerate(result):
                                        parsed_result = FrozenDict(parsed_result_temp)
                                        parsed_result['info_text'] = value_pair['bullet_id']
                                        if index == 0:
                                            days_period = datetime.strptime(item,'%d/%m/%Y') - (revision_date + timedelta(days=4))
                                            parsed_result['info_value'] = float(days_period.days)
                                            parsed_result['info_id'] = 'settlement_period_end'
                                        else:
                                            parsed_result['info_value'] = float(item)
                                            parsed_result['info_id'] = sub_regs['info_id']
                                            parsed_result['value_based'] = sub_regs['value_based']
                                            parsed_result['info_sup_text'] = 'early_settlement'
                                            parsed_result['price_based'] = sub_regs['price_based']
                                            
                                        parsed_result['regex_code'] = sub_regs['regex_code']
                                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                        parsed_result['payment_term'] = value_pair['payment_term']
                                        result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_51':
                                for result in match:
                                    for index, item in enumerate(result):
                                        parsed_result = FrozenDict(parsed_result_temp)
                                        parsed_result['info_value'] = float(item)
                                        parsed_result['info_text'] = value_pair['bullet_id']
                                        if index == 1:
                                            parsed_result['info_id'] = 'settlement_period_end'
                                        else:
                                            parsed_result['info_id'] = sub_regs['info_id']
                                            parsed_result['info_sup_text'] = 'early_settlement'
                                            parsed_result['value_based'] = sub_regs['value_based']
                                            parsed_result['price_based'] = sub_regs['price_based']
                                        parsed_result['regex_code'] = sub_regs['regex_code']
                                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                        parsed_result['payment_term'] = value_pair['payment_term']
                                        result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_55':
                                for result in match:
                                    for index, item in enumerate(result):
                                        parsed_result = FrozenDict(parsed_result_temp)
                                        parsed_result['info_value'] = float(item)
                                        parsed_result['info_text'] = value_pair['bullet_id']
                                        if index == 0:
                                            parsed_result['info_id'] = 'settlement_period_start'
                                        elif index == 1:
                                            parsed_result['info_id'] = 'settlement_period_end'
                                        else:
                                            parsed_result['info_id'] = sub_regs['info_id']
                                            parsed_result['info_sup_text'] = 'early_settlement'
                                            parsed_result['value_based'] = sub_regs['value_based']   
                                            parsed_result['price_based'] = sub_regs['price_based']
                                            
                                        parsed_result['regex_code'] = sub_regs['regex_code']
                                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                        parsed_result['payment_term'] = value_pair['payment_term']
                                        result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_56':
                                for result in match:
                                    for index, item in enumerate(result):
                                        parsed_result = FrozenDict(parsed_result_temp)
                                        parsed_result['info_value'] = float(item)
                                        parsed_result['info_text'] = value_pair['bullet_id']
                                        if index == 0:
                                            parsed_result['info_id'] = sub_regs['info_id']
                                            parsed_result['info_sup_text'] = 'early_settlement'
                                            parsed_result['value_based'] = sub_regs['value_based']   
                                            parsed_result['price_based'] = sub_regs['price_based']
                                        elif index == 1:
                                            parsed_result['info_id'] = 'settlement_period_end'
                                            

                                        if 'operation_pair_id' in value_pair:
                                            parsed_result['operation_pair_id'] = value_pair['operation_pair_id']
                                        
                                        parsed_result['regex_code'] = sub_regs['regex_code']
                                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                        parsed_result['payment_term'] = value_pair['payment_term']
                                        result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_57':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[0][0].replace(',',''))
                                condition_field['unit'] = [match[0][1]]
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_58':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result['info_value'] = float(match[0][1].replace(',',''))
                                condition_field['symbol'] = [match[0][0]]
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] in ['RM_CR_59','RM_CR_60']:
                                condition_field = FrozenDict(condition_field_temp)
                                match = [tuple(filter(None, element)) for element in match]
                                if 'or below' in match[-1][0]:
                                    condition_field['area'] = '<=' + match[-1][0].split()[0]
                                elif 'or above' in match[-1][0]:
                                    condition_field['area'] = '>=' + match[-1][0].split()[0]
                                elif 'not less than' in match[-1][0]:
                                    condition_field['area'] = '>=' + match[-1][0].split()[-3]
                                elif 'not greater than' in match[-1][0]:
                                    condition_field['area'] = '<=' + match[-1][0].split()[-3]
                                
                                if sub_regs['regex_code'] == 'RM_CR_59':
                                    condition_field['unit'] = [match[-1][1]]
                                    condition_field['floor'] = [match[-1][2]]
                                    condition_field['tower'] = [match[-1][3]]
                                
                                for index, result in enumerate(match[0][-2:]):
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    if index == 0:
                                        parsed_result['info_value'] = float(result)
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        parsed_result['info_id'] = 'settlement_period_end_unit'
                                    elif index == 1:
                                        parsed_result['info_value'] = float(result)
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        parsed_result['info_sup_text'] = 'early_settlement'
                                        parsed_result['info_id'] = sub_regs['info_id']
                                        parsed_result['value_based'] = sub_regs['value_based']
                                        parsed_result['price_based'] = sub_regs['price_based']
                                
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_61':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[-1])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_62':
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field = FrozenDict(condition_field_temp)
                                condition_field['unit'] = match[-1][0]
                                condition_field['floor'] = match[-1][1]
                                condition_field['tower'] = match[-1][2]
                                
                                for index, result in enumerate(match[0][-2:]):
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    if index == 0:
                                        parsed_result['info_value'] = float(result)
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        parsed_result['info_id'] = 'settlement_period_end_unit'
                                    elif index == 1:
                                        parsed_result['info_value'] = float(result)
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        parsed_result['info_sup_text'] = 'early_settlement'
                                        parsed_result['info_id'] = sub_regs['info_id']
                                        parsed_result['value_based'] = sub_regs['value_based']
                                        parsed_result['price_based'] = sub_regs['price_based']
                                    
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                
                                break
                             
                            elif len(match) != 0 and sub_regs['regex_code'] in regex_codes_mort_rebate:
                                if sub_regs['regex_code'] in ['RM_CR_53', 'RM_CR_54']:
                                    match[0] = match[0][1:] + (match[0][0],)
                                for index, item in enumerate(match[0]):
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    if index == 0:
                                        parsed_result['info_id'] = 'mortgage_no_of_days'
                                        if sub_regs['regex_code'] in ['RM_CR_65']:
                                            parsed_result['info_value'] = float(math.floor(int(item)*30.44))
                                        else:
                                            parsed_result['info_value'] = float(item)
                                        
                                    elif index == 1:
                                        parsed_result['info_id'] = 'mortgage_ref_date'
                                        if item == 'drawdown': 
                                            parsed_result['info_value_text'] = 'DD'
                                        elif item in ['settlement', 'completion']:
                                            parsed_result['info_value_text'] = 'SB'
                
                                    else:
                                        parsed_result['info_id'] = 'mortgage_rebate'
                                        parsed_result['info_value'] = float(item)
                                        parsed_result['value_based'] = sub_regs['value_based']
                                        parsed_result['price_based'] = sub_regs['price_based']
                                        parsed_result['price_deduct_factor'] = sub_regs['price_deduct_factor']
     

                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                
                                break
                            
                        
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PD_16':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                if 'or below' in match[-1][1]:
                                    condition_field['area'] = '<=' + match[-1][1].split()[0]
                                elif 'or above' in match[-1][1]:
                                    condition_field['area'] = '>=' + match[-1][1].split()[0]
                                elif 'not less than' in match[-1][1]:
                                    condition_field['area'] = '>=' + match[-1][1].split()[-3]
                                elif 'not greater than' in match[-1][1]:
                                    condition_field['area'] = '<=' + match[-1][1].split()[-3]
                                
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_value'] = float(match[-1][0])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PD_18':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[-1][0])
                                # if "&" in match[-1][1]:
                                #     match[-1][1] = match[-1][1].split('&')
                                symbol = match[-1][1].replace(' ','').replace('"','').replace('&','')
                                condition_field['symbol'] = [symbol]
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PD_19':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[-1][0])
                                condition_field['symbol'] = [match[-1][1]]
                                parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                                                 
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_27':
                                match = merge_tuple_type_3(match)
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result[3])
                                    condition_field['unit'] = result[0]
                                    condition_field['floor'] = result[1]
                                    condition_field['tower'] = result[2]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_28':
                                match = merge_tuple(match)
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit'] = result[0]
                                    condition_field['tower'] = result[1]
                                    parsed_result['info_value'] = float(result[2].replace(',',''))
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_30':
                                match = merge_tuple_type_3(match)
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit'] = result[0]
                                    condition_field['floor'] = result[1]
                                    condition_field['tower'] = result[2]
                                    parsed_result['info_value'] = float(result[3].replace(',',''))
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_31':
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['tower'] = [result[0]]
                                    condition_field['floor'] = [result[1]]
                                    condition_field['unit'] = [result[2]]
                                    parsed_result['info_value'] = float(result[3])
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_33':
                                match = group_tuple_by_last_element(match)
                                for key, item in match.items():
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(key.replace(',',''))
                                    condition_field['tower'] = [d[0] for d in item]
                                    condition_field['floor'] = [d[1] for d in item]
                                    condition_field['unit'] = [d[2] for d in item]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] in ['RM_OD_09', 'RM_CR_35']:
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[0][1].replace(',',''))
                                group_unit = re.findall(r'unit ([A-Z])', match[0][0], re.IGNORECASE)
                                condition_field['unit'] = group_unit
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['operation_pair_id'] = value_pair['operation_pair_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break         
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_10':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[0][1].replace(',',''))
                                group_unit = []
                                group_floor = []
                                if 'or any' not in input_value.lower():
                                    group_unit.append(re.findall(r'flat ([A-Z])', match[0][0], re.IGNORECASE))
                                    group_floor.append(re.findall(r'([0-9]+\/F - [0-9]+\/F)', match[0][0], re.IGNORECASE))
                                else:
                                    group_info = match[-1][0].split('or any')
                                    for unit_item in group_info:
                                        group_unit.append(re.findall(r'flat ([A-Z])', unit_item, re.IGNORECASE))
                                        group_floor.append(re.findall(r'([0-9]+\/F - [0-9]+\/F)', unit_item, re.IGNORECASE))
                                condition_field['unit'] = group_unit
                                condition_field['floor'] = group_floor
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_sup_text'] = 'furniture_subsidy'
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break 
                                
                            elif len(match) != 0 and (sub_regs['regex_code'] == 'RM_CR_36' or sub_regs['regex_code'] == 'RM_CR_37'):
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result[3].replace(',',''))
                                    condition_field['tower'] = [result[0]]
                                    condition_field['floor'] = [result[1]]
                                    condition_field['unit'] = [result[2]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)                               
                                break   
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_39':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)                               
                                condition_field['unit_type'] = unit_type_pair.get(match[-1][0].lower())
                                parsed_result['info_value'] = float(match[-1][1].replace(',',''))
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)    
                                                           
                                break  
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_40':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                if match[-1][2] == '':
                                    pattern = r'unit(.*?)tower ((?:[0-9][A-Z]|[0-9]|[A-Z]))'
                                    unit_details = re.findall(pattern, match[-1][0], re.IGNORECASE)
                                    new_tuples = [(re.sub(r' of ', '', t[0]).strip(), t[1].strip()) for t in unit_details]
                                    group_unit = [item[0] for item in new_tuples if item[0]]
                                    group_tower = [item[1] for item in new_tuples if item[1]]
                                    condition_field['unit'] = group_unit
                                    condition_field['tower'] = group_tower
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_value'] = float(match[-1][1])
                                    parsed_result['info_id'] = sub_regs['info_id']
                                else:
                                    parsed_result['info_value'] = float(match[-1][2])
                                    parsed_result['info_id'] = 'cash_rebate'
                                    
                                parsed_result['info_text'] = value_pair['bullet_id']
                                
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result) 
                                                                                                                                              
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_25':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = [match[-1][1]]
                                condition_field['floor'] = [match[-1][2]]
                                condition_field['tower'] = [match[-1][3]]
                                parsed_result['info_value'] = float(match[-1][4])
                                
                                if match[-1][0].lower() == 'not':
                                    parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                                else:
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                
                                break
                                                                                                                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_CR_13':
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit'] = re.findall(r'(\b[A-Z]\b)', result[0], re.IGNORECASE)
                                    
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result[1].replace(',',''))
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)  
                                break
                                    
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_11':
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field = FrozenDict(condition_field_temp)
                                    condition_field['tower'] = result[0]
                                    condition_field['unit'] = result[1]
                                    parsed_result['info_value'] = float(result[2])
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)    
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_12':
                                condition_field = FrozenDict(condition_field_temp)
                                if 'or below' in match[-1][0]:
                                    condition_field['area'] = '<=' + match[-1][0].split()[0]
                                elif 'or above' in match[-1][0]:
                                    condition_field['area'] = '>=' + match[-1][0].split()[0]
                                elif 'not less than' in match[-1][0]:
                                    condition_field['area'] = '>=' + match[-1][0].split()[-3]
                                elif 'not greater than' in match[-1][0]:
                                    condition_field['area'] = '<=' + match[-1][0].split()[-3]
                                                        
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[-1][1])
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_13':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = [match[-1][0]]
                                parsed_result['info_value'] = float(match[-1][-1])
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_14':
                                match = merge_tuple(match)
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['unit'] = result[0]
                                    condition_field['tower'] = result[1]
                                    parsed_result['info_value'] = float(result[2])
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    if 'rebate' in input_value.lower():
                                        parsed_result['info_id'] = 'cash_rebate_unit'
                                    else:
                                        parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_15':
                                match = merge_tuple_type_2(match)
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(result[0])
                                    condition_field['unit'] = result[1] if result[1] else None
                                    condition_field['floor'] = result[2] if result[2] else None
                                    condition_field['tower'] = result[3] if result[3] else None
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_16':
                                match = merge_tuple(match)
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    if any('/F' in item for item in result[0]):
                                        result = expand_floor(result)
                                        condition_field['unit'] = result[0]
                                        condition_field['floor'] = result[1]
                                        condition_field['tower'] = result[2]
                                        parsed_result['info_value'] = float(result[3])
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                        
                                    else:
                                        condition_field['unit'] = result[0]
                                        condition_field['tower'] = result[1]
                                        parsed_result['info_value'] = float(result[2])
                                        parsed_result['info_value_text'] = json.dumps([condition_field])
                                    
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_17':
                                match = [tuple(filter(None, item)) for item in match]
                                units = [(x, y) for x, y, _ in match]
                                discount = [z for _, _, z in match]
                                for index, value in enumerate(units):
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['floor'] = [value[0]]
                                    condition_field['unit'] = [value[1]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = 'specific_condition'
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    parsed_result['cond_id'] = index
                                    result_list.append(parsed_result)
                                
                                for index, value in enumerate(discount):
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    parsed_result['info_value'] = float(value)
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    parsed_result['cond_id'] = index
                                    result_list.append(parsed_result)
                                break  
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_19':
                                match = [tuple(filter(None, item)) for item in match]
                                for result in match:
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field = FrozenDict(condition_field_temp)
                                    condition_field['unit_type'] = unit_type_pair.get(result[0].lower())
                                    parsed_result['info_value'] = float(result[1])
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result) 
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_ID_20':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                condition_field['unit'] = [match[-1][0]]
                                condition_field['floor'] = [match[-1][1]]
                                condition_field['tower'] = [match[-1][2]]
                                parsed_result['info_value'] = float(match[-1][3])
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                break
                                                       
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_06':
                                parsed_result = FrozenDict(parsed_result_temp)
                                parsed_result['info_value'] = float(match[-1].replace(',',''))
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_07':
                                match = [tuple(filter(None, item)) for item in match]
                                for result in match:
                                    condition_field = FrozenDict(condition_field_temp)
                                    parsed_result = FrozenDict(parsed_result_temp)
                                    condition_field['tower'] = [result[0]]
                                    condition_field['floor'] = [result[1]]
                                    condition_field['unit'] = [result[2]]
                                    parsed_result['info_value'] = float(result[3].replace(',',''))
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                    parsed_result['info_text'] = value_pair['bullet_id']
                                    parsed_result['info_id'] = sub_regs['info_id']
                                    parsed_result['value_based'] = sub_regs['value_based']
                                    parsed_result['regex_code'] = sub_regs['regex_code']
                                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                    parsed_result['payment_term'] = value_pair['payment_term']
                                    result_list.append(parsed_result)
                                break
                            
                            elif len(match) != 0 and sub_regs['regex_code'] == 'RM_OD_08':
                                condition_field = FrozenDict(condition_field_temp)
                                parsed_result = FrozenDict(parsed_result_temp)
                                group_unit = [item.strip() for item in match[0][0].replace('or',',').split(',')]
                                condition_field['unit'] = group_unit
                                parsed_result['info_value'] = float(match[0][1].replace(',',''))*(-1)
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                                parsed_result['info_sup_text'] = 'furniture_subsidy'
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['info_id'] = sub_regs['info_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                parsed_result['payment_term'] = value_pair['payment_term']
                                result_list.append(parsed_result)
                                break
                                
                                                                  
                        except Exception as error:
                            self.logger.error(f'error: {error}')
                            self.logger.error(f'traceback: {traceback.format_exc()}')              
            else:
                sc_regex = [d for d in sd_regex if d.get('info_id') in ["specific_condition", "specific_condition_na"]]  
                sd_regex = [d for d in sd_regex if (d.get('info_id') == "stamp_duty" or d.get('info_id') == "stamp_duty_unit")]
                sd_with_unit = ['RM_SD_11', 'RM_SD_12']            
                for reg in sd_regex:
                    parsed_result = FrozenDict(parsed_result_temp)
                    if (reg['dev_id'] is not None and str(dev_id) != reg['dev_id']) or (reg['sales_manager'] is not None and sales_manager != reg['sales_manager']):
                        match = []
                        
                    elif reg['regex_code'] == 'RM_SD_06' and 'only applicable' in input_value.lower():
                        match = []
                    
                    elif reg['regex_code'] in ['RM_SD_01','RM_SD_02'] and 'residential property' in input_value.lower():
                        if 'unit' not in input_value.lower():
                            match = re.findall(reg['regex'], input_value, re.IGNORECASE)
                        else:
                            match = []
                        
                    elif reg['regex_code'] in sd_with_unit and 'unit' not in input_value.lower():
                        match = []
                        
                    else:
                        match = re.findall(reg['regex'], input_value, re.IGNORECASE)  
                    
                    if len(match) != 0 and reg['regex_code'] in sd_with_unit:
                        condition_field = FrozenDict(condition_field_temp)
                        parsed_result = FrozenDict(parsed_result_temp)
                        if reg['regex_code'] == 'RM_SD_12':
                            match = merge_tuple(match)
                            parsed_result['info_value'] = float(match[-1][2])
                            condition_field['unit'] = match[-1][0]
                            condition_field['tower'] = match[-1][1]

                        else:
                            match = merge_tuple_type_2(match)     
                            parsed_result['info_value'] = float(match[-1][0])
                            condition_field['unit'] = match[-1][1]
                            condition_field['floor'] = match[-1][2]
                            condition_field['tower'] = match[-1][3]
                               
                        parsed_result['info_value_text'] = json.dumps([condition_field])
                        parsed_result['info_text'] = value_pair['bullet_id']
                        parsed_result['value_based'] = reg['value_based']
                        parsed_result['info_id'] = reg['info_id']   
                        parsed_result['price_based'] = reg['price_based']
                        parsed_result['regex_code'] = reg['regex_code']
                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                        parsed_result['payment_term'] = value_pair['payment_term']
                        parsed_result['price_deduct_factor'] = reg['price_deduct_factor']
                        result_list.append(parsed_result)
                        break
                    
                    elif len(match) != 0:
                        parsed_result = FrozenDict(parsed_result_temp)
                        avd2_patterns = [r'amount of ad valorem stamp duty.*?whichever is lower']
                        for pattern in avd2_patterns:
                            avd2_match = re.findall(pattern, input_value)
                            if len(avd2_match) != 0:
                                parsed_result['info_sup_text'] = 'AVD2'
                        parsed_result['info_text'] = value_pair['bullet_id']
                        parsed_result['value_based'] = reg['value_based']
                        parsed_result['info_value'] = float(match[-1].replace('%','').replace(',',''))
                        if 'stamp duty subsidy rebate' in input_value.lower():
                            parsed_result['info_id'] = 'cash_rebate'
                            parsed_result['price_deduct_factor'] = None
                        
                        elif 'extra stamp duty cash rebate' in input_value.lower():
                            parsed_result['info_id'] = reg['info_id'] 
                            parsed_result['price_deduct_factor'] = 'YC'
                        
                        elif 'stamp duty rebate' in input_value.lower() and dev_id == 4665:
                            parsed_result['info_id'] = 'cash_rebate'
                            parsed_result['price_deduct_factor'] = None
                        
                        elif reg['regex_code'] == 'RM_SD_05' and dev_id in [7407,7406] and 'marked with a' in input_value.lower():
                            parsed_result['info_id'] = 'stamp_duty_unit'
                        
                        elif len(avd2_match) != 0:
                            parsed_result['info_id'] = reg['info_id']  
                            parsed_result['price_deduct_factor'] = 'YC'
                            
                        else:
                            parsed_result['info_id'] = reg['info_id']  
                            parsed_result['price_deduct_factor'] = reg['price_deduct_factor'] 
                        parsed_result['price_based'] = reg['price_based']
                        parsed_result['regex_code'] = reg['regex_code']
                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                        parsed_result['payment_term'] = value_pair['payment_term']
                        parsed_result['operation_pair_id'] = value_pair['operation_pair_id'] if 'operation_pair_id' in value_pair and \
                                                             value_pair['operation_pair_id'] else None 
                        result_list.append(parsed_result)
                        break
                
                for reg in sc_regex:
                    if dev_id == 9406:
                        pattern = r'Only applicable.*?who.*?in paragraph \(.*?\)\(.*?\)'
                        skip_merge = re.findall(pattern, input_value, re.IGNORECASE)
                        if len(skip_merge) != 0:
                            input_value_edited = ' '.join(skip_merge)
                            if reg['regex_code'] == 'RM_SC_02' and re.search(r'\b(or|and)\b', input_value_edited):
                                match = []
                            else:
                                match = re.findall(reg['regex'], input_value_edited, re.IGNORECASE)
                                
                        else:
                            match = re.findall(reg['regex'], input_value, re.IGNORECASE)
                            
                    elif reg['dev_id'] is not None and str(dev_id) not in reg['dev_id']:
                        match = []
                        
                    elif reg['regex_code'] == 'RM_SC_06' and 'for each residential' not in input_value.lower():
                            match = []
                            
                    elif reg['regex_code'] == 'RM_SC_05' and (('for each residential' not in input_value.lower() and 'for each specified residential' not in input_value.lower()) or '/f' in input_value.lower()):
                        match = []
                    
                    elif (reg['regex_code'] == 'RM_SC_02' or reg['regex_code'] == 'RM_SC_23') and re.search(r'\b(or|and)\b', input_value):
                        match = []
                        
                    elif reg['regex_code'] == 'RM_SC_17' and 'purchasers of unit' not in input_value.lower():
                        match = []
                        
                    else:
                        match = re.findall(reg['regex'], input_value, re.IGNORECASE)
                                
                    if len(match) != 0:
                        condition_field = FrozenDict(condition_field_temp)
                        if not isinstance(match[-1], tuple) and reg['regex_code'] not in  ['RM_SC_31','RM_SC_NA_03',
                                                                                           'RM_SC_45','RM_SC_53',
                                                                                           'RM_SC_54']:
                            match = [tuple(element.replace('“', '').replace('”', '').replace(' ','').replace('"','').replace('&',',').strip() for item in match for element in item.split('&'))]
                        elif reg['regex_code'] not in  ['RM_SC_NA_03', 'RM_SC_45', 'RM_SC_53', 'RM_SC_54']:
                            match = [tuple(element.replace(')','').replace('(','') for item in match[-1] for element in item.split(', '))]
                        parsed_result = FrozenDict(parsed_result_temp)
                        parsed_result['info_text'] = value_pair['bullet_id']
                        
                        if reg['regex_code'] in regex_codes_sc_pp:
                            if reg['regex_code'] == 'RM_SC_24':
                                if match[-1][0].lower() == 'not':
                                    condition_field['payment_plan'] = ['not'+match[-1][1]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                                else:
                                    condition_field['payment_plan'] = [match[-1][1]]
                                    parsed_result['info_value_text'] = json.dumps([condition_field])
                            
                            elif reg['regex_code'] == 'RM_SC_38':
                                related_pp_name_list = []
                                match = [item.strip() for t in match for item in t[0].replace('or', ',').split(',')]
                                for result in match:
                                    related_pp_name = [d['info_value_text'].strip() for d in result_list if d['info_text'] == result and d['info_id'] == 'payment_plan']
                                    related_pp_name_list.extend(related_pp_name)
                                condition_field['payment_plan'] = related_pp_name_list
                                parsed_result['info_value_text'] = json.dumps([condition_field])
                            
                            elif reg['regex_code'] == 'RM_SC_53':
                                match = re.split(r',|\band\b', match[-1])
                                match = [item.replace('"','').strip() for item in match]
                                condition_field['payment_plan'] = match
                                parsed_result['info_value_text']= json.dumps([condition_field])
                            
                            else:
                                condition_field['payment_plan'] = [match[-1]]
                            
                        elif reg['regex_code'] in regex_codes_sc_pp_sym:
                            for index, ele in enumerate(match[-1]):
                                match_char = re.findall(printable_char,ele)
                                if len(match_char) != 0:
                                    condition_field['symbol'] = ele
                                else:
                                    condition_field['payment_plan'] = [ele]
                        elif reg['regex_code'] in regex_codes_sc_sym:
                            condition_field['symbol'] = match[-1] 
                        elif reg['regex_code'] in regex_codes_sc_unit_floor:
                            condition_field['unit'] = match[-1][0]
                            condition_field['floor'] = match[-1][-1]
                        elif reg['regex_code'] in regex_codes_sc_floor:
                                condition_field['floor'] = match[-1]
                                
                        elif reg['regex_code'] in regex_codes_sc_unit_floor_tower:
                            group_unit = [item[0] for item in match if item[0]]
                            group_floor = [item[1] for item in match if item[1]]
                            group_tower = [item[2] for item in match if item[2]]
                            condition_field['unit'] = group_unit 
                            condition_field['floor'] = group_floor 
                            condition_field['tower'] = group_tower
                        
                        elif reg['regex_code'] in regex_codes_sc_na_plan:
                            payment_term = [d['payment_term'] for d in result_list if d['info_id'] == 'payment_plan' and d['info_value_text'] == match[0]]
                            condition_field['payment_plan'] = ['not'+payment_term[0]]
                        
                        parsed_result['info_value_text'] = json.dumps([condition_field])
                        parsed_result['value_based'] = reg['value_based']
                        parsed_result['info_id'] = reg['info_id']   
                        parsed_result['price_based'] = reg['price_based']
                        parsed_result['regex_code'] = reg['regex_code']
                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                        parsed_result['payment_term'] = value_pair['payment_term']
                        parsed_result['price_deduct_factor'] = reg['price_deduct_factor']
                        result_list.append(parsed_result)
                        break
        
        ## Complete the name of payment plan
        payment_plan_dicts = [d for d in result_list if d['info_id'] == 'payment_plan' and d['info_value_text'] == 'Regular Payment']
        payday_within = [d for d in result_list if d['info_id'] == 'payday_within']

        if len(payment_plan_dicts) != 0 and len(payday_within) != 0:
            grouped_data = {d1['info_text']: [d1] + [d2 for d2 in payday_within if d2['info_text'].startswith(d1['info_text'])] for d1 in payment_plan_dicts}

            for key, value in grouped_data.items():
                if len(value) > 1:
                    value[0]['info_value_text'] = str(value[1]['info_value']) + ' days ' + value[0]['info_value_text']
                    result_list = [{**d, **value[0]} if d['info_id'] == value[0]['info_id'] and d['info_text'] == value[0]['info_text'] else d for d in result_list]
                            
        sorted_result_list = sorted(result_list, key=lambda x: x['srpe_dev_doc_remark_id'])
        grouped_data = itertools.groupby(sorted_result_list, key=lambda x: (x['srpe_dev_doc_remark_id'], x['cond_id']))
        all_plans = [d['bullet_text'].strip('()') for d in self.rt_db_connector.get_payment_plan_name_letter(doc_id)]
        for key, group in grouped_data:
            group_list = list(group)
            sc_dict = [d for d in group_list if d['info_id'] in ['specific_condition','specific_condition_na'] and len(json.loads(d['info_value_text'])) == 1 and json.loads(d['info_value_text'])[0]['payment_plan']]
            
            if len(sc_dict) != 0 and len(group_list) >= 2:
                group_list.remove(sc_dict[0])
                if 'not' not in json.loads(sc_dict[0]['info_value_text'])[0]['payment_plan'][0]:
                    condition_plans = json.loads(sc_dict[0]['info_value_text'])[0]['payment_plan']
                else:
                    plans_excluded = re.sub('not','',json.loads(sc_dict[0]['info_value_text'])[0]['payment_plan'][0])
                    if plans_excluded in all_plans:
                        all_plans.remove(plans_excluded)
                    condition_plans = all_plans

                group_list = [{**item, 'info_sup_text': ((item['info_sup_text'] or '') + '_plan').lstrip('_'), 'info_value_text':json.dumps(condition_plans) if item['info_value_text'] is None else 
                                    json.dumps([condition_plans, json.loads(item['info_value_text'])
                                        if item['info_value_text'] is not None and re.search(r'[\[\]]', item['info_value_text'])
                                        else [ item['info_value_text']]
                                    ])
                                } 
                                if item['info_id'] not in ['specific_condition', 'specific_condition_na'] else item for item in group_list]
                
                for item in group_list:
                    subset_dict = {key: item[key] for key in ['info_id', 'info_text', 'info_value', 'srpe_dev_doc_remark_id', 'cond_id']}
                    original_dict_index = next((i for i, d in enumerate(result_list) if all(item in d.items() for item in subset_dict.items())), None)
                    if original_dict_index is not None:
                        result_list[original_dict_index] = item
        
        
        ## handle either or benefit case
        grouped_by_pair_id = defaultdict(list)
        for index, d in enumerate(result_list):
            if d["operation_pair_id"] is None:
                grouped_by_pair_id[None].append(d)
            else:
                grouped_by_pair_id[d["operation_pair_id"]].append((index,d))
        
        grouped_by_pair_id = dict(grouped_by_pair_id)
        for key, value in grouped_by_pair_id.items():
            if key is not None:
                upload_item = {"srpe_dev_doc_id":doc_id,
                               "operation_type":OPERATION_TYPE_OR}
                srpe_dev_doc_remark_info_ops_id = self.rt_db_connector.upload_pair_benefit_info([upload_item],
                                                                                                SrpeDevDocRemarkInfoOps, 
                                                                                                [doc_id])
                for item in value:
                    result_list[item[0]].update({"srpe_dev_doc_remark_info_ops_id": srpe_dev_doc_remark_info_ops_id})
        
        
        
        
        for index, result_ele in enumerate(result_list):
            if result_ele['regex_code'] in ['RM_ML_01', 'RM_ML_02', 'RM_ML_03', 'RM_ML_04', 'RM_ML_05']:
                payment_plan_value = next((d['info_value'] for d in result_list if d['srpe_dev_doc_remark_id'] == result_ele['parent_srpe_dev_doc_remark_id'] and d['info_id'] in ['fst_mr_loan','snd_mr_loan']), None)
                if payment_plan_value:
                    del result_list[index]
            
            if result_ele['regex_code'] in ['RM_ML_03', 'RM_ML_04', 'RM_ML_05']:
                target_value = next((d['info_value'] for d in result_list if d['srpe_dev_doc_remark_id'] == result_ele['srpe_dev_doc_remark_id'] and d['regex_code'] in ['RM_ML_01','RM_ML_02']), None)
                if target_value:
                    del result_list[index]
        
           
        for index, result_ele in enumerate(result_list):
            # add back 'early_settlement_start' if not mention in the para
            if result_ele['regex_code'] in ['RM_CR_49',
                                            'RM_CR_50',
                                            'RM_CR_51',
                                            'RM_CR_56',
                                            'RM_CR_59',
                                            'RM_CR_60',
                                            'RM_CR_62',
                                            'RM_CR_63'] and result_ele['info_id'].startswith('settlement_period_end'):
                dict_to_copy = result_list[index].copy()
                if not result_ele['info_id'].endswith('unit'):
                    dict_to_copy.update({'info_id':'settlement_period_start',
                                        'info_value': float(0)
                                        })
                else:
                    dict_to_copy.update({'info_id':'settlement_period_start_unit',
                                        'info_value': float(0)
                                        }) 
                result_list.append(dict_to_copy)  
            
            # handle discount, stamp duty and cash rebate inside payment plan paragraph     
            if dev_id in [9265,7306,9826,1225]:
                if result_ele['payment_term'] is not None and \
                    result_ele['info_id'] in ['other_im_discount', 'stamp_duty', 'cash_rebate'] and \
                    result_ele['info_sup_text'] is None:
                        result_ele['info_sup_text'] = ((result_ele['info_sup_text'] or '') + '_plan').lstrip('_')
                        result_ele['info_value_text'] = json.dumps([result_ele['payment_term']])
                        result_list[index] = result_ele
                
                del result_list[index]['payment_term']
            
            else:
                del result_list[index]['payment_term']
                
             
                                      
        for idx, ele in enumerate(result_list):
            del result_list[idx]['operation_pair_id']
            del result_list[idx]['parent_srpe_dev_doc_remark_id']
            

        ## data type validation
        for index, data in enumerate(result_list):
            try:
                PL_Remark_Model.model_validate(data, strict = True)
                
                if data['regex_code']: 
                    if data['info_id'] == 'specific_condition' or data['regex_code'].endswith(('unit', 'un')):
                        loaded_data = json.loads(data['info_value_text'])
                        Con_Field_Model.model_validate(loaded_data[0], strict = True)
    
            except Exception as err:
                err_msg = err
                err_traceback = traceback.format_exc()
        
                self.logger.error(f'Error: data_input -- index {index} fail because {err_msg}')
                self.logger.error(f'Traceback: {err_traceback}')
  
        try:
            srpe_dev_doc_ids = []
            for item in remark_value_to_parse:
                if item['srpe_dev_doc_id'] not in srpe_dev_doc_ids:
                    srpe_dev_doc_ids.append(item['srpe_dev_doc_id'])
                    
            upload_remark_info = self.rt_db_connector.upload_remark_info(result_list,SrpeDevDocRemarkInfo,SrpeDevDocRemark,SrpeDevDocRemarkInfoUnit,srpe_dev_doc_ids)
            
        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()
    
            self.logger.error(f'Error: {err_msg}')
            self.logger.error(f'Traceback: {err_traceback}')
 
        return result_list