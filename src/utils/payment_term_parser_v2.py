import re
from .others import *
from word2number import w2n
from dateutil import parser
from utils import check_empty_str

## Price List
RT_CM_PL01 = {"regex": r'Price List\n{0,}[ ]{0,}No.\s*(?P<list>\d{1,}[a-zA-Z]*)', "regex_code": 'RT_CM_PL01', "dev_id": None, "sales_manager": None}
RT_KW_PL01 = {"regex": r'Pricelist\s?No.\s?(?P<list>\d{1,}[a-zA-Z]*)', "regex_code": 'RT_KW_PL01', "dev_id": None, "sales_manager": 'KWAH'}

## Payment_Paln
RT_CM_PP01 = {"regex": r'Payment (?:Plan|Method|Terms|Term)[ ]{0,}(?:\(|)(?P<plan>(?:[a-zA-Z]+\d+|\d+[a-zA-Z]+|[a-zA-Z]+|\d+(?!%)))(?:\)|)', "regex_code": 'RT_CM_PP01', "dev_id": None, "sales_manager": None}
RT_CM_PP02 = {"regex": r'(?:Term|Terms) of Payment[ ]{0,}\((?P<plan>(?:[a-zA-Z]+\d+|\d+|\d+[a-zA-Z]+|[a-zA-Z]+))\)', "regex_code": 'RT_CM_PP02', "dev_id": None, "sales_manager": None}
RT_CM_PP03 = {"regex": r'(?:Term|Terms) of Payment[ ]{0,}(?P<plan>(?:[a-zA-Z]+\d+|\d+|\d+[a-zA-Z]+|[a-zA-Z]+))', 'regex_code': 'RT_CM_PP03', "dev_id": None, "sales_manager": None}

## Remark
RT_CM_RM01 = {"regex": r'See\n{0,}[ ]{0,}(?:Remarks|Remark)\s*(?P<term>.*\S)', "regex_code": 'RT_CM_RM01', "dev_id": None, "sales_manager": None}
RT_CM_RM02 = {"regex": r'remark\(s\):\s*(?P<term>[\w\s\(\),]+)', "regex_code": "RT_CM_RM02", "dev_id": None, "sales_manager:": None}
RT_CM_RM03 = {"regex": r'See\n{0,}[ ]{0,}the following (?:Remarks|Remark)\s*(?P<term>.*\S)', "regex_code": "RT_CM_RM03", "dev_id":None, "sales_manager":None}
RT_CM_RM04 = {"regex": r'See\n{0,}[ ]{0,}(?:the |)(?:Remarks|Remark)\s*(?P<term>.*\S) below', "regex_code": "RT_CM_RM04", "dev_id":None, "sales_manager":None}

## Payment Discount
RT_CM_PD01 = {"regex": r'(?:Regular|)\s?Payment\s?(?:Plan|Method|Term|Terms)(?::\s?|\s?)\((?P<payment_discount>[0-9\.]{1,}%)\ discount (?:on|from) (?:the |)(?:price|p|pric|pri)\s?(?:\)|)', "regex_code": ' RT_CM_PD01', "dev_id":None, "sales_manager":None}
RT_CM_PD02 = {"regex": r'(?P<payment_discount>[0-9\.]{1,}%) discount (?:on|from|of)\s?(?:the \s?|)price\s?\([0-9\.]{1,}%\)', "regex_code":'RT_CM_PD02', "dev_id":None, "sales_manager": None}
RT_CM_PD03 = {"regex": r'Payment Plan\s?-(?P<payment_discount>[0-9\.]{1,}%)\sdiscount on the price', "regex_code":'RT_CM_PD03', "dev_id":None, "sales_manager":None}
RT_CM_PD04 = {"regex": r'Payment Plan of Price List.*?\((?P<payment_discount>[0-9\.]{1,}%)\ndiscount (?:on|of|from) the price\)', "regex_code":'RT_CM_PD04', "dev_id":None, "sales_manager":None}
RT_HORIZON_PD01 = {"regex": r'Occupation\s*Before\s*Completion\s*.*?\(((?P<payment_discount>[0-9\.]{1,})%\s?discount\s?(?:on|from) (?:the|)\s?price)\)', "regex_code":'RT_HORIZON_PD01', "dev_id": 5185, "sales_manager": None}
RT_HORIZON_PD02 = {"regex": r'(?:Acquisition|Purchase) Plan\s?\d(?::\s?|\s?)\((?P<payment_discount>[0-9\.]{1,}%)\ discount (?:on|from) (?:the |)(?:price|p|pric|pri)\s?(?:\)|)', "regex_code":'RT_HORIZON_PD02', "dev_id":5965, "sales_manager": None}

