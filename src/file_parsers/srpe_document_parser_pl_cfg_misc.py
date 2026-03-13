import re

from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *
from providers import (
    REGEX_UNIT_BLOCK_FLOOR_FLAT_01, REGEX_UNIT_FLOOR_FLAT_01, REGEX_UNIT_BLOCK_FLAT_01, 
    REGEX_VALUE_BASED_CASH, REGEX_VALUE_BASED_PERCENT, REGEX_CDATE_EARLYSETTLE_PPLAN_01, REGEX_CDATE_EARLYSETTLE_PPLAN_02,
    REGEX_UNIT_ONLY_01
)

# to be deleted
# DEV_ID_NOT_RESOLVED_BULLET_INSIDE = [8907]

# Handling for VICTORIA COAST (9025) bullet not in seq. Please refer to coding in srpe_document_parser_pl.py
DEV_ID_SEARCH_UPPER_BULLET_IF_NOT_SEQ = [9025]

# to be obsolete
DEV_ID_NO_ROMAN_AFTER_1ST_BULLET =  {}


DEV_ID_PAGE_DEDUPE_CHARS = [4025, 5385, 5965, 9826, 7365, 6405]
SALES_MANAGERS_PAGE_NOT_DEDUPE_CHARS = [SALES_MANAGER_SINO, SALES_MANAGER_WHEELOCK, SALES_MANAGER_HENDERSON]
SALES_MANAGERS_TO_DETECT_MORT_LOAN = [SALES_MANAGER_CHINACHEM]

# {"regex": r"提前付清樓價現金回贈金額", "code": REGEX_CDATE_EARLYSETTLE_PPLAN_02, "field_seq": "cdate,earlysettle,pplan", "dev_ids": [7385]}, 
# UNIT_BLOCK_FLOOR_FLAT_01 for LA MARINA_揚海_2-6B-32914230508004PR.pdf(1863) 
PATTERN_TABLE_TYPE = [
    {"regex": r"\[\'(樓層|Floor).*(單位|Flat|Unit)", "code": REGEX_UNIT_FLOOR_FLAT_01, "field_seq": "floor,flat"},
    {"regex": r"\[\'(大廈|座數|座|Block|Tower|Wing).*(樓層|Floor).*(單位|Flat|Unit)", "code": REGEX_UNIT_BLOCK_FLOOR_FLAT_01, "field_seq": "block,floor,flat"},
    {"regex": r"\[\'(大廈|座數|座|Block|Tower).*(單位|Flat|Unit)", "code": REGEX_UNIT_BLOCK_FLAT_01, "field_seq": "block,flat"},
    {"regex": r"\[\'(指\s*明\s*住\s*宅\s*物業|Specified Residential Property)", "code": REGEX_UNIT_ONLY_01, "field_seq": "unit"},
    {"regex": r"(Date of completion).*(Early Completion Benefit amount).*(Only available to.*payment plan)", "code": REGEX_CDATE_EARLYSETTLE_PPLAN_01, "field_seq": "cdate,earlysettle,pplan"},
    {"regex": r"\[\'(一房連儲物室；兩房及兩房連儲物室|一房連儲物室及兩房|One-bedroom with Store Room and Two-bedroom|One-bedroom with Store Room, Tow-bedroom and Two-bedroom with Store Room)", "code": "FLAT_TYPE_01"},    
    {"regex": r"\[\'(開放式|兩房|三房|Studio|One-bedroom|Three-bedroom)", "code": "FLAT_TYPE_02"},
    {"regex": r"(飯廳|主人房|睡房|書枱|窗簾|床單|書枱|組合櫃 )", "code": "FURN_01"},                            
    {"regex": r"(物品).*(數量)", "code": "FURN_02"},                               
]


PATTERN_EMPTY = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}


PATTERN_PARA_EXTRACT_PLAN_FROM_PAYMENT_NAMES = [
    {"regex": r"付款計劃\s*(?P<payment_term>[A-Z0-9]+)\s*:", "code" : "PARA_EXT_PLAN_01", "sales_managers": [SALES_MANAGER_STAR_PROPERTIES]},            
]

