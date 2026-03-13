import re
import traceback
import json
from collections import namedtuple
# refer to web site https://regex101.com/

# *** Wheelock ***
MATCH_WHEELOCK_PLAN_01_REGEX = r'Payment Plan \((?P<plan>.*)\) of Price List No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_WHEELOCK_PLAN_01_CODE = 'WK_P01'

MATCH_WHEELOCK_PLAN_02_REGEX = r"Terms of Payment\((?P<content>[^)]+)\) of Price List No\.s*(?P<list>\d{1,}[a-zA-Z]*)"
MATCH_WHEELOCK_PLAN_02_CODE = 'WK_P02'

MATCH_WHEELOCK_TERMS_01_REGEX = r'See Remark[s] (?P<term>.*\S)'
MATCH_WHEELOCK_TERMS_01_CODE = 'WK_T01'

MATCH_WHEELOCK_REV_DATE_ON_01_REGEX = r'On\s?(?P<revised_date>\d{1,2}/\d{1,2}/\d{4}), the terms of payment adjusted*'
MATCH_WHEELOCK_REV_DATE_ON_01_CODE = 'WK_RD01'

# *** Cheung Kong ***
MATCH_CHEUNGKONG_PLAN_01_REGEX = r'Price List No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_CHEUNGKONG_PLAN_01_CODE = 'CK_P01'

MATCH_CHEUNGKONG_TERMS_01_REGEX = r'See (?:Remarks|Remark) (?P<term>.*\S)'
MATCH_CHEUNGKONG_TERMS_01_CODE = 'CK_T01'

MATCH_CHEUNGKONG_REV_DATE_ON_01_REGEX = r'On\s?(?P<revised_date>\d{1,2}-\d{1,2}-\d{4}), the terms of payment adjusted*'
MATCH_CHEUNGKONG_REV_DATE_ON_01_CODE = 'CK_RD01'

# *** SHKP ***
MATCH_SHKP_PLAN_01_REGEX = r'Payment Plan \((?P<plan>.*)\) of Price List No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_SHKP_PLAN_01_CODE = 'SK_P01'

MATCH_SHKP_PLAN_02_REGEX = r'Payment Plan \((?P<plan>.*)\) of Tender Document'
MATCH_SHKP_PLAN_02_CODE = 'SK_P02'

MATCH_SHKP_PLAN_03_REGEX = r'Terms of Payment: Stage Payment \((?P<plan>.*)\)'
MATCH_SHKP_PLAN_03_CODE = 'SK_P03'

MATCH_SHKP_TERMS_01_REGEX = r'See Remark[s](.*) (?P<term>[1-9].*\S)'
MATCH_SHKP_TERMS_01_CODE = 'SK_T01'

MATCH_SHKP_REV_DATE_ON_01_REGEX = r'revised on (?P<revised_date>[0-9\-]*)'
MATCH_SHKP_REV_DATE_ON_01_CODE = 'SK_RD01'

# # *** Sino ***
MATCH_SINO_PLAN_01_REGEX = r'Payment Plan \((?P<plan>.*)\) of Price List No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_SINO_PLAN_01_CODE = 'SI_P01'

MATCH_SINO_TERMS_01_REGEX = r'See (?:Remarks|Remark) (?P<term>.*\S)'
MATCH_SINO_TERMS_01_CODE = 'SI_T01'

MATCH_SINO_REV_DATE_ON_01_REGEX = r'On\s?(?P<revised_date>\d{1,2}/{0,}\d{1,2}/{0,}\d{4}), the terms of payment adjusted*'
MATCH_SINO_REV_DATE_ON_01_CODE = 'SI_RD01'

# # *** Henderson ***
MATCH_HENDERSON_PLAN_01_REGEX = r'Payment (?:Method|method) \((?P<plan>.*)\) of Price List No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_HENDERSON_PLAN_01_CODE = 'HD_P01'

