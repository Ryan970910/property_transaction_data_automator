import re
from providers import RtDbConnector
import logging
import utils.logging_setup as logging_setup

import sys
import traceback
import itertools
from providers.srpe_orm import *
from utils.others import *
from word2number import w2n
from datetime import datetime
from dateutil import parser
from utils.date_formatter import *

### Payment Discount
RM_PD_01 = {"regex":r'Payment (?:Plan|Method)\s?\((?P<payment_discount>[0-9\.]{1,}%)\ discount (?:on|from) (?:the|) (?:price|p|pric|pri)\s?(?:\)|\()', "regex_code":'RM_PD_01'}
RM_PD_02 = {"regex":r'(?:-|:) (?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from) (?:the|) price', "regex_code":'RM_PD_02'}
RM_PD_03 = {"regex": r'Payment Plan (?:[a-zA-Z]+\d+|\d+[a-zA-Z]+|[a-zA-Z]+|\d+(?!%)) \(.*?\) (?P<payment_discount>[0-9\.]{1,}%)', "regex_code": 'RM_PD_03'}
RM_PD_04 = {"regex": r'(?P<payment_discount>[0-9\.]{1,})% discount from the price for (?P<unit_type>.*?)unit', "regex_code": 'RM_PD_04'}

### Other Immediate Discount
RM_ID_01 = {"regex":r'An extra (?P<im_discount>[0-9\.]{1,}%).*?discount (?:on|from) the Price', "regex_code": 'RM_ID_01'}
RM_ID_02 = {"regex":r'(?:A|A\)) (?P<im_discount>[0-9\.]{1,}%) discount (?:on|from) (?:the|) Price', "regex_code": 'RM_ID_02'}
RM_ID_03 = {"regex":r'(?P<im_discount>[0-9\.]{1,}%) discount from the Specified Amount', "regex_code": 'RM_ID_03'}
RM_ID_04 = {"regex":r'a not more than (?P<im_discount>[0-9\.]{1,}%) discount (?:on|from) (?:the|) Price', "regex_code": 'RM_ID_04'}
RM_ID_05 = {"regex":r'(?P<im_discount>[0-9\.]{1,}%) discount (?:on|from) the Price would be offered', "regex_code": 'RM_ID_05'}
RM_ID_06 = {"regex":r'the Purchaser will be offered (?P<im_discount>[0-9\.]{1,}%) discount (?:on|from) the Price', "regex_code": 'RM_ID_06'}
RM_ID_07 = {"regex": r'the amount capped at (?P<im_discount>[0-9\.]{1,}%) of the purchase price', "regex_code": 'RM_ID_07'}
RM_ID_08 = {"regex":r'discount - (?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from) (?:the|) price', "regex_code": 'RM_ID_08'}

### Cash Rebate
RM_CR_01 = {"regex":r'An (?P<cash_rebate>[0-9\.]{1,}%) rebate (?:on|from) the Transaction Price', "regex_code": 'RM_CR_01'}
RM_CR_02 = {"regex":r'(?:value|price|cash subsidy) of HK\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?)', "regex_code": 'RM_CR_02'}
RM_CR_03 = {"regex":r'Cash Rebate shall be equal to (?P<cash_rebate>[0-9\.]{1,}%) of the net pruchase price', "regex_code": 'RM_CR_03'}
RM_CR_04 = {"regex":r'Cash Rebate.*?(?P<cash_rebate>[0-9\.]{1,}%) of the transaction price', "regex_code": 'RM_CR_04'}
RM_CR_05 = {"regex":r'the Purchaser will be offered (?:a|) HK\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?) (?:discount|deduction) on the Price', "regex_code": 'RM_CR_05'}
RM_CR_06 = {"regex":r'cash rebate.*?within \d+ days.*?(\d+)% of the (?:purchase|transaction) price', "regex_code": 'RM_CR_06'}
RM_CR_07 = {"regex":r'(?P<cash_rebate>[0-9\.]{1,}%) of the transaction price as .*? cash rebate', "regex_code": 'RM_CR_07'}
RM_CR_08 = {"regex": r'early bird discount.*?the fixed amount of\s*\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?)', "regex_code": 'RM_CR_08'}
RM_CR_09 = {"regex": r'\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?) .*? voucher', "regex_code": 'RM_CR_09'}
RM_CR_10 = {"regex": r'Cash Rebate.*?in the amount of HK\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?)', "regex_code": 'RM_CR_10'}
RM_CR_11 = {"regex": r'a total value equivalent to HKD\s?\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?)\s?\(.*?\)', "regex_code": 'RM_CR_11'}