# PARA_BNL_01 - the person is (i) a parent
# PARA_BNL_02 - or shareholder; (iv) an associate 
# PARA_BNL_04 - ；或 (ii) 不其其或子 from 7985_THE HOLBORN
# PARA_BNL_05 - 而該人是\uf050－ (i) 該賣方的父母 from 7605_THE UPPER SOUTH_逸南
# PARA_BNL_06 - for 4025_EDEN MANOR_高爾夫．御苑-
# PARA_BNL_05 - for add 人士 to handle 6365,8565,9305,7745
# PARA_BNL_11 - for BAL RESIDENCE (8907)
# PARA_BNL_17 - for PANO HARBOUR_澐璟 for 8a. parsing
# PARA_BNL_18 - for THE ARLES_星凱‧堤岸 for 8(d)(1) not in next line e.g 2 月 8 日)     (1) 買方須於簽署
PATTERN_PARA_BULLET_NEXT_LINE = [                               
    {"regex": r"person\s*is[\s\–\-]*(?P<bullet_text>\(.*\))\s*a\s*parent", "code": "PARA_BNL_01", "code_type": "PARA_BNL_01", "order_type": None},        
    {"regex": r";\s*(?P<bullet_text>\({0,1}.*\))\s*an\sassociate", "code": "PARA_BNL_02", "code_type": "PARA_BNL_02", "order_type": None},    
    {"regex": r";\s*or\s*(?P<bullet_text>\(.*\)).*a\smanager ", "code": "PARA_BNL_03", "code_type": "PARA_BNL_03", "order_type": None},    
    {"regex": r"；或\s*(?P<bullet_text>\(.*\))\s*(?:不|其董事)", "code": "PARA_BNL_04", "code_type": "PARA_BNL_04", "order_type": None},    
    {"regex": r"(?:the person is|而該人是|人士)(?:.*)[－\-\s]*(?P<bullet_text>\([a-z]*\))\s*(?:該賣方|a\spartner|a director)", "code": "PARA_BNL_05", "code_type": "PARA_BNL_05", "order_type": None},        
    {"regex": r"vendor if(?:.*)\s*(?P<bullet_text>\(.*\))\s*where", "code": "PARA_BNL_06", "code_type": "PARA_BNL_06", "order_type": None}, 
    {"regex": r"if\s(?P<bullet_text>a\.)\s*where that vendor",  "code": "PARA_BNL_08", "code_type": "PARA_BNL_08", "order_type": None, "sales_managers": [SALES_MANAGER_WHEELOCK]},
    {"regex": r"Purchaser\.*\s(?P<bullet_text>\(.*\))\s*建築期",  "code": "PARA_BNL_09", "code_type": "PARA_BNL_09", "order_type": None, "sales_managers": [SALES_MANAGER_SINO]},
    {"regex": r"人士(?:.*)(?P<bullet_text>\(.*\))\s*該賣方", "code": "PARA_BNL_06", "code_type": "PARA_BNL_06", "order_type": None}, 
    {"regex": r"'\d{1,}.*\([a-z]\)[ ]*New'", "code": "PARA_BNL_10", "code_type": "PARA_BNL_10", "order_type": None, "dev_ids": [6065]},  
    {"regex": r"the\s*purchase\s*price\.\s*(?P<bullet_text>[ivx]{1,9}\))\s*一按", "code": "PARA_BNL_11", "code_type": "PARA_BNL_11", "order_type": None, "dev_ids": [8907]},          
    {"regex": r"respect thereof\.\s*(?P<bullet_text>[ivx]{1,9}\))\s*買方", "code": "PARA_BNL_12", "code_type": "PARA_BNL_11", "order_type": None, "dev_ids": [8907]},          
    {"regex": r"(?:a partner;|that vendor;)\s*(?:or)\s*(?P<bullet_text>\({0,1}.*\))\s*(?:a\s*private\s*company)", "code": "PARA_BNL_13", "code_type": "PARA_BNL_13", "order_type": None},          
    {"regex": r"(?:a director;)\s*or\s*(?P<bullet_text>\({0,1}.*\))\s*(?:a\smanager)", "code": "PARA_BNL_14", "code_type": "PARA_BNL_14", "order_type": None},          
    {"regex": r"(?:子女；)\s*(?:或)\s*(?P<bullet_text>\({0,1}.*\))\s*(?:上述)", "code": "PARA_BNL_15", "code_type": "PARA_BNL_15", "order_type": None},          
    {"regex": r"(?:私人公司；)\s*(?P<bullet_text>\({0,1}.*\))\s*(?:該賣方)", "code": "PARA_BNL_16", "code_type": "PARA_BNL_16", "order_type": None},          
    {"regex": r"tender sale concerned(?P<bullet_text>\s+)\s*", "code": "PARA_BNL_17", "code_type": "PARA_BNL_17", "order_type": None},               
]