MATCH_HENDERSON_TERMS_01_REGEX = r'See (?:Remarks|Remark) (?P<term>.*\S)'
MATCH_HENDERSON_TERMS_01_CODE = 'HD_T01'

MATCH_HENDERSON_REV_DATE_ON_01_REGEX = r'On\s?(?P<revised_date>\d{1,2}-\d{1,2}-\d{4}), the term[s] of payment adjusted*'
MATCH_HENDERSON_REV_DATE_ON_01_CODE = 'HD_RD01'

MATCH_HENDERSON_MAINTENANCE_01_REGEX = r'First (?P<maintenance_year>[0-9]*) Years Warranty Offer'
MATCH_HENDERSON_MAINTENANCE_01_CODE = 'HD_MA01'

#MATCH_HENDERSON_PAY_DISCOUNT_01_REGEX = r'(?P<payment_discount>(\d+(?:\.\d+)?))\% discount from the price'
MATCH_HENDERSON_PAY_DISCOUNT_01_REGEX = r'(?P<payment_discount>[0-9\.]{1,})\% discount (?:on|from) the price[ ]{1,}\('
MATCH_HENDERSON_PAY_DISCOUNT_01_CODE = 'HD_PD01'

MATCH_HENDERSON_PAY_DISCOUNT_02_REGEX = r'in accordance with the price[ ]{1,}\((?P<payment_discount>\d+)%\)'
MATCH_HENDERSON_PAY_DISCOUNT_02_CODE = 'HD_PD02'

# # *** Chinachem ***
MATCH_CHINACHEM_PRICE_01_REGEX = r'Price List No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_CHINACHEM_PRICE_01_CODE = 'CC_P01'

MATCH_CHINACHEM_PLAN_01_REGEX = r'Payment (?:Plans|Plan) \((?P<plan>.*)\)'
MATCH_CHINACHEM_PLAN_01_CODE = 'CC_PL01'

MATCH_CHINACHEM_PLAN_02_REGEX = r'(?<=Term of Payment\s)(?P<plan>\w+)'
MATCH_CHINACHEM_PLAN_02_CODE = 'CC_PL02'

MATCH_CHINACHEM_TERMS_01_REGEX = r'See (?:Remarks|Remark)[\n]{0,4}[ ]{0,1}(?P<term>.*\S)'
MATCH_CHINACHEM_TERMS_01_CODE = 'CC_T01'

MATCH_CHINACHEM_REV_DATE_ON_01_REGEX = r'On\s?(?P<revised_date>\d{1,2}/\d{1,2}/\d{4}), the terms of payment adjusted*'
MATCH_CHINACHEM_REV_DATE_ON_01_CODE = 'CC_RD01'

# # *** Kwah ***
MATCH_KWAH_PLAN_01_REGEX = r'Pricelist No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_KWAH_PLAN_01_CODE = 'K_P01'

MATCH_KWAH_TERMS_01_REGEX = r'remark\(s\):\s*([\w\s\(\),]+)'
MATCH_KWAH_TERMS_01_CODE = 'K_T01'

MATCH_KWAH_REV_DATE_ON_01_REGEX = r'On\s?(?P<revised_date>\d{1,2}/\d{1,2}/\d{4}), the terms of payment adjusted*'
MATCH_KWAH_REV_DATE_ON_01_CODE = 'K_RD01'

# # *** Road King ***
MATCH_ROADKING_PLAN_01_REGEX = r'Price List No.\s*(?P<list>\d{1,}[a-zA-Z]*)'
MATCH_ROADKING_PLAN_01_CODE = 'RK_P01'

MATCH_ROADKING_TERMS_01_REGEX = r'See (?:Remarks|Remark) (?P<term>.*\S)'
MATCH_ROADKING_TERMS_01_CODE = 'RK_T01'

MATCH_ROADKING_REV_DATE_ON_01_REGEX = r'On\s?(?P<revised_date>\d{1,2}-\d{1,2}-\d{4}), the terms of payment adjusted*'
MATCH_ROADKING_REV_DATE_ON_01_CODE = 'K_RD01'