### Mortgage Loan
RM_ML_01 = {"regex":r'(?P<mortgage_loan>(?:First|1st)) Mortgage', "regex_code":'RM_ML_01'}
RM_ML_02 = {"regex":r'(?P<mortgage_loan>(?:Second|2nd)) Mortgage', "regex_code":'RM_ML_02'}

### Stamp Duty
# RM_SD_01 = {'regex':r'stamp duty\s.*?\s(?P<stamp_duty>[0-9\.]{1,}%) of the (?:Transaction|Purchase) Price', "regex_code": 'RM_SD_01'}
RM_SD_01 = {"regex":r'An extra (?P<stamp_duty>[0-9\.]{1,}%) discount (?:on|from) (?:the|) Price', "regex_code": 'RM_SD_01'}
RM_SD_02 = {"regex":r'Stamp Duty (?:Discount|Subsidy Benefit)\s?.*?(?P<stamp_duty>[0-9\.]{1,}%) discount (?:on|from) the Price', "regex_code": 'RM_SD_02'}
RM_SD_03 = {"regex":r'Stamp Duty Payment Discount\s?.*?shalle be the lower of (?P<stamp_duty>[0-9\.]{1,}%) of the Purchase Price', "regex_code": 'RM_SD_03'}
# RM_SD_04 = {"regex":r'Benefit.*?(?P<stamp_duty>[0-9\.]{1,}%) of the Purchase Price', "regex_code":'RM_SD_04'}
RM_SD_05 = {"regex":r'The amount is equal to the actual amount of ad valorem stamp duty.*?(?P<stamp_duty>[0-9\.]{1,}%) of the Transaction Price', "regex_code": "RM_SD_05"}
RM_SD_06 = {"regex":r'Stamp Duty Cash Rebate\s?.*?is equivalent to (?P<stamp_duty>[0-9\.]{1,}%) of the transaction price', "regex_code":'RM_SD_06'}
RM_SD_07 = {"regex": r'ad valorem stamp duty \(maximum (?:(\d+%) of the transaction price)\)', "regex_code": 'RM_SD_07'}
RM_SD_08 = {"regex": r'ad valorem stamp duty \(maximum HK\$([0-9,]+(?:\.[0-9]{2})?)\)', "regex_code": 'RM_SD_08'}
RM_SD_09 = {"regex": r'ad valorem stamp duty.*?the amount being ([0-9\.]{1,}%) of the Transaction Price', "regex_code": 'RM_SD_09'}
RM_SD_10 = {"regex": r'(?P<stamp_duty>[0-9\.]{1,}%) discount.*?as "ad valorem stamp duty"', "regex_code": 'RM_SD_10'}

### Car Park Option
RM_CP_01 = {"regex": r'(?:priority to|) purchase (?:of |)(?:not more than |)(\b(?:[A-Za-z]+|\d+)\b) (?:\b(?:[A-Za-z]+|\d+)\b |)car[ ]{0,1}parking space', "regex_code":'RM_CP_01'}
RM_CP_02 = {"regex": r'purchase \(.*?\) (?:of |)(\b(?:[A-Za-z]+|\d+)\b) (?:\(\d+\) |)Residential (?:Car|) Parking Space', "regex_code": 'RM_CP_02'}

