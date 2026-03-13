from datetime import datetime
import re
from itertools import groupby

def is_nested_list(lst):
        for element in lst:
            if isinstance(element, list):
                return True
        return False   
     
def get_pdf_properties(file):
    properties = file.metadata
    
    title = properties.get("title")
    author = properties.get("author")
    subject = properties.get("subject")
    created_date = properties.get("creationDate")
    modified_date = properties.get("modDate")
    
    created_date, modified_date = created_date[2:-7], modified_date[2:-7]

    created_date, modified_date = datetime.strptime(created_date, "%Y%m%d%H%M%S"), datetime.strptime(modified_date, "%Y%m%d%H%M%S")

    formatted_created_date = created_date.strftime("%Y-%m-%d %H:%M:%S")
    formatted_modified_date = modified_date.strftime("%Y-%m-%d %H:%M:%S")
    
    return formatted_created_date

def keep_visible_lines(obj):
    if obj['object_type'] == 'rect':
        return obj['non_stroking_color'] == (0,) or obj['non_stroking_color'] == None or obj['non_stroking_color'] == (0, 0, 0) or \
                                            obj['non_stroking_color'] == (0.502, 0, 0) or obj['non_stroking_color'] == (0.133, 0.122, 0.122) or \
                                            obj['non_stroking_color'] == (0.501961, 0.501961, 0.501961)   
    return True

def clear_cell_values(worksheet, min_row, min_col, max_row, max_col):
    for row in worksheet.iter_rows(min_row=min_row, min_col=min_col, max_row=max_row, max_col=max_col):
        for cell in row:
            cell.value = None
            
def locate_column(worksheet, value, min_col=None, max_col=None):
    break_outer_loop = False
    for row in worksheet.iter_rows(min_row=2, max_row=3, min_col=min_col, max_col=max_col):
        if not break_outer_loop:
            for cell in row:
                match = re.match(value, str(cell.value), re.IGNORECASE)
                if match:
                    target_column_index = cell.column  
                    break_outer_loop = True
                    break
                else:
                    target_column_index = None
            # if cell.value == value:
            #     target_column_index = cell.column
            #     break
        else:
            break
    
    return target_column_index

def locate_column_pl(worksheet, value, min_col=None, max_col=None):
    break_outer_loop = False
    for row in worksheet.iter_rows(min_row=2, max_row=3, min_col=min_col, max_col=max_col):
        if not break_outer_loop:
            for cell in row:
                cell.value = str(cell.value).replace('\n','')
                
                if value == 'unit' and ('flat' in str(cell.value).lower() or 'house number' in str(cell.value).lower()):
                    cell.value = 'unit'
                
                if value == 'block' and ('tower' in str(cell.value).lower() or 'building name' in str(cell.value).lower()):
                    cell.value = 'block name'
                               
                if value == 'saleable area' and ('saleablearea' in str(cell.value).lower() or 'salesable area' in str(cell.value).lower()):
                    cell.value = 'saleable area'
                    
                match = re.search(value.lower(), str(cell.value), re.IGNORECASE)
                
                if match:
                    target_column_index = cell.column  
                    break_outer_loop = True
                    break
                else:
                    target_column_index = None
            # if cell.value == value:
            #     target_column_index = cell.column
            #     break
        else:
            break
    
    return target_column_index


def split_cell_value_with_revision(value):
    split_conditions = ['Price List No', 'Pricelist No', 'Payment Plan', 'Terms of Payment: Stage Payment', 'Payment Method', 'Tender Document']
    pattern = r"\b(?:{})\b".format("|".join(split_conditions))
    updated_cell_value = re.split(pattern, value)
    updated_cell_value = [item.strip() for item in updated_cell_value if item.strip()]
    
    return updated_cell_value[-1]

