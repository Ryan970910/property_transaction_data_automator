import re
from utils import check_empty_str

PATTERN_CHINESE = r'[\u4e00-\u9fff]+'
PATTERN_BLOCK_ENG = r'(Tower|Block|Mansion|Court|Condominium) .*'
PATTERN_DETECT_TOWER_01 = r'(?:Tower|Block|Mansion|Court|Condominium)[ ]{1,}(?P<tower>[0-9A-Za-z]{1,2})$'
PATTERN_DETECT_TOWER_02 = r'(?:Tower|Block|Mansion|Court|Condominium){0,1}[ ]{0,}[0-9]{0,1}[ ]{0,}\((?P<tower>[0-9A-Za-z]{1,2})\)$'
PATTERN_DETECT_TOWER_03 = r'(?:Tower|Block|Mansion|Court|Condominium)[ ]{1,}[0-9A-Za-z]{1,2}[ ]{1,}\((?P<tower>.*)\)'
PATTERN_DETECT_TOWER_04 = r'(?:Tower|Block|Mansion|Court|Condominium)[ ]{1,}(?P<tower>[0-9A-Za-z][0-9A-Za-z]{1,2})'
PATTERN_DETECT_TOWER_05 = r'\([0-9][A-Z]\)\s?Tower\s[0-9]\s\((?P<tower>[0-9][A-Z])\)'
PATTERN_DETECT_TOWER_06 = r'.*Tower[ ]{0,}(?P<tower>[0-9A-Za-z]{1,2})'
PATTERN_DETECT_TOWER_07 = r'(?:Tower|Block|Mansion|Court|Condominium)[ ]{1,}(?P<tower>[0-9A-Za-z]{1,2})[ ]{1,}\(.*?\)'
PATTERN_DETECT_TOWER_08 = r'(?:Tower|Block|Mansion|Court|Condominium)[ ]{1,}[0-9A-Za-z]{1,2}[ ]{1,}\(T(?P<tower>[0-9A-Z]{2}).*?\)'


PATTERN_BLOCK_PL_01 = r'第(?P<block_c>.*)座\s*Tower\s*(?P<block_e>.*)'
PATTERN_BLOCK_PL_02 = r'(?P<block_c>.*)座\s*Block\s*(?P<block_e>.*)'

PATTERN_FLOOR_RT_01 = r'(?P<floor>[0-9A-Za-z]+)\/F.s*&'
PATTERN_FLOOR_RT_02 = r'(?P<floor>\d+)\s?(?:&|-|,|and)'

PATTERN_FLOOR_PL_01 = r'.*?(?P<floor>\d+)/F'
PATTERN_FLOOR_PL_02 = r'(?P<floor>[0-9A-Za-z]+)'
PATTERN_FLOOR_PL_03 = r'(?P<floor_c>.*)樓\s*(?P<floor_e>.*)/F'

PATTERN_UNIT_RT_01 = r'House No.(?P<flat>[0-9A-Za-z]+)'

PATTERN_UNIT_PL_01 = r'[ ]{0,}(?P<flat>[0-9A-Za-z]+)[ ]{0,}(?P<flat_appx>.*)'
PATTERN_UNIT_PL_02 = r'.*?Unit[ ]{0,}(?P<flat>[0-9A-Za-z]+)(?P<flat_appx>)'
PATTERN_UNIT_PL_03 = r'(?P<flat_c>.*)單位\s*Unit\s*(?P<flat_e>.*)'
PATTERN_UNIT_PL_04 = r'.*?(?P<flat>House [A-Z]$)(?P<flat_appx>)'
PATTERN_UNIT_PL_05 = r'.*?House No.(?P<flat>\d+)(?P<flat_appx>)'


def parse_flat(value):
    parse_flat = None
    if value is None:
        return value
         
    match = re.search(PATTERN_UNIT_RT_01, value, re.IGNORECASE)
    if match is not None:
        parse_flat = match.group('flat')
    else:
        if '\n' in value and "Duplex" not in value.splitlines()[-1] :
            parse_flat = value.splitlines()[-1]
        else:
            parse_flat = value.splitlines()[0]
    
    return parse_flat