## Maint Year
RT_CM_MY01 = {"regex": r'First (?P<maintenance_year>[0-9]*) Years (?:Warranty|Maintenance) Offer', "regex_code":'RT_CM_MY01', "dev_id": None, "sales_manager": None}

## Revised Date
RT_CM_RD01 = {"regex": r'revised on\s?(?P<revised_date>\d{1,2}(?:\/|-)\d{1,2}(?:\/|-)\d{4})', "regex_code": 'RT_CM_RD01', "dev_id": None, "sales_manager": None}
RT_CM_RD02 = {"regex": r'\$[0-9,]+(?:\.[0-9]{2}).*?On\s?(?P<revised_date>\d{1,2}(?:\/|-)\d{1,2}(?:\/|-)\d{4})\s?,\s?the\s?price\s?adjusted\s?to.*?\$(?P<new_price>[0-9,]+(?:\.[0-9]{2})?)', "regex_code":'RT_CM_RD02', "dev_id": None, "sales_manager": None}
RT_CM_RD03 = {"regex":r'On\s?(?P<revised_date>\d{1,2}(?:\/|-)\d{1,2}(?:\/|-)\d{4}).*?from HK\$[0-9,]+(?:\.[0-9]{2})? to HK\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?)', "regex_code": 'RT_CM_RD03', "dev_id": None, "sales_manager": None}
RT_CM_RD04 = {"regex": r'On\s?(?P<revised_date>\d{1,2}(?:\/|-)\d{1,2}(?:\/|-)\d{4}).*?adjust the purchase price to \$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?)',"regex_code": 'RT_CM_RD04', "dev_id": None, "sales_manager": None}

## Other Immediate Discount
RT_HD_ID01 = {"regex": r'An extra ([0-9\.]{1,})\s*%\s*discount.*?Purchaser as(?: the|) "([^"]+)"|"([^"]+)" Benefit|([0-9\.]{1,})\s*%\s*of the purchase price .*? offered by the Vendor \((.*?)\)|Purchaser settles the purchase .*? Purchaser will be entitled .*? offered by the Vendor \((.*?)\)|given by.*?\$([0-9,]+(?:\.[0-9]{2})?).*?by the purchaser as the "([^"]+)" Benefit', "regex_code":'RT_CM_ID01', "dev_id": None, "sales_manager":'Henderson'}
RT_PAVILIA_ID01 = {"regex": r'([0-9\.]{1,})\s*%\s*discount from The Price as (.*)', "regex_code":'RT_PAVILIA_ID01', "dev_id": 7705, "sales_manager": None}
RT_HP_ID01 = {"regex":'/\s?(.*?)\s?Discount', "regex_code":'RT_HP_ID01', "dev_id": 9265, "sales_manager": None}

## Carpark Option
RT_CM_CP01 = {"regex": r'priority to purchase (?P<cp_option>\b(?:[A-Za-z]+|\d+)\b) car parking space', "regex_code": 'RT_CM_CP01', "dev_id": None, "sales_manager": None}