def transform_cell_value(value):
    chinese_pattern = r'[\u4e00-\u9fff]+'
    non_english_punctuation = r'[\u4e00-\u9fff“”“”‘’【】『』【】，。！？¡“”‘’【】『』【】、；：·「」（）【】<>《》（）（）【】〔〕〈〉《》「」『』〖〗【】〔〕〈〉《》（）（）【】〔〕〈〉](?!\w)'
    text = re.sub(chinese_pattern, '', value)
    text = re.sub(non_english_punctuation, '"', text)
    lines = text.splitlines()
    non_benefit_lines = []
    benefit_lines = []
    
    for i, line in enumerate(lines):
        if "Benefit" in line:
            non_benefit_lines = lines[:i]
            benefit_lines = lines[i:]
            break
        
    non_benefit_lines = ' '.join(non_benefit_lines)

    updated_list = []
    next_two_ele = None
    
    for index, i in enumerate(benefit_lines):
        if index+2 < len(benefit_lines):
            next_two_ele = benefit_lines[index+2]
        if next_two_ele is not None and not next_two_ele.startswith("An extra"):
            updated_list.append(i) 

    if len(updated_list) == 0:
        updated_list = benefit_lines
        
    combined_string = ' '.join(updated_list)
    combined_string = combined_string.replace('""', '"').replace('“','"')
    
    if 'Benefit -' in combined_string:
        pattern1 = r'"([^"]+)"[^"]+Vendor'
        matches =re.findall(pattern1, combined_string)
        output = [(f'{matches[i]} ("{matches[i]}")', 'Vendor') for i in range(0, len(matches), 2)]
        combined_string = re.sub(pattern1, lambda x: f'{x.group()} ("{x.group(1)}")', combined_string)
    
    combined_string = combined_string.replace('Benefit -','')  
    # pattern2 = r'"([^"]+)" Benefit - |"([^"]+)" Benefit'
    # matches = re.findall(pattern2, combined_string)
    
    # if matches:
    #     for match in matches:
    #         for item in match:  
    #             if item != '':
    #                 text_to_remove = str(item) + ' Benefit - '
    #                 text_to_remove2 = str(item) + ' Benefit '
    #                 combined_string = combined_string.replace('"','').replace(text_to_remove, '').replace(text_to_remove2, '')
    
    pattern2 = r"Vendor \((.*?)\)"
    
    values_to_remove = re.findall(pattern2, combined_string)
    for value in values_to_remove:
        parts = re.split(r'(\(.*?\))', combined_string)
        result_parts = [part.replace(value, '') if not part.startswith('(') else part for part in parts]
    
        combined_string = ''.join(result_parts)
    
    combined_string = non_benefit_lines + combined_string
        
    return combined_string  

def flatten_list(nested_list):
    flat_list = []
    for item in nested_list:
        if isinstance(item, list):
            flat_list.extend(flatten_list(item))
        else:
            flat_list.append(item)
    return flat_list

def remove_duplicate_match(value):

    value = list({tuple(sorted(d.items())): d for d in value}.values())
    
    if '))' in value:
        value = value.replace('))', ')')
        
    value_to_remove = []
    for i in range(len(value)):
        for j in range(i+1,len(value)):
            value_i_info_text = '<empty>' if value[i].get('info_text') is None else value[i].get('info_text')
            value_j_info_text = '<empty>' if value[j].get('info_text') is None else value[j].get('info_text')
            if i !=j and value[i].get('info_id') == value[j].get('info_id') and (value_i_info_text in value_j_info_text):
                if value[i].get('info_value') is not None and value[j].get('info_value') is not None:
                    if value[i].get('info_value') != value[j].get('info_value'):
                        continue
                elif value[i].get('info_value') is None:
                    value_to_remove.append(i)
                elif value[j].get('info_value') is None:
                    value_to_remove.append(j)
                    
    value_to_remove.sort(reverse=True)
    
    for index in value_to_remove:
        if len(value) > 0 and len(value) > index: 
            value.pop(index)
        
    updated_list = value
    
    return updated_list