PATTERN_PARA_NOTES = [ 
    {"regex":  r"^(備註[ ]{0,}:[ ]{0,}Note|Note)", "code": "PARA_NOTE_01"}
]


PATTERN_PARA_RESET_BULLET = [
    {"regex":  r"^The transactions in which the purchaser is", "code": "PARA_RESET_B_01"}
]

PATTERN_REPLACE_MULTI_SPACE_TO_SINGLE_SPACE = '[\t\v ]+'
PATTERN_CLEAN_TABLE_STR_TO_SINGLE_SPACE = '[\r\n\t\v\x07 ]+'

PATTERN_REPLACE_WRONG_PARA_TEXT_BULLET = [
    {"regex":  r"^\(4\)\(i\) \(4\)", "code": "PARA_RWP_01", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(4)(i)", "dev_ids": [8905]},            
    {"regex":  r"^\(a\) \(4\)\(i\).*", "code": "PARA_RWP_02", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(a)", "dev_ids": [8905]},                
]

# for "dev_ids": [2985]},
PATTERN_SAME_BULLET = [
    {"regex":  r"^9\d+\%\s*of\s*purchase\s*price", "code": "PARA_SB_01", "regex_same_bullet": r"^樓價\s*9\d+\%：於買方簽署", "sales_manager": [SALES_MANAGER_HENDERSON]},
]
     
PATTERN_HENDERSON_NOT_EXPAND_POST_CONDITION = [
    {"regex":  r"the Property to the Purchaser\$", "code": "PARA_HLD_NETE_01"}
]

PATTERN_INSERT_PREV_LEVEL_BULLET = [
    {"regex":  r"^[A-Za-z0-9“” ]{1,25}(Loan|Living Benefit|Arrangement)\s*(\(Only|Not){0,1}", "code": "PARA_IPLB_01", "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE]},
]

PATTERN_CASCADE_CHILD_WITH_TABLE = [
    {"regex": r"^This Benefit is (only|not) applicable to purchaser.*who purchase.* residential property below", "code": "PARA_CASCADE_CHILD_W_TABLE_01", "sales_managers" :[SALES_MANAGER_GREAT_EAGLE],  "flags": re.IGNORECASE},       
]

PATTERN_REDUNDANT_HEADER_IN_TABLE_01 = r'SPECIFIC RESIDENTIAL UNITS(?!.*(?:折扣金額|Discount Amount))'
PATTERN_REDUNDANT_HEADER_IN_TABLE_02 = r'(?:SPECIFIC RESIDENTIAL UNITS.*(?:折扣金額|Discount Amount)|Designated residential property.*(?:折扣金額|Amount of discount))'

PATTERN_ADD_SUP_TEXT_IN_TABLE = r'\'[0-9][A-Z]\', \'[0-9]\', \'[A-Z]\', \'[0-9\.]{1,}%\''

PATTERN_PAYMENT_PLAN_IN_HEADER_IN_TABLE_01 = r'Applicable payment plan'

