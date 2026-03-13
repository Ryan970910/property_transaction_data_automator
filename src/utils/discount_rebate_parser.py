import sys
import re
import pycld2 as cld2
import logging as logger
import traceback

def clean_completion_day(value):
    res = value    
    patterns = [
        'Within (?P<completion_day_1>\d+) or (?P<completion_day_2>\d+) days',
        'Within (?P<completion_day_1>\d+) days',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, value)
        value_list = []
        if match is not None:
            value_list.append(int(match.group('completion_day_1')))        
            if match.groupdict().get('completion_day_2'):
                value_list.append(int(match.group('completion_day_2')))        
        
            value_list.sort(reverse=True)                
        
            res = f"Within {value_list[0]} days"
            return res
            
    return res
            
def clean_early_settle_amount(value):
    res = value
    patterns = [
        '(?P<percent_1>\d+(?:\.\d+){0,1})% or (?P<percent_2>\d+(?:\.\d+){0,1})% of the purchase price',
        '(?P<percent_1>\d+(?:\.\d+){0,1})% of the purchase price',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, value)
        value_list = []
        if match is not None:
            value_list.append(float(match.group('percent_1')))        
            if match.groupdict().get('percent_2'):
                value_list.append(float(match.group('percent_2')))        
        
            value_list.sort(reverse=True)                
        
            res = f"{value_list[0]}% of the purchase price "
            return res
        
    return res

def clean_payment_plan(value):
    func_name = sys._getframe().f_code.co_name
    
    texts = value.split('\n')
    en_text = value
    for text_to_detect in texts:
        try:
            res = cld2.detect(text_to_detect)
            for x in res[2]:
                if x[1] == 'en':
                    en_text = text_to_detect

        except Exception as err:
            # explicit convert to str to prevent "expected string or byte-like array"
            match_error_as_info = re.search(r'input contains invalid UTF-8', str(err))
            if match_error_as_info is not None:
                logger.info(f"{func_name}: warning: {err}, text: {value}, text_to_detect: {text_to_detect}")
            else:            
                logger.error(f"{func_name}: Error: {err}, text: {value}, text_to_detect: {text_to_detect}")
                logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                        
                            
    return en_text