def remove_column_names(table_obj,current_page_number, starting_page):
    parsed_tables = []
    for index, row in enumerate(table_obj):
        if not (isinstance(row, list) and all(elem is None or elem.strip() == "" for elem in row)):                                        
            if current_page_number > starting_page:
                # ignore header field to append on next page starting from page 3
                field_date_of_pasp = row[0] if len(row) > 0 else None
                field_floor = row[4] if len(row) > 4 else None
                if field_floor is not None:
                    field_floor = field_floor.replace('.','')
                field_house_no = row[3] if len(row) > 3 else None
                # match Date of PASP or (A)
                field_date_of_pasp_exist = (re.search(r'(Date\s*of\s*PASP|\(A\))', field_date_of_pasp, re.IGNORECASE)) if field_date_of_pasp is not None else False
                field_floor_exist =  (re.search(r'(?:\nFloor$|House Number)', field_floor, re.IGNORECASE)) if field_floor is not None else False
                field_house_no_exist = (re.search('House Number', field_house_no, re.IGNORECASE)) if field_house_no is not None else False
                
                if not (field_date_of_pasp_exist or field_floor_exist or field_house_no_exist):
                    parsed_tables.append(row)
                
            else:
                parsed_tables.append(row)
    
    return parsed_tables

def remove_duplicate_match_remark(value):

    value_to_remove = []
    for i in range(len(value)):
        for j in range(i+1,len(value)):
            if i !=j and value[i].get('info_id') == value[j].get('info_id') and value[i].get('info_text') in value[j].get('info_text'):
               if 'mr_loan' in value[i].get('info_id'):
                   value_to_remove.append(j)
                    
    value_to_remove.sort(reverse=True)
    
    for index in value_to_remove:
        value.pop(index)
        
    updated_list = value
    
    return updated_list

import re

def retrieve_nested_list(text):
    pattern = r"\[\[.*?\]\]"
    match = re.search(pattern, text)
    if match:
        nested_list_str = match.group()
        try:
            nested_list = eval(nested_list_str)
            if isinstance(nested_list, list):
                return nested_list
        except (SyntaxError, NameError):
            pass
    return None

def operator_converter(text):
    parsed_value = None
    
    if text is None:
        return text
    
    if 'or below' in text:
        parsed_value = '<=' + text.split()[0]
        
    elif 'or above' in text:
        parsed_value = '>=' + text.split()[0]
        
    elif 'not less than' in text:
        parsed_value = '>=' + text.split()[-3]
        
    elif 'not greater than' in text:
        parsed_value = '<=' + text.split()[-3]
        
    return parsed_value

def merge_tuple(value):
    output_list = []
    temp_tuple = ('', '', '')
    temp_tuple_list = []

    if len(value) == 1:
        return value
    
    for item in value:
        if item[0] != '' and item[-1] == '':
            temp_tuple = item
            temp_tuple_list.append(temp_tuple)

        else:
            for data in temp_tuple_list:
                new_tuple = (data[0], data[1], (item[2] or item[3] or item[4]))
                output_list.append(new_tuple)
            temp_tuple_list = []
            
    grouped_data = groupby(output_list, key=lambda x: x[-1])
    output_data = []
    for key, group in grouped_data:
        group = list(group)
        merged_tuple = ([t[0] for t in group], [t[1] for t in group], key)
        output_data.append(merged_tuple)
        
    return output_data

def merge_tuple_type_2(value):
    output_list = []
    temp_tuple = ('', '', '')
    temp_tuple_list = []

    for item in value:
        if item[0] != '' and all(d == '' for d in item[-3:]):
            temp_tuple_list = []
            temp_tuple = item
            temp_tuple_list.append(temp_tuple)
        
        else:
            for data in temp_tuple_list:
                new_tuple = (data[0], item[1], item[2], item[3])
                output_list.append(new_tuple)

    grouped_data = groupby(output_list, key=lambda x: x[0])
    output_data = []
    for key, group in grouped_data:
        group = list(group)
        merged_tuple = (key, [t[1] for t in group], [t[2] for t in group], [t[3] for t in group])
        output_data.append(merged_tuple)
    
    if len(output_data) == 0:
        output_data = value
            
    return output_data