### Warrenty Offer
RM_MY_01 = {"regex": r'\b(?P<maintenance_year>[1-9]{1,}|[A-Za-z]+)\b Years Warranty', "regex_code": 'RM_MY_01'}

### Tailored Regex for Montego Bay (dev_id: 7306)
RM_PD_01_MB = {"regex": r'Payment Plan Benefit - (?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from) the price', "regex_code": 'RM_PD_01_MB'}
RM_PD_02_MB = {"regex": r'(?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from) the price would be offered', "regex_code": 'RM_PD_02_MB'}
RM_ID_01_MB = {"regex": r'優惠.*?(?P<benefit_name>.*?)\s?Discount (?:- |)(?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from) the price', "regex_code":'RM_ID_01_MB'}
RM_ID_02_MB = {"regex": r'The Purchaser will be offered (?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from) the price', "regex_code":'RM_ID_02_MB'}
RM_CR_01_MB = {"regex":r'within \d+ days.*?(\d+)% of the (?:purchase|transaction) price', "regex_code": 'RM_CR_01_MB'}

class RemarkParser():
    def __init__(self, rt_db_connector:RtDbConnector, regexs, remark_value_to_parse):
        self.logger = logging.getLogger(__name__)
        self.rt_db_connector = rt_db_connector
        self.regexs = regexs
        self.remark_value_to_parse = remark_value_to_parse
        logging_setup.setup_logging()
    
    # def destroy(self):
    #     super().destroy()  
        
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
        for value_pair in remark_value_to_parse:
            parsed_result_temp = {"info_id":None,
                            "info_text":None,
                            "info_value":None,
                            "info_value_text":None,
                            "info_sup_text":None,
                            "value_based":None,
                            "price_based":None,
                            "price_deduct_factor":None,
                            "regex_code":None,
                            "srpe_dev_doc_remark_id":None}
            
            input_value = value_pair['para_text']
            dev_id = value_pair['dev_id']
            table_pattern = r'within.*?\d+ days.*?([0-9\.]{1,})% of (?:the |)(?:purchase|transaction) price'
            last_pay_percent_threshold = 70.0
            is_table = re.findall(table_pattern, input_value.lower(), re.IGNORECASE)
            sd_regex = [d for d in regexs if d.get('info_id') == "stamp_duty"]
            non_sd_regex = [d for d in regexs if d.get('info_id') != "stamp_duty"]
            non_sd_regex_dict = {} 
            for key, gp in itertools.groupby(non_sd_regex, key=lambda x:x['info_id']):
                non_sd_regex_dict[key] = list(gp)
            
            if ("stamp duty" not in input_value.lower() or "stamp duty ordinance" in input_value.lower() or "payment method" in input_value.lower() or "early completion benefit" in input_value.lower()) and dev_id != 7306:
                for group, regs in non_sd_regex_dict.items():
                    regex_codes_cash = ['RM_TP_CP01','RM_TP_CP02', 'RM_TP_CP03']
                    regex_codes_stage = ['RM_TP_SP01']
                    regex_codes_to_skip = ['RM_PD_04', 'RM_PP_01']
                    for sub_regs in regs:
                        parsed_result = parsed_result_temp.copy()
                        match = []
                        #below if-elif block used to parse the table
                        if sub_regs['regex_code'] == 'RM_CR_06' and 'rebate' not in input_value.lower(): 
                            match = []
                            
                        elif sub_regs['dev_id'] is not None and str(dev_id) != sub_regs['dev_id']:
                            match = []
                            
                        elif sub_regs['regex_code'] == 'RM_CR_04' and len(is_table) != 0:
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
                                                              
                        else:
                            match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                            
                               
                        if sub_regs['info_id'] == 'cp_option' and len(match) != 0:
                            match = [x for x in match if x != 'the' and x != 'any' and x != 'Parking']
                            try:    
                                if match[-1] == 'a':
                                    match[-1] = match[-1].replace('a', '1')
                                match = [str(w2n.word_to_num(str(match[-1])))]
                            except Exception as error:
                                match = []
                                pass
                            
                        if len(match) != 0 and sub_regs['regex_code'] not in regex_codes_to_skip and all(str(x).lower() == str(match[0]).lower() for x in match) and sub_regs['regex_code'] not in regex_codes_cash and sub_regs['regex_code'] not in regex_codes_stage:
                            try:
                                replacements = {'%': '', ',':'','First':'1', 'Second':'2', 'first':'1', 'second':'2', '1st':'1', '2nd':'2'}
                                for old, new in replacements.items():
                                    match[-1] = match[-1].replace(old, new)
                                if sub_regs['regex_code'] == 'RM_PD_05':
                                    parsed_result['info_value'] = float(match[-1])*(-1.0)
                                elif sub_regs['regex_code'] == 'RM_MY_02' or sub_regs['regex_code'] == 'RM_MY_04':
                                    parsed_result['info_value'] = float(match[-1])/12
                                elif sub_regs['regex_code'] == 'RM_ID_09':
                                    parsed_result['info_value'] = float(match[-1])*12
                                else:
                                    parsed_result['info_value'] = float(match[-1])
                            except Exception as error:
                                    pass
                                
                            if ("club" in input_value.lower() or "members" in input_value.lower()) and sub_regs['regex_code'] != 'RM_CR_11':
                                parsed_result["info_sup_text"] = "club"
                            
                            if sub_regs['regex_code'] == 'RM_ID_08' or sub_regs['regex_code'] == 'RM_ID_09':
                                parsed_result['info_sup_text'] = 'management_fees'
                            
                            if sub_regs['regex_code'] == 'RM_CR_06':
                                parsed_result['info_sup_text'] = 'early_settlement'
                                
                            parsed_result['info_text'] = value_pair['bullet_id']
                            parsed_result['value_based'] = sub_regs['value_based']
                            parsed_result['info_id'] = sub_regs['info_id']   
                            parsed_result['price_based'] = sub_regs['price_based']
                            parsed_result['regex_code'] = sub_regs['regex_code']
                            parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                            result_list.append(parsed_result)
                            break
                        
                        elif len(match) != 0 and sub_regs['regex_code'] not in regex_codes_to_skip and not all(x == match[0] for x in match) and sub_regs['regex_code'] not in regex_codes_cash and sub_regs['regex_code'] not in regex_codes_stage:
                            for result in match:
                                parsed_result = parsed_result_temp.copy()
                                
                                try:
                                    replacements = {'%': '', ',':'','First':'1', 'Second':'2', 'first':'1', 'second':'2', '1st':'1', '2nd':'2'}
                                    for old, new in replacements.items():
                                        result = result.replace(old, new)
                                    if sub_regs['regex_code'] == 'RM_PD_05':
                                        parsed_result['info_value'] = float(result)*(-1.0)
                                    elif sub_regs['regex_code'] == 'RM_MY_02' or sub_regs['regex_code'] == 'RM_MY_04':
                                        parsed_result['info_value'] = float(match[-1])/12
                                    else:
                                        parsed_result['info_value'] = float(result)
                                        
                                except Exception as error:
                                    pass
                                
                                if "club" in input_value.lower() or "all star developer fans" in input_value.lower() or 'members' in input_value.lower():
                                    parsed_result["info_sup_text"] = "club"
                                
                                if sub_regs['regex_code'] == 'RM_ID_08' or sub_regs['regex_code'] == 'RM_ID_09':
                                    parsed_result['info_sup_text'] = 'management_fees'
                                
                                if sub_regs['regex_code'] == 'RM_CR_06':
                                    parsed_result['info_sup_text'] = 'early_settlement'
                                
                                if sub_regs['regex_code'] == 'RM_PD_04':
                                    parsed_result['info_value_text'] = match[-2]
                                parsed_result['info_text'] = value_pair['bullet_id']
                                parsed_result['value_based'] = sub_regs['value_based']
                                parsed_result['info_id'] = sub_regs['info_id']   
                                parsed_result['price_based'] = sub_regs['price_based']
                                parsed_result['regex_code'] = sub_regs['regex_code']
                                parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                                result_list.append(parsed_result)
                            break
                        
                        elif len(match) != 0 and sub_regs['regex_code'] not in regex_codes_to_skip and (sub_regs['regex_code'] in regex_codes_cash or sub_regs['regex_code'] in regex_codes_stage):       
                            if sub_regs['regex_code'] in regex_codes_cash:
                                if sub_regs['regex_code'] != 'RM_TP_CP02':
                                    update_info = [
                                        {'info_id': 'payment_type', 'info_value_text': 'c','regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                        {'info_id': 'payday_within', 'info_value': int(match[-1][-1]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                        {'info_id': 'last_pay_percent', 'info_value': float(match[-1][0]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']}
                                    ]

                                    for update in update_info:
                                        sub_parsed_result = parsed_result.copy()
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
                                        {'info_id': 'payday_by', 'info_value_text': date,'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                        {'info_id': 'last_pay_percent', 'info_value': float(match[-1][0]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']}
                                    ]

                                    for update in update_info:
                                        sub_parsed_result = parsed_result.copy()
                                        sub_parsed_result.update(update)
                                        result_list.append(sub_parsed_result)
                            
                            elif sub_regs['regex_code'] in regex_codes_stage:
                                update_info = [
                                    {'info_id': 'payment_type', 'info_value_text': 's','regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']},
                                    {'info_id': 'last_pay_percent', 'info_value': float(match[-1]),'regex_code': sub_regs['regex_code'],"info_text":value_pair['bullet_id'],"srpe_dev_doc_remark_id": value_pair['srpe_dev_doc_remark_id']}
                                ]
                                
                                for update in update_info:
                                    sub_parsed_result = parsed_result.copy()
                                    sub_parsed_result.update(update)
                                    result_list.append(sub_parsed_result)
                            break
                        
                        elif  len(match) != 0 and sub_regs['regex_code'] == 'RM_PD_04' and sub_regs['regex_code'] not in regex_codes_cash and sub_regs['regex_code'] not in regex_codes_stage: 
                            for result in match:
                                sub_parsed_result = parsed_result_temp.copy()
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
                        
                        elif len(match) != 0 and sub_regs['regex_code'] == 'RM_PP_01' and sub_regs['regex_code'] not in regex_codes_cash and sub_regs['regex_code'] not in regex_codes_stage:
                            parsed_result = parsed_result_temp.copy()
                            parsed_result['info_value_text'] = match[-1]
                            parsed_result['info_text'] = value_pair['bullet_id']
                            parsed_result['value_based'] = sub_regs['value_based']
                            parsed_result['info_id'] = sub_regs['info_id']   
                            parsed_result['price_based'] = sub_regs['price_based']
                            parsed_result['regex_code'] = sub_regs['regex_code']
                            parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                            result_list.append(parsed_result)
                            break
                                  
            elif dev_id != 7306:
                for reg in sd_regex:
                    parsed_result = parsed_result_temp.copy()
                    match = re.findall(reg['regex'], input_value, re.IGNORECASE)
                    if len(match) != 0:
                        parsed_result['info_text'] = value_pair['bullet_id']
                        parsed_result['value_based'] = reg['value_based']
                        parsed_result['info_value'] = float(match[-1].replace('%','').replace(',',''))
                        parsed_result['info_id'] = reg['info_id']   
                        parsed_result['price_based'] = reg['price_based']
                        parsed_result['regex_code'] = reg['regex_code']
                        parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                        parsed_result['price_deduct_factor'] = reg['price_deduct_factor']
                        result_list.append(parsed_result)
                        break
            
            elif dev_id == 7306:
                regex_codes_needed = ['RM_ML_01', 'RM_ML_02', 'RM_SD_07',
                                      'RM_ID_01','RM_PD_01_MB', 'RM_ID_01_MB', 
                                      'RM_ID_02_MB', 'RM_PD_02_MB','RM_SD_08',
                                      'RM_CR_01_MB','RM_CP_01','RM_CP_09']
                mb_regexs = [d for d in regexs if d.get('regex_code') in regex_codes_needed]
                input_value = input_value.split('\n')
                for index, value in enumerate(input_value):
                    for reg in mb_regexs:
                        parsed_result = parsed_result_temp.copy()
                        match = re.findall(reg['regex'], value, re.IGNORECASE)
                        if reg['info_id'] == 'cp_option' and len(match) != 0:
                            match = [x for x in match if x != 'the']
                            try:    
                                if match[-1] == 'a':
                                    match[-1] = match[-1].replace('a', '1')
                                match = [str(w2n.word_to_num(str(match[-1])))]
                            except Exception as error:
                                match = []
                                pass
                        if reg['regex_code'] == 'RM_CR_01_MB' and 'rebate' not in value.lower():
                            match = []
                            
                        if len(match) != 0:
                            parsed_result['info_text'] = value_pair['bullet_id']
                            parsed_result['value_based'] = reg['value_based']
                            parsed_result['info_id'] = reg['info_id']
                            parsed_result['regex_code'] = reg['regex_code']
                            parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                            parsed_result['price_deduct_factor'] = reg['price_deduct_factor']
                            parsed_result['price_based'] = reg['price_based']
                            
                            if reg['regex_code'] == 'RM_PD_01_MB':
                                parsed_result['info_value'] = float(match[-1].replace('%',''))
                                
                            elif reg['regex_code'] == 'RM_ID_02_MB' or reg['regex_code'] == 'RM_PD_02_MB':
                                benefit_name = input_value[index-2]
                                parsed_result['info_value'] = float(match[-1].replace('%',''))
                                
                                if 'payment plan benefit' in benefit_name.lower():      
                                    parsed_result['price_based'] = 'LP'
                                    
                                    
                                elif 'stamp duty' in benefit_name.lower():
                                    parsed_result['price_based'] = 'TP'
                                    parsed_result['price_deduct_factor'] = 'YL'
                                    
                            
                            elif 'stamp duty' in value.lower():
                                if reg['regex_code'] == 'RM_ID_01_MB':
                                    parsed_result['info_value'] = float(match[-1][1].replace('%',''))
                                
                                else:
                                    parsed_result['info_value'] = float(match[-1].replace('%','').replace(',',''))
                                    
                                parsed_result['info_id'] = 'stamp_duty'

                                if 'ad valorem' in value.lower():
                                    parsed_result['price_deduct_factor'] = 'YC'
                                else:
                                    parsed_result['price_deduct_factor'] = 'YL'
                                
                            
                            elif reg['regex_code'] == 'RM_CR_06':
                                parsed_result['info_value'] = float(match[-1].replace('%',''))
                                parsed_result['info_id'] = 'cash_rebate'
                                parsed_result['info_sup_text'] = 'early_settlement'
                            
                            else:
                                if reg['regex_code'] == 'RM_ID_01_MB':
                                    parsed_result['info_value'] = float(match[-1][1].replace('%',''))
                                
                                else:
                                    replacements = {'%': '', ',':'','First':'1', 'Second':'2', 'first':'1', 'second':'2', '1st':'1', '2nd':'2'}
                                    for old, new in replacements.items():
                                        match[-1] = match[-1].replace(old, new)                    
                                    parsed_result['info_value'] = float(match[-1])
                                    
                                    

                            result_list.append(parsed_result)   
                                                
                            result_list = remove_duplicate_match_remark(result_list)
        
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
                     

