import re
from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *

"""
*** regex to combine "1st sub-node only" for this node text 
    condition:
        1) scanning "first 2 text line" matching regex as follow
        2) regex only scan text only without bullet after resolving
    limitation: This node > 1 level of sub-node text line on and after 2nd level will be removed
    possible enhancement: 
        1) extend combining node handling >= 2nd level
        
"""
PATTERN_COMBINE_NODE = [
    {   "regex": r"^(「利息津貼現金回贈」優惠|\"Interest Allowance Cash Rebate\" Benefit|「特別現金回贈」優惠|\"Special Cash Rebate\" Benefit|「金融專才/學術人才現金回贈」優惠|\"Financial / Academic Talent Cash Rebate\" Benefit|.{1,10}傢俬津貼現金回贈.{0,5}優惠|.{1,10}新居入伙.{0,10}優惠|.{1,10}New Home.{1,20}Benefit)$", 
        "code": "PARA_COMBINE_NODE_01", "sales_managers": [SALES_MANAGER_HENDERSON]},
    {   "regex": r"^(「提前成交優惠」現金回贈|\"Early Completion Benefit\" Cash Rebate|「沒有使用貸款」現金回贈|\"Not utilized Mortgage Loan\" Cash Rebate)", 
        "code": "PARA_COMBINE_NODE_02", "sales_managers": [SALES_MANAGER_SINO]},
    {   "regex": r"^\(\d+\)\s*(Specialty Immediate Mortgage Payment Plan)", 
        "code": "PARA_COMBINE_NODE_03", "sales_managers": [SALES_MANAGER_CK]},
    {   "regex": r".*\".*Bedrooms Last Call\"\s*Discount", 
        "code": "PARA_COMBINE_NODE_04", "sales_managers": [SALES_MANAGER_WANG_ON], "remark": "For PhoneExt 9205/8344"},    
    {   "regex": r"^.{1,10}(易供易借按揭貸款 \(只適用於個人買家或有個人擔保的公司買家\)|現金回贈|特別現金回贈)", 
        "code": "PARA_COMBINE_NODE_05", "sales_managers": [SALES_MANAGER_WING_TAI], "remark": "OMA OMA-8"},        
]

"""
*** regex to join all text line from this node and updated to srpe_dev_doc_remark.para_join_text
    condition:
        1) scanning "first 2 text line" matching regex as follow
        2) regex only scan text only without bullet after resolving
        3) "replaces" parameters to replace content matched in para_join_text by "from" and "to" parameters
    result:
        1) if sub-nodes with bullet are resolved, it will pack with text line of the same line 
        e.g. "3) 利息津貼現金回贈」優惠" but not "利息津貼現金回贈」優惠" only
    limitation:
        1) not applicable with all sub-nodes of data_type = json,list. Only applicable for data_type = text       

"""
PATTERN_PARA_JOIN = [
    {
        "regex": r".*(先住後付優惠|Early Occupation Benefit|提(?:前|早)入住優惠\s*(?:\((?:此優惠|只適用).*){0,1}|Early Move-in Offer|「\d+ 先住後付」優惠|\d+ Occupy-Then-Pay Benefit|「許可入住」優惠及「特別對消回贈」優惠|先住後付優惠|Occupation before Completion Benefit|「先住後付」優惠\s*\(只適用.*買方\)|“Occupation before completion” Benefit\s*\(Only applicable to.*\))$", 
        "code": "PARA_JOIN_01", 
        "case_1": " SILVERSANDS-1J 7365/1377",
        "case_2": "For ONTOLO_朗濤-4V 6205/1184",
        "case_3": "For AFTER THE RAIN_雨後-1H 8686/3269",
        "case_4": "For EDEN MANOR_高爾夫．御苑-1ZP 4025/5404",
        "case_5": "For MONACO MARINE_2-3R 8205/3720",
        "case_6": "For L'AQUATIQUE_逸璟．龍灣-4Q 4145/513",
        "not_sale_manager": [SALES_MANAGER_CONTINENTAL],
        "replaces": [
            {"from": r"stamp\s*duty", "to": ""}
        ]
    },
    {
        "regex": r"僱員.{0,5}回贈.{0,5}優惠$", 
        "code": "PARA_JOIN_02", 
        "case_1": "(d) 「僱員現金回贈」優惠",
        "sale_manager": [SALES_MANAGER_EARLY_LIGHT_INTL],
        "replaces": []
    },
    {
        "regex": r"^.{0,5}(傢俬現金津貼折扣|傢俬禮券優惠)",
        "code": "PARA_JOIN_03", 
        "sales_managers": [SALES_MANAGER_WANG_ON],
        "replaces": []
    },
    {
        "regex": r"^.{0,5}租約優惠",
        "code": "PARA_JOIN_04", 
        "sale_manager": [SALES_MANAGER_HENDERSON],
        "replaces": []
    },                       
]