def merge_tuple_type_3(value):
    output_list = []
    temp_tuple = ('', '', '', '')
    temp_tuple_list = []

    for item in value:
        if item[0] != '' and item[-1] == '':
            temp_tuple = item
            temp_tuple_list.append(temp_tuple)

        else:
            for data in temp_tuple_list:
                new_tuple = (data[0], data[1], data[2], (item[2] or item[3] or item[4]))
                output_list.append(new_tuple)
            temp_tuple_list = []
            
    grouped_data = groupby(output_list, key=lambda x: x[-1])
    output_data = []
    for key, group in grouped_data:
        group = list(group)
        merged_tuple = ([t[0] for t in group], [t[1] for t in group], [t[2] for t in group], key)
        output_data.append(merged_tuple)
        
    return output_data


def expand_floor(value):
    output = [
    [item.split()[0] for item in value[0]],
    [", ".join(x.split("/")[0] for x in item.split("(")[1].split(", ")) if item != value[0][0] else "" for item in value[0]],
    value[1],
    value[2]
    ]
    
    return output   

class FrozenDict(dict):
    def __setitem__(self, key, value):
        if key not in self:
            raise KeyError(f"Attempt to add new key '{key}' '{self.__class__.__name__}'. Only the following keys are allowed: {', '.join(self.keys())}")
        super().__setitem__(key, value)
        
def split_unit_info_by_tower(value):
    towers = [t.strip() for t in re.split(r'Tower \d+\(\d+[A-B]?\)', value) if t.strip()]
    tower_nums = [t.split('(')[1].split(')')[0] for t in re.findall(r'Tower \d+\(\d+[A-B]?\)', value)]

    if len(tower_nums) != 0:
        result = []
        for i, tower in enumerate(towers):
            tower_letter = tower_nums[i]
            units = tower.split(' and ')
            updated_list = []

            for input_string in units:
                # Split the input string by the comma and the slash
                parts = input_string.split(',')
                unit_parts = parts[-1].split('/')
                unit_letter = unit_parts[1].split()[2]
                
                if len(parts) > 1:
                    for part in parts[:-1]:
                        output_string = f"{part.strip()}/F Unit {unit_letter}"
                        updated_list.append(output_string)
                
                output_string = f"{unit_parts[0]}/F Unit {unit_letter}"
                updated_list.append(output_string)
                
            for unit in updated_list:
                result.append(f"Tower {tower_letter} {unit.strip()}")
    else:
        result = value
    
    return str(result)

def add_back_tower_name(value):
    tower_name, *unit_descriptions = value.split(': ')
    unit_descriptions = [desc.strip() for desc in ''.join(unit_descriptions).split(', ')]
    unit_descriptions = [desc.split(' and ') for desc in unit_descriptions]
    unit_descriptions = [item for sublist in unit_descriptions for item in sublist]
    output_string = ', '.join(f"{tower_name}: {desc}" for desc in unit_descriptions)
    
    return output_string

def group_unit_info_by_tower_unit(data):
    grouped_data = {}
    for item in data:
        key = (item[0], item[1])
        if key not in grouped_data:
            grouped_data[key] = []
        grouped_data[key].append(int(item[2]))
    
    for key, value in grouped_data.items():
        grouped_data[key] = sorted(value)
    
    return grouped_data
    

def remove_dict(data, keys_and_values):
    for i, d in enumerate(data):
        match = True
        for key, value in keys_and_values.items():
            if d[key] != value:
                match = False
                break
        if match:
            updated_data = [value for value in data if value != data[i]]
            break
        else:
            updated_data = data
    return updated_data

def extract_units(value): ## Unit D on 8/F to 11/F, Unit A & B on 5/F to 10/F and Unit E on 8/F- 12/F
    new_value = value.split('and')
    result_dict = {'unit':None,
                   'floor':None}
    group_unit = []
    group_floor = []
    for item in new_value:
        updated_item = item.split('on')
        updated_item[0] = updated_item[0].strip()
        unit = re.findall(r'Unit (.*)', updated_item[0], re.IGNORECASE)
        group_unit.append(unit[0].strip().replace('\\',''))
        result_dict['unit'] = group_unit
        group_floor.append(updated_item[1].strip().replace('\\',''))
        result_dict['floor'] = group_floor

    return result_dict

