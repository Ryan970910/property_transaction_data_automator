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
from utils.set_common_field_pl_remark_parser import *
from dateutil import parser
from utils.date_formatter import *
from collections import defaultdict
from datetime import timedelta
from word2number import w2n
import math

class PlRemarkParserV2():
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
    
    def handle_cash_rebate(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        """
        Handles the parsing and classification of cash rebate related remarks from the input value.
        Args:
            value_pair (dict): A dictionary containing data type regex code and other related information.
            input_value (str): The input string containing the remark to be parsed.
            regs (list): A list of dictionaries containing regex patterns and associated metadata for parsing.
            parsed_result_temp (dict): A temporary dictionary to store parsed results.
            condition_field_temp (dict): A temporary dictionary to store condition fields.
            result_list (list): A list to store the final parsed results.
            dev_id (str): The device ID associated with the remark.
            parent_remark_id (str): The parent remark ID associated with the remark.
        Returns:
            list: The updated result_list containing parsed cash rebate related remarks.
        """
        if check_keywords_in_string(PL_CASH_REBATE_KW, input_value) and not check_keywords_in_string(PL_EARLY_SETTLEMENT_KW, input_value) and \
            not check_keywords_in_string(PL_FIRST_MORTGAGE_KW, input_value) and not check_keywords_in_string(PL_CASH_REBATE_EXCLUDE_KW, input_value) and \
            not check_keywords_in_string(PL_MORTGAGE_REBATE_KW, input_value):
        
            for sub_regs in regs:
                match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = []
                
                if value_pair['data_type_regex_code'] is not None:
                    if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                        match = []
                    
                ## classification of stamp duty
                if len(match) != 0:
                    if check_keywords_in_string(PL_STAMP_DUTY_KW, input_value) and not check_keywords_in_string(PL_STAMP_DUTY_EXCLUDE_KW, input_value):
                        parsed_result_stamp_duty = set_common_fields_cash_rebate('stamp_duty', value_pair, sub_regs, match)
                        avd2_patterns = r'amount of ad valorem stamp duty.*?whichever is lower'
                        if check_keywords_in_string(PL_STAMP_DUTY_YC_KW, input_value) and not check_keywords_in_string(PL_STAMP_DUTY_YC_EXCLUDE_KW, input_value):
                            parsed_result_stamp_duty['price_deduct_factor'] = 'YC'
                        else:
                            parsed_result_stamp_duty['price_deduct_factor'] = 'YL'  
                        
                        if re.search(avd2_patterns, input_value, re.IGNORECASE):
                            parsed_result_stamp_duty['info_sup_text'] = 'AVD2'
                        
                        result_list.append(parsed_result_stamp_duty)                     
                    else:
                        if sub_regs['regex_code'] == 'RM_CR_01':
                            for match_value in match:
                                parsed_result_cash_rebate = set_common_fields_cash_rebate('cash_rebate', value_pair, sub_regs, match_value)
                                parsed_result_cash_rebate['info_value_text'] = match_value[-1]
                                result_list.append(parsed_result_cash_rebate)
                        
                        else:        
                            parsed_result_cash_rebate = set_common_fields_cash_rebate('cash_rebate', value_pair, sub_regs, match)
                            result_list.append(parsed_result_cash_rebate)
                    break
                    
        return result_list

    def handle_early_settlement(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        # Logic for handling early settlement
        if check_keywords_in_string(PL_EARLY_SETTLEMENT_KW, input_value) and \
        (not check_keywords_in_string(PL_EARLY_OCCUPY_KW, input_value) or check_keywords_in_string(PL_EARLY_OCCUPY_EXCLUDE_KW, input_value)) and \
        not check_keywords_in_string(PL_MORTGAGE_REBATE_KW, input_value):
            revision_date = value_pair['revision_date']
            for sub_regs in regs:
                matches = list(re.finditer(sub_regs['regex'], input_value, re.IGNORECASE))
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = False
                
                if value_pair['data_type_regex_code'] is not None:
                    if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                        match = False
                        
                if len(matches) != 0:
                    for match in matches:
                        parsed_result_period_start = set_common_fields_early_settlement('settlement_period_start', value_pair, sub_regs)
                        if match.groupdict().get('settlement_period_start'):
                            parsed_result_period_start['info_value'] = float(match['settlement_period_start'])
                        else:
                            parsed_result_period_start['info_value'] = float(0)
                                                    
                        result_list.append(parsed_result_period_start)
                        
                        parsed_result_period_end = set_common_fields_early_settlement('settlement_period_end', value_pair, sub_regs)
                        if match['settlement_period_end'].isdigit():
                            parsed_result_period_end['info_value'] = float(match['settlement_period_end'])
                        else:
                            days_period = datetime.strptime(match['settlement_period_end'],'%d/%m/%Y') - (revision_date + timedelta(days=4))
                        
                            parsed_result_period_end['info_value'] = float(days_period.days)
                            
                        result_list.append(parsed_result_period_end)
        
                        parsed_result_rebate = set_common_fields_early_settlement('cash_rebate', value_pair, sub_regs)
                        parsed_result_rebate['info_value'] = float(match['cash_rebate'])
                        parsed_result_rebate['value_based'] = sub_regs['value_based']   
                        parsed_result_rebate['info_sup_text'] = 'early_settlement'  
                        result_list.append(parsed_result_rebate) 
                    break
                    
        return result_list   
          
    def handle_mortgage_rebate(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        # Logic for handling mortgage rebate
        if check_keywords_in_string(PL_MORTGAGE_REBATE_KW, input_value):
            for sub_regs in regs:
                match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = []
                
                if value_pair['data_type_regex_code'] is not None:
                    if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                        match = []
                        
                if len(match) != 0:
                    for item in match:
                        mortgage_ref_date = next(filter(lambda x: x in PL_MORTGAGE_REBATE_TYPE_KW, item), None)
                        mortgage_no_of_days = next(filter(lambda x: any(day in x for day in PL_MORTGAGE_REBATE_NO_OF_DAYS), item), None)
                        percentage_value = next(filter(lambda x: '%' in x, item), None)
                        
                        parsed_result_no_of_days = set_common_fields_mortgage_rebate('mortgage_no_of_days', value_pair, sub_regs)
                        if 'month' in mortgage_no_of_days:
                            mortgage_no_of_days = re.search('(\d+)',mortgage_no_of_days,re.IGNORECASE)
                            parsed_result_no_of_days['info_value'] = float(math.floor(int(mortgage_no_of_days.group(0))*30.44))
                        elif 'day' in mortgage_no_of_days:
                            mortgage_no_of_days = re.search('(\d+)',mortgage_no_of_days,re.IGNORECASE)
                            parsed_result_no_of_days['info_value'] = float(int(mortgage_no_of_days.group(0)))
                        result_list.append(parsed_result_no_of_days)

                        parsed_result_rebate = set_common_fields_mortgage_rebate('mortgage_rebate', value_pair, sub_regs)
                        percentage_value = re.search('([0-9\.]{1,})',percentage_value,re.IGNORECASE)
                        parsed_result_rebate['info_value'] = float(percentage_value.group(0))
                        parsed_result_rebate['value_based'] = sub_regs['value_based']
                        result_list.append(parsed_result_rebate)
                        
                        parsed_result_ref_date = set_common_fields_mortgage_rebate('mortgage_ref_date', value_pair, sub_regs)
                        if mortgage_ref_date == 'drawdown':
                            parsed_result_ref_date['info_value_text'] = 'DD'
                        elif mortgage_ref_date in ['settlement', 'completion']:
                            parsed_result_ref_date['info_value_text'] = 'SB'
                        result_list.append(parsed_result_ref_date)
                    break
        return result_list
    
    def handle_other_im_discount(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        if not check_keywords_in_string(PL_CASH_REBATE_KW, input_value) and \
            not check_keywords_in_string(PL_MORTGAGE_REBATE_KW, input_value) and \
            not check_keywords_in_string(PL_EARLY_SETTLEMENT_KW, input_value) and \
            not value_pair['regex_code'].startswith('PARA_BPP') and \
            not check_keywords_in_string_long_text(PL_TENDER_PAYMENT_INFO_KW, input_value) and \
            not check_keywords_in_string(PL_OTHER_IM_DISCOUNT_EXCLUDE_KW, input_value):
                for sub_regs in regs:
                    match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                    if sub_regs['dev_id'] is not None:
                        if str(dev_id) not in [sub_regs['dev_id']]:
                            match = []
                    
                    if value_pair['data_type_regex_code'] is not None:
                        if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                            match = []

                    ## classification of stamp duty
                    if len(match) != 0:
                        if check_keywords_in_string(PL_STAMP_DUTY_KW, input_value) and not check_keywords_in_string(PL_STAMP_DUTY_EXCLUDE_KW, input_value):
                            parsed_result_stamp_duty = set_common_fields_other_im_discount('stamp_duty', value_pair, sub_regs, match)
                            if check_keywords_in_string(PL_STAMP_DUTY_YC_KW, input_value) and not check_keywords_in_string(PL_STAMP_DUTY_YC_EXCLUDE_KW, input_value):
                                parsed_result_stamp_duty['price_deduct_factor'] = 'YC'
                            else:
                                parsed_result_stamp_duty['price_deduct_factor'] = 'YL'  
                            
                            result_list.append(parsed_result_stamp_duty)    
                             
                        elif len(match) > 1:
                            for result in match:
                                parsed_result_other_im_discount = set_common_fields_other_im_discount('other_im_discount', value_pair, sub_regs, [result[0]])
                                parsed_result_other_im_discount['info_value_text'] = result[-1]
                                result_list.append(parsed_result_other_im_discount)
                        
                        elif 'payment plan benefit' in input_value.lower() and dev_id == 9265:
                            parsed_result_other_im_discount = set_common_fields_other_im_discount('payment_discount', value_pair, sub_regs, match)
                            result_list.append(parsed_result_other_im_discount)
            
                        else:
                            parsed_result_other_im_discount = set_common_fields_other_im_discount('other_im_discount', value_pair, sub_regs, match)
                            if sub_regs['regex_code'] == 'RM_ID_09':
                                parsed_result_other_im_discount['info_sup_text'] = 'management_fees'
                            if re.search(r'club|會員折扣|all star developer fans|member.{0,5}benefit', input_value, re.IGNORECASE) and \
                               sub_regs['regex_code'] != 'RM_ID_09':
                                parsed_result_other_im_discount['info_sup_text'] = 'club'
                            if check_keywords_in_string(PL_OTH_DISC_BEFORE_KW, input_value):
                                parsed_result_other_im_discount['info_sup_text'] = 'oth_disc_offer_bef_discount'
                            result_list.append(parsed_result_other_im_discount)
                        break
        
        return result_list
    
    def handle_early_occupy(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        if check_keywords_in_string(PL_EARLY_OCCUPY_KW, input_value):
            for sub_regs in regs:
                match = re.search(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = False
                
                if value_pair['data_type_regex_code'] is not None:
                    if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                        match = []
                        
                if match:
                    occupation_start_date = re.search(r'\d+', match.group(0), re.IGNORECASE)
                    parsed_result = FrozenDict(parsed_result_temp)
                    parsed_result['info_id'] = sub_regs['info_id']
                    parsed_result['info_text'] = value_pair['bullet_id']
                    if occupation_start_date:
                        parsed_result['info_value'] = float(occupation_start_date.group(0))
                    elif sub_regs['regex_code'] == 'RM_OS_02':
                        parsed_result['info_value'] = float(30)
                    else:
                        parsed_result['info_value'] = float(1)
                    parsed_result['value_based'] = sub_regs['value_based']
                    parsed_result['price_based'] = sub_regs['price_based']
                    parsed_result['regex_code'] = sub_regs['regex_code']
                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                    result_list.append(parsed_result)
                    
                    break
                    
        return result_list
    
    def handle_oth_disc_offer(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        if check_keywords_in_string(PL_OTH_DISC_OFFER_KW, input_value):
            for sub_regs in regs:
                match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = []
                
                if value_pair['data_type_regex_code'] is not None:
                    if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                        match = []
                        
                if len(match) != 0:
                    parsed_result = FrozenDict(parsed_result_temp)
                    if sub_regs['regex_code'] == 'RM_OD_03':
                        parsed_result['info_value'] = float(match[-1].replace(',',''))*(-1.0)    
                    else:
                        parsed_result['info_value'] = float(match[-1].replace(',',''))
                    parsed_result['info_text'] = value_pair['bullet_id']
                    if check_keywords_in_string(PL_FURNITURE_SUBSIDY_KW,input_value):
                        parsed_result['info_sup_text'] = 'furniture_subsidy'
                    elif check_keywords_in_string(PL_OTH_DISC_BEFORE_KW, input_value):
                        parsed_result['info_sup_text'] = 'oth_disc_offer_bef_discount'
                    parsed_result['info_id'] = sub_regs['info_id']
                    parsed_result['value_based'] = sub_regs['value_based']
                    parsed_result['regex_code'] = sub_regs['regex_code']
                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                    parsed_result['payment_term'] = value_pair['payment_term']
                    result_list.append(parsed_result)
                    
                    break
        
        return result_list
    
    def handle_payment_discount(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        if value_pair['regex_code'].startswith('PARA_BPP'):
            for sub_regs in regs:
                match = re.search(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = False
                    
                if value_pair['data_type_regex_code'] is not None:
                    if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                        match = []
                    
                if match:
                    parsed_result = FrozenDict(parsed_result_temp)
                    percent = re.search(r'[0-9\.]{1,}', match.group(0), re.IGNORECASE)
                    if match.groupdict().get('positive_discount'):
                        parsed_result['info_value'] = float(percent.group(0))
                    elif match.groupdict().get('negative_discount'):
                        parsed_result['info_value'] = float(percent.group(0))*(-1)
                    parsed_result['info_text'] = value_pair['bullet_id']
                    parsed_result['info_id'] = sub_regs['info_id']
                    parsed_result['value_based'] = sub_regs['value_based']
                    parsed_result['regex_code'] = sub_regs['regex_code']
                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                    parsed_result['payment_term'] = value_pair['payment_term']
                    result_list.append(parsed_result)
                    
                    break
                    
        return result_list
    
    def handle_payment_plan(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        if value_pair['regex_code'].startswith('PARA_BPP'):
            for sub_regs in regs:
                match = re.findall(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = []
                
                if len(match) != 0:
                    parsed_result = FrozenDict(parsed_result_temp)
                    parsed_result['info_value_text'] = match[-1].rstrip()
                    parsed_result['info_text'] = value_pair['bullet_id']
                    parsed_result['info_id'] = sub_regs['info_id']
                    parsed_result['value_based'] = sub_regs['value_based']
                    parsed_result['regex_code'] = sub_regs['regex_code']
                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                    parsed_result['payment_term'] = value_pair['payment_term']
                    result_list.append(parsed_result)
                    
                    break
                    
        return result_list
    
    def append_payment_type(self, result_list, value_pair, sub_regs, payment_type):
        parsed_result_payment_type = set_common_fields_tender_payment_info('payment_type', value_pair, sub_regs)
        parsed_result_payment_type['info_value_text'] = payment_type
        result_list.append(parsed_result_payment_type)
        
        return result_list
        
    def handle_tender_payment_info(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        tender_payment_type = check_keywords_in_string_long_text(PL_TENDER_PAYMENT_INFO_KW, input_value)
        if value_pair['payment_term'] and tender_payment_type:
            for sub_regs in regs:
                match = re.search(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = False
                
                if match and float(match['last_pay_percent']) < 60.0:
                    match = False
                
                if match:
                    parsed_result_last_pay_percent = set_common_fields_tender_payment_info('last_pay_percent', value_pair, sub_regs)
                    parsed_result_last_pay_percent['info_value'] = float(match['last_pay_percent'])
                    result_list.append(parsed_result_last_pay_percent)
                    
                    if match.groupdict().get('payday_within') and int(match['payday_within']) > 14:
                        parsed_result_payday_within = set_common_fields_tender_payment_info('payday_within', value_pair, sub_regs)
                        parsed_result_payday_within['info_value'] = float(match['payday_within'])
                        result_list.append(parsed_result_payday_within)
                        
                        self.append_payment_type(result_list, value_pair, sub_regs, CASH_PAYMENT)
                        
                    elif match.groupdict().get('payday_by') and 'type_3' in tender_payment_type:
                        parsed_result_payday_by = set_common_fields_tender_payment_info('payday_by', value_pair, sub_regs)
                        ordinal_indicators = ['th', 'st', 'nd', 'rd']
                        if any(indicator in match.groupdict().get('payday_by') for indicator in ordinal_indicators) or \
                            datetime.strptime(match.groupdict().get('payday_by'), '%d %B %Y'):
                            date = parser.parse(match.groupdict().get('payday_by'), dayfirst=True)
                            date = date.strftime('%d/%m/%Y')
                        else:
                            date = match.groupdict().get('payday_by')
                        parsed_result_payday_by['info_value_text'] = date
                        result_list.append(parsed_result_payday_by)
                        
                        self.append_payment_type(result_list, value_pair, sub_regs, CASH_PAYMENT)
                    
                    else:
                        self.append_payment_type(result_list, value_pair, sub_regs, STAGE_PAYMENT)
                        
                    break
                        
        return result_list

    def handle_first_mortgage(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        if check_keywords_in_string(PL_FIRST_MORTGAGE_KW, input_value):
            for sub_regs in regs:
                match = re.search(sub_regs['regex'], input_value)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = None
                
                if sub_regs['regex_code'] in ['RM_ML_07'] and not value_pair['regex_code'].startswith('PARA_BPP'):
                    match = None 
                                
                if match:
                    parsed_result = FrozenDict(parsed_result_temp)
                    parsed_result['info_value'] = 1.0
                    parsed_result['info_text'] = value_pair['bullet_id']
                    parsed_result['info_id'] = sub_regs['info_id']
                    parsed_result['value_based'] = sub_regs['value_based']
                    parsed_result['regex_code'] = sub_regs['regex_code']
                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                    parsed_result['parent_srpe_dev_doc_remark_id'] = parent_remark_id
                    parsed_result['payment_term'] = value_pair['payment_term']
                    result_list.append(parsed_result)
                    
                    break
        
        return result_list
    
    def handle_second_mortgage(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        if check_keywords_in_string(PL_SECOND_MORTGAGE_KW, input_value):
            for sub_regs in regs:
                match = re.search(sub_regs['regex'], input_value, re.IGNORECASE)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = None
                
                if sub_regs['regex_code'] in ['RM_ML_06'] and not value_pair['regex_code'].startswith('PARA_BPP'):
                    match = None 
                
                if match:
                    parsed_result = FrozenDict(parsed_result_temp)
                    parsed_result['info_value'] = 2.0
                    parsed_result['info_text'] = value_pair['bullet_id']
                    parsed_result['info_id'] = sub_regs['info_id']
                    parsed_result['value_based'] = sub_regs['value_based']
                    parsed_result['regex_code'] = sub_regs['regex_code']
                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                    parsed_result['parent_srpe_dev_doc_remark_id'] = parent_remark_id
                    parsed_result['payment_term'] = value_pair['payment_term']
                    result_list.append(parsed_result)
                    
                    break
        
        return result_list
    
    def clean_input_value_for_specific_condition(self, input_value, condition_type):
        if condition_type == 'plan':
            new_input_value = re.sub(r'.*only applicable to\s*|.*only applicable for\s*', '', input_value, flags=re.IGNORECASE)
            new_input_value = re.sub(r'.*use|.*select|.*choose|.*has selected|.*have selected|.*is are individuals\(s\) and use\(s\)', '', new_input_value, count=-1, flags=re.IGNORECASE)
            if not check_keywords_in_string(['payment', 'plan'], new_input_value):
                new_input_value = input_value   
                
        return new_input_value
    
    def handle_specific_condition_plan(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        only_applicable = (check_keywords_in_string(PL_SPECIFIC_CONDITION_KW, input_value)) 
        not_applicable = (check_keywords_in_string(PL_SPECIFIC_CONDITION_NA_KW, input_value))
        exclude_case = (check_keywords_in_string(PL_SPECIFIC_CONDITION_EXCLUDE_KW, input_value))
        if (only_applicable or not_applicable) and not value_pair['regex_code'].startswith('PARA_BPP') and not exclude_case:
            new_input_value = self.clean_input_value_for_specific_condition(input_value, 'plan')
            for sub_regs in regs:
                match = re.findall(sub_regs['regex'], new_input_value)
                if sub_regs['dev_id'] is not None:
                    if str(dev_id) not in [sub_regs['dev_id']]:
                        match = []
                
                if not keep_expected_match(match, 50) and 'Payment Plan' not in new_input_value:
                    match = []
                
                if any(str(tup) == '' or tup[0] == '' for tup in match):
                    match = []

                if len(match) != 0:
                    parsed_result = FrozenDict(parsed_result_temp)
                    condition_field = FrozenDict(condition_field_temp)
                    condition_field['payment_plan'] = list(set(match))
                    condition_field['payment_plan'] = convert_bullet_to_pp_name(sub_regs['regex_code'], condition_field['payment_plan'], result_list)
                    if not_applicable:
                        condition_field['payment_plan'] = ['not' + item for item in condition_field['payment_plan']] 
                    parsed_result['info_value_text'] = json.dumps([condition_field])             
                    parsed_result['info_text'] = value_pair['bullet_id']
                    parsed_result['info_id'] = sub_regs['info_id']
                    parsed_result['value_based'] = sub_regs['value_based']
                    parsed_result['regex_code'] = sub_regs['regex_code']
                    parsed_result['srpe_dev_doc_remark_id'] = value_pair['srpe_dev_doc_remark_id']
                    parsed_result['payment_term'] = value_pair['payment_term']
                    result_list.append(parsed_result)
                    
                    break

        return result_list
    
    def process_conditions(self, condition_kw, regex_suffix, condition_keys, input_value, regs, dev_id, value_pair, condition_field_temp, result_list):
        only_applicable = (check_keywords_in_string(PL_SPECIFIC_CONDITION_KW, input_value)) 
        not_applicable = (check_keywords_in_string(PL_SPECIFIC_CONDITION_NA_UNIT_KW, input_value))
        if dev_id == 8565:
            input_value = re.sub(r'(Unit.*listed in this price list), except.*', r'\g<1>', input_value, flags=re.IGNORECASE)
        if not check_keywords_in_string(condition_kw, input_value):
            for sub_regs in regs:
                match = re.findall(sub_regs['regex'], input_value)
                if sub_regs['dev_id'] is not None and str(dev_id) != sub_regs['dev_id']:
                    match = []
                
                if not sub_regs['regex_code'].endswith(regex_suffix):
                    match = []
                
                if value_pair['data_type_regex_code'] is not None:
                    if value_pair['data_type_regex_code'].endswith(('PERCENT','CASH')):
                        match = []
                
                if match:
                    parsed_result = set_common_fields_specific_condition_unit(value_pair, sub_regs)
                    condition_field = FrozenDict(condition_field_temp)
                    
                    for key in condition_keys:
                        if key == 'unit':
                            if len(condition_keys) == 1:
                                condition_field[key] = list(set(match))
                            elif condition_keys == ['unit', 'tower']:
                                units = []
                                for value in match:
                                    match_result = re.findall(r'Unit ((?:[A-Z][0-9]+|[A-Z]))', value[0])
                                    units.append(','.join(match_result))
                                condition_field[key] = units
                            elif condition_keys == ['unit', 'floor']:
                                if sub_regs['regex_code'] == 'RM_SC_28_gp8':
                                    match = [tuple(value for value in item if value) for item in match]
                                condition_field[key] = [value[0] for value in match]
                            elif condition_keys == ['unit', 'floor', 'tower']:
                                condition_field[key] = [value[0] for value in match]
                            elif condition_keys == ['area', 'unit', 'floor', 'tower']:
                                condition_field[key] = [match[0][1]]
                                 
                        elif key == 'floor':
                            if len(condition_keys) == 1:
                                condition_field[key] = list(match[-1])
                            elif condition_keys == ['unit', 'floor']:
                                if sub_regs['regex_code'] == 'RM_SC_28_gp8':
                                    condition_field[key] = [value[1] if len(value) > 1 else '' for value in match]
                                else:
                                    condition_field[key] = [value[1] for value in match]
                            elif condition_keys == ['unit', 'floor', 'tower']:
                                condition_field[key] = [value[1] for value in match]
                            elif condition_keys == ['area', 'unit', 'floor', 'tower']:
                                condition_field[key] = [match[0][2]]
                        
                        elif key == 'tower':
                            if condition_keys == ['unit', 'tower']:
                                towers = []
                                for value in match:
                                    match_result = re.findall(r'Tower ((?:[0-9][A-Z]|[0-9]|[A-Z]))', value[1])
                                    towers.append(','.join(match_result))
                                condition_field[key] = towers
                            elif condition_keys == ['unit', 'floor', 'tower']:
                                condition_field[key] = [value[2] for value in match] 
                            elif condition_keys == ['area', 'unit', 'floor', 'tower']:
                                condition_field[key] = [match[0][3]]
                        
                        elif key == 'symbol':
                            condition_field[key] = match[0].strip()
                        
                        elif key == 'unit_type':
                            if len(condition_keys) == 1:
                                if match[-1] == 'studio':
                                    condition_field[key] = [0]
                                else:
                                    condition_field[key] = [w2n.word_to_num(match[-1])]
                            
                            elif condition_keys == ['unit_type', 'area']:
                                condition_field[key] = [w2n.word_to_num(match[0][0])]
                         
                        elif key == 'area':
                            if len(condition_keys) == 1:
                                condition_field[key] = convert_english_to_math_representation(match[0])
                            
                            elif condition_keys == ['unit_type', 'area']:
                                condition_field[key] = convert_english_to_math_representation(match[0][1])
                        
                            elif condition_keys == ['area', 'unit', 'floor', 'tower']:
                                condition_field[key] = convert_english_to_math_representation(match[0][0])
                        
                        else:
                            condition_field[key] = match
                            
                    if not_applicable:
                        parsed_result['info_value_text'] = json.dumps(['not']+[condition_field])
                    else:
                        parsed_result['info_value_text'] = json.dumps([condition_field])
                    result_list.append(parsed_result)
                   
                    return result_list
        
        else:
            return False
  
    def handle_specific_condition_unit(self, value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id):
        ## there are 10 type of SPECIFIC_condition_unit
           #gp1. only flat/unit
           #gp2. only floor
           #gp3. only bedroom type
           #gp4. only symbol
           #gp5. only area
           #gp6. unit type and area
           #gp7. unit and tower
           #gp8. unit and floor
           #gp9. unit, floor and tower
           #gp10. area or (unit, floor and tower) 

        group_processer = {
            'gp1': (['unit'], PL_SPECIFIC_CONDITION_UNIT_GP1_KW),
            'gp2': (['floor'], PL_SPECIFIC_CONDITION_UNIT_GP2_KW),
            'gp3': (['unit_type'],PL_SPECIFIC_CONDITION_UNIT_GP3_KW),
            'gp4': (['symbol'], PL_SPECIFIC_CONDITION_UNIT_GP4_KW),
            'gp5': (['area'], PL_SPECIFIC_CONDITION_UNIT_GP5_KW,),
            'gp6': (['unit_type', 'area'], PL_SPECIFIC_CONDITION_UNIT_GP6_KW),
            'gp7': (['unit', 'tower'], PL_SPECIFIC_CONDITION_UNIT_GP7_KW),
            'gp8': (['unit', 'floor'], PL_SPECIFIC_CONDITION_UNIT_GP8_KW),
            'gp9': (['unit', 'floor', 'tower'], PL_SPECIFIC_CONDITION_UNIT_GP9_KW),
            'gp10': (['area', 'unit', 'floor', 'tower'], PL_SPECIFIC_CONDITION_UNIT_GP10_KW)
        }
           
        for gp, value in group_processer.items():
            result = self.process_conditions(value[1], gp, value[0], input_value, regs, dev_id, value_pair, condition_field_temp, result_list)
            if result:
                result_list = result
                break
            else:
                result_list = result_list
        
        return result_list
    
    def revise_payment_plan_value(self, input_value):
        payment_plan_dicts = [d for d in input_value if d['info_id'] == 'payment_plan' and d['info_value_text'] == 'Regular Payment']
        payday_within = [d for d in input_value if d['info_id'] == 'payday_within']

        if len(payment_plan_dicts) != 0 and len(payday_within) != 0:
            grouped_data = {d1['info_text']: [d1] + [d2 for d2 in payday_within if d2['info_text'].startswith(d1['info_text'])] for d1 in payment_plan_dicts}

            for key, value in grouped_data.items():
                if len(value) > 1:
                    value[0]['info_value_text'] = str(int(value[1]['info_value'])) + ' days ' + value[0]['info_value_text']
                    input_value = [{**d, **value[0]} if d['info_id'] == value[0]['info_id'] and d['info_text'] == value[0]['info_text'] else d for d in input_value]
               
        return input_value 
    
    def add_operation_pair_id(self, doc_id, result_list, remark_value_to_parse):
        a_to_c_map = {d['srpe_dev_doc_remark_id']: d['operation_pair_id'] for d in remark_value_to_parse if 'operation_pair_id' in d}

        for d in result_list:
            if 'operation_pair_id' in d and d['srpe_dev_doc_remark_id'] in a_to_c_map:
                d['operation_pair_id'] = a_to_c_map[d['srpe_dev_doc_remark_id']]
                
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
        
        result_list = [{key: value for key, value in d.items() if key != 'operation_pair_id'} for d in result_list]
            
        return result_list
    
    def remove_not_applicable_payment_plan(self, input_value, doc_id):
        sorted_result_list = sorted(input_value, key=lambda x: x['srpe_dev_doc_remark_id'])
        grouped_data = itertools.groupby(sorted_result_list, key=lambda x: (x['srpe_dev_doc_remark_id']))
        all_plans = [d['bullet_text'].strip('()') for d in self.rt_db_connector.get_payment_plan_name_letter(doc_id)]
        for key, group in grouped_data:
            group_list = list(group)
            sc_dict = [d for d in group_list if d['info_id'] in ['specific_condition_plan'] and len(json.loads(d['info_value_text'])) == 1 and json.loads(d['info_value_text'])[0]['payment_plan']]
            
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
                                if item['info_id'] not in ['specific_condition_unit', 'specific_condition_plan','payment_discount'] else item for item in group_list]
                
                for item in group_list:
                    subset_dict = {key: item[key] for key in ['info_id', 'info_text', 'info_value', 'srpe_dev_doc_remark_id']}
                    original_dict_index = next((i for i, d in enumerate(input_value) if all(item in d.items() for item in subset_dict.items())), None)
                    if original_dict_index is not None:
                        input_value[original_dict_index] = item
        
        return input_value
    
    def distribute_applicable_payment_plan(self, input_value, dev_id):
         # handle discount, stamp duty and cash rebate inside payment plan paragraph    
        for index in range(len(input_value) - 1, -1, -1):
            result_ele = input_value[index] 
            if dev_id in [9265,7306,9826,1225]:
                if result_ele['payment_term'] is not None and \
                    result_ele['info_id'] in ['other_im_discount', 'stamp_duty', 'cash_rebate'] and \
                    result_ele['info_sup_text'] is None:
                        result_ele['info_sup_text'] = ((result_ele['info_sup_text'] or '') + '_plan').lstrip('_')
                        result_ele['info_value_text'] = json.dumps([result_ele['payment_term']])
                        input_value[index] = result_ele
                
                del input_value[index]['payment_term']
            
            else:
                del input_value[index]['payment_term']

        return input_value
    
    def convert_payment_plan_name_to_payment_term(self, input_value, dev_id):
        for d in input_value:
            if d['info_id'] == 'specific_condition_plan':
                payment_term = [t['payment_term'] for t in input_value if t['info_id'] == 'payment_plan' and any(t['info_value_text'] in item for item in json.
                                                                                                                 loads(d['info_value_text'])[0]['payment_plan'])] 

                if payment_term:
                    d['info_value_text'] = json.loads(d['info_value_text'])
                    payment_plans =  d['info_value_text'][0]
                    if 'not' in payment_plans['payment_plan'][0]:
                        d['info_value_text'][0]['payment_plan'] = ['not'+p for p in payment_term]
                    else:
                        d['info_value_text'][0]['payment_plan'] = payment_term
                    d['info_value_text'] = json.dumps(d['info_value_text'])
        
        return input_value
        
    def remove_bullet_with_mortgage(self, input_value):
        for index in range(len(input_value) - 1, -1, -1):
            result_ele = input_value[index]
            if result_ele['regex_code'].startswith('RM_ML'):
                payment_plan_value = next((d['info_value'] for d in input_value if d['srpe_dev_doc_remark_id'] == result_ele['parent_srpe_dev_doc_remark_id'] and d['info_id'] in ['fst_mr_loan', 'snd_mr_loan']), None)
                if payment_plan_value:
                    del input_value[index]
                else:
                    del input_value[index]['parent_srpe_dev_doc_remark_id']
            else:
                del input_value[index]['parent_srpe_dev_doc_remark_id']
        
        return input_value
    
    def add_suffix_for_benefits_with_unit(self, input_value):
        # Create a mapping based on 'srpe_dev_doc_remark_id'
        mapping = {}
        for entry in input_value:
            remark_id = entry['srpe_dev_doc_remark_id']
            if remark_id not in mapping:
                mapping[remark_id] = []
            mapping[remark_id].append(entry)

        # Update info_id based on the conditions
        for entries in mapping.values():
            has_specific_condition = any(entry['info_id'] == 'specific_condition_unit' for entry in entries)
            
            if has_specific_condition:
                for entry in entries:
                    if entry['info_id'] not in ['specific_condition_plan', 'fst_mr_loan', 'snd_mr_loan']:
                        if entry['info_id'] == 'other_im_discount':
                            entry['info_id'] += '_un'  # Rename to other_im_discount_un
                        elif entry['info_id'] != 'specific_condition_unit':
                            entry['info_id'] += '_unit'  # Rename to other_ids_unit
        
        return input_value
                                  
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
            
            input_value = value_pair['para_join_text'].replace('\n',' ') if value_pair['para_join_text'] else value_pair['para_text']
            input_value = input_value.replace('（','(').replace('）',')').replace('“', '"').replace('”','"')
            input_value = input_value.replace('(for studio unit / 1-bedroom unit) or HK$35,000 (for 2-bedroom unit)', ' ')
            input_value = input_value.replace('\\n', ' ') if value_pair['data_type_regex_code'] == 'FLAT_TYPE_01_CASH' else input_value
            parent_remark_id = value_pair['parent_srpe_dev_doc_remark_id']
            dev_id = value_pair['dev_id']
            doc_id = value_pair['srpe_dev_doc_id']
            
            regexs_dict = {}
            for key, gp in itertools.groupby(regexs, key=lambda x:x['info_id']):
                regexs_dict[key] = list(gp)

            group_handlers = {
                'cash_rebate': self.handle_cash_rebate,
                'early_settlement': self.handle_early_settlement,
                'mortgage_rebate': self.handle_mortgage_rebate,
                'other_im_discount': self.handle_other_im_discount,
                'occupation_start_date': self.handle_early_occupy,
                'oth_disc_offer': self.handle_oth_disc_offer,
                'payment_discount': self.handle_payment_discount,
                'payment_plan': self.handle_payment_plan,
                'tender_payment_info': self.handle_tender_payment_info,
                'specific_condition_plan': self.handle_specific_condition_plan,
                'specific_condition_unit': self.handle_specific_condition_unit,
                'fst_mr_loan': self.handle_first_mortgage,
                'snd_mr_loan': self.handle_second_mortgage
            }
            
            for group, regs in regexs_dict.items():
                handler = group_handlers.get(group)
                if handler:
                    result_list = handler(value_pair, input_value, regs, parsed_result_temp, condition_field_temp, result_list, dev_id, parent_remark_id)
                    
        ## add operation_pair_id for 'OR' case benefit
        result_list = self.add_operation_pair_id(doc_id, result_list, remark_value_to_parse)

        ## revise payment_plan value (e.g. dev_id: 6424)
        result_list = self.revise_payment_plan_value(result_list)
        
        ## remove not applicable payment plan and add applicable payment plan into the field of 'info_value_text' of corresponding discount
        result_list = self.convert_payment_plan_name_to_payment_term(result_list, dev_id)
        result_list = self.remove_not_applicable_payment_plan(result_list, doc_id)
        result_list = self.distribute_applicable_payment_plan(result_list, dev_id)
        
        
        ## remove bullet point with first/second mortgage if its parent with first/second mortgage as well
        result_list = self.remove_bullet_with_mortgage(result_list)
        
        ## add suffix for benefit that bound with unit
        result_list = self.add_suffix_for_benefits_with_unit(result_list)
        
        for idx, ele in enumerate(result_list):
            if ele['regex_code'] == 'RM_SC_28_gp8':
                value_text = json.loads(ele['info_value_text'])[0]
                result = [{**value_text, 'unit': [], 'floor': None}, {**value_text, 'unit': [], 'floor': []}]

                for unit, floor in zip(value_text['unit'], value_text['floor']):
                    if floor:  # If floor is not empty
                        result[1]['unit'].append(unit)
                        result[1]['floor'].append(floor)
                    else:
                        result[0]['unit'].append(unit)
                new_ele_list = []
                for res in result:
                    new_ele = ele.copy()
                    new_ele['info_value_text'] = json.dumps([res])
                    new_ele_list.append(new_ele)
                
                result_list[idx:idx] = new_ele_list
                result_list.remove(ele)
                break
        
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
                        
                            
                            
            
            
        
