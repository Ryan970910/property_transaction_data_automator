import re
import json
import itertools
import ast
import logging
import utils.logging_setup as logging_setup

import sys
import traceback
from providers.srpe_orm import *
from utils.others import *
from utils.unit_parser import pl_remark_floor_transform
from utils.date_formatter import *


class PlRemarkInfoExpander():
    def __init__(self, rt_db_connector, value_table, value_info, value_unit, doc_ids):
        self.logger = logging.getLogger(__name__)
        logging_setup.setup_logging()
        self.rt_db_connector = rt_db_connector
        self.value_table = value_table
        self.value_unit = value_unit
        self.value_info = value_info
        self.doc_ids = doc_ids
        self.updated_items_info_temp = {"srpe_dev_doc_remark_info_id": None,
                                        "srpe_dev_doc_remark_id": None,
                                        "block": None,
                                        "flat": None,
                                        "floor": None}

        
            
    def run_expander(self):
        func_name = sys._getframe().f_code.co_name
        try:
            self.remark_info_expander(self.value_table, self.value_info, self.value_unit, self.doc_ids)

        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()

            if err_msg.args[0] == 'list index out of range':
                self.logger.error(f'{func_name}: Error: Part 2 is empty, the function can not resolve the corresponding unit')

            else:    
                self.logger.error(f'{func_name}: Error: {err_msg}')
                self.logger.error(f'{func_name}: Traceback: {err_traceback}')
    
    def remark_info_expander(self, value_table, value_info, value_unit, doc_ids):
        updated_items_info_list_a = []
        srpe_dev_doc_remark_ids_a = []
        updated_items_info_list_na = []
        srpe_dev_doc_remark_ids_na = []
        
        
        for key, item in value_info.items():
            for ele in item:
                if ele['info_sup_text'] == 'plan' and ele['regex_code'] == 'RM_CR_47':
                    ele['info_value_text'] = json.loads(ele['info_value_text'])[1][0]
        
        part_two_empty = False
        if len(value_unit) == 0:
            part_two_empty = True
        
        if len(value_table) != 0:
            merged_dict = {}
            
            for key, value in value_table.items():
                merged_dict.setdefault(key, []).append(value)
            
            for key, value in value_unit.items():
                merged_dict.setdefault(key, []).append(value)
                
            for key, value in merged_dict.items():
                updated_data = []
                key_values = set()

                # for index, ele in enumerate(value[0]):
                #     if ele['data_type'] == 'json' and json.loads(ele['para_text'])['ref'] is not None:
                #         ref_type = ' '.join(json.loads(ele['para_text'])['ref'].split()[:2]).lower()
                #         target_info = next(((d['info_value'],d['srpe_dev_doc_remark_info_id']) for d in next(iter(value_info.items()))[1] if d['info_value_text'] == ref_type), None)
                #         if target_info:
                #             ele['info_value'] = target_info[0]
                #             ele['srpe_dev_doc_remark_info_id'] = target_info[1]
                #             value[0][index] = ele
                
                for d in value[0]:    
                    d_key_values = tuple(d[key] for key in ['srpe_dev_doc_remark_id', 'srpe_dev_doc_remark_info_id', 'bullet_id', 'info_value'])
                    if d_key_values not in key_values:
                        updated_data.append(d)
                        key_values.add(d_key_values)
                
                value[0] = updated_data
                        
                for ele in value[0]:
                    remark_id = ele['srpe_dev_doc_remark_id']
                    data_type_regex_code = ele['data_type_regex_code']
                    data_type = ele['data_type']
                    related_texts = self.rt_db_connector.fetch_remark_table_related_text_price_list(remark_id)
                    info_id = ele['info_id']
                    remark_info_id = ele['srpe_dev_doc_remark_info_id']
                    if not any(info_id.endswith(suffix) for suffix in ('unit', 'un')) and not data_type_regex_code.startswith('CDATE'):
                        new_info_id = info_id + '_un' if info_id in ['other_im_discount'] else info_id + '_unit'
                        update_info_id = self.rt_db_connector.update_info_id_in_remark_for_table(remark_info_id, new_info_id)
                    
                    if not data_type_regex_code.endswith("NA"):
                        if ele['srpe_dev_doc_remark_id'] not in srpe_dev_doc_remark_ids_a:
                            srpe_dev_doc_remark_ids_a.append(ele['srpe_dev_doc_remark_id'])
                    else:
                        if ele['srpe_dev_doc_remark_id'] not in srpe_dev_doc_remark_ids_na:
                            srpe_dev_doc_remark_ids_na.append(ele['srpe_dev_doc_remark_id'])
                            
                    if ele['data_type_regex_code'].endswith("_NA"):
                        na_present = True
                        data_type_regex_code = ele['data_type_regex_code'][:-3]
                    else:
                        na_present = False
                        data_type_regex_code = ele['data_type_regex_code']

                    if ele['data_type'] != 'json':
                        value_list = ast.literal_eval(ele['para_text'])
                    else:
                        value_list = json.loads(ele['para_text'])['table_dict']
                        
                    if data_type_regex_code == REGEX_UNIT_BLOCK_FLOOR_FLAT_01:
                        value_list.pop(0)
                        value_list_na = [item[3] for item in value_list if len(item) > 3 and item[3] and item[3] != '@']
                        if len(value_list_na) != 0:
                            value_list_na = ast.literal_eval(value_list_na[0])
                        value_list = [[sublist[0]] + num.split(',') + [sublist[2]] for sublist in value_list for num in sublist[1].split(',')]
                        updated_value_list = []
                        for index, data in enumerate(value_list):
                            data[1] = data[1].replace('G', '0')
                            if '@' in data[1] and '@' not in data[2]:
                                if ',' in data[2]:
                                    target_unit_list = data[2].split(',')
                                else:
                                    target_unit_list = [data[2]]
                                target_block_list = [data[0]]
                                floor_range = list([d.get('floor') for d in value[1] if d.get('flat') in target_unit_list and 
                                                    d.get('block') in target_block_list])
                                floor_range = list(set(floor_range))

                            elif '@' in data[1] and '@' in data[2] and '@' not in data[0]:
                                target_block_list = [data[0]]
                                floor_range = list([d.get('floor') for d in value[1] if d.get('block') in target_block_list])
                            
                            else:
                                floor_range = pl_remark_floor_transform(data[1])
                            
                            if len(floor_range) != 0 and floor_range[0] == '0':
                                floor_range[0] = 'G'
                            
                            if ',' in data[2]:
                                data[2] =  data[2].split(',')     
                                full_info = [list(map(str, x)) for x in itertools.product([data[0]], floor_range, data[2])]  
                            elif '@' in data[0]:
                                data[0] = None
                                full_info = [list(map(str, x)) for x in itertools.product([data[0]], floor_range, [data[2]])] 
                                full_info = [[None if item == 'None' else item for item in sublist] for sublist in full_info]
                            elif '@' in data[1] and '@' in data[2] and '@' not in data[0]:
                                full_unit = list([d.get('flat') for d in value[1] if d.get('block') in target_block_list])
                                full_info = [list(map(str, x)) for x in itertools.product(target_block_list, floor_range, full_unit)] 

                            else:                     
                                full_info = [list(map(str, x)) for x in itertools.product([data[0]], floor_range, [data[2]])] 
                                
                            if len(value_list_na) != 0:
                                full_info_na = value_list_na[0]
                                full_info = [l for l in full_info if l != full_info_na]

                            updated_value_list.extend(full_info)    
                        
                        if not part_two_empty:           
                            common_result = [d for d in value[1] for item in updated_value_list if d.get('block') == item[0] and 
                                                d.get('floor') == item[1] and 
                                                d.get('flat') == item[2]]
                        else:
                            common_result = [{'block':inner[0], 'floor':inner[1], 'flat':inner[2]} for inner in updated_value_list]
                        
                        for item in common_result:
                            updated_items_info = self.updated_items_info_temp.copy()
                            updated_items_info['block'] = item['block']
                            updated_items_info['floor'] = item['floor']
                            updated_items_info['flat'] = item['flat']
                            updated_items_info['srpe_dev_doc_remark_info_id'] = ele['srpe_dev_doc_remark_info_id']
                            updated_items_info['srpe_dev_doc_remark_id'] = ele['srpe_dev_doc_remark_id']
                            
                            if not na_present:
                                updated_items_info_list_a.append(updated_items_info)
                            else:
                                updated_items_info_list_na.append(updated_items_info)
                    
                    elif data_type_regex_code == REGEX_UNIT_FLOOR_FLAT_01:
                        updated_data = value[1].copy() if not part_two_empty else []
                        value_list.pop(0)
                        value_list = [[num, elem] for item in value_list for num in item[0].split(',') for elem in item[1].split(',')]
                        pattern_na_unit = r'flat ([A-Z]) on the (\d+)(?:st|nd|rd|th) floor is not applicable to this offer'
                        # pattern_only_unit = r'flat ([A-Z]) on the (\d+)(?:st|nd|rd|th) floor is only applicable to this offer '
                        
                        na_unit_match = re.findall(pattern_na_unit, related_texts[0]['para_text'], re.IGNORECASE)
                        if len(na_unit_match) != 0:
                            na_unit_match = list(reversed(na_unit_match[-1]))
                        
                        # only_unit_match = re.findall(pattern_only_unit, related_texts[0]['para_text'], re.IGNORECASE)
                        # if len(only_unit_match) != 0:
                        #     only_unit_match = list(reversed(only_unit_match[-1]))
                        combined_result_empty_count = 0
                        for item in value_list:
                            if '-' in item[0]:
                                range_floor = list([d.get('floor') for d in value[1] if d.get('flat') == item[1]])
                                floor_range_info = re.findall(r'\d+', item[0])
                                start_floor = int(floor_range_info[0])
                                end_floor = int(floor_range_info[1])
                                expanded_range = [str(i) for i in range(start_floor, end_floor + 1)]
                                common_floors = set(range_floor).intersection(expanded_range)       
                                combined_result = [list(map(str, x)) for x in itertools.product(common_floors, item[1])]
                                for i in combined_result:
                                    updated_items_info = self.updated_items_info_temp.copy()
                                    updated_items_info['flat'] = i[1]
                                    updated_items_info['floor'] = i[0]
                                    updated_items_info['srpe_dev_doc_remark_info_id'] = ele['srpe_dev_doc_remark_info_id']
                                    updated_items_info['srpe_dev_doc_remark_id'] = ele['srpe_dev_doc_remark_id']
                                    
                                    if not na_present and i != na_unit_match:
                                        updated_items_info_list_a.append(updated_items_info)
                                    else:
                                        updated_items_info_list_na.append(updated_items_info)                          
                            else:
                                combined_result = [d for d in value[1] if d.get('floor') == item[0] and d.get('flat') == item[1]]
                                if len(combined_result) != 0:
                                    updated_items_info = self.updated_items_info_temp.copy()
                                    updated_items_info['floor'] = item[0]
                                    updated_items_info['flat'] = item[1]
                                    updated_items_info['srpe_dev_doc_remark_info_id'] = ele['srpe_dev_doc_remark_info_id']
                                    updated_items_info['srpe_dev_doc_remark_id'] = ele['srpe_dev_doc_remark_id']
                                
                                    if not na_present:
                                        updated_items_info_list_a.append(updated_items_info)
                                    else:
                                        updated_items_info_list_na.append(updated_items_info)
                                
                                else:
                                    combined_result_empty_count += 1
                            
                        if combined_result_empty_count == len(value_list) and na_present:
                            keys_to_keep = ['block', 'flat', 'floor']
                            updated_data = [{k: d[k] for k in keys_to_keep if k in d} for d in updated_data]
                            new_keys = {'srpe_dev_doc_remark_info_id': ele['srpe_dev_doc_remark_info_id'], 
                                        'srpe_dev_doc_remark_id': ele['srpe_dev_doc_remark_id']}
                            updated_data = [{**new_keys, **d} for d in updated_data]
                            updated_items_info_list_a.extend(updated_data)

                    elif data_type_regex_code == REGEX_UNIT_BLOCK_FLOOR_FLAT_01_CASH:
                        value_list.pop(0)
                        value_list = [sublist[:-1] + [float(sublist[-1].replace(',', ''))] for sublist in value_list]
                        target_list = next((sublist for sublist in value_list if ele['info_value'] in sublist), None)
                        combined_result = [d for d in value[1] if d.get('block') == target_list[0] 
                                                                and d.get('floor') == target_list[1]
                                                                and d.get('flat') == target_list[2]]
                        if len(combined_result) != 0:
                            for result in combined_result:
                                updated_items_info = self.updated_items_info_temp.copy()
                                updated_items_info['block'] = result.get('block')
                                updated_items_info['floor'] = result.get('floor')
                                updated_items_info['flat'] = result.get('flat')
                                updated_items_info['srpe_dev_doc_remark_info_id'] = ele['srpe_dev_doc_remark_info_id']
                                updated_items_info['srpe_dev_doc_remark_id'] = ele['srpe_dev_doc_remark_id']
                            
                                if not na_present:
                                    updated_items_info_list_a.append(updated_items_info)
                                else:
                                    updated_items_info_list_na.append(updated_items_info)

                        
        if len(value_info) != 0:
            merged_dict = {}
            sc = None
          
            for key, value in value_info.items():
                merged_dict.setdefault(key, []).append(value)
            
            for key, value in value_unit.items():
                merged_dict.setdefault(key, []).append(value)
                                        
            for key,value in merged_dict.items():
                doc_id = key
                value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['cond_id'] == d2['cond_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] == 'RM_ID_17' else d2 for d2 in value[0]]
                
                value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] in ['RM_ID_05','RM_CR_06','RM_SD_05','RM_PD_09','RM_PD_17','RM_ID_56'] else d2 for d2 in value[0]]
                
                # value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] == 'RM_CR_06' else d2 for d2 in value[0]]
                
                # value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] == 'RM_SD_05' else d2 for d2 in value[0]]
                
                # value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] == 'RM_PD_09' else d2 for d2 in value[0]]
                
                # value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] == 'RM_PD_17' else d2 for d2 in value[0]]
                
                value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] == 'RM_PP_01' and d2['info_id'] == 'payment_plan_unit' else d2 for d2 in value[0]]
                
                value[0] = [{**d2, 'info_value_text': next((d['info_value_text'] for d in value[0] if d['srpe_dev_doc_remark_id'] == d2['srpe_dev_doc_remark_id'] and d['cond_id'] == d2['cond_id'] and d['info_id'] == 'specific_condition'), d2['info_value_text'])} if d2['regex_code'] == 'RM_ID_31' and d2['info_id'] == 'payment_plan_unit' else d2 for d2 in value[0]]
                
                exclusion_unit_info_list = []
                unit_exclusion_list = [d for d in value[0] if d['regex_code'] in ['RM_SC_NA_01','RM_SC_NA_02','RM_SC_NA_04']]
                for unit_exl in unit_exclusion_list:
                    info_value_text = json.loads(unit_exl['info_value_text'])[1]
                    exclusion_unit_info = {}
                    exclusion_unit_info.update({
                                                "srpe_dev_doc_remark_id": unit_exl["srpe_dev_doc_remark_id"],
                                                "block": info_value_text['tower'][0] if info_value_text['tower'] else None,
                                                "flat": info_value_text['unit'][0] if info_value_text['unit'] else None,
                                                "floor": info_value_text['floor'][0] if info_value_text['floor'] else None})
                    exclusion_unit_info_list.append(exclusion_unit_info)

                for info in value[0]:
                    dev_id = info['dev_id']
                    if info['info_value_text'] and (info['info_id'] in ['cash_rebate_unit','other_im_discount_un', 
                                                                       'oth_disc_offer', 'payment_plan_unit',
                                                                       'payment_discount_unit','stamp_duty_unit',
                                                                       'oth_disc_offer_unit','settlement_period_end_unit',
                                                                       'settlement_period_start_unit',
                                                                       'oth_disc_offer_bef_discount_unit'] or info['regex_code'] in ['RM_SC_22','RM_SC_AND_03','RM_ID_31']):
                        pre_sc = json.loads(info['info_value_text'])
                        if len(pre_sc) >= 2 and pre_sc[0] != 'not':
                            sc = pre_sc[1]
                        elif len(pre_sc) >= 2 and pre_sc[0] == 'not':
                            sc = pre_sc
                        else:
                            sc = [pre_sc[0]]

                        pid = info['pid']
                                               
                        ## Applicable to all floor (tower is not empty)
                        ### '[{"payment_plan": null, "symbol": null, "unit": ["G"], "floor": null, "tower": ["1"], "unit_type": null, "period_end": null, "amount": [], "area": null, "percent": null}]'
                        if isinstance(sc[-1], dict):
                            filter_sc_no_floor = [d for d in sc if isinstance(d, dict) and not d['floor'] and (d['unit'] or d['tower'])]
                            if len(filter_sc_no_floor) != 0:
                                if info['srpe_dev_doc_remark_id'] not in srpe_dev_doc_remark_ids_a:
                                    srpe_dev_doc_remark_ids_a.append(info['srpe_dev_doc_remark_id'])
                                target_unit_list = filter_sc_no_floor[0]['unit']
                                target_block_list = filter_sc_no_floor[0]['tower']
                                
                                if target_block_list:
                                    for target_unit, target_block in zip(target_unit_list, target_block_list):
                                        flatten_value_unit = []
                                        if ',' in target_unit:
                                            target_unit = target_unit.split(', ')
                                                
                                        if ',' in target_block:
                                            target_block = target_block.split(', ')
                                            
                                        if any('/F' in item for item in target_unit):
                                            output_list = []
                                            for item in target_unit:
                                                if '(' in item:
                                                    name, floors = item.split(' (')
                                                    if 'to' in floors:
                                                        start, end = [int(x[:-2]) for x in floors.strip(')').split(' to ')]
                                                        output_list.append((name, list(range(start, end+1))))
                                                    else:
                                                        floor = int(floors[:-3])
                                                        output_list.append((name, [floor]))
                                                else:
                                                    output_list.append((item, ''))
                                            
                                            for item in output_list:
                                                group_unit = item[0] if item[0] else None
                                                group_floor = item[1] if item[1] else None
                                                sub_flatten_value_unit = [d for d in value[1] if (d.get('flat') == group_unit or d.get('flat') in group_unit) and 
                                                                          (d.get('block') == target_block or d.get('block') in target_block) and (group_floor is None or int(d.get('floor')) in group_floor)]
                                                flatten_value_unit.extend(sub_flatten_value_unit)
                                        else:
                                            flatten_value_unit = [d for d in value[1] if (d.get('flat') == target_unit or (d.get('flat') in target_unit if isinstance    (target_unit, list) else False)) and (d.get('block') == target_block or d.get('block') in target_block)]
                                        
                                        updated_data = value[1].copy() if not part_two_empty else [] # use for handling na unit
                                        for data in flatten_value_unit:
                                            full_data = {}
                                            full_data.update({
                                                            "srpe_dev_doc_remark_id": info["srpe_dev_doc_remark_id"],
                                                            "block": data['block'],
                                                            "flat": data['flat'],
                                                            "floor": data['floor']})
                                            if full_data in exclusion_unit_info_list:
                                                continue

                                            updated_items_info = self.updated_items_info_temp.copy()
                                            updated_items_info['flat'] = data['flat']
                                            updated_items_info['floor'] = data['floor']
                                            updated_items_info['block'] = data['block']
                                            updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                            updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                            if sc[0] != 'not':
                                                updated_items_info_list_a.append(updated_items_info)
                                            else:
                                                updated_items_info_list_na.append(updated_items_info)
                                                keys_and_values = {'flat': data['flat'], 'floor': data['floor'], 'block': data['block']}
                                                updated_data = remove_dict(updated_data, keys_and_values)
                                                keys_to_keep = ['block', 'flat', 'floor']
                                                updated_data = [{k: d[k] for k in keys_to_keep if k in d} for d in updated_data]
                                                new_keys = {'srpe_dev_doc_remark_info_id': info['srpe_dev_doc_remark_info_id'], 
                                                            'srpe_dev_doc_remark_id': info['srpe_dev_doc_remark_id']}
                                                updated_data = [{**new_keys, **d} for d in updated_data]
                                        
                                        if not part_two_empty and len(updated_data) < len(value[1]):
                                            updated_items_info_list_a.extend(updated_data)                      
                                                            
                                else:
                                    for target_unit in target_unit_list:
                                        if ',' in target_unit:
                                            target_unit = target_unit.split(', ')
                                        flatten_value_unit = [d for d in value[1] if (d.get('flat') == target_unit or d.get('flat') in target_unit)]
                                        
                                        for data in flatten_value_unit:
                                            full_data = {}
                                            full_data.update({
                                                              "srpe_dev_doc_remark_id": info["srpe_dev_doc_remark_id"],
                                                              "block": data['block'],
                                                              "flat": data['flat'],
                                                              "floor": data['floor']})
                                            if full_data in exclusion_unit_info_list:
                                                continue
                                            updated_items_info = self.updated_items_info_temp.copy()
                                            updated_items_info['flat'] = data['flat']
                                            updated_items_info['floor'] = data['floor']
                                            updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                            updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                            if sc[0] != 'not':
                                                updated_items_info_list_a.append(updated_items_info)
                                            else:
                                                updated_items_info_list_na.append(updated_items_info) 
                                                                                        
                            ##  Applicable to certain units, floor and tower/block
                            filter_sc_all = [d for d in sc if isinstance(d, dict) and d['floor'] and d['unit'] and d['tower']]
                            ### Handle the case that '[{"payment_plan": null, "symbol": null, "unit": ["M, P", "J, K, L"], "floor": ["6/F to 26/F", "6/F to 26/F"], "tower": ["1", "2"], "unit_type": null, "period_end": null, "amount": 12888.0, "area": null, "percent": null}
                            if len(filter_sc_all) != 0:
                                for unit, floor, block in zip(filter_sc_all[0]['unit'], filter_sc_all[0]['floor'], filter_sc_all[0]['tower']):
                                    if ',' in unit:
                                        unit = unit.replace(' ','')
                                        unit = unit.split(',')
                                    
                                    if not isinstance(unit, list):
                                        unit = [unit]
                                        
                                    if ',' in block:
                                        block = block.replace(' ','')
                                        block = block.split(',')
                                        
                                    if floor not in ['','@']:
                                        floor_info = pl_remark_floor_transform(floor)
                                        if len(value) == 2:
                                            floor_range = list(set([f.get('floor') for f in value[1]]))
                                            common_floors = set(floor_range).intersection(floor_info)
                                        else:
                                            common_floors = floor_info
                                        combined_result = [list(map(str, x)) for x in itertools.product(unit, common_floors, [block])]
                                        try:
                                            combined_result = [
                                                                d2 for d in value[1]
                                                                for d2 in combined_result
                                                                if d.get('flat') == d2[0] and d.get('floor') == d2[1] and d.get('block') == d2[2]
                                                            ]
                                        except Exception as err:
                                            if err.args[0] == 'list index out of range':
                                                combined_result = [list(map(str, x)) for x in itertools.product(unit, common_floors, [block])]
                                                
                                    elif floor in ['','@']:
                                        flatten_value_unit = [d for d in value[1] if (d.get('flat') == unit or (d.get('flat') in unit if isinstance(unit,list) else False)) and 
                                                            (d.get('block') == block or d.get('block') in block)]
                                        target_floor_list = [d.get('floor') for d in flatten_value_unit]
                                        combined_result = [list(map(str, x)) for x in itertools.product(unit, target_floor_list, block)]
                                    else:
                                        floor_no = re.findall(r'\d+', floor)
                                        combined_result = [list(map(str, x)) for x in itertools.product(unit, floor_no, [block])]
                                    
                                    updated_data = value[1].copy() if not part_two_empty else [] # use for handling na unit
                                    for ele in combined_result:
                                        updated_items_info = self.updated_items_info_temp.copy()
                                        updated_items_info['flat'] = ele[0]
                                        updated_items_info['floor'] = ele[1]
                                        updated_items_info['block'] = ele[2]
                                        updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                        updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                        if sc[0] != 'not':
                                            updated_items_info_list_a.append(updated_items_info)
                                            
                                        else:
                                            updated_items_info_list_na.append(updated_items_info)  
                                            keys_and_values = {'flat': ele[0], 'floor': ele[1], 'block': ele[2]}
                                            updated_data = remove_dict(updated_data, keys_and_values)
                                            keys_to_keep = ['block', 'flat', 'floor']
                                            updated_data = [{k: d[k] for k in keys_to_keep if k in d} for d in updated_data]
                                            new_keys = {'srpe_dev_doc_remark_info_id': info['srpe_dev_doc_remark_info_id'], 
                                                        'srpe_dev_doc_remark_id': info['srpe_dev_doc_remark_id']}
                                            updated_data = [{**new_keys, **d} for d in updated_data]
                                    
                                    if len(combined_result) == 0 and sc[0] == 'not':
                                        keys_to_keep = ['block', 'flat', 'floor']
                                        updated_data = [{k: d[k] for k in keys_to_keep if k in d} for d in updated_data]
                                        new_keys = {'srpe_dev_doc_remark_info_id': info['srpe_dev_doc_remark_info_id'], 
                                                    'srpe_dev_doc_remark_id': info['srpe_dev_doc_remark_id']}
                                        updated_data = [{**new_keys, **d} for d in updated_data]
                                        updated_items_info_list_a.extend(updated_data)
                                    
                                    if not part_two_empty and len(updated_data) < len(value[1]):
                                        updated_items_info_list_a.extend(updated_data)
                                            
                                        
                                         
                            
                            ##  Applicable to certain unit types
                            filter_sc_unit_type = [d for d in sc if isinstance(d, dict) and d['unit_type'] and not d['area']]
                            unit_type_list = self.rt_db_connector.fetch_unit_type_list(pid)
                            if len(filter_sc_unit_type) != 0:
                                unit_type = filter_sc_unit_type[0]['unit_type']    
                                common_unit = [d1 for d1 in unit_type_list for d2 in value[1] if d1.get('block') == d2.get('block') and d1.get('floor') == d2.get('floor') and d1.get('flat') == d2.get('flat')]
                                filter_common_unit_list = []                     
                                if is_nested_list(unit_type):
                                    for sub_type in unit_type:
                                        if len(sub_type) == 2:
                                            sub_type[-1] = sub_type[-1]*(-1)
                                            filter_common_unit = [d for d in common_unit if d['bedroom'] == sub_type[0] and d['store_room'] == sub_type[1]]
                                            filter_common_unit_list.append(filter_common_unit)
                                        else:
                                            filter_common_unit = [d for d in common_unit if d['bedroom'] in sub_type and d['store_room'] == 0]
                                            filter_common_unit_list.append(filter_common_unit)
                                else:          
                                    filter_common_unit = [d for d in common_unit if d['bedroom'] in unit_type and d['store_room'] == 0] #doc_id:2708
                                    # filter_common_unit = [d for d in common_unit if d['bedroom'] in unit_type]
                                    filter_common_unit_list.append(filter_common_unit)

                                if len(filter_common_unit_list) != 0:
                                    for ele in filter_common_unit_list:
                                        updated_data = value[1].copy() if not part_two_empty else [] # use for handling na unit
                                        for sub_ele in ele:
                                            updated_items_info = self.updated_items_info_temp.copy()
                                            updated_items_info['flat'] = sub_ele['flat']
                                            updated_items_info['floor'] = sub_ele['floor']
                                            updated_items_info['block'] = sub_ele['block']
                                            updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                            updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                            if sc[0] != 'not':
                                                updated_items_info_list_a.append(updated_items_info)
                                            else:
                                                updated_items_info_list_na.append(updated_items_info)
                                                keys_and_values = {'flat': sub_ele['flat'], 'floor': sub_ele['floor'], 'block': sub_ele['block']}
                                                updated_data = remove_dict(updated_data, keys_and_values)
                                                keys_to_keep = ['block', 'flat', 'floor']
                                                updated_data = [{k: d[k] for k in keys_to_keep if k in d} for d in updated_data]
                                                new_keys = {'srpe_dev_doc_remark_info_id': info['srpe_dev_doc_remark_info_id'], 
                                                            'srpe_dev_doc_remark_id': info['srpe_dev_doc_remark_id']}
                                                updated_data = [{**new_keys, **d} for d in updated_data]    

                                        if not part_two_empty and len(updated_data) < len(value[1]):
                                            updated_items_info_list_a.extend(updated_data)
                                        
                            ## Applicable to units that withing certain area range
                            filter_sc_sa = [d for d in sc if isinstance(d, dict) and d['area'] and not d['unit_type']] 
                            if len(filter_sc_sa) != 0:
                                area_range = filter_sc_sa[0]['area']  
                                match = re.match(r'([<>]=?)(\d+)', area_range)
                                
                                if match:
                                    operator = match.group(1)
                                    threshold = float(match.group(2))
                                    
                                    operator_map = {
                                        "<=": lambda x, y: x<=y,
                                        ">": lambda x, y: x < y,
                                        ">=": lambda x, y: x>=y,
                                        "<": lambda x, y: x < y
                                    }
                                
                                    common_unit = [d for d in value[1] if operator_map[operator](d['saleable_area_ft'], threshold)]
                                    
                                    for ele in common_unit:
                                        updated_items_info = self.updated_items_info_temp.copy()
                                        updated_items_info['flat'] = ele['flat']
                                        updated_items_info['floor'] = ele['floor']
                                        updated_items_info['block'] = ele['block']
                                        updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                        updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                        if sc[0] != 'not':
                                            updated_items_info_list_a.append(updated_items_info)
                                        else:
                                            updated_items_info_list_na.append(updated_items_info)  
                            
                            ## Applicable to certain unit type with certain area
                            filter_sc_area_unit_type = [d for d in sc if isinstance(d, dict) and d['area'] and d['unit_type']]
                            if len(filter_sc_area_unit_type) != 0:
                                unit_type_list = self.rt_db_connector.fetch_unit_type_list(pid)
                                unit_type = filter_sc_area_unit_type[0]['unit_type']  
                                area_range = filter_sc_area_unit_type[0]['area']
                                match = re.match(r'([<>]=?)(\d+)', area_range)
                                
                                if match:
                                    operator = match.group(1)
                                    threshold = float(match.group(2))
                                    
                                    operator_map = {
                                        "<=": lambda x, y: x<=y,
                                        ">": lambda x, y: x > y,
                                        ">=": lambda x, y: x>=y,
                                        "<": lambda x, y: x < y
                                    }
                                
                                    common_unit = [d1 for d1 in unit_type_list for d2 in value[1] if d1.get('block') == d2.get('block') and d1.get('floor') == d2.get('floor') and d1.get('flat') == d2.get('flat') and operator_map[operator](d2['saleable_area_ft'], threshold)]
                                
                                for ele in common_unit:
                                    updated_items_info = self.updated_items_info_temp.copy()
                                    updated_items_info['flat'] = ele['flat']
                                    updated_items_info['floor'] = ele['floor']
                                    updated_items_info['block'] = ele['block']
                                    updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                    updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                    if sc[0] != 'not':
                                        updated_items_info_list_a.append(updated_items_info)
                                    else:
                                        updated_items_info_list_na.append(updated_items_info)
                            
                            ## Applicable to certain floors
                            filter_sc_cf = [d for d in sc if isinstance(d, dict) and d['floor'] and not d['unit'] and not d['tower']] 
                            if len(filter_sc_cf) != 0:
                                certain_floors = filter_sc_cf[0]['floor']
                                common_result = [d for d in value[1] if (d['floor'] in certain_floors[-1] or d['floor'] == certain_floors[-1])]
                                
                                for data in common_result: 
                                    updated_items_info = self.updated_items_info_temp.copy()
                                    updated_items_info['flat'] = data['flat']
                                    updated_items_info['floor'] = data['floor']
                                    updated_items_info['block'] = data['block']
                                    updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                    updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                    if certain_floors[0] == 'only':
                                        updated_items_info_list_a.append(updated_items_info)
                                    elif certain_floors[0] == 'not':
                                        updated_items_info_list_na.append(updated_items_info)

                            
                            ## Applicable to cetain floor and unit
                            filter_sc_cfu = [d for d in sc if isinstance(d, dict) and d['floor'] and d['unit'] and not d['tower']]
                            if len(filter_sc_cfu) != 0:
                                updated_data = value[1].copy() if not part_two_empty else [] # use for handling na unit
                                for floor, unit in zip(filter_sc_cfu[0]['floor'], filter_sc_cfu[0]['unit']):
                                # certain_floors = pl_remark_floor_transform(filter_sc_cfu[0]['floor'])
                                # certain_units = filter_sc_cfu[0]['unit']
                                    certain_floors = pl_remark_floor_transform(floor)
                                    certain_units = unit
                                
                                    common_result = [d for d in value[1] if (d['floor'] in certain_floors or d['floor'] == certain_floors) and (d['flat'] == certain_units or d['flat'] in certain_units)]
                                    if len(common_result) != 0 :
                                        for data in common_result:
                                            updated_items_info = self.updated_items_info_temp.copy()
                                            updated_items_info['flat'] = data['flat']
                                            updated_items_info['floor'] = data['floor']
                                            updated_items_info['block'] = data['block']
                                            updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                            updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                            if sc[0] != 'not':
                                                updated_items_info_list_a.append(updated_items_info)
                                            else:
                                                updated_items_info_list_na.append(updated_items_info)  
                                                keys_and_values = {'flat': data['flat'], 'floor': data['floor'], 'block': data['block']}
                                                updated_data = remove_dict(updated_data, keys_and_values)
                                                keys_to_keep = ['block', 'flat', 'floor']
                                                updated_data = [{k: d[k] for k in keys_to_keep if k in d} for d in updated_data]
                                                new_keys = {'srpe_dev_doc_remark_info_id': info['srpe_dev_doc_remark_info_id'], 
                                                            'srpe_dev_doc_remark_id': info['srpe_dev_doc_remark_id']}
                                                updated_data = [{**new_keys, **d} for d in updated_data]
                                                
                                if not part_two_empty and len(updated_data) < len(value[1]):
                                    updated_items_info_list_a.extend(updated_data)
                                            
                            ## Applicable to unit with symbol
                            filter_sc_sym = [d for d in sc if isinstance(d, dict) and d['symbol']]
                            if len(filter_sc_sym) != 0:
                                symbol = filter_sc_sym[0]['symbol']
                                common_result = [d for d in value[1] if d['flat_appx'] and symbol[0] in d['flat_appx']]
                                updated_data = value[1].copy() if not part_two_empty else [] # use for handling na unit
                                if len(common_result) != 0:
                                    for data in common_result:
                                        updated_items_info = self.updated_items_info_temp.copy()
                                        updated_items_info['flat'] = data['flat']
                                        updated_items_info['floor'] = data['floor']
                                        updated_items_info['block'] = data['block']
                                        updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                        updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                        if sc[0] != 'not':
                                            updated_items_info_list_a.append(updated_items_info)
                                        else:
                                            updated_items_info_list_na.append(updated_items_info) 
                                            keys_and_values = {'flat': data['flat'], 'floor': data['floor'], 'block': data['block']}
                                            updated_data = remove_dict(updated_data, keys_and_values)
                                            keys_to_keep = ['block', 'flat', 'floor']
                                            updated_data = [{k: d[k] for k in keys_to_keep if k in d} for d in updated_data]
                                            new_keys = {'srpe_dev_doc_remark_info_id': info['srpe_dev_doc_remark_info_id'], 
                                                        'srpe_dev_doc_remark_id': info['srpe_dev_doc_remark_id']}
                                            updated_data = [{**new_keys, **d} for d in updated_data]
                                    if not part_two_empty and len(updated_data) < len(value[1]):
                                        updated_items_info_list_a.extend(updated_data)
                                
                    elif info['info_value_text'] and info['info_id'] not in ['specific_condition','cash_rebate_unit',
                                                                             'other_im_discount_un', 'specific_condition_na',
                                                                             'oth_disc_offer','payment_discount_unit',
                                                                             'stamp_duty_unit','oth_disc_offer_unit', 'cash_rebate'] and dev_id == 8085:
                        if info['info_value_text'] == ' Superior Residential Property':
                            info['info_value_text'] = 'Superior Edition Residential Property'
                        rmrk_ids = self.rt_db_connector.fetch_remark_id_by_value(info['info_value_text'].lstrip(), doc_ids)
                        if not check_empty_str(rmrk_ids):
                            related_text = self.rt_db_connector.fetch_remark_table_by_remark_id_price_list(rmrk_ids, doc_ids)
                            value_list = ast.literal_eval(related_text[0][0]['para_text'])
                            value_list.pop(0)
                            value_list = [[sublist[0], sublist[1], value] for sublist in value_list for value in sublist[2].replace('. ',',').split(',')]
                            if dev_id in [8085, 4145] and len(value) == 1:
                                common_unit = value_list
                            else:
                                common_unit = [d1 for d1 in value_list for d2 in value[1] if d1[0] == d2.get('block') and d1[1] == d2.get('floor') and d1[2] == d2.get('flat')]
                        
                            for ele in common_unit:
                                updated_items_info = self.updated_items_info_temp.copy()
                                updated_items_info['flat'] = ele[2]
                                updated_items_info['floor'] = ele[1]
                                updated_items_info['block'] = ele[0]
                                updated_items_info['srpe_dev_doc_remark_info_id'] = info['srpe_dev_doc_remark_info_id']
                                updated_items_info['srpe_dev_doc_remark_id'] = info['srpe_dev_doc_remark_id']
                                # if sc[0] != 'not':
                                #     updated_items_info_list_a.append(updated_items_info)
                                # else:
                                #     updated_items_info_list_na.append(updated_items_info)    
                                updated_items_info_list_a.append(updated_items_info)
                                             
        if len(updated_items_info_list_a) != 0:         
            upload_table_expander_item = self.rt_db_connector.upload_remark_table_expander_info(updated_items_info_list_a, SrpeDevDocRemarkInfoUnit, srpe_dev_doc_remark_ids_a)

        if len(updated_items_info_list_na) != 0:
            upload_table_expander_item = self.rt_db_connector.upload_remark_table_expander_info(updated_items_info_list_na, SrpeDevDocRemarkInfoUnitNA, srpe_dev_doc_remark_ids_na)