# trace_params for tracing which regex meets

def create_payterm_object():
    return namedtuple("Payterm", ['payment_plan', 'price_list', 'rev_date', 'terms', 'trace_params'])

def create_payterm_object_hen():
    return namedtuple("Payterm", ['payment_plan', 'price_list', 'rev_date', 'maintenance_year','payment_discount', 'terms', 'trace_params'])

def create_payterm_object_chinachem():
    return namedtuple("Payterm", ['payment_plan', 'price_list', 'rev_date', 'tender', 'terms', 'trace_params'])

def parse_terms(values):
    result = []
    if values is not None:
        for value in values:
            result.append(re.sub(r'\){2,}', ')', value))    
        return result
    
    return result

def text_to_payterm_roadking(value):
    payment_plan, price_list, rev_date, match_plan_code, match_term_code,match_rev_date_code =  None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_ROADKING_PLAN_01_REGEX, "code": MATCH_ROADKING_PLAN_01_CODE}
    ]
    
    # match plan & price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            price_list = match[-1] 
            match_plan_code = pattern['code']
            break
    
    patterns = [
        { "regex": MATCH_ROADKING_TERMS_01_REGEX, "code": MATCH_ROADKING_TERMS_01_CODE}
    ]
    
    # match any terms in remark fields
    for pattern in patterns:
        try:
            value_edited = value.split("Price List No")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)

        if matches is not None and len(matches) != 0:
            matches = [item.strip().split(',') for item in matches]
            matches = [value.strip() for sublist in matches for value in sublist]
            terms = parse_terms(matches)
            match_term_code = pattern['code']            
            break  
    
    patterns = [
        { "regex": MATCH_ROADKING_REV_DATE_ON_01_REGEX, "code": MATCH_ROADKING_REV_DATE_ON_01_CODE}
    ]
    
    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1]
            match_rev_date_code = pattern['code']            
            break  
        
    PayTerm = create_payterm_object()
    
    return PayTerm(
        payment_plan=payment_plan, 
        price_list=price_list,
        rev_date=rev_date,
        terms=terms,
        trace_params={"match_price_code": match_plan_code, "match_term_code": match_term_code,
                      "match_rev_date_code": match_rev_date_code}
    ) 
    

def text_to_payterm_kwah(value):
    payment_plan, price_list, rev_date, match_plan_code, match_term_code,match_rev_date_code =  None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_KWAH_PLAN_01_REGEX, "code": MATCH_KWAH_PLAN_01_CODE}
    ]
    
    # match plan & price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            price_list = match[-1] 
            match_plan_code = pattern['code']
            break
    
    patterns = [
        { "regex": MATCH_KWAH_TERMS_01_REGEX, "code": MATCH_KWAH_TERMS_01_CODE}
    ]
    
    # match any terms in remark fields
    for pattern in patterns:
        try:
            value_edited = value.split("Pricelist No")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)

        if matches is not None and len(matches) != 0:
            terms = ','.join(matches).replace('\n', ', ').split(',')
            terms = parse_terms(terms)
            match_term_code = pattern['code']            
            break  
    
    patterns = [
        { "regex": MATCH_KWAH_REV_DATE_ON_01_REGEX, "code": MATCH_KWAH_REV_DATE_ON_01_CODE}
    ]
    
    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1]
            match_rev_date_code = pattern['code']            
            break  
        
    PayTerm = create_payterm_object()
        
    return PayTerm(
        payment_plan=payment_plan, 
        price_list=price_list,
        rev_date=rev_date,
        terms=terms,
        trace_params={"match_price_code": match_plan_code, "match_term_code": match_term_code,
                      "match_rev_date_code": match_rev_date_code}
    ) 