## Cash Rebate
RT_CM_CR01 = {"regex": r'([0-9\.]{1,})\s*% Cash Rebate', "regex_code": 'RT_CM_CR01', "dev_id":None, "sales_manager": None}
RT_CM_CR02 = {"regex": r'Rebate.*?\$[0-9,]+(?:\.[0-9]{2})', "regex_code": 'RT_CM_CR02', "dev_id":None, "sales_manager": None}
RT_CM_CR03 = {"regex": r'a fixed sum equivalent to ([0-9\.]{1,})\s*%reimbursement', "regex_code": 'RT_CM_CR03', "dev_id":None, "sales_manager":None}


## Tender Payment
RT_CM_TP_CP01 = {"regex": r'([0-9\.]{1,}%).*?within (\d+) days.*?(?:Preliminary Agreement|Letter of Acceptance|PASP|Notice of Acceptance)', "regex_code": 'RT_CM_TP01', "dev_id":None, "sales_manager":None}
RT_CM_TP_CP02 = {"regex": r'([0-9\.]{1,}%) of (?:the |)purchase price.*?(\d+)\s?(?:th|st|nd|rd) day.*?(?:Preliminary Agreement|Letter of Acceptance|PASP|Notice of Acceptance)', "regex_code": 'RT_CM_TP02', "dev_id":None, "sales_manager": None}
RT_CM_TP_CP03 = {"regex": r'([0-9\.]{1,}%).*?on or before (\d{1,2}(?:st|nd|rd|th) [A-Za-z]+ \d{4})', "regex_code": 'RT_CM_TP03', "dev_id": None, "sales_manager": None}

RT_CM_TP_SP01 = {"regex": r'([0-9\.]{1,}%).*?position validly', "regex_code":'RT_CN_SP01', "dev_id":None, "sales_manager":None}