def parse_flat_from_table(value):
    
    if value is not None:
        match = re.search(PATTERN_UNIT_PL_03, value)
        if match is not None:
            value = match.group('flat_e')
    
    # handle this case 'A1, A2, A3, A5, A6, A7, B1, B2, B3, B5, B6, B7, C2,\nC3, C5, C6, C7, C8, C9, C10, C11, C12, D1, D2, D3, D5,\nD6, D7, D8'
    value = value.replace('\n', ',')
    # handle this case 'A1, A2, A3, A5, A6, A7, B1, B2, B3, B5, B6, B7, C2,,C3, C5, C6, C7, C8, C9, C10, C11, C12, D1, D2, D3, D5,,D6, D7, D8'
    value = re.sub('[,，]+', ',', value)    
    # handlE for A1,A2,A3,
    value = value.strip(',')
    res_list = value.split(',')
    res_list_adj = []
    for item in res_list:
        res = parse_flat(item.strip())
        if not check_empty_str(res):
            res_list_adj.append(res)

    res_list = sorted(list(set(res_list_adj)))
    return ','.join(res_list).strip(',')
    
def parse_block(value):
    
    parse_block = None
    # if None return None
    if value is None:
        return value
    elif isinstance(value, int):
        parse_block = str(value)
    elif isinstance(value, float):
        parse_block = str(int(value))
    elif '\n' in value:
        words = [s for s in value.split('\n') if re.match(r'^[A-Za-z0-9\\\&\/\,\(\)\‧ ]*$', s)]        
        value = ' '.join(words).strip()
        
        # solve the problem in GRAND VICTORIA phase 1 in page 51 for the following sentence in block
        # 'An extra 2%\ndiscount on\nthe Price\nwould be\noffered to the\nPurchasers as\nthe "Home
        
        blocks = value.splitlines()
            
        for index, block in enumerate(blocks):
            if re.search(PATTERN_BLOCK_ENG, block, re.IGNORECASE):
                parse_block = block
                break

        if parse_block is None:
            if len(blocks) >= 2:
                if re.search(PATTERN_CHINESE, blocks[0]):
                    parse_block = blocks[1]
                else:
                    parse_block = blocks[0]
            else:
                parse_block = value.replace('\n', ' ')
    elif '\n' not in value and re.search(PATTERN_BLOCK_ENG, value, re.IGNORECASE) and not re.search(PATTERN_CHINESE, value, re.IGNORECASE):
        parse_block = value.split(" ")[-1]
    
    elif '\n' not in value and re.search(PATTERN_BLOCK_ENG, value, re.IGNORECASE) and re.search(PATTERN_CHINESE, value, re.IGNORECASE):
        parse_block = value.split(" ")[1]        
    elif re.search(PATTERN_CHINESE, value):
        words = re.findall(r'[A-Za-z0-9\\\&\/\,\(\) ]+', value)
        parse_block = " ".join(words).strip()
    else:
        parse_block = value
        
    patterns = [PATTERN_DETECT_TOWER_01, PATTERN_DETECT_TOWER_02,
                PATTERN_DETECT_TOWER_08, PATTERN_DETECT_TOWER_07, 
                PATTERN_DETECT_TOWER_03, PATTERN_DETECT_TOWER_04, 
                PATTERN_DETECT_TOWER_05, PATTERN_DETECT_TOWER_06]
    for pattern in patterns:        
        match = re.match(pattern, parse_block, re.IGNORECASE)
        if (match is not None):
            parse_block = match.group('tower')
            break

    parse_block = re.sub(r'[\r\n\s]+', ' ', parse_block)
    
    if parse_block == 'West Wing':
        parse_block = 'W'
    elif parse_block == 'East Wing':
        parse_block = 'E'
        
    # for pid 2416/dev id 8665 wetland        
    parse_block = re.sub('T([0-9][A-Z])', '\g<1>', parse_block)
    
    # for dev id 9945
    parse_block = parse_block.replace('DVWR','')
    
    # for dev id 8485
    parse_block = parse_block.replace('J LOFT', '')
            
    return str(parse_block).upper()
     
def parse_block_from_table(value):

    if value is not None:
        for pattern in [PATTERN_BLOCK_PL_01, PATTERN_BLOCK_PL_02]:
            match = re.search(pattern, value)
            if match is not None:
                value = match.group('block_e')
                break
    
    value = value.replace('\n', ',')
    
    value = re.sub('[，]+', ',', value)    
    value = re.sub('[,]+', ',', value)    
    value = value.strip(',')
    res_list = value.split(',')

    res_list_adj = []
    for item in res_list:
        res = parse_block(item.strip())
        if not check_empty_str(res):
            res_list_adj.append(res)
    res_list = sorted(list(set(res_list_adj)))
    return ','.join(res_list).strip(',')
         