def text_to_payterm_chinachem(value):
    payment_plan, price_list, tender, rev_date, match_price_code, \
    match_plan_code, match_term_code, match_tender_code, match_rev_date_code = None, None, None, None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_CHINACHEM_PRICE_01_REGEX, "code": MATCH_CHINACHEM_PRICE_01_CODE}
    ]
    
    # match price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            price_list = match[-1]
            match_price_code = pattern['code']
            break
        
    patterns = [
        { "regex": MATCH_CHINACHEM_PLAN_01_REGEX, "code": MATCH_CHINACHEM_PLAN_01_CODE},
        { "regex": MATCH_CHINACHEM_PLAN_02_REGEX, "code": MATCH_CHINACHEM_PLAN_02_CODE}
    ]
    
    # match plan list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            payment_plan = match[-1]
            match_plan_code = pattern['code']

    patterns = [
        { "regex": MATCH_CHINACHEM_TERMS_01_REGEX, "code": MATCH_CHINACHEM_TERMS_01_CODE}
    ]

    # match any terms in remark fields
    for pattern in patterns:
        try:
            value_edited = value.split("Price List No")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)

        if matches is not None and len(matches) != 0:
            terms = parse_terms(matches)
            match_term_code = pattern['code']            
            break    

    patterns = [
        { "regex": MATCH_CHINACHEM_REV_DATE_ON_01_REGEX, "code": MATCH_CHINACHEM_REV_DATE_ON_01_CODE}
    ]

    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1]
            match_rev_date_code = pattern['code']            
            break    
    
    PayTerm = create_payterm_object_chinachem()
       
    return PayTerm(
        payment_plan=payment_plan, 
        price_list=price_list,
        tender=tender,
        rev_date=rev_date,
        terms=terms,
        trace_params={"match_plan_code": match_plan_code, "match_term_code": match_term_code, 
                      "match_price_code": match_price_code, "match_tender_code": match_tender_code,
                      "match_rev_date_code": match_rev_date_code}
    )
    
def text_to_payterm_wheelock(value):
    
    payment_plan, price_list, rev_date, match_plan_code, match_term_code, match_rev_date_code = None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_WHEELOCK_PLAN_01_REGEX, "code": MATCH_WHEELOCK_PLAN_01_CODE},
        { "regex": MATCH_WHEELOCK_PLAN_02_REGEX, "code": MATCH_WHEELOCK_PLAN_02_CODE}
    ]
    
    # match payment_plan & price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            payment_plan = match[-1][0]
            price_list = match[-1][1]
            match_plan_code = pattern['code']
            break
        
    patterns = [
        { "regex": MATCH_WHEELOCK_TERMS_01_REGEX, "code": MATCH_WHEELOCK_TERMS_01_CODE}
    ]

    # match any terms in remark fields
    for pattern in patterns:
        try:
            value_edited = value.split("Payment Plan")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)
            
        if matches is not None and len(matches) != 0:
            terms = parse_terms(matches)
            match_term_code = pattern['code']            
            break    

    patterns = [
        { "regex": MATCH_WHEELOCK_REV_DATE_ON_01_REGEX, "code": MATCH_WHEELOCK_REV_DATE_ON_01_CODE}
    ]

    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1]
            match_rev_date_code = pattern['code']            
            break    

    PayTerm = create_payterm_object()
      
    return PayTerm(
        payment_plan=payment_plan, 
        price_list=price_list,
        rev_date=rev_date,
        terms=terms,
        trace_params={"match_plan_code": match_plan_code, "match_term_code": match_term_code, "match_rev_date_code": match_rev_date_code}
    )

    