def parse_regexs_groups(regex_groups, revised_price_cell_value, value_to_parse, dev_id):
    result_list = []
    num_list = ['maint_year', 'stamp_duty', 'payment_discount', 'immediate_discount', 'cp_option', 'cash_rebate']
    for tp, terms in regex_groups.items():
        stop_execution = False
        for group, value in terms.items():
            if value is not None:
                if not stop_execution:
                    for i in value:
                        parsed_result = {"info_id":None,
                                         "info_text":None,
                                         "info_value":None,
                                         "info_sup_text":None,
                                         "regex_code":None,
                                         "value_based":None,
                                         "price_based":None,
                                         "price_deduct_factor":None}
                        regex_codes_negative_pd = ['RT_CM_PD05']
                        
                        if i['INFO_ID'] != 'part3_term' and i['INFO_ID'] != 'other_im_discount' and i['INFO_ID'] != 'revised_date' and i['INFO_ID'] != 'tender_payment_info' and i['INFO_ID'] != 'through_agency':
                            if i['DEV_ID'] is not None and str(dev_id) != i['DEV_ID']:
                                match = []
                            else:
                                match = re.findall(i['REGEX'], value_to_parse, re.IGNORECASE)
                                
                            if len(match) != 0 and i['INFO_ID'] == 'cp_option': 
                                try:
                                    if match[-1] == 'a':
                                        match[-1] = match[-1].replace('a', '1')
                                    match = [str(w2n.word_to_num(str(match[-1])))]
                                except:
                                    match = []
                                    pass
                            
                            if len(match) != 0 and i['INFO_ID'] == 'payment_plan':
                                value_to_remove = ['was', 'of', 'adjusted','the', 'benefit', 'see', 'with']
                                if match[-1].lower() in value_to_remove:
                                    match = []
                                    
                            if len(match) != 0:                           
                                if i['INFO_ID'] not in num_list:
                                    parsed_result['info_text'] = match[-1]
                                else:                                       
                                    match = match[-1].replace('%','').replace(',','')
                                    if i['REGEX_CODE'] in regex_codes_negative_pd:
                                        match = float(match)*(-1)
                                    parsed_result['info_value'] = float(match)  
                            
                                parsed_result['info_id'] = i['INFO_ID']
                                parsed_result['regex_code'] = i['REGEX_CODE']
                                parsed_result['price_based'] = i['PRICE_BASED']
                                parsed_result['value_based'] = i['VALUE_BASED']
                                result_list.append(parsed_result)
                                stop_execution = True
                                break
                            
                        elif i['INFO_ID'] == 'part3_term':
                            if i['DEV_ID'] is not None and str(dev_id) != i['DEV_ID']:
                                match = []
                            elif revised_price_cell_value is not None or "revised on" in value_to_parse.lower():
                                value_to_parse_edited = split_cell_value_with_revision(value_to_parse)
                                match = re.findall(i['REGEX'], value_to_parse_edited, re.IGNORECASE)
                            else:
                                match = re.findall(i['REGEX'], value_to_parse, re.IGNORECASE)

                            if len(match) != 0:
                                for value in match:
                                    if '\n' in value or ';' in value or '&' in value or ',' in value or 'and' in value or ':' in value:
                                         # value = value.split(',')
                                        # value = value.replace('\n',',').replace(';',',').replace('))',')').replace('&',',').replace('and',',').replace(' ','').replace('(7)','7').split(',')
                                        replacement = {'\n':',',
                                                       ';':',',
                                                       '))':')', 
                                                       '&':',',
                                                       'and':',',
                                                       ' ':'',
                                                       '(7)':'7',
                                                       ':':''}
                                        for old, new in replacement.items():
                                            value = value.replace(old, new)
                                        value = value.split(',')
                                        value = list(filter(lambda x: x != "", value))
                                        value = [item for item in value if not re.search(r'\(在\d+', item, re.IGNORECASE)]
                                        for item in value:
                                            if ':' in item:
                                                item = item.replace(':','')

                                            if len(item) > 0:
                                                if not item[0].replace(' ','').isdigit():
                                                    item = '7' + item
                                                    
                                            sub_parsed_result = parsed_result.copy()
                                            sub_parsed_result['info_text'] = item.replace(' ','')
                                            sub_parsed_result['info_id'] = i['INFO_ID']
                                            sub_parsed_result['regex_code'] = i['REGEX_CODE']
                                            result_list.append(sub_parsed_result) 
                                                      
                                    else:        
                                        sub_parsed_result = parsed_result.copy()
                                        value = value.replace('(7)','7')
                                        if not value[0].isdigit():
                                            value = '7' + value
                                        sub_parsed_result['info_text'] = value.replace('))',')').replace(' ','')
                                        sub_parsed_result['info_id'] = i['INFO_ID']
                                        sub_parsed_result['regex_code'] = i['REGEX_CODE']
                                        result_list.append(sub_parsed_result)
                                        
                                stop_execution = True
                                break
                            
                        elif i['INFO_ID'] == 'other_im_discount': 
                            red_packet_pattern = r'"Chinese New Year Red Packet Money" Benefit|cash rebate.*HK\$(?P<cash_rebate>[0-9,]+(?:\.[0-9]{2})?)'              
                            if revised_price_cell_value is not None:
                                value_to_parse_edited = split_cell_value_with_revision(value_to_parse)
                                value_to_parse_edited = value_to_parse_edited.replace('\n',' ')
                                if i['DEV_ID'] is not None and str(dev_id) != i['DEV_ID']:
                                    match = []
                                else:
                                    match = re.findall(i['REGEX'], value_to_parse_edited, re.IGNORECASE)
                                red_packet_match = re.findall(red_packet_pattern, value_to_parse_edited, re.IGNORECASE)
                                
                            else:
                                value_to_parse_edited = value_to_parse.replace('\n',' ')
                                if i['DEV_ID'] is not None and str(dev_id) != i['DEV_ID']:
                                    match = []
                                else:
                                    match = re.findall(i['REGEX'], value_to_parse_edited, re.IGNORECASE)
                                red_packet_match = re.findall(red_packet_pattern, value_to_parse_edited, re.IGNORECASE)
                                
                            if len(match) != 0:                                 
                                if dev_id == 7745 and i['REGEX_CODE'] == 'RT_TA_ID01':
                                # [('2', '', ''), ('', 'Stamp Duty Subsidy 3.75', ''), ('', '', '1')]
                                    for value in match:
                                        sub_parsed_result = parsed_result.copy()
                                        if value[0]:
                                            sub_parsed_result['info_value'] = float(value[0])
                                            sub_parsed_result['info_id'] = i['INFO_ID']
                            
                                        elif value[1]:
                                            percent_value_match = re.search(r'[0-9\.]{1,}',value[1],re.IGNORECASE)
                                            sub_parsed_result['info_value'] = float(percent_value_match.group(0))
                                            sub_parsed_result['price_deduct_factor'] = 'YL'
                                            sub_parsed_result['info_id'] = 'stamp_duty'
                                            
                                        elif value[2]:
                                            sub_parsed_result['info_value'] = float(value[2])
                                            sub_parsed_result['info_id'] = i['INFO_ID']
                                        
                                        sub_parsed_result['regex_code'] = i['REGEX_CODE']
                                        sub_parsed_result['value_based'] = i['VALUE_BASED']
                                        sub_parsed_result['price_based'] = i['PRICE_BASED']
                                        result_list.append(sub_parsed_result)
                                    
                                    stop_execution = True
                                    break
                                                   
                                else:   
                                    for value in match:
                                        sub_parsed_result = parsed_result.copy()
                                        if i['REGEX_CODE'] == 'RT_CM_ID01':
                                            sub_parsed_result['info_text'] = match[-1]
                                        else:
                                            sub_parsed_result['info_value'] = next((float(element.replace(',','')) for element in value if element.isdigit() or (True if isinstance(element, str) and (element.replace(',','',1).isdigit() or element.replace(".", "", 1).isdigit() or element.replace('%','').isdigit()) else False)), None)
                                            sub_parsed_result['info_text'] = next((element for element in value if not element.isdigit() and element != '' and not (True if isinstance(element, str) and (element.replace(',','',1).isdigit() or element.replace(".", "", 1).isdigit()) else False)), None)
                                        sub_parsed_result['regex_code'] = i['REGEX_CODE']
                                                                             
                                        if "stamp duty" in sub_parsed_result['info_text'].lower() and "rebate" not in sub_parsed_result['info_text'].lower():
                                            sub_parsed_result['info_id'] = 'stamp_duty'
                                            if "valorem" in sub_parsed_result['info_text'].lower():
                                                sub_parsed_result['price_deduct_factor'] = 'YC'
                                                sub_parsed_result['value_based'] = i['VALUE_BASED']
                                            else:
                                                sub_parsed_result['price_deduct_factor'] = 'YL'
                                                sub_parsed_result['value_based'] = i['VALUE_BASED']
                                            
                                        elif "rebate" in sub_parsed_result['info_text'].lower() and "stamp duty" not in sub_parsed_result['info_text'].lower():
                                            sub_parsed_result['info_id'] = 'cash_rebate'
                                            # if '%' in value or sub_parsed_result['info_value'] is None:    
                                            #     sub_parsed_result['value_based'] = i['VALUE_BASED']
                                            # else:
                                            #     sub_parsed_result['value_based'] = 'cash'
                                            if sub_parsed_result['info_value'] is None or sub_parsed_result['info_value'] < 100.0:
                                                sub_parsed_result['value_based'] = i['VALUE_BASED']
                                            else:
                                                sub_parsed_result['value_based'] = 'cash'
                                                
                                        elif 'lunar new year' in sub_parsed_result['info_text'].lower():
                                            sub_parsed_result['info_id'] = 'cash_rebate'
                                            sub_parsed_result['value_based'] = 'cash'
                                        
                                        elif 'chinese new year red packet money' in sub_parsed_result['info_text'].lower():
                                            match_value = red_packet_match[-1].replace(',','')
                                            if not check_empty_str(match_value):
                                                sub_parsed_result['info_value'] = float(red_packet_match[-1].replace(',',''))
                                            sub_parsed_result['info_id'] = 'cash_rebate'
                                            sub_parsed_result['value_based'] = 'cash' 
                                                                                
                                        else:
                                            sub_parsed_result['info_id'] = i['INFO_ID']
                                            sub_parsed_result['value_based'] = i['VALUE_BASED']
                                            
                                        sub_parsed_result['price_based'] = i['PRICE_BASED']
                                        result_list.append(sub_parsed_result)
                                    
                                    stop_execution = True
                                    break
                            
                            elif i["REGEX_CODE"] == 'RT_HD_ID01' and len(red_packet_match) != 0:
                                sub_parsed_result = parsed_result.copy()
                                sub_parsed_result['info_value'] = float(red_packet_match[0].replace(',',''))
                                sub_parsed_result['info_id'] = 'cash_rebate'
                                sub_parsed_result['value_based'] = 'cash'
                                sub_parsed_result['price_based'] = 'TP'
                                result_list.append(sub_parsed_result)
                                                 
                        elif i['INFO_ID'] == 'revised_date':
                            if revised_price_cell_value is not None:
                                revised_price_cell_value =revised_price_cell_value.replace('\n',' ')
                                if i['DEV_ID'] is not None and str(dev_id) != i['DEV_ID']:
                                    match = []
                                else:
                                    match = re.findall(i['REGEX'], revised_price_cell_value, re.IGNORECASE)
                                if len(match) != 0:
                                    parsed_result['info_text'] = match[0][0].replace(' ','')
                                    parsed_result['info_value'] = float(match[0][1].replace(',',''))
                                    if len(match) >= 2:
                                        parsed_result['info_text'] = match[-1][0].replace(' ','')
                                        parsed_result['info_value'] = float(match[-1][1].replace(',',''))
                                    parsed_result['info_id'] = i['INFO_ID']
                                    parsed_result['regex_code'] = i['REGEX_CODE']
                                    parsed_result['price_based'] = i['PRICE_BASED']
                                    parsed_result['value_based'] = i['VALUE_BASED']
                                    result_list.append(parsed_result)
                                    stop_execution = True
                                    break
                            elif "revised on" in value_to_parse.lower():
                                match = re.findall(i['REGEX'], value_to_parse, re.IGNORECASE)
                                if len(match) != 0:
                                    parsed_result['info_text'] = match[-1]
                                    parsed_result['info_id'] = i['INFO_ID']
                                    parsed_result['regex_code'] = i['REGEX_CODE']
                                    parsed_result['price_based'] = i['PRICE_BASED']
                                    parsed_result['value_based'] = i['VALUE_BASED']
                                    result_list.append(parsed_result)
                                    stop_execution = True
                                    break
                            
                        elif i['INFO_ID'] == 'tender_payment_info':
                            value_to_parse_edited = value_to_parse.replace('\n',' ')
                            ## retrieve the largest percentage from the texts and then retrieve the texts that following tis percentage
                            pattern_percent = r'(\d+(?:\.\d+)?%)'
                            pattern_amount = r'HK\$([0-9,]+(?:\.[0-9]{2})?)'
                            percent_matches = re.findall(pattern_percent, value_to_parse_edited)
                            amount_matches = re.findall(pattern_amount,value_to_parse_edited)
                            if len(percent_matches) != 0:
                                largest_percentage = max(percent_matches, key=lambda x: float(x.strip('%')))
                                index = percent_matches.index(largest_percentage)
                                value_to_parse_edited = str(largest_percentage) + value_to_parse_edited.split(percent_matches[index])[-1].strip()
                            elif len(amount_matches) != 0:
                                largest_amount = max(amount_matches, key=lambda x: float(x.replace(',', '')))
                                index = amount_matches.index(str(largest_amount))
                                value_to_parse_edited = 'HK$' + str(largest_amount) + value_to_parse_edited.split(amount_matches[index])[-1].strip()
                            
                            if i['DEV_ID'] is not None and str(dev_id) != i['DEV_ID']:
                                match = []
                            else:
                                match = re.findall(i['REGEX'], value_to_parse_edited, re.IGNORECASE)
                            if len(match) != 0:
                                regex_codes = ['RT_CM_TP_CP01', 'RT_CM_TP_CP02', 'RT_CM_TP_CP04']
                                if i['REGEX_CODE'] in regex_codes:
                                    update_info = [
                                        {'info_id': 'payment_type', 'info_text': 'c','regex_code': i['REGEX_CODE']},
                                        {'info_id': 'payday_within', 'info_value': int(match[-1][-1]),'regex_code': i['REGEX_CODE']},
                                        {'info_id': 'last_pay_percent', 'info_value': float(match[-1][0]),'regex_code': i['REGEX_CODE']}
                                    ]

                                    for update in update_info:
                                        sub_parsed_result = parsed_result.copy()
                                        sub_parsed_result.update(update)
                                        result_list.append(sub_parsed_result)
                                
                                elif i['REGEX_CODE'] == 'RT_CM_TP_CP03' or i['REGEX_CODE'] == 'RT_CM_TP_CP06':
                                    ordinal_indicators = ['th', 'st', 'nd', 'rd']
                                    if any(indicator in match[-1][-1] for indicator in ordinal_indicators):
                                        date = parser.parse(match[-1][-1], dayfirst=True)
                                        date = date.strftime('%d/%m/%Y')
                                    else:
                                        date = match[-1][-1]
                                    update_info = [
                                        {"info_id": 'payment_type', 'info_text': 'c','regex_code': i['REGEX_CODE']},
                                        {"info_id": 'payday_by', 'info_text': date,'regex_code': i['REGEX_CODE']},
                                        {"info_id": 'last_pay_percent', 'info_value': float(match[-1][0]),'regex_code': i['REGEX_CODE']}
                                    ]
                                    
                                    for update in update_info:
                                        sub_parsed_result = parsed_result.copy()
                                        sub_parsed_result.update(update)
                                        result_list.append(sub_parsed_result)
                                
                                elif i['REGEX_CODE'] == 'RT_CM_TP_SP01' or i['REGEX_CODE'] == 'RT_CM_TP_SP02':
                                    update_info = [
                                        {"info_id": 'payment_type', 'info_text': 's','regex_code': i['REGEX_CODE']},
                                        {"info_id": 'last_pay_percent', 'info_value': float(match[-1]),'regex_code': i['REGEX_CODE']}
                                    ]
                                    
                                    for update in update_info:
                                        sub_parsed_result = parsed_result.copy()
                                        sub_parsed_result.update(update)
                                        result_list.append(sub_parsed_result)  
                                
                                elif i['REGEX_CODE'] == 'RT_CM_TP_CP05':
                                    update_info = [
                                        {'info_id': 'payment_type', 'info_text': 'c','regex_code': i['REGEX_CODE']},
                                        {'info_id': 'payday_within', 'info_value': int(match[-1][-1]),'regex_code': i['REGEX_CODE']},
                                        {'info_id': 'last_pay_amount', 'info_value': float(match[-1][0].replace(',','')),'regex_code': i['REGEX_CODE']}
                                    ]
                                    
                                    for update in update_info:
                                        sub_parsed_result = parsed_result.copy()
                                        sub_parsed_result.update(update)
                                        result_list.append(sub_parsed_result)  
                                                                      
                                stop_execution = True
                                break
                        
                        elif i['INFO_ID'] == 'through_agency':
                            match = re.findall(i['REGEX'], value_to_parse, re.IGNORECASE)
                            if len(match) != 0:
                                parsed_result['info_id'] = i['INFO_ID']
                                parsed_result['info_text'] = 'Y'
                                parsed_result['regex_code'] = i['REGEX_CODE']
                                result_list.append(parsed_result)
                                stop_execution = True
                                break
                                
    return result_list
                 
                
            
            
        

            
            