"""
*** repeat text line matched in current node to his child node (limited to 1 level only)
    condition: 
        1) match all the text line in this node
    result:
        1) text line will be saved to srpe_dev_doc_remark.sup_para_text
        2) Under the view srpe_dev_doc_remark_para_desc_v, srpe_dev_doc_remark.sup_para_text will be appended to last line of paragraph
        e.g. 
            a) para_text: Only individual Purchasers are eligible to apply for the first mortgage loan.
            b) sub_para_text: (Only applicable to purchasers with Hong Kong income proof who select Terms of Payment (A) or (D) in paragraph 4(i))
            c) para_text_sub (a+b): Only individual Purchasers are eligible to apply for the first mortgage loan.(Only applicable to purchasers with Hong Kong income proof who select Terms of Payment (A) or (D) in paragraph 4(i))
"""
PATTERN_CASCADE_CHILD = [
    {"regex": r"Only applicable (?:for a|to)\s*(?:the){0,1}\s*Purchaser.*(?:choose|select|purchas|use|selected).*(?:Payment Plan|Terms of Payment)", "code": "PARA_CASCADE_CHILD_01", "not_sales_managers" :[SALES_MANAGER_WANG_ON, SALES_MANAGER_CHEVALIER], "flags": re.IGNORECASE},    
    {"regex": r"NOT applicable (?:for a|to)\s*(?:the){0,1}\s*Purchaser.*(?:choose|select|purchas|use).*(?:Payment Plan|Terms of Payment)", "code": "PARA_CASCADE_CHILD_02", "flags": re.IGNORECASE},    
    {"regex": r"Only applicable (?:for a|to)\s*(?:the){0,1}\s*Purchaser.*(?:choose|select|purchas|use|selected).*(?:Payment Plan|Terms of Payment [A-Z] in)", "code": "PARA_CASCADE_CHILD_03", "flags": re.IGNORECASE, "sales_managers": [SALES_MANAGER_WANG_ON, SALES_MANAGER_CHEVALIER]},        
    {"regex": r"Only applicable (?:for a|to)\s*(?:the){0,1}\s*Purchaser.*(?:choose|select|purchas|use).*(?:Unit|Flat)\s*[A-Z].{1,30}list", "code": "PARA_CASCADE_CHILD_04", "flags": re.IGNORECASE, "sales_managers": [SALES_MANAGER_WANG_ON, SALES_MANAGER_CHEVALIER]},        
    {"regex": r"^(\((?:Only|Not) applicable to.*Plan.{0,5}\))$", "code": "PARA_CASCADE_CHILD_06", "flags": re.IGNORECASE, "sales_managers": [SALES_MANAGER_CK]},        
    {"regex": r"Purchaser.{1,20}entitle.{1,20}Early Settlement Cash Rebate", "code": "PARA_CASCADE_CHILD_05", "flags": re.IGNORECASE, "remark": "4G 9205/8989", "sales_managers": [SALES_MANAGER_WANG_ON]},        
    {"regex": r"^(\((?:Only|Not) applicable to a transaction .{1,30}for Sale and Purchase.*\))$", "code": "PARA_CASCADE_CHILD_07", "flags": re.IGNORECASE, "remark": "MONACO MARINE_2-1S 8205/3676", "sales_managers": [SALES_MANAGER_WHEELOCK]},        
    {"regex": r"^\((?:only|not) applicable to.*any Flat.*listed in.*price list.{0,10}\)$", "code": "PARA_CASCADE_CHILD_08", "flags": re.IGNORECASE, "remark": "DES VOEUX W RESIDENCE_尚逸-1 9945/10214", "sales_managers": [SALES_MANAGER_TAI_HUNG_FAI]},
    {   
        "regex": r"discount from the Price.{1,30}offered.{1,30}all.{1,30}Payment Plan", 
        "pattern_sub": {
            "replace": True,
            "match": "(?P<match_text>[0-9\.\% ]+discount from the price)",
            "position": '(day Payment Plan$)',
            "sub": "\g<1> - {match_text}",            
        },
        "code": "PARA_CASCADE_CHILD_09", 
        "flags": re.IGNORECASE, 
        "remark": "For J LOFT_喜‧揚-1D (8485/3528)", 
        "sales_managers": [SALES_MANAGER_ASCEND_SPEED_LIMITED]
    }, 
    {
        "regex": r"Employee.{0,10} Benefit$", "code": "PARA_CASCADE_CHILD_10", "flags": re.IGNORECASE,
        "remark": "For THE UPPLAND_意嵐_PHASE 1-1 (10067/10559)"
    },
    {
        "regex": r"Applicable (?:for a|to)\s*(?:Payment Plan|Term[s]{0,} of Payment)", "code": "PARA_CASCADE_CHILD_11", 
        "sales_managers" :[SALES_MANAGER_CHINACHEM],  "flags": re.IGNORECASE,
        "remark": "MOUNT ANDERSON_安峯-1 (7345/12045)",
        "sample": "(Applicable to Terms of Payment (B) and (D) only)"
    },    
    {
        "regex": r"Only applicable to.*who.*using.*in paragraph", "code": "PARA_CASCADE_CHILD_12",
        "sales_managers": [SALES_MANAGER_GREAT_EAGLE], "flags": re.IGNORECASE,
        "remark": "ONMANTIN_朗賢峯_PHASE IIB-1A (9826/8970)",
        "samle": "Only applicable to purchaser(s) who is/are natural person(s) using Terms of Payment Plan B or D in paragraph (4)(i)"
    },
    {"regex": r"Only applicable (?:for a|to)\s*(?:the){0,1}\s*Purchaser.*(?:choose|select|purchas|use|selected).*(?:Payment Plan|Terms of Payment \([A-Z]\) in)", "code": "PARA_CASCADE_CHILD_13", "flags": re.IGNORECASE, "sales_managers": [SALES_MANAGER_WANG_ON]},
    {"regex": r"Only applicable to the purchaser who chooses to purchase.*\)", "code": "PARA_CASCADE_CHILD_14", "flags": re.IGNORECASE, "sales_managers": [SALES_MANAGER_COUNTRY_GARDEN], "flags": re.IGNORECASE,
     "remark": "ALLEGRO_瓏碧-2J (7886/3609)",
     "sample": 'Only applicable to the purchaser who chooses to purchase Unit B or Unit J'}
]