def text_to_payterm_shkp(value):
    
    payment_plan, price_list, rev_date, match_plan_code, match_term_code, match_rev_date_code = None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_SHKP_PLAN_01_REGEX, "code": MATCH_SHKP_PLAN_01_CODE},
        { "regex": MATCH_SHKP_PLAN_02_REGEX, "code": MATCH_SHKP_PLAN_02_CODE},
        { "regex": MATCH_SHKP_PLAN_03_REGEX, "code": MATCH_SHKP_PLAN_03_CODE}
    ]
    
    # match payment_plan & price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            if pattern['code'] == MATCH_SHKP_PLAN_01_CODE:
                payment_plan = match[-1][0]
                price_list = match[-1][1]
                match_plan_code = pattern['code']
                break
            else:
                payment_plan = match[-1]
                match_plan_code = pattern['code']
                
    patterns = [
        { "regex": MATCH_SHKP_TERMS_01_REGEX, "code": MATCH_SHKP_TERMS_01_CODE}
    ]

    # match any terms in remark fields

    for pattern in patterns:
        try:
            if "Payment Plan" in value:
                value_edited = value.split("Payment Plan")[-1] 
                matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
            elif "Terms of Payment: Stage Payment" in value:
                value_edited = value.split("Terms of Payment: Stage Payment")[-1] 
                matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
            else:
                continue
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)

        if matches is not None and len(matches) != 0:
            terms = [t[1] for t in matches]
            terms = parse_terms(terms)
            match_term_code = pattern['code']            
            break    

    patterns = [
        { "regex": MATCH_SHKP_REV_DATE_ON_01_REGEX, "code": MATCH_SHKP_REV_DATE_ON_01_CODE}
    ]

    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1]
            match_rev_date_code = pattern['code']            
            break    
                
    PayTerm = create_payterm_object()
    
    return PayTerm(
        payment_plan=payment_plan, 
        price_list=price_list,
        rev_date=rev_date,
        terms=terms,
        trace_params={"match_plan_code": match_plan_code, "match_term_code": match_term_code, "match_rev_date_code": match_rev_date_code}
    )

def text_to_payterm_sino(value):
    
    payment_plan, price_list, rev_date, match_plan_code, match_term_code, match_rev_date_code = None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_SINO_PLAN_01_REGEX, "code": MATCH_SINO_PLAN_01_CODE}
    ]
    
    # match payment_plan & price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            payment_plan = match[-1][0]
            price_list = match[-1][1]
            match_plan_code = pattern['code']
            break

    patterns = [
        { "regex": MATCH_SINO_TERMS_01_REGEX, "code": MATCH_SINO_TERMS_01_CODE}
    ]

    # match any terms in remark fields
    for pattern in patterns:
        try:
            value_edited = value.split("Payment Plan")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            terms = parse_terms(matches)
            match_term_code = pattern['code']            
            break    

    patterns = [
        { "regex": MATCH_SINO_REV_DATE_ON_01_REGEX, "code": MATCH_SINO_REV_DATE_ON_01_CODE}
    ]

    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1].replace('//','/')
            match_rev_date_code = pattern['code']            
            break    
                
    PayTerm = create_payterm_object()
  
    return PayTerm(
        payment_plan=payment_plan, 
        price_list=price_list,
        rev_date=rev_date,
        terms=terms,
        trace_params={"match_plan_code": match_plan_code, "match_term_code": match_term_code, "match_rev_date_code": match_rev_date_code}
    )