def group_tuple_by_last_element(value):
    grouped_data = {}
    for tup in value:
        last_element = tup[-1]
        if last_element not in grouped_data:
            grouped_data[last_element] = []
        grouped_data[last_element].append(tup)
    
    return grouped_data

def is_valid_email(emails):
    email_list = emails.split(',')
    email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    invalid_emails= []
    for email in email_list:
        if not re.match(email_pattern,email):
            invalid_emails.append(email)
    
    if len(invalid_emails) != 0:
        return invalid_emails

def check_keywords_in_string(keywords, string):
    for keyword in keywords:
        if re.search(keyword, string, re.IGNORECASE):
            return True
    
    return False

def check_keywords_in_string_long_text(keywords, string):
    type_list = []
    for type, keyword in keywords.items():
        result = [string.find(s) != -1 for s in keyword]
        if result.count(True) >= 2:
            type_list.append(type)
    
    if len(type_list) != 0:
        return type_list
    
    else:
        return False 

def convert_english_to_math_representation(value):
    result = None
    
    if 'or below' in value:
        result = '<=' + value.split()[0]
        
    elif 'or above' in value:
        result = '>=' + value.split()[0]
        
    elif 'not less than' in value:
        result = '>=' + value.split()[-3]
        
    elif 'not greater than' in value:
        result = '<=' + value.split()[-3]
    
    elif 'larger than' in value:
        result = '>' + value.split()[-3]
    return result


def convert_bullet_to_pp_name(regex_code, value, result_list):
    if regex_code in ['RM_SC_21']:
        results = []
        base = None
        for match in value:
            if match[0] and match[1] and match[2]:
                base = f"({match[0]})({match[1]})"
                results.append(f"{base}({match[2]})")
            elif base:
                results.append(f"{base}({match[3]})")

        related_pp_name_list = []
        for result in results:
            related_pp_name = [d['info_value_text'].strip() for d in result_list if d['info_text'] == result and d['info_id'] == 'payment_plan']
            related_pp_name_list.extend(related_pp_name)
        
        return related_pp_name_list
    
    return value

def classify_group(data):
    # Define conditions for each group
    conditions = {
        'gp1': data['unit'] and not data['floor'] and not data['tower'] and not data['area'],
        'gp2': data['floor'] and not data['unit'] and not data['tower'] and not data['area'],
        'gp3': data['unit_type'] and not data['unit'] and not data['floor'] and not data['tower'] and not data['area'],
        'gp4': data['symbol'] and not data['unit'] and not data['floor'] and not data['tower'] and not data['area'],
        'gp5': data['area'] and not data['unit'] and not data['floor'] and not data['tower'] and not data['unit_type'],
        'gp6': data['unit_type'] and data['area'] and not data['floor'] and not data['tower'],
        'gp7': data['unit'] and data['tower'] and not data['floor'] and not data['area'],
        'gp8': data['unit'] and data['floor'] and not data['tower'] and not data['area'],
        'gp9': data['unit'] and data['floor'] and data['tower'] and not data['area'],
        'gp10': data['area'] and data['unit'] and data['floor'] and data['tower'],
    }

    # Iterate over conditions and return the first matching group
    return next((group for group, condition in conditions.items() if condition), 'Unknown')

