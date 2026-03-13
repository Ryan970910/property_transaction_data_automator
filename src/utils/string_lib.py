import random
import re
from datetime import datetime
# from providers.constant_sales_managers import *

REGEX_SPACING_CHAR_TO_SINGLE_SPACE = '[\t\r\n\v ]+'

def parse_value_for_compare(value):
    if isinstance(value, datetime):
        value = value.strftime("%Y-%m-%d %H:%M:%S")
    else: 
        value = str(value)
    return value

def check_empty_str(value):
    return value is None or value.strip() == ''

def check_empty_value(value):
    return value is None or value == 0

# for  ；丶。  12734 = ，
CID_SYMBOL_MAPPING = {740:12290, 28859:65292}
CID_SYMBOL_MAPPING_CK = {271: 98, 272: 99, 373:109, 374:110, 396:114, 448:118, 449:119, 454:120, 455:121}

def cid_to_char(cid_char, dev_id=None, sales_manager=None):
    # resource from this link
    # https://www.zhihu.com/question/55063377
    
    map_value, map_key_index = None, 0
    cid_char_ord = int(re.findall(r'\(cid\:(\d+)\)', cid_char)[0])

    # dev_id 7227, 7925, 8505, 9145, 9385, 9445, 9827 belong to CHEUNG KONG
    if dev_id in [6766, 7227, 7925, 8505, 9145, 9385, 9445, 9827 ]:
   
        if cid_char_ord in CID_SYMBOL_MAPPING:
            map_value = CID_SYMBOL_MAPPING[cid_char_ord]
        elif cid_char_ord in CID_SYMBOL_MAPPING_CK:
            map_value = CID_SYMBOL_MAPPING_CK[cid_char_ord]
        elif 1004 <= int(cid_char_ord) <= 1013:
            # number
            map_key_index = -956        
        elif 372 <= int(cid_char_ord) <= 404:
            # number
            map_key_index = -282                                
        elif int(cid_char_ord) <= 1000:
            map_key_index = 11550        
        elif int(cid_char_ord) < 28859:
            map_key_index = 12376
        else:
            map_key_index = 36433            
    # for koko hill -197?
        # map_key_index = -197                  
    elif sales_manager is not None and sales_manager.upper() in [ 'CHEUNG KONG' ]:
        if cid_char_ord in CID_SYMBOL_MAPPING:
            map_value = CID_SYMBOL_MAPPING[cid_char_ord]
        elif cid_char_ord in CID_SYMBOL_MAPPING_CK:
            map_value = CID_SYMBOL_MAPPING_CK[cid_char_ord]
        elif 1004 <= int(cid_char_ord) <= 1013:
            # number
            map_key_index = -956        
        elif 372 <= int(cid_char_ord) <= 404:
            # number
            map_key_index = -282                                
        elif int(cid_char_ord) <= 1000:
            map_key_index = 11550        
        elif int(cid_char_ord) < 28859:
            map_key_index = 12376
        else:
            map_key_index = 36433        

    res = ''                    
    try:
        res = chr(max(0, cid_char_ord + map_key_index) if map_value is None else map_value)        
    except Exception as err:
        print(f'cid_char_ord: {err}')
        print(f'cid_char_ord: {cid_char_ord}, map_key_index: {map_key_index}, map_value: {map_value} ')        
        print(f'cid_char_ord: {type(cid_char_ord)}, map_key_index: {type(map_key_index)}, map_value: {type(map_value)} ')        
        
    return res

def correct_cid_char_pattern(text, dev_id, sales_manager=None):
    if check_empty_str(text):
        return None
    
    match_cid = re.findall(r'\(cid\:\d+\)', text)
    if match_cid is not None:
        for cid in match_cid: 
            text=text.replace(cid, cid_to_char(cid, dev_id, sales_manager))                
    
    return text

def correct_unicode_char_pattern(text):
    if check_empty_str(text):
        return None
    
    match_uid = re.findall(r'\\u[a-z0-9]{4}', text)
    if match_uid is not None:
        for cid in match_uid: 
            text=text.replace(cid, cid_to_char(cid))                
    
    return text

def standardize_word_en_for_compare(text):
    if check_empty_str(text):
        return None

    pattern_standards = [
        {'from': r'[^A-Za-z0-9]+', 'to': ''}
    ]
    for pattern in pattern_standards:
        text = re.sub(pattern['from'], pattern['to'], text)
        
    return text.strip().upper()