def parse_floor(value):
    parse_floor = None
    # if None return None
    if value is None:
        return value
    
    if isinstance(value, int):
        parse_floor = str(value)
    elif isinstance(value, float):
        parse_floor = str(int(value))
    elif value.isdigit():
        parse_floor = str(value).lstrip("0")
    else:
        parse_floor = value
        
    words = [s for s in parse_floor.split('\n') if re.match(r'^[A-Za-z0-9\\\&\/\,\(\)\- ]*$', s)]       
    parse_floor = ' '.join(words).strip()
                                
    # replace () after cleansing chinese
    parse_floor = re.sub(r'\(\s*\)', '', parse_floor)    
    parse_floor = re.sub(r'[\n\r\t ]+', ' ', parse_floor)    
    match = re.search(r'(?P<floor>.*\))', parse_floor, re.IGNORECASE)
    if match is not None:
        parse_floor = match.group('floor')
    
    patterns = [PATTERN_FLOOR_RT_01, PATTERN_FLOOR_RT_02]
    for pattern in patterns:
        match = re.match(pattern, str(parse_floor), re.IGNORECASE)
        if (match is not None):
            parse_floor = match.group('floor')

    # remove all /F after parsing
    parse_floor = re.sub(r'/F', '', parse_floor)    
   
    return str(parse_floor).upper()

def parse_floor_pl(value):
    parse_floor_pl = None
    # if None return None
    if value is None:
        return value
    
    if isinstance(value, int):
        parse_floor_pl = str(value)
    elif isinstance(value, float):
        parse_floor_pl = str(int(value))
    elif value.isdigit():
        parse_floor_pl = str(value).lstrip("0")
    elif '\n' in value:
        floor = value.splitlines()
        parse_floor_pl = floor[-1]
    else:
        parse_floor_pl = value
    
    patterns = [PATTERN_FLOOR_PL_01, PATTERN_FLOOR_PL_02]
    for pattern in patterns:
        match = re.match(pattern, str(parse_floor_pl), re.IGNORECASE)
        if (match is not None):
            parse_floor_pl = match.group('floor')

            
    return str(parse_floor_pl).upper()

def parse_saleable_area_pl(value):
    parse_sa_pl = None
    ## '53.421(575)\n露台 Balcony: 2.024(22);\n工作平台 Utility Platform: -'
    if value is None:
        return value 
    
    match = re.search(r'\((\d+)\)', str(value).split('\n')[0].replace(',',''), re.IGNORECASE)
    
    if match:
        area = match.group(1)
    else:
        area = None
        
    if area:
        parse_sa_pl = float(area)
    
    return parse_sa_pl
    
def parse_floor_from_table(value):
    
    if value is not None:
        match = re.search(PATTERN_FLOOR_PL_03, value)
        if match is not None:
            value = match.group('floor_e')
                     
    value = re.sub('[，]+', ',', value)            
    value = re.sub('[,]+', ',', value)    
    value = value.strip(',')
    
    # sample string  2樓,21樓, 16樓-17樓、18樓、27樓、28樓、30樓 及 31樓<br>16/F-17/F, 18/F, 27/F, 28/F, 30/F & 31/F
    res = None
    # if None return None
    if value is None:
        return value
    
    res = value
    
    pattern_subs = [
        {"from": "樓", "to": ""},
        {"from": "/F", "to": ""},         
        {"from": "(至|to)", "to": "-"},         
        {"from": "[-]+", "to": "-"},         
        {"from": r"([\n及\&\、]|<br>)", "to": ","},  
        {"from": r"\s+", "to": ""},                    
    ]
    
    for pattern in pattern_subs:
        res = re.sub(pattern['from'], pattern['to'], res, flags=re.IGNORECASE)
    
    res_list=list(set(res.split(',')))
    # pack leading zero for sorting and extract word (e.g. "16-17" before "-" for sorting)
    res_list_dict = [{'key': item, 'sort_key': f'0{item}'[-2:] if not '-' in item else f"0{item.split('-')[0]}"[-2:]} for item in res_list]  
    res_list_dict = sorted(res_list_dict, key=lambda d: d['sort_key'])  
    res = ','.join([item['key'] for item in res_list_dict]) 

    return res.upper().strip(',')