def add_remark_id_and_remark_info_id(srpe_dev_doc_remark_id, 
                                     srpe_dev_doc_remark_info_id,
                                     pid,
                                     subset_list:None, 
                                     dict_list,
                                     group_type=None):
    matched_dicts = []

    if subset_list:
        for subset in subset_list:
            for d in dict_list:
                if group_type == 'gp4':
                    if all(d[key] not in ('', None) and value in d[key] for key, value in subset.items()):
                        d['srpe_dev_doc_remark_id'] = srpe_dev_doc_remark_id
                        d['srpe_dev_doc_remark_info_id'] = srpe_dev_doc_remark_info_id
                        matched_dicts.append(d)
                else:
                    if all(item in d.items() for item in subset.items()):
                        d['srpe_dev_doc_remark_id'] = srpe_dev_doc_remark_id
                        d['srpe_dev_doc_remark_info_id'] = srpe_dev_doc_remark_info_id
                        matched_dicts.append(d)

    else:
        for d in dict_list:
            d['srpe_dev_doc_remark_id'] = srpe_dev_doc_remark_id
            d['srpe_dev_doc_remark_info_id'] = srpe_dev_doc_remark_info_id
            matched_dicts.append(d)
            
    if dict_list == [] and pid in [475,297]:
        for d in subset_list:
            d['srpe_dev_doc_remark_id'] = srpe_dev_doc_remark_id
            d['srpe_dev_doc_remark_info_id'] = srpe_dev_doc_remark_info_id
            matched_dicts.append(d)
    
                
    return matched_dicts if matched_dicts else None

def add_remark_id_and_remark_info_id_na(srpe_dev_doc_remark_id, 
                                     srpe_dev_doc_remark_info_id,
                                     pid,
                                     subset_list:None, 
                                     dict_list,
                                     group_type=None):
    matched_dicts = []

    if subset_list:
        if group_type == 'gp4':
            for subset in subset_list:
                for d in dict_list:
                    if not all(d[key] not in ('', None) and value in d[key] for key, value in subset.items()):
                        d['srpe_dev_doc_remark_id'] = srpe_dev_doc_remark_id
                        d['srpe_dev_doc_remark_info_id'] = srpe_dev_doc_remark_info_id
                        matched_dicts.append(d)

        else:
            for item in dict_list:
                found = False
                for short_item in subset_list:
                    if all(item[key] == value for key, value in short_item.items()):
                        found = True
                        break
                if not found:
                    item['srpe_dev_doc_remark_id'] = srpe_dev_doc_remark_id
                    item['srpe_dev_doc_remark_info_id'] = srpe_dev_doc_remark_info_id
                    matched_dicts.append(item)

    else:
        for d in dict_list:
            d['srpe_dev_doc_remark_id'] = srpe_dev_doc_remark_id
            d['srpe_dev_doc_remark_info_id'] = srpe_dev_doc_remark_info_id
            matched_dicts.append(d)
                
    return matched_dicts if matched_dicts else None

def keep_expected_match(match, max_length):
    for result in match:
        if len(result) > max_length:
            return []
    
    return match

def filter_unit_by_area(area_range, value_unit):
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
    
        common_unit = [d for d in value_unit if operator_map[operator](d['saleable_area_ft'], threshold)]
        
        return common_unit
    
    return []

def rephrase_sentence(sentence):
    units_pattern = r'Unit [A-Z](?: and Unit [A-Z])*'
    towers_pattern = r'Tower \d+(?:, Tower \d+)*(?: and Tower \d+)?'

    units_match = re.search(units_pattern, sentence)
    towers_match = re.search(towers_pattern, sentence)

    if not units_match or not towers_match:
        return False

    units = units_match.group().split(' and ')
    towers = re.split(r', | and ', towers_match.group())

    prefix = sentence[:units_match.start()].strip()
    suffix = sentence[towers_match.end():].strip()

    rephrased_units = '; '.join([', '.join([f"{unit} of {tower}" for tower in towers]) for unit in units])

    rephrased_sentence = f"{prefix} {rephrased_units} {suffix}"

    return rephrased_sentence

import itertools

def generate_unit_combinations(unit_list, floors_list, block_list):
    unit_split = [u.strip() for sublist in unit_list for u in sublist.split(',')]
    common_floors_split = [f.strip() for sublist in floors_list for f in sublist.split(',')]
    block_split = [b.strip() for sublist in block_list for b in sublist.split(',')]
    
    product = itertools.product(unit_split, common_floors_split, block_split)
    
    result = [{'flat': u, 'floor': f, 'block': b} for u, f, b in product]
    
    return result

