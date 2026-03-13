import re
import json
import itertools
import ast
import copy
import logging
import utils.logging_setup as logging_setup
from utils.set_common_field_pl_remark_parser import *
from utils.unit_parser import pl_remark_floor_transform

import sys
import traceback
from providers.srpe_orm import *
from providers.constants import *
from utils.others import *
from utils.date_formatter import *
from word2number import w2n


class PlRemarkInfoExpanderV2():
    def __init__(self, rt_db_connector, value_table, value_info, remark_value, value_unit, doc_ids, batch_id, regexs):
        self.logger = logging.getLogger(__name__)
        logging_setup.setup_logging()
        self.rt_db_connector = rt_db_connector
        self.value_table = value_table
        self.value_unit = value_unit
        self.value_info = value_info
        self.remark_value = remark_value
        self.doc_ids = doc_ids
        self.batch_id = batch_id
        self.regexs = regexs
        self.updated_items_info_temp = {"srpe_dev_doc_remark_info_id": None,
                                        "srpe_dev_doc_remark_id": None,
                                        "block": None,
                                        "flat": None,
                                        "floor": None}

    def run_expander(self):
        func_name = sys._getframe().f_code.co_name
        try:
            self.main_expander(self.value_info, self.value_table, self.value_unit, self.remark_value, self.doc_ids, self.regexs)

        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()
            
            self.logger.error(f'{func_name}: Error: {err_msg}')
            self.logger.error(f'{func_name}: Traceback: {err_traceback}') 

    
    def process_units(self, group_type, loaded_unit_sc, value, value_unit, remark_value, not_applicable, unit_type_source_list):
        def add_results(keys_list, elements_list):
            results = []
            modified_elements_list = generate_full_unit_info(elements_list)
            results = [dict(zip(keys_list, value)) for value in modified_elements_list]
            
            return results

        def handle_remark_addition(remark_id, remark_info_id, pid, results, group_type):
            if not_applicable:
                return add_remark_id_and_remark_info_id_na(remark_id, remark_info_id, pid, results, value_unit, group_type)
            else:
                return add_remark_id_and_remark_info_id(remark_id, remark_info_id, pid, results, value_unit, group_type)

        group_type_actions = {
            'gp1': lambda: add_results(['flat'], loaded_unit_sc['unit']),
            'gp2': lambda: add_results(['floor'], loaded_unit_sc['floor']),
            'gp3': lambda: add_results(['unit_type'], loaded_unit_sc['unit_type']),
            'gp4': lambda: add_results(['flat_appx'], loaded_unit_sc['symbol']),
            'gp5': lambda: add_results(['saleable_area_ft'], loaded_unit_sc['area']),
            'gp6': lambda: add_results(['unit_type', 'saleable_area_ft'], [loaded_unit_sc['unit_type'], loaded_unit_sc['area']]),
            'gp7': lambda: add_results(['flat', 'block'], [loaded_unit_sc['unit'], loaded_unit_sc['tower']]),
            'gp8': lambda: add_results(['flat', 'floor'], [loaded_unit_sc['unit'], loaded_unit_sc['floor']]),
            'gp9': lambda: add_results(['flat', 'floor', 'block'], [loaded_unit_sc['unit'], loaded_unit_sc['floor'], loaded_unit_sc['tower']]),
            'gp10': lambda: add_results(['saleable_area_ft', 'flat', 'floor', 'block'], [loaded_unit_sc['area'], loaded_unit_sc['unit'], 
                                                                                         loaded_unit_sc['floor'], loaded_unit_sc['tower']])
        }

        result = []
        
        if group_type in ['gp3', 'gp6']:
            result = [d1 for d1 in value_unit for d2 in unit_type_source_list if d1.get('block') == d2.get('block') and d1.get('floor') == d2.get('floor') and d1.get('flat') == d2.get('flat') and d2['bedroom'] == loaded_unit_sc['unit_type'][0]]
            if group_type == 'gp6':
                result = filter_unit_by_area(loaded_unit_sc['area'],result)
                
        elif group_type in ['gp5']:
            result = filter_unit_by_area(loaded_unit_sc['area'], value_unit)
        
        elif group_type in ['gp9']:
            floor_info = loaded_unit_sc['floor']
            for index, info in enumerate(floor_info):
                floor_info[index] = ','.join(pl_remark_floor_transform(info))
            
            result = generate_unit_combinations(loaded_unit_sc['unit'], loaded_unit_sc['floor'], loaded_unit_sc['tower'])
        
        elif group_type in ['gp10', 'gp11']:
            floor_info = loaded_unit_sc['floor']
            for index, info in enumerate(floor_info):
                floor_info[index] = ','.join(pl_remark_floor_transform(info))
            
            result_set1 = generate_unit_combinations(loaded_unit_sc['unit'], loaded_unit_sc['floor'], loaded_unit_sc['tower'])
            result_set2 = filter_unit_by_area(loaded_unit_sc['area'], value_unit)
            
            if group_type == 'gp10':
                result.extend(itertools.chain(result_set1, result_set2))
            elif group_type == 'gp11':
                intersection = [d for d in result_set1 if all(d[key] == d2[key] for d2 in result_set2 for key in ['keys'])]
             

        else:
            result = group_type_actions.get(group_type, lambda: [])()
        
        if result:
            matched_units_list = []
            matched_units = handle_remark_addition(value['srpe_dev_doc_remark_id'], value['srpe_dev_doc_remark_info_id'], value['pid'], result, group_type)
            if matched_units:
                related_remark_text = next((item['para_text'] for item in remark_value if item['srpe_dev_doc_remark_id'] == value['srpe_dev_doc_remark_id']), None)
                except_unit_pattern = re.search(r'except for Unit (?P<unit>[A-Z]) on (?P<floor>[0-9]+)(?:st|nd|rd) Floor',  related_remark_text, re.IGNORECASE)
                if except_unit_pattern:
                    except_unit = except_unit_pattern.groupdict()
                    matched_units = [d for d in matched_units if not (d['flat'] == except_unit['unit'] and d['floor'] == except_unit['floor'])]
                matched_units = [dict(t) for t in {tuple(d.items()) for d in matched_units}]
                matched_units_list.extend(matched_units)
            
            return copy.deepcopy(matched_units_list)
        else:
            return None
    
    def assgin_info_value_text(self, dicts):
        grouped_data = itertools.groupby(dicts, key=lambda x: (x['srpe_dev_doc_remark_id']))
        output_list = []
        for key, group in grouped_data:
            group_list = list(group)
            
            if len(group_list) == 3 and 'cash_rebate_unit' in [item['info_id'] for item in group_list]:
                output = []
                for entry in group_list:
                    if entry['info_id'] == 'cash_rebate_unit':
                        cash_rebate_entry = entry
                    elif entry['info_id'] == 'specific_condition_unit':
                        # Create a new entry based on cash_rebate_unit
                        new_entry = cash_rebate_entry.copy()
                        new_entry['info_value_text'] = entry['info_value_text']
                        output.append(new_entry)
                output_list.extend(output)
            
            else:
                # Find the info_value_text for specific_condition_unit
                specific_condition_value = next((item['info_value_text'] for item in group_list if item['info_id'] == 'specific_condition_unit'), None)

                # Update other dictionaries' info_value_text
                if specific_condition_value is not None:
                    for item in group_list:
                        if item['info_id'] != 'specific_condition_unit':
                            item['info_value_text'] = specific_condition_value
            
                output_list.extend(group_list)
        
        return output_list

    def remark_info_expander(self, value_info, value_unit, remark_value, doc_ids):
        result_list = []
        
        filtered_value_info = [d for d in value_info if d['info_id'].endswith('unit') or d['info_id'].endswith('un')]
        filtered_value_info = self.assgin_info_value_text(filtered_value_info)
        filtered_value_info = [d for d in filtered_value_info if d['info_id'] != 'specific_condition_unit']
        for value in filtered_value_info:
            not_applicable = True if json.loads(value['info_value_text'])[0] == 'not' else False
            loaded_unit_sc = json.loads(value['info_value_text'])[-1]
            unit_type_source_list = self.rt_db_connector.fetch_unit_type_list(value['pid'],'')
            result = None
            
            #gp1. only flat/unit
            #gp2. only floor
            #gp3. only bedroom type
            #gp4. only symbol
            #gp5. only area
            #gp6. unit type and area
            #gp7. unit and tower
            #gp8. unit and floor
            #gp9. unit, floor and tower
            #gp10. area, unit, floor and tower
            gp_type = classify_group(loaded_unit_sc)
            result = self.process_units(gp_type,loaded_unit_sc,value,value_unit, remark_value, not_applicable,unit_type_source_list)
            
            if result:
                result_list.extend(copy.deepcopy(result))
            
        return result_list
    
    def unit_table_expander(self, tables, value_unit, doc_ids, regexs):
        cash_rebate_regx = self.get_regex_by_info_id(regexs, 'cash_rebate')
        other_im_discount_regx = self.get_regex_by_info_id(regexs, 'other_im_discount')

        unit_type_source_list = self.rt_db_connector.fetch_unit_type_list(tables[0]['pid'], '')

        without_info_value = ['UNIT_BLOCK_FLOOR_FLAT_01', 'UNIT_FLOOR_FLAT_01', 'UNIT_BLOCK_FLAT_01', 'UNIT_BLOCK_FLAT_01_WITH_REF']
        with_info_value = [
            'UNIT_BLOCK_FLOOR_FLAT_01_PERCENT', 'FLAT_TYPE_01_PERCENT', 'FLAT_TYPE_02_PERCENT', 'UNIT_BLOCK_FLOOR_FLAT_01_CASH',
            'UNIT_BLOCK_FLAT_01_PERCENT', 'FLAT_TYPE_01_CASH', 'FLAT_TYPE_02_CASH', 'UNIT_FLOOR_FLAT_01_PERCENT', 'FLAT_TYPE_01', 'FLAT_TYPE_02'
        ]
        na_unit_info_type = ['UNIT_BLOCK_FLOOR_FLAT_01_NA', 'UNIT_FLOOR_FLAT_01_NA', 'UNIT_BLOCK_FLAT_01_NA', 'UNIT_BLOCK_FLAT_01_WITH_REF_NA']

        unit_type_pair = self.define_unit_type_pairs()

        result_list = []

        for table in tables:
            results = None
            table_value = self.parse_table_value(table)
            if table['data_type_regex_code'] in without_info_value and table['info_value'] is not None and table['regex_code'].startswith('PARA_BPP'):
                results = self.process_payment_discount(table, table_value, value_unit)
                result_list.extend(copy.deepcopy(results))
            
            elif table['data_type_regex_code'] in without_info_value and (table['info_value'] is not None or table['info_value'] is None):
                results = self.process_without_info_value_table(table, table_value, value_unit)
                except_units = []
                except_units_dict = {}
                if 'Except' in table_value[0][-1]:
                    except_units = [json.loads(unit[-1]) for unit in table_value[1:] if unit[-1] != '@']
                    if except_units and results:
                        distinct_except_units = []
                        for sublist in except_units:
                            for item in sublist:
                                if item not in distinct_except_units:
                                    distinct_except_units.append(item)        
                        distinct_except_units.insert(0, table_value[0][0:3])      
                        cleased_except_units = expand_floor_units(distinct_except_units)      
                        filtered_results = [d for d in results if not any(d2.items() <= d.items() for d2 in cleased_except_units)]
                        results = filtered_results
                    
                related_texts = self.rt_db_connector.fetch_remark_table_related_text_price_list(table['srpe_dev_doc_remark_id'])
                na_unit_matchs = list(re.finditer(PL_UNIT_INFO_EXCLUDE_KW, related_texts[0]['para_text'], re.IGNORECASE))
                na_unit_info_list = []
                if na_unit_matchs:
                    for na_unit in na_unit_matchs:
                        na_unit_info = {}
                        na_unit_info['flat'] = na_unit['flat']
                        na_unit_info['floor'] = na_unit['floor']
                        na_unit_info_list.append(na_unit_info)
                if na_unit_info_list and results:
                    results = [d1 for d1 in results if not any(d2.items() <= d1.items() for d2 in na_unit_info_list)]
                    
                
                suffix_to_add = 'other_im_discount_un' if table['info_id'] == 'other_im_discount' else f"{table['info_id']}_unit"
                update_info_id = self.rt_db_connector.update_info_id_in_remark_for_table(table['srpe_dev_doc_remark_info_id'], suffix_to_add)
                if results:
                    result_list.extend(copy.deepcopy(results))

            elif table['data_type_regex_code'] in with_info_value and table['info_value'] is None:
                benefit_type = table_value[0][-1]  # Assume the first row contains the benefit type
                if check_keywords_in_string(PL_CASH_REBATE_KW, benefit_type):
                    results = self.process_cash_rebate(table, table_value, cash_rebate_regx, unit_type_source_list, unit_type_pair, value_unit)
                    # result_list.extend(copy.deepcopy(results))
                elif 'Discount Amount' in benefit_type or ('Discount on the Price' in benefit_type and table['data_type_regex_code'].endswith('CASH')):
                    results = self.process_oth_disc_offer(table, table_value, unit_type_source_list, unit_type_pair, value_unit)
                else:
                    results = self.process_other_im_discount(table, table_value, other_im_discount_regx, unit_type_source_list, unit_type_pair,value_unit)
            
            elif table['data_type_regex_code'] in na_unit_info_type:
                na_unit_info_list = expand_floor_units(table_value)
                filter_unit_info = [d1 for d1 in value_unit if not any(d2.items() <= d1.items() for d2 in na_unit_info_list)]
                results = add_remark_id_and_remark_info_id(table['srpe_dev_doc_remark_id'], table['srpe_dev_doc_remark_info_id'], table['pid'], filter_unit_info, value_unit)
                if results:
                    result_list.extend(copy.deepcopy(results))
                
        return result_list

    def get_regex_by_info_id(self, regexs, info_id):
        return [d for d in regexs if d.get('info_id') == info_id]

    def define_unit_type_pairs(self):
        return {
            'studio': [{'bedroom': 0}],
            'one-bedroom': [{'bedroom': 1}],
            '1 bedroom': [{'bedroom': 1}],
            'two-bedroom': [{'bedroom': 2}],
            '2 bedrooms': [{'bedroom': 2}],
            'three-bedroom': [{'bedroom': 3}],
            '3 bedrooms': [{'bedroom': 3}],
            '3-bedroom': [{'bedroom': 3}],
            'studio and one-bedroom': [{'bedroom': 0}, 
                                       {'bedroom': 1}],
            'studio and one-bedroom without store room': [{'bedroom': 0}, 
                                                          {'bedroom': 1, 'store_room':0}],
            'studio & 1 bedroom': [{'bedroom': 0}, 
                                   {'bedroom': 1}],
            'studio and 1 bedroom': [{'bedroom': 0}, 
                                     {'bedroom': 1}],
            'one-bedroom with store room, two-bedroom and two-bedroom with store room': [{'bedroom': 1, 'store_room': 1}, 
                                                                                         {'bedroom': 2, 'store_room': 0}, 
                                                                                         {'bedroom': 2, 'store_room': 1}],
            'one-bedroom with store room and two-bedroom': [{'bedroom': 1, 'store_room': 1}, 
                                                            {'bedroom': 2}],
            'one-bedroom with store room': [{'bedroom': 1, 'store_room': 1}],
            '2 bedroom and 2 bedroom with store': [{'bedroom': 2, 'store_room': 0}, 
                                                   {'bedroom': 2, 'store_room': 1}],
            '3 bedroom and 3 bedroom with store': [{'bedroom': 3, 'store_room': 0}, 
                                                   {'bedroom': 3, 'store_room': 1}]
        }

    def parse_table_value(self, table):
        if table['data_type'] == 'json':
            return json.loads(table['para_text'])['table_dict']
        elif table['data_type'] == 'list':
            return ast.literal_eval(table['para_text'])

    def process_without_info_value_table(self, table, table_value, value_unit):
        return_results = None
        return_results = expand_floor_units(table_value)
        return_results = add_remark_id_and_remark_info_id(
            table['srpe_dev_doc_remark_id'], table['srpe_dev_doc_remark_info_id'], table['pid'], return_results, value_unit
        )
        return return_results

    def process_cash_rebate(self, table, table_value, cash_rebate_regx, unit_type_source_list, unit_type_pair, value_unit):
        # Implementation of cash rebate processing
        # This should include matching regex, setting fields, and adding remark IDs
        results = {'unit_info':[],
                   'parsed_result_info':[]}
        for item in table_value[1:]:
            for reg in cash_rebate_regx:
                match = re.findall(reg['regex'], item[-1], re.IGNORECASE)
                if match:                  
                    parsed_result = set_common_fields_cash_rebate('cash_rebate_unit', table, reg, match)
                    filtered_parsed_result = {k: v for k, v in parsed_result.items() if k not in {'operation_pair_id', 'payment_term', 'parent_srpe_dev_doc_remark_id'}}
                    results['parsed_result_info'].append(filtered_parsed_result)
                    if table['data_type_regex_code'].startswith('FLAT_TYPE'):
                        unit_type_matched = unit_type_pair.get(re.sub(r'[^\x00-\x7F]+', '', item[0], re.IGNORECASE).lower().replace('\n', ''))
                        common_units = [d1 for d1 in unit_type_source_list for d2 in unit_type_matched if d2.items() <= d1.items()]
                        filtered_common_units = [d1 for d1 in value_unit for d2 in common_units if d1.get('block') == d2.get('block') and d1.get('floor') == d2.get('floor') and d1.get('flat') == d2.get('flat')]
                        filtered_common_units = [dict(t) for t in {tuple(sorted(d.items())) for d in filtered_common_units}]
                        filtered_common_units = [{key: d[key] for key in ['block', 'flat', 'floor'] if key in d} for d in filtered_common_units]
                        for ele in filtered_common_units:
                            ele['srpe_dev_doc_remark_id'] = table['srpe_dev_doc_remark_id']
                        results['unit_info'].append(filtered_common_units)
                    else:
                        clean_units_info = expand_floor_units([sublist[:-1] for sublist in [table_value[0], item]])
                        for ele2 in clean_units_info:
                            ele2['srpe_dev_doc_remark_id'] = table['srpe_dev_doc_remark_id']
                        results['unit_info'].append(clean_units_info)
        
        if results['unit_info'] != [] and results['parsed_result_info'] != []:                          
            upload_record = self.rt_db_connector.upload_unit_info_record(results)
                            
        return results

    def process_other_im_discount(self, table, table_value, other_im_discount_regx, unit_type_source_list, unit_type_pair, value_unit):
        results = {'unit_info':[],
                   'parsed_result_info':[]}
        for item in table_value[1:]:
            for reg in other_im_discount_regx:
                match = re.findall(reg['regex'], item[-1], re.IGNORECASE)
                if match:
                    if re.search(r'-[0-9\.]{1,}%', item[-1]):
                        match[0] = '-'+match[0]
                    parsed_result = set_common_fields_other_im_discount('other_im_discount_un', table, reg, match)
                    filtered_parsed_result = {k: v for k, v in parsed_result.items() if k not in {'operation_pair_id', 'payment_term',                  
                                                                                                  'parent_srpe_dev_doc_remark_id'}}
                    results['parsed_result_info'].append(filtered_parsed_result)
                    if table['data_type_regex_code'].startswith('FLAT_TYPE'):
                        unit_type_matched = unit_type_pair.get(re.sub(r'[^\x00-\x7F]+', '', item[0], re.IGNORECASE).lower().replace('\n', ''))
                        common_units = [d1 for d1 in unit_type_source_list for d2 in unit_type_matched if d2.items() <= d1.items()]
                        filtered_common_units = [d1 for d1 in value_unit for d2 in common_units if d1.get('block') == d2.get('block') and d1.get('floor') == d2.get('floor') and d1.get('flat') == d2.get('flat')]
                        filtered_common_units = [{key: d[key] for key in ['block', 'flat', 'floor'] if key in d} for d in filtered_common_units]
                        for ele in filtered_common_units:
                            ele['srpe_dev_doc_remark_id'] = table['srpe_dev_doc_remark_id']
                        results['unit_info'].append(filtered_common_units)
                    else:
                        clean_units_info = expand_floor_units([sublist[:-1] for sublist in [table_value[0], item]])
                        common_units = [d2 for d1 in clean_units_info for d2 in value_unit if d1.items() <= d2.items()]
                        filtered_common_units = [{k: d[k] for k in ['block','flat','floor']} for d in common_units]
                        for ele2 in filtered_common_units:
                            ele2['srpe_dev_doc_remark_id'] = table['srpe_dev_doc_remark_id']
                        results['unit_info'].append(filtered_common_units)
                    break
        
        if results['unit_info'] != [] and results['parsed_result_info'] != []:                          
            upload_record = self.rt_db_connector.upload_unit_info_record(results)
            
        return results
    
    def process_oth_disc_offer(self, table, table_value, unit_type_source_list, unit_type_pair, value_unit):
        results = {'unit_info':[],
                   'parsed_result_info':[]}
        reg = r'(?:\$|)([0-9,]+(?:\.[0-9]{2})?)' ## this is an special case handling
        specific_payment_plan = json.loads(table['info_value_text'])[0] if table['info_value_text'] else None
        table_desc = f"{table['para_text']}" if table['para_text'] else None
        furniture_discout_pattern = re.search(r'unit type.*discount on the price', table_desc, re.IGNORECASE)
        for item in table_value[1:]:
            match = re.findall(reg, item[-1], re.IGNORECASE)
            if match:
                parsed_result = {
                'info_id': 'oth_disc_offer_unit',
                'info_text': table['bullet_id'],
                'info_value': float(match[0].replace(',','')),
                'operation_pair_id': None,
                'info_value_text': None,
                'info_sup_text': 'furniture_subsidy' if furniture_discout_pattern else None,
                'regex_code': None,
                'value_based': 'cash',
                'srpe_dev_doc_remark_id': table['srpe_dev_doc_remark_id'],
                'payment_term': table['payment_term'],
                'parent_srpe_dev_doc_remark_id': table['parent_srpe_dev_doc_remark_id']
                }
                
                if specific_payment_plan:
                    parsed_result['info_sup_text'] = parsed_result['info_sup_text'] + '_plan' if parsed_result['info_sup_text'] else 'plan'
                    parsed_result['info_value_text'] = str(specific_payment_plan['payment_plan'])
                                
                filtered_parsed_result = {k: v for k, v in parsed_result.items() if k not in {'operation_pair_id', 'payment_term',                  
                                                                                                'parent_srpe_dev_doc_remark_id'}}
                results['parsed_result_info'].append(filtered_parsed_result)
            
                if table['data_type_regex_code'].startswith('FLAT_TYPE'):
                    unit_type_matched = unit_type_pair.get(re.sub(r'[^\x00-\x7F]+', '', item[0], re.IGNORECASE).lower().replace('\n', ''))
                    common_units = [d1 for d1 in unit_type_source_list for d2 in unit_type_matched if d2.items() <= d1.items()]
                    filtered_common_units = [d1 for d1 in value_unit for d2 in common_units if d1.get('block') == d2.get('block') and d1.get('floor') == d2.get('floor') and d1.get('flat') == d2.get('flat')]
                    filtered_common_units = [{key: d[key] for key in ['block', 'flat', 'floor'] if key in d} for d in filtered_common_units]
                    for ele in filtered_common_units:
                        ele['srpe_dev_doc_remark_id'] = table['srpe_dev_doc_remark_id']
                    results['unit_info'].append(filtered_common_units)
                else:
                    clean_units_info = expand_floor_units([sublist[:-1] for sublist in [table_value[0], item]])
                    for ele2 in clean_units_info:
                        ele2['srpe_dev_doc_remark_id'] = table['srpe_dev_doc_remark_id']
                    results['unit_info'].append(clean_units_info)
            
        
        if results['unit_info'] != [] and results['parsed_result_info'] != []:                          
            upload_record = self.rt_db_connector.upload_unit_info_record(results)
            
        return results
        
    
    def process_payment_discount(self, table, table_value, value_unit):
        results = []
        update_info_id = self.rt_db_connector.update_info_id_in_remark_for_table(table['srpe_dev_doc_remark_info_id'], 'payment_discount_unit')
        clean_units_info = expand_floor_units(table_value)
        match_results = add_remark_id_and_remark_info_id(table['srpe_dev_doc_remark_id'], table['srpe_dev_doc_remark_info_id'], table['pid'],clean_units_info, value_unit)
        if match_results:
            results.extend(match_results)
        return copy.deepcopy(results)
    
    def get_remark_info_id(self, parsed_result, table):
        value_info_base = self.rt_db_connector.fetch_remark_info_price_list_v2(self.batch_id, None, self.doc_ids)
        filtered_parsed_result = {k: v for k, v in parsed_result.items() if k not in {'operation_pair_id', 'payment_term', 'parent_srpe_dev_doc_remark_id'}}
        srpe_dev_doc_ids = [table['srpe_dev_doc_id']]
        filtered_value_info = [
                                {key: d[key] for key in filtered_parsed_result if key in d}
                                for d in value_info_base
                                ]
        filtered_value_info.extend([filtered_parsed_result])
        remark_info_id = self.rt_db_connector.upload_remark_info(filtered_value_info, SrpeDevDocRemarkInfo, SrpeDevDocRemark, SrpeDevDocRemarkInfoUnit, srpe_dev_doc_ids)

        return copy.deepcopy(remark_info_id)
    
    def main_expander(self, value_info, value_table, value_unit, remark_value, doc_ids, regexs):
        if value_table:
            result_one = self.unit_table_expander(value_table, value_unit, doc_ids, regexs)
        else:
            result_one = []
        result_two = self.remark_info_expander(value_info, value_unit, remark_value, doc_ids)
        
        if result_one:
            srpe_dev_doc_remark_id_list =  [entry['srpe_dev_doc_remark_id'] for entry in result_one]
            keys_to_extract = ['block', 'flat', 'floor', 'srpe_dev_doc_remark_id', 'srpe_dev_doc_remark_info_id']
            values_to_upload = [{key: entry.get(key, None) for key in keys_to_extract} for entry in result_one]
            upload_table_expander_item = self.rt_db_connector.upload_remark_table_expander_info(values_to_upload, SrpeDevDocRemarkInfoUnit, srpe_dev_doc_remark_id_list)
        
        if result_two:
            srpe_dev_doc_remark_id_list =  [entry['srpe_dev_doc_remark_id'] for entry in result_two]
            keys_to_extract = ['block', 'flat', 'floor', 'srpe_dev_doc_remark_id', 'srpe_dev_doc_remark_info_id']
            values_to_upload = [{key: entry.get(key, None) for key in keys_to_extract} for entry in result_two]
            upload_table_expander_item = self.rt_db_connector.upload_remark_table_expander_info(values_to_upload, SrpeDevDocRemarkInfoUnit, srpe_dev_doc_remark_id_list)


            
            
        

                        
