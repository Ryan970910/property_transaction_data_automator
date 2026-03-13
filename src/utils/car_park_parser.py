import re

def remove_redundant_text(value):
    pattern = r'\*.*'
    value = re.sub(pattern, '', value)
    return value
        
def all_text_in_on_line(value):
    if '\n' in value:
        value = value.replace('\n', ' ').split('#')
        value = '#'.join(filter(None, value))
    else:
        value = value
    return value

def standardise_delimiter(value):
    if '&' in value:
        value = value.replace('&', ',')
    else:
        value = value 
    return value 

## if \n found, check if there is comma in front of \n, if no, insert a comma
def insert_comma(value):
    pattern = r',\s*\n'
    if '\n' in value:
        pattern = r'(?<!,)\s*\n'
        value = re.sub(pattern, '#\n', value)
    return value

def text_transform(value,dev_id):
    if ('# Car Parking' in value or 'Basement' in value) and dev_id != 5925:
        pattern = r'\b([A-Za-z]\d+|Basement \d+|Basement)\b'
        matches = re.findall(pattern, value)

        match_list = []
        # Print the matches
        for match in matches:
            match_list.append(match)
        
        result = []

        for elem in match_list:
            if re.match(r'^[A-Za-z]\d+$', elem):
                result.append(elem)
            elif re.match(r'(?:^Basement (\d+)$|^Basement$)', elem):
                match = re.match(r'(?:^Basement (\d+)$|^Basement$)', elem)
                basement_number = match.group(1)
                if basement_number is None:
                    basement_number = ''
                for item in result:
                    if re.match(r'^[A-Za-z]\d+$', item):
                        result.append("B{}-{}".format(basement_number, item))
            else:
                result.append(elem)

        transformed_values = [item for item in result if item.startswith("B")]

        transformed_values = list(set(transformed_values))
        
        if len(transformed_values) != 0:
            value = ', '.join(transformed_values)
        else:
            value = value
           
    elif 'No.' in value and '/F' in value: 
        pattern = r'\b(\d+|[A-Za-z]/F)\b'
        matches = re.findall(pattern, value)
    
        match_list = []

        for match in matches:
            match_list.append(match)
       
        result = []
    
        for elem in match_list:
            if re.match(r'^\d+$', elem):
                result.append(elem)
            elif re.match(r'(^[A-Za-z])/F$', elem):
                match = re.match(r'(^[A-Za-z])/F$', elem)
                floor_number = match.group(0)
                for item in result:
                    if re.match(r'^\d+$', item):
                        result.append("{}-{}".format(floor_number, item))
            else:
                result.append(elem)
        
        transformed_values = [item for item in result if item[0].isalpha()]
    
        transformed_values = list(set(transformed_values))
        
        value = ', '.join(transformed_values)
        
    elif 'No.' in value and dev_id == 5925:
        pattern = r'No(?:.|)(\d+)'
        matches = re.findall(pattern, value, re.IGNORECASE)
        
        result_list = []
        for match in matches:
            match = "G-{}".format(match)
            result_list.append(match)
        
        value = ', '.join(result_list)
        
    else:
        value = value
    
    return value

def cleanse_value(value,dev_id):
    if value is not None:
        value = insert_comma(value)
        value = all_text_in_on_line(value)
        value = remove_redundant_text(value)
        value = standardise_delimiter(value)
        value = text_transform(value,dev_id)  
    
    else:
        value = value  
    return value  



###################################### Parser ######################################
pattern_01 = r'(?P<floor>[A-Za-z]\d+)\s*-(?P<unit>[A-Za-z0-9]+)'
match_01 = 'm01'

pattern_02 = r'^(?P<floor>)(?P<unit>[A-Za-z0-9]+)(#)?$'
match_02 = 'm02'

pattern_03 = r'(?P<unit>\d{1,4}) on (?P<floor>[A-Za-z]\d+)'
match_03 = 'm03'

pattern_04 = r'(?P<floor>.*)/F[ ]{0,1}[\u2013-][ ]{0,1}(?P<unit>\d{1,4})'
match_04 = 'm04'

pattern_05 = r'^(?P<floor>[A-Za-z]+)\s*-(?P<unit>\d+)'
match_05 = 'm05'

pattern_06 = r'(?P<floor>[A-Za-z]\d+)\s*# No.(?P<unit>[A-Za-z0-9]+)'
match_06 = 'm06'

pattern_07 = r'(?P<floor>[A-Za-z]{2})(?P<unit>\d+)'
match_07 = 'm07'

pattern_08 = r'No.(?P<unit>\d+), (?P<floor>[A-Za-z])'
match_08 = 'm08'

pattern_09 = r'^(?P<floor>)No.[ ]{0,1}(?P<unit>\d+)$'
match_09 = 'm09'

pattern_10 = r'(?P<floor>[B])\s*-(?P<unit>[A-Za-z0-9]+)'
match_10 = 'm10'

pattern_list = None

def carparkparser(input_text, dev_id):
    pattern_list = [{"regex":pattern_01, "code":match_01},
                    {"regex":pattern_02, "code":match_02},
                    {"regex":pattern_03, "code":match_03},
                    {"regex":pattern_04, "code":match_04},
                    {"regex":pattern_05, "code":match_05},
                    {"regex":pattern_06, "code":match_06},
                    {"regex":pattern_07, "code":match_07},
                    {"regex":pattern_08, "code":match_08},
                    {"regex":pattern_09, "code":match_09},
                    {"regex":pattern_10, "code":match_10}]
    
    match_result = None
    match_result_list = []
    if input_text is not None:
        cleaned_input_text = cleanse_value(str(input_text),dev_id)
        for pattern in pattern_list:
            if ', ' in cleaned_input_text and 'No.' not in cleaned_input_text:
                input_value = cleaned_input_text.split(', ')
                for text in input_value:
                    text = text.replace(' ','')
                    match = re.search(pattern['regex'], text, re.IGNORECASE)
                    if match:
                        floor = match.group('floor')
                        unit = match.group('unit')
                        match_result = {"floor": floor, "unit": unit}
                        match_result_list.append(match_result)
                        match_code = pattern['code']
 
            elif '# ' in cleaned_input_text and '# N' not in cleaned_input_text and '# Basement' not in cleaned_input_text and '# #' not in cleaned_input_text:
                input_value = cleaned_input_text.split('# ')
                for text in input_value:
                    match = re.search(pattern['regex'], text, re.IGNORECASE)
                    if match:
                            floor = match.group('floor')
                            unit = match.group('unit')
                            match_result = {"floor": floor, "unit": unit}
                            match_result_list.append(match_result)
                            match_code = pattern['code']
                                           
            elif '# #' in cleaned_input_text:
                input_value = cleaned_input_text.split('# #')
                for text in input_value:
                    match = re.search(pattern['regex'], text, re.IGNORECASE)
                    if match:
                            floor = match.group('floor')
                            unit = match.group('unit')
                            match_result = {"floor": floor, "unit": unit}
                            match_result_list.append(match_result)
                            match_code = pattern['code']
                                    
            else:
                match = re.search(pattern['regex'], cleaned_input_text, re.IGNORECASE)
                if match is not None:
                    floor = match.group('floor')
                    unit = match.group('unit')
                    match_result = {"floor": floor, "unit": unit}
                    match_result_list.append(match_result)
                    match_code = pattern['code']
                    break
                                  
    else:
        match_result_list = None        
    return match_result_list