def is_in_desired_order(headers):
    if len(headers) > 4:
        deduplicated_list = []
        seen = set()
        
        for item in headers:
            if item not in seen:
                deduplicated_list.append(item)
                seen.add(item)
        
        headers = deduplicated_list

    patterns = [
        [r'Block|Tower', r'Floor', r'Unit|Flat'],
        [r'Block|Tower', r'Floor', r'Unit|Flat', r'Except'],
        [r'Floor', r'Unit|Flat'],
        [r'Floor', r'Unit|Flat', r'Discount'] ,
        [r'Block|Tower', r'Unit|Flat'],
        [r'Block|Tower', r'Floor'],
    ]
    
    for pattern in patterns:
        if len(headers) != len(pattern):
            continue
        
        if all(re.search(p, i) for p, i in zip(pattern, headers)):
            return True
    
    return False

def reorder(data):
    desired_order_patterns = [r'Block|Tower', r'Floor', r'Unit|Flat']
    headers = data[0]
    values = data[1]
    
    if is_in_desired_order(headers):
        return data
    
    def find_index(header):
        for index, pattern in enumerate(desired_order_patterns):
            if re.search(pattern, header):
                return index
        return float('inf')  # If not found, return infinity

    reordered_headers = sorted(headers, key=find_index)
    reordered_values = [values[headers.index(h)] for h in reordered_headers]

    return [reordered_headers, reordered_values]

def expand_floor_units(data):
    data = reorder(data)
    headers = data[0]  # Headers can be ['Block', 'Floor', 'Unit'], ['Floor', 'Unit'], or ['Block', 'Unit']
    result = []
    
    def has_header(header, headers):    
        pattern = re.compile(header, re.IGNORECASE)    
        return any(pattern.search(h) for h in headers)
    
    has_block = has_header(r'(?:Block|Tower)', headers)
    has_floor = has_header('Floor', headers)
    has_location = has_header('Location', headers)

    if not has_location:
        for entry in data[1:]:
            if has_block and has_floor :
                block, floor_range, units = entry[0:3]
            elif has_floor:
                floor_range, units = entry[0:3]
                block = None
            elif has_block:
                block, units = entry[0:3]
                floor_range = None
                floors = [None]

            units_list = units.split(',')

            # Expand the floor range if it exists
            if floor_range:
                if '-' in floor_range:
                    start, end = map(int, floor_range.split('-'))
                    floors = range(start, end + 1)
                elif ',' in floor_range:
                    floors = floor_range.split(',')
                elif '@' in floor_range:
                    floors = [None]
                elif 'G' in floor_range:
                    floors = floor_range
                else:
                    floors = [int(floor_range)]
            else:
                floors = [None]

            # Create entries for each floor-unit combination
            for floor in floors:
                for unit in units_list:
                    entry = {'flat': unit}
                    if block is not None:
                        entry['block'] = str(block)
                    if floor is not None:
                        entry['floor'] = str(floor)
                    result.append(entry)
        
        for d in range(len(result)):    
            result[d] = {k: v for k, v in result[d].items() if v != '@'}
            
        return result
    else:
        return None
def rephrase_sentence_2(text): ### covnert unit A, B, C, D of Tower A to unit A, unit B, unit C, unit D of Tower A
    # Define the regex pattern to capture units and towers
    pattern = r"(unit\s+((?:[A-Z]\d+(?:,\s*)?)+)\s+of\s+Tower\s+[A-Z])"
    
    # Function to process each match
    def replacer(match):
        # Capture the full unit-tower portion and the list of units
        full_match = match.group(1)
        units = match.group(2)
        # Split the units by comma and space, then join with the desired format
        unit_list = units.split(', ')
        transformed_units = ', '.join(f"Unit {unit}" for unit in unit_list)
        # Replace the original units part with the transformed units
        return full_match.replace(units, transformed_units)
    
    # Substitute the pattern with the desired format
    transformed_text = re.sub(pattern, replacer, text, flags=re.IGNORECASE)
    return transformed_text