def parse_unit_pl(value):
    parse_unit_pl = {"flat": None, "flat_appx": None}
    # value_to_remove = ['Garden Villa','Sky Villa']
    
    if value is None:
        return parse_unit_pl
    value_to_remove = [r'.*[\n\r ]+Villa\s(?P<value>[A-Z0-9]*)']
    
    if isinstance(value, int):
        value = str(value)
    elif isinstance(value, float):
        value = str(int(value))
    ## remove \n
    elif '\n' in value:
        value = value.replace('\n', ' ')

    ## remove redundant word
    for word in value_to_remove:
        # if word in value:
        #     value = value.replace(word,"")
        # use regex to extract value instead
        match = re.search(word, value, re.IGNORECASE)
        if match is not None:
            value = match.group("value")
            
    if value is None:
        parse_unit_pl = parse_unit_pl
            
    else:
        patterns = [PATTERN_UNIT_PL_05, PATTERN_UNIT_PL_04, PATTERN_UNIT_PL_02, PATTERN_UNIT_PL_01]
        for pattern in patterns:
            matches = re.match(pattern, value)
            if matches:
                flat_value = matches.group("flat")
                if 'House' in flat_value:
                    flat_value = flat_value.replace('House ','H')
                flat_appx_value = matches.group("flat_appx")
                if flat_appx_value == "":
                    flat_appx_value = None
                parse_unit_pl = {"flat": flat_value.upper() if flat_value is not None else flat_value, "flat_appx": flat_appx_value}
                break
        
    return parse_unit_pl

def parse_price_pl(value, dev_id):
    if value is None:
        return value
    
    if 'sold' in str(value).lower():
        return 0
    
    if '作' in value:
        value = value.replace('作','')
        
    if 'TheQueens' in value:
        value = value.replace('TheQueens','')
    
    if '\n.' in value:
        value = value.replace('.','')
        
    if isinstance(value, int):
        value = str(value)
    elif isinstance(value, float):
        value = str(int(value))
    
    parse_price_pl = value
    if '\n' in value:
        price = value.splitlines()
        parse_price_pl = price[-1]
    
    # elif dev_id == 10707:
    #     price = value.splitlines()
    #     parse_price_pl = price[0]

    else:
        parse_price_pl = parse_price_pl
    
    translation_table = str.maketrans('', '', ', $ HK')
    parse_price_pl = parse_price_pl.translate(translation_table)
    
    return parse_price_pl

def pl_remark_floor_transform(value):
    if isinstance(value,list):
        value = value[0]
        
    value = re.sub(r'\s+', '', value)

    if 'and' in value or '&' in value:
        value = re.sub(r'[&and]+', ',', value)

    if ',' in value:
        value = value.split(',')
    
    else:
        value = [value]

    for index, data in enumerate(value):
        floor_range_pattern = r'((?:\d+|[A-Z]))(?:\/F|st|)\s?(?:to|-)\s?(\d+)(?:\/F|th|)'
        match1 = re.findall(floor_range_pattern, data, re.IGNORECASE)
        if len(match1) != 0:
            start_floor = int(match1[0][0])
            end_floor = int(match1[0][1])
            expanded_range = [str(i) for i in range(start_floor, end_floor + 1)]
            value[index] = expanded_range

    floor_info = re.findall(r'\d+', str(value))
    
    return floor_info

def add_back_block_column(table_obj):
    # if dev_id in [9225,5685,9925]:
    for index,row in enumerate(table_obj):
        field_floor = row[0] if len(row) > 1 else None
        field_house = row[0] if len(row) > 1 else None
        field_of_desp = row[0] if len(row) > 1 else None
        field_floor_exist = (re.search(r'[\n]{0,}Floor$', field_floor, re.IGNORECASE)) if field_floor is not None else False
        field_house_exist = (re.search(r'House number', field_house, re.IGNORECASE)) if field_house is not None else False
        field_of_desp_exist = (re.search(r'Description of|Descripton of|大廈名稱|\nBlockName|樓層|Floor|物業的描述|\nDescription\s*of\s*Residential|\n{0,1}Part\s*2', field_of_desp, re.IGNORECASE)) if field_of_desp is not None else False
        if isinstance(row, list) and len(row) == 15:
            if field_floor_exist:
                row.insert(0, '大廈名稱\nBlockName')
            elif field_of_desp_exist:
                row.insert(1, None)
            else:
                row.insert(0, None)
                
        if isinstance(row, list) and len(row) == 14:
            if field_house_exist:
                row.insert(0, '大廈名稱\nBlockName')
                row.insert(1, '樓層\nFloor')
            elif field_of_desp_exist:
                row.insert(1, None)
                row.insert(2, None)
            else:
                row.insert(0, None)
                row.insert(1, None)
        
    return table_obj