def text_to_payterm_henderson(value):
    
    payment_plan, price_list, rev_date, maintenance_year, payment_discount, match_plan_code, match_term_code, match_rev_date_code, match_maintenance_code, match_payment_discount_code = None, None, None, None, None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_HENDERSON_PLAN_01_REGEX, "code": MATCH_HENDERSON_PLAN_01_CODE}
    ]
    
    # match payment_plan & price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            payment_plan = match[-1][0]
            price_list = match[-1][1]
            match_plan_code = pattern['code']
            break
        
    patterns = [
        { "regex": MATCH_HENDERSON_TERMS_01_REGEX, "code": MATCH_HENDERSON_TERMS_01_CODE}
    ]

    # match any terms in remark fields
    for pattern in patterns:
        try:
            value_edited = value.split("Payment Method")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            terms = parse_terms(matches)
            match_term_code = pattern['code']            
            break    

    patterns = [
        { "regex": MATCH_HENDERSON_REV_DATE_ON_01_REGEX, "code": MATCH_HENDERSON_REV_DATE_ON_01_CODE}
    ]

    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1]
            match_rev_date_code = pattern['code']            
            break 
        
    patterns = [
        { "regex": MATCH_HENDERSON_MAINTENANCE_01_REGEX, "code": MATCH_HENDERSON_MAINTENANCE_01_CODE}
    ]

    # match maintenance year fields
    for pattern in patterns:        
        try:
            value_edited = value.split("Payment Method")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)

        if matches is not None and len(matches) != 0:
            maintenance_year = matches[-1]
            match_maintenance_code = pattern['code']
            break    

    patterns = [
        { "regex": MATCH_HENDERSON_PAY_DISCOUNT_01_REGEX, "code": MATCH_HENDERSON_PAY_DISCOUNT_01_CODE},
        { "regex": MATCH_HENDERSON_PAY_DISCOUNT_02_REGEX, "code": MATCH_HENDERSON_PAY_DISCOUNT_02_CODE}
    ]

    # match payment discount
    for pattern in patterns:
        try:
            value_edited = value.split("Payment Method")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            payment_discount = matches[-1]
            match_payment_discount_code = pattern['code']
            break    
                    
    PayTerm = create_payterm_object_hen()
    
    return PayTerm(
        payment_plan=payment_plan, 
        payment_discount=payment_discount,
        price_list=price_list,
        rev_date=rev_date,
        maintenance_year = maintenance_year,
        terms=terms,
        trace_params={"match_plan_code": match_plan_code, "match_term_code": match_term_code, "match_payment_discount_code": match_payment_discount_code,"match_rev_date_code": match_rev_date_code,
                      "match_maintenance_code": match_maintenance_code}
    )

def text_to_payterm_cheungkong(value):
    
    payment_plan, price_list, rev_date, match_plan_code, match_term_code, match_rev_date_code = None, None, None, None, None, None
    terms = []
    
    patterns = [
        { "regex": MATCH_CHEUNGKONG_PLAN_01_REGEX, "code": MATCH_CHEUNGKONG_PLAN_01_CODE}
    ]
    
    # match payment_plan & price list
    for pattern in patterns:
        match = re.findall(pattern['regex'], value, re.IGNORECASE)
        if match is not None and len(match) != 0:
            # payment_plan = match[-1][0]
            price_list = match[-1]
            match_plan_code = pattern['code']
            break
        
    patterns = [
        { "regex": MATCH_CHEUNGKONG_TERMS_01_REGEX, "code": MATCH_CHEUNGKONG_TERMS_01_CODE}
    ]

    # match any terms in remark fields
    for pattern in patterns:
        try:
            value_edited = value.split("Price List No")[-1] 
            matches = re.findall(pattern['regex'], value_edited, re.IGNORECASE)
        except:
            matches = re.findall(pattern['regex'], value, re.IGNORECASE)

        if matches is not None and len(matches) != 0:
            terms = parse_terms(matches)
            match_term_code = pattern['code']            
            break    

    patterns = [
        { "regex": MATCH_CHEUNGKONG_REV_DATE_ON_01_REGEX, "code": MATCH_CHEUNGKONG_REV_DATE_ON_01_CODE}
    ]

    # match revised date fields
    for pattern in patterns:
        matches = re.findall(pattern['regex'], value, re.IGNORECASE)
        if matches is not None and len(matches) != 0:
            rev_date = matches[-1]
            match_rev_date_code = pattern['code']            
            break    
                
    PayTerm = create_payterm_object()
       
    return PayTerm(
        payment_plan=payment_plan, 
        price_list=price_list,
        rev_date=rev_date,
        terms=terms,
        trace_params={"match_plan_code": match_plan_code, "match_term_code": match_term_code, "match_rev_date_code": match_rev_date_code}
    )