def rephrase_sentence_3(text):
    modified_string = re.sub(r'(\bUnit\s*[A-Z])', r'Unit \1', text)
    modified_string = re.sub(r'(?<=, )([A-Z])', r'Unit \1', modified_string)
    return modified_string

# def check_length(ls):
#     check_result_list = []
#     for item in zip(*ls):
#         if len(item) == 2:
#             fst_ele = item[0].split(',')
#             snd_ele = item[1].split(',')
#             if len(fst_ele) <= 1 and len(snd_ele) <= 1:
#                 check_result_list.append(False)
#             else:
#                 check_result_list.append(True)
        
#         elif len(item) == 3:
#             fst_ele = item[0].split(',')
#             snd_ele = item[1].split(',')
#             trd_ele = item[2].split(',')
#             if len(fst_ele) <= 1 and len(snd_ele) <= 1 and len(trd_ele) <= 1:
#                 check_result_list.append(False)
#             else:
#                 check_result_list.append(True)
                
#     return check_result_list

def check_length(ls):
    def has_multiple_elements(*args):
        return any(len(element.split(',')) > 1 for element in args)

    check_result_list = []
    for item in zip(*ls):
        if has_multiple_elements(*item):
            check_result_list.append(has_multiple_elements(*item))
        else:
            check_result_list.append(True)
    
    return check_result_list
    
def generate_full_unit_info(input_list):
    result_list = []
    if len(input_list) == 1 or (all(isinstance(item, str) for item in input_list) and all(item.isalpha() and len(item) == 1 for item in input_list)):
        output_list = ','.join(input_list).split(',')
        result_list = output_list
    
    elif len(input_list) == 2 and check_length(input_list).count(True) > 0:
        for elements in zip(*input_list):
            fst_ele = elements[0].split(',')
            snd_ele = elements[1].split(',')
            result = [list(map(str, x)) for x in itertools.product(fst_ele, snd_ele)]
            result_list.extend(result)
            
    elif len(input_list) == 3 and check_length(input_list).count(True) > 0:
        for elements in zip(*input_list):
            fst_ele = elements[0].split(',')
            snd_ele = elements[1].split(',')
            trd_ele = elements[2].split(',')
            result = [list(map(str, x)) for x in itertools.product(fst_ele, snd_ele,trd_ele)]
            result_list.extend(result)
  
        
    return result_list
        
        
    # output_list = []
    # if unit_list and not floor_list and not tower_list:
    #     unit_list = ','.join(unit_list).split(',')
        
    # elif unit_list and floor_list and not tower_list:
    #     for unit, floor in zip(unit_list, floor_list):
    #         unit = unit.split(',')
    #         floor = floor.split(',') 
    #         full_unit_info = [[u, f]  for u, f in itertools.product(unit, floor)]
    #         output_list.extend(full_unit_info)
    # elif unit_list and tower_list and not floor_list:
    #     for unit, tower in zip(unit_list, tower_list):
    #         unit = unit.split(',')
    #         tower = tower.split(',')
    #         full_unit_info = [[u, t] for u, t in itertools.product(unit, tower)]
    #         output_list.extend(full_unit_info)
    # elif floor_list and not unit_list and not tower_list:
    #     floor_list = ','.join(floor_list).split(',')
    #     for floor in floor_list:
    #         full_unit_info = {'floor': None}
    #         full_unit_info['floor'] = floor
    #         output_list.extend(full_unit_info)
    # elif floor_list and tower_list and not unit_list:
    #     for floor, tower in zip(floor_list, tower_list):
    #         floor = floor.split(',')
    #         tower = tower.split(',')
    #         full_unit_info = [[u, t]for u, t in itertools.product(floor, tower)]
    #         output_list.extend(full_unit_info)
    # elif unit_list and floor_list and tower_list:
    #     for unit, floor, tower in zip(unit_list, floor_list, tower_list):
    #         unit = unit.split(',')
    #         floor = floor.split(',')
    #         tower = tower.split(',') 
    #         full_unit_info = [[u, f, t] for u, f, t in itertools.product(unit, floor, tower)]
    #         output_list.extend(full_unit_info)
    
    # return output_list
