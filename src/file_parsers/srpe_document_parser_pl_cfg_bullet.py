from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *

"""

*** Pattern to recognize common, exception, and other Bullet ***

"""

"""
    
    ** classify romans bullet starting from beginning and inside pattern
        1) if code_type of two record are the same e.g. code type of code PARA_BC_04, PARA_BC_24 is PARA_BC_04
            This means that we treat these two format are the same.
            The purpose of this usage is for specific dev_id with minor difference with core code but not affecting other dev_id
             
        2) sql which can explore data as follow
        e.g. 
            select * from SRPE_DEV_DOC_REMARK_PARA_DESC_V
            where doc_type='price_list'
            and regex_code in ('PARA_BC_13','PARA_BC_04','PARA_BC_24','PARA_BC_05','PARA_BC_22','PARA_BC_34')
        
        3) additional parameters such as dev_ids, not_dev_ids, sales_managers, not_sales_manager can be defined 
            in dictionary object to filter out which dev_id or sales_managers are applicable or not applicable

        4) order_type define bullet order in order to capture consecutive sequence for bullet order which help to determine 
            whether previous bullet vs this bullet are of the same type. The value will be saved to srpe_dev_doc_remark_para.bullet_order
            
        5) Major bullet type are defined on PATTERN_PARA_BULLET_COMMONS but it will get some problem for particular pattern during development.
            The pattern PATTERN_PARA_BULLET_COMMONS_EXCEPT is to exclude the result from PATTERN_PARA_BULLET_COMMONS.
            e.g. 45 天付款辦法 - 照售價減 8%
                45 is of bullet in integer type but successive word belongs to 天 and it will not be valid bullet
"""

"""
*** handle whether the bullet in roman type PATTERN_PARA_BULLET_ROMANS and PATTERN_PARA_BULLET_ROMANS_CAN_MISS_BRACKET_CODES which romans can miss blacket
"""    
    
PATTERN_PARA_BULLET_ROMANS = [
    {   "regex":  r"^[ ]{0,2}[ivx]{1,9}\.",                 "sample": "iv.",
        "code": "PARA_BC_13", "code_type": "PARA_BC_13", "order_type": ORDER_TYPE_ROMAN },
    {   "regex":  r"^[ ]{0,2}\([ivx]{1,9}[ ]{0,1}\){0,1}",  "sample": "(iv)",
        "code": "PARA_BC_04", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN },
    {   "regex":  r"^[ ]{0,2}\([ivxl]{1,9}[ ]{0,1}\){0,1}", "sample": "(ivl)", "remark": "with l as this format appear in rt pdf document",
        "code": "PARA_BC_24", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6425] },    
    {   "regex":  r"^[ ]{0,2}[ivx]{1,9}\){0,1}",            "sample": "iv) ",
        "code": "PARA_BC_05", "code_type": "PARA_BC_05", "order_type": ORDER_TYPE_ROMAN },    
    {   "regex":  r"^\s*\(\s{0,2}[IVX]{1,9}\s{0,2}\)",      "sample": "(IV)",
        "code": "PARA_BC_22", "code_type": "PARA_BC_22", "order_type": ORDER_TYPE_ROMAN },
    {   "regex":  r"^\s*[IVX]+\.\s+",                       "sample": "IV.",
        "code": "PARA_BC_34", "code_type": "PARA_BC_34", "order_type": ORDER_TYPE_ROMAN },    
]

PATTERN_PARA_BULLET_ROMANS_CAN_MISS_BRACKET_CODES = ["PARA_BC_04", "PARA_BC_05", "PARA_BC_23"]

        
# PARA_BC_26 for Chill residence (8906) for (ea) around page 20   
# PARA_BC_18 for code_type such match with 1ST_BULLET settting by same dev_id  
 

PATTERN_PARA_BULLET_COMMONS = [
    {"regex":  r"^\([a-z]\)",     "code": "PARA_BC_30", "code_type": "PARA_BC_30", "order_type": ORDER_TYPE_ALPHA, "search_flag": 0, "sales_managers": [SALES_MANAGER_MINMETALS_LAND, SALES_MANAGER_KOWLOON_DEV]},       
    {"regex":  r"^\(a[a-z]{1,2}\)",     "code": "PARA_BC_31", "code_type": "PARA_BC_30", "order_type": ORDER_TYPE_ALPHA, "search_flag": 0, "sales_managers": [SALES_MANAGER_KOWLOON_DEV]},    
    {"regex":  r"^\([a-z][0-9]{0,1}\)",     "code": "PARA_BC_29", "code_type": "PARA_BC_29", "order_type": ORDER_TYPE_ALPHANUMERIC, "search_flag": 0, "dev_ids": [5185, 5965]},    
    {"regex":  r"^\d{1,2}[A-Z]{0,1}\.",     "code": "PARA_BC_28", "code_type": "PARA_BC_28", "order_type": ORDER_TYPE_NUMERIC_ALPHA, "dev_ids": [5185, 5965]},            
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_17", "code_type": "PARA_BC_17", "order_type": ORDER_TYPE_ALPHA, "sales_managers": [SALES_MANAGER_KOWLOON_DEV]}, 
    {"regex":  r"^\d{1,2}\)\s+",               "code": "PARA_BC_41", "code_type": "PARA_BC_41", "order_type": ORDER_TYPE_NUMERIC, "remark": "for Garden Crescent 8885/9870", "sales_managers": [SALES_MANAGER_EASYKNIT]}, 
    {"regex":  r"^\d{1,2}\)\s+",               "code": "PARA_BC_32", "code_type": "PARA_BC_03", "order_type": ORDER_TYPE_NUMERIC},        
    {"regex":  r"^\d{1,2}\.",               "code": "PARA_BC_18", "code_type": "PARA_BC_18", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365, 7865]},        
    {"regex":  r"^\d{1,2}\s+",              "code": "PARA_BC_19", "code_type": "PARA_BC_18", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365, 7865]},            
    {"regex":  r"^\d{1,2}$",                "code": "PARA_BC_20", "code_type": "PARA_BC_18", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365]},            
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_21", "code_type": "PARA_BC_21", "order_type": ORDER_TYPE_ALPHA_2, "dev_ids": [6065]},            
    {"regex":  r"^[ ]{0,2}\([ivxIVX]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_23", "code_type": "PARA_BC_23", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6365]},                
    {"regex":  r"^\([A-Z][0-9]{1,2}\)",     "code": "PARA_BC_01", "code_type": "PARA_BC_01", "order_type": ORDER_TYPE_ALPHANUMERIC},
    {"regex":  r"^\d{1,2}\.",               "code": "PARA_BC_02", "code_type": "PARA_BC_02", "order_type": ORDER_TYPE_NUMERIC},
    {"regex":  r"^\(\s*[一二三四五六七八九十]\s*\)",  "code": "PARA_BC_36", "code_type": "PARA_BC_03", "order_type": ORDER_TYPE_NUMERIC},    
    {"regex":  r"^\([']{0,1}[0-9]{1,3}\)",  "code": "PARA_BC_03", "code_type": "PARA_BC_03", "order_type": ORDER_TYPE_NUMERIC},
    {"regex":  r"^[0-9]{1,3}\)",            "code": "PARA_BC_25", "code_type": "PARA_BC_03", "order_type": ORDER_TYPE_NUMERIC},
    {"regex":  r"^\([ ]{0,3}[a-z]\)",       "code": "PARA_BC_06", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^\([z][a-z]{0,1}\)",       "code": "PARA_BC_09", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_26", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA, "dev_ids": [8906]},    
    {"regex":  r"^\([a-z][1-9]{0,1}\)",     "code": "PARA_BC_40", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA, "sales_managers" :[SALES_MANAGER_METALLURGICAL_CORPORATION ]},    
    {"regex":  r"^[a-z]\s+",                "code": "PARA_BC_35", "code_type": "PARA_BC_35", "order_type": ORDER_TYPE_ALPHA, "dev_ids": [4025]},    
    {"regex":  r"^[a-z]\.",                 "code": "PARA_BC_07", "code_type": "PARA_BC_07", "order_type": ORDER_TYPE_ALPHA},        
    {"regex":  r"^[a-z]\)",                 "code": "PARA_BC_08", "code_type": "PARA_BC_08", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^[A-Z]\.",                 "code": "PARA_BC_10", "code_type": "PARA_BC_10", "order_type": ORDER_TYPE_ALPHA},        
    {"regex":  r"^[A-Z]\)",                 "code": "PARA_BC_11", "code_type": "PARA_BC_11", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^\([A-Z]\)",               "code": "PARA_BC_12", "code_type": "PARA_BC_12", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^[ ]{0,2}[ivx]{1,9}\.",   "code": "PARA_BC_13", "code_type": "PARA_BC_13", "order_type": ORDER_TYPE_ROMAN},            
    {"regex":  r"^[ ]{0,2}\([ivx]{1,9}[ ]{0,1}\)", "code": "PARA_BC_04", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r"^[ ]{0,2}\([ivxl]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_24", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6425]},     
    {"regex":  r"^[ ]{0,2}[ivx]{1,9}\)",   "code": "PARA_BC_05", "code_type": "PARA_BC_05", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r"^[\u2022]",                "code": "PARA_BC_14", "code_type": "PARA_BC_14", "order_type": ORDER_TYPE_SYMBOL},    
    {"regex":  r"^\d{1,3}[ \t]",                 "code": "PARA_BC_15", "code_type": "PARA_BC_15", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_KERRY]},
    {"regex":  r"^\d{1,3}$",                 "code": "PARA_BC_16", "code_type": "PARA_BC_15", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_KERRY]},
    {"regex":  r"^附錄\s*[1-9A-Z]+",           "code": "PARA_BC_17", "code_type": "PARA_BC_17", "order_type": None},
    {"regex":  r"^\s*\(\s{0,2}[IVX]{1,9}\s{0,2}\)", "code": "PARA_BC_22", "code_type": "PARA_BC_22", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r"^優惠提供",           "code": "PARA_BC_33", "code_type": "PARA_BC_33", "order_type": None}, 
    {"regex":  r"^\s*[IVX]+\.\s+", "code": "PARA_BC_34", "code_type": "PARA_BC_34", "order_type": ORDER_TYPE_ROMAN},   
    {"regex":  r"^註\s*\d+\s+", "code": "PARA_BC_37", "code_type": "PARA_BC_37", "order_type": ORDER_TYPE_SYMBOL, "sales_managers": [SALES_MANAGER_KOWLOON_DEV]},
    {"regex":  r"^備註\s+", "code": "PARA_BC_38", "code_type": "PARA_BC_38", "order_type": ORDER_TYPE_SYMBOL, "sales_managers": [SALES_MANAGER_KOWLOON_DEV]},           
    {"regex":  r"^\(ZZ\d+\)\s+", "code": "PARA_BC_39", "code_type": "PARA_BPP_01", "order_type": ORDER_TYPE_ALPHANUMERIC, "sales_managers": [SALES_MANAGER_HENDERSON]},               
    {"regex":  r"^\(ZZ\)\s+", "code": "PARA_BC_40", "code_type": "PARA_BPP_01", "order_type": ORDER_TYPE_ALPHANUMERIC, "remark": "For (ZZ) 備註：Note: in THE PAVILIA FOREST 3", "sales_managers": [SALES_MANAGER_NEW_WORLD]},               
    {"regex":  r"^\d+\s+", "force_bullet_regex": "^\d+\s+.{1,50}優惠$", "code": "PARA_BC_41", "code_type": "PARA_BC_41", "order_type": ORDER_TYPE_ALPHANUMERIC, "sales_managers": [SALES_MANAGER_NEW_WORLD]},
]

PATTERN_DEV_ID_FIRST_BULLET_NOT_START_FROM_ONE_BUT_SIMILAR_WITH_PREVIOUS_NODE = [8686]

# remove as affect wheelock and others
    # {"regex":  r"^\d{1,2}",               "code": "PARA_BC_15", "code_type": "PARA_BC_15", "order_type": ORDER_TYPE_NUMERIC},

# PARA_BCE_01 - add (i.e. for 7787 for text parser
# PARA_BCE_02 - (P) - 2% discount incorrect identified, search_flag = 0 for case-sensitive search
# PARA_BCE_08 - r"^[ ]{0,2}min for "minus 3% per annum" for roman number in GRAND MAYFAIR II_柏瓏 II_PHASE 1B-75380230925001RT_remark.docx
# PARA_BCE_09 - implementation of the Vendor's redevelopment 
# PARA_BCE_04 - "of the" change to "of" for regex to handle 9426_BAKER CIRCLE．GREENWICH
# PARA_BCE_07 - two difference char of 欄|欄
# PARA_BCE_05 - exclude PARA_BCE_05 \uf06c for SOUTHLAND_晉環_1-51563240120001RT_remark.docx
# // TODO -- duplicate this
# PARA_BCE_11 - duplicate check dev_id 8907, 8005, 5965, 9265, 5185
# PARA_BCE_15 - for Grand Homm (6365) during parsing text file to paragraph
# PARA_BCE_16 - for 5185 the horizon
# PARA_BCE_05, PARA_BCE_16, PARA_BCE_17 add \({0,1}) as some word as (include , (if, (vendor e.g. Eden Manor (4025)
# PARA_BCE_17 - add [^\)] for 7306 with bullet xa
# PARA_BCE_06, PARA_BCE_15 chagne .{2,20} to [^\「]{2,20} because of 6766 _利奧坊‧曦岸-5L price list for 「恒地會」會員如直接經由「恒基物業代理有
# TO_DO_LIST to check why 第\(\d+\)\([ivx]+\)\(\d+\)段 added
# 6/28 remove cheung kong for 0.5-90% of the transation suppressing bullet 
# {"regex":  r"^\d+\.\s*[0-9.]+\% of the",  "code": "PARA_BCE_08", "code_type": "PARA_BCE_08", "order_type": None, "sales_managers": [SALES_MANAGER_CK]},           
# {"regex":  r"^\d+\.\s*成交",  "code": "PARA_BCE_09", "code_type": "PARA_BCE_09", "order_type": None, "sales_managers": [SALES_MANAGER_CK]}, 
PATTERN_PARA_BULLET_COMMONS_EXCEPT = [
    {"regex":  r"^\s*\({0,1}(p\.a|i\.e.)",          "code": "PARA_BCE_01", "code_type": "PARA_BCE_01", "order_type": None},        
    {"regex":  r"^\s*\([a-z]\)\s*(?:「售價」|「折扣價」|「樓價」|「工作日」|「辦公日」|「臨時合約」|「正式合約」|「買賣合約」|「賣方」指|“working day”|“PASP”|“ASP”|\"Vendor\" means)",   "code": "PARA_BCE_02", "code_type": "PARA_BCE_02", "order_type": None, "not_sales_managers": [SALES_MANAGER_CHINACHEM]},            
    {"regex":  r"^\s*\([a-z]\)\s*(?:買方於簽署臨時買賣合約|“Price” means the price|Upon signing of the preliminary agreement)",   "code": "PARA_BCE_15", "code_type": "PARA_BCE_15", "order_type": None, "sales_managers":[SALES_MANAGER_KERRY, SALES_MANAGER_HANG_LUNG]},            
    {"regex":  r"^\({0,1}i[a-gj-uwz][^\)]",  "code": "PARA_BCE_03", "code_type": "PARA_BCE_03", "order_type": None},   
    {"regex":  r"^\({0,1}v[a-gj-uwz][^\)]",  "code": "PARA_BCE_04", "code_type": "PARA_BCE_04", "order_type": None},   
    {"regex":  r"^\({0,1}x[a-gj-uwz][^\)]",  "code": "PARA_BCE_05", "code_type": "PARA_BCE_05", "order_type": None},       
    {"regex":  r"^\d+\.\s*(中原|美聯|利嘉閣|香港置業|仲量|世紀\s*21|((?!恒地會).){2,20}(地產|代理|聯行|有限公司))",  "code": "PARA_BCE_06", "code_type": "PARA_BCE_06", "order_type": None},           
    {"regex":  r"^[a-z]\s*(中原|美聯|利嘉閣|香港置業|仲量|世紀\s*21|((?!恒地會).){2,20}(地產|代理|聯行|有限公司))",  "code": "PARA_BCE_15", "code_type": "PARA_BCE_15", "order_type": None},           
    {"regex":  r"\([ivx]+\)\s*(如買方於簽署|有關折扣)",  "code": "PARA_BCE_07", "code_type": "PARA_BCE_07", "order_type": None, "dev_ids": [8885]},                          
    {"regex":  r"^\(\s*[ivx]+\s*\)\s*(the preliminary agreement is terminated|the preliminary deposit is forfeited|the owner does not have any further claim)",  "code": "PARA_BCE_10", "code_type": "PARA_BCE_10", "order_type": None},               
    {"regex":  r"^\(P\), thereafter",  "code": "PARA_BCE_11", "code_type": "PARA_BCE_11", "order_type": None},
    {"regex":  r"^\d+(?:.\d+)*\%",  "code": "PARA_BCE_12", "code_type": "PARA_BCE_12", "order_type": None},
    {"regex":  r"^\(\d+\)\([ivx]+\)\(\d+\)\s*and",  "code": "PARA_BCE_13", "code_type": "PARA_BCE_13", "order_type": None},
    {"regex":  r"第\(\d+\)\([ivx]+\)\(\d+\)段",  "code": "PARA_BCE_14", "code_type": "PARA_BCE_14", "order_type": None},
    {"regex":  r"^\d+\s*(?:天|day|樓)",  "code": "PARA_BCE_15", "code_type": "PARA_BCE_15", "order_type": None},        
    {"regex":  r"(\(1\) upon the termination|\(2\) be responsible)",  "code": "PARA_BCE_16", "code_type": "PARA_BCE_16", "order_type": None},            
    {"regex":  r"^\(P\)\s*quoted",  "code": "PARA_BCE_17", "code_type": "PARA_BCE_17", "order_type": None, "search_flag": 0},  
    {"regex":  r"^\d+\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",  "code": "PARA_BCE_18", "code_type": "PARA_BCE_18", "order_type": None},    
    {"regex":  r"\d+ 天.*\d+ Days .*Payment Plan.*\d+\%$",  "code": "PARA_BCE_19", "code_type": "PARA_BCE_19", "order_type": None},    
    {"regex":  r"^\([A-Z]\)\s*\"\d+-day Payment Plan\" in paragraph \(\d+\)\([ivx]\) and",  "code": "PARA_BCE_20", "code_type": "PARA_BCE_20", "order_type": None, "sales_managers": [SALES_MANAGER_BILLION_DEVELOPMENT]},        
    {"regex":  r"^\([a-z]\)\s*(如買方在簽署臨時買賣合約前已向新世界|在其他情況下，買方須提供一張港幣|If the Purchaser has provided a “registration deposit”|For other cases, the Purchaser shall provide a cashier's order)",  "code": "PARA_BCE_21", "code_type": "PARA_BCE_21", "order_type": None, "sales_managers": [SALES_MANAGER_NEW_WORLD]},            
    {"regex":  r"^\([a-z]\)\s*(?:The Purchaser \(or any individual comprising the Purchaser\)|買方\(或組成買方的任何個人\))",  "code": "PARA_BCE_22", "code_type": "PARA_BCE_22", "order_type": None, "sales_managers": [SALES_MANAGER_CK]},            
    {"regex":  r"^\s*\([a-z]\)\s*(?:「售價」|「工作日」|「成交金額|「臨時合約」|「正式合約」|「買賣合約」|買方須為於同一份臨時買賣合約|「賣方」指|“working day”|“PASP”|“ASP”|\"Vendor\" means|\"Price\" means |\"Transaction Price\"|The Purchaser must choose the same term of payment)",   "code": "PARA_BCE_23", "code_type": "PARA_BCE_23", "order_type": None, "sales_managers": [SALES_MANAGER_ASCEND_SPEED_LIMITED]},            
    {"regex":  r"^\d{2,} 即供付款.*$",  "code": "PARA_BCE_24", "code_type": "PARA_BCE_24", "remark": "For SKYEHI-5 (7905/10712)", "order_type": None},        
    {"regex":  r"^\s*\([IVX]+\)\s*(?:「售價」|「折扣價」|「樓價」|「工作日」|「辦公日」|「臨時合約」|「正式合約」|「買賣合約」|「賣方」指|“working day”|“PASP”|“ASP”|\"Vendor\" means)", "code": "PARA_BCE_25", "code_type": "PARA_BCE_25", "order_type": None, "dev_ids": [2585]},                
    {"regex":  r"^(a\.m\.|p\.m\.)",   "code": "PARA_BCE_26", "code_type": "PARA_BCE_26", "order_type": None},                    
]    
    
    
"""
*** handle whether the bullet is true for word with "a" ***
"""    
# PARA_BAFP_03 for 6766_AQUILA.SQUARE MILE_利奧坊‧曦岸   
# PARA_BAFP_04(tenderer) for 9165 THE KNIGHTSBRIDGE_天瀧
    # {"regex":  r"(sum of|preliminary deposit|further deposit|balance)", "code": "PARA_BAFP_01", "code_type": "PARA_BAFP_01"},
# PARA_BAFP_05 set begin of chinese char to make it more confident e.g. a 買方須根據買 in 4025 5S price list

PATTERN_PARA_BULLET_A_FALSE_PARAS = [ 
    {"regex":  r"(sum of|preliminary deposit|further deposit|balance)", "code": "PARA_BAFP_01", "code_type": "PARA_BAFP_01"},
    {"regex":  r"\d[\.]{0,1}\d{0,2}% discount", "code": "PARA_BAFP_02", "code_type": "PARA_BAFP_02"}, 
    {"regex":  r"Licence Agreement", "code": "PARA_BAFP_03", "code_type": "PARA_BAFP_03"},     
    {"regex":  r"tenderer", "code": "PARA_BAFP_04", "code_type": "PARA_BAFP_04"}         
]

"""
    *** check bullet pattern and then split these sentences before calling self.resolve_para_structure in srpe_document_parser_pl.py
        pattern use: PATTERN_PARA_CHECK_BULLET_INSIDE_RESOLVE_PARA, PATTERN_PARA_BULLET_ROMANS_INSIDE_CODES
            PATTERN_PARA_BULLET_ROMANS_INSIDE, PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS_INSIDE
    
"""  
PATTERN_PARA_CHECK_BULLET_INSIDE_RESOLVE_PARA = [ 
    {"regex":  r"to a vendor if ([a-z]\.)", "code": "PARA_BATP_01", "code_type": "PARA_BATP_01", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"to a vendor if ([a-z]\.)", "code": "PARA_BATP_02", "code_type": "PARA_BATP_02", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r";[ ]{0,2}([iv]{1,3}\))", "code": "PARA_BATP_03", "code_type": "PARA_BATP_03", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r";[ ]{0,2}or[ ]{0,2}([iv]{1,3}\))", "code": "PARA_BATP_04", "code_type": "PARA_BATP_04", "order_type": ORDER_TYPE_ROMAN}
]                                    

PATTERN_PARA_BULLET_ROMANS_INSIDE_CODES = ["PARA_BC_04", "PARA_BC_05", "PARA_BC_13", "PARA_BC_23"]

PATTERN_PARA_BULLET_ROMANS_INSIDE = [
    {   "regex":  r"[ ]{0,2}[ivx]{1,9}\.",                  "sample": "iv.",
        "code": "PARA_BC_13", "code_type": "PARA_BC_13", "order_type": ORDER_TYPE_ROMAN},            
    {   "regex":  r"[ ]{0,2}\([ivx]{1,9}[ ]{0,1}\){0,1}",   "sample": "(iv)",
        "code": "PARA_BC_04", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN, "not_dev_ids": [8885]},
    {   "regex":  r"[ ]{0,2}[ivx]{1,9}\){0,1}",             "sample": "iv)",
        "code": "PARA_BC_05", "code_type": "PARA_BC_05", "order_type": ORDER_TYPE_ROMAN},    
]

# exclude s as some wording in plural form e.g. voucher(s)
# not add [ ]{0,3} PARA_BC_06 and need further testing
PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS_INSIDE = [
    {"regex":  r"[ ]{1,}\([a-rt-z]\)",               "code": "PARA_BC_06", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"[ ]{1,}[a-z]\.",                 "code": "PARA_BC_07", "code_type": "PARA_BC_07", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"[ ]{1,}[a-z][ ]{0,1}\)",                 "code": "PARA_BC_08", "code_type": "PARA_BC_08", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"[ ]{1,}\([z][a-rt-z]{0,1}\)",       "code": "PARA_BC_09", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"^[A-Z]\.",                 "code": "PARA_BC_10", "code_type": "PARA_BC_10", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"^[A-Z]\)",                 "code": "PARA_BC_11", "code_type": "PARA_BC_11", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"^\([A-Z]\)",               "code": "PARA_BC_12", "code_type": "PARA_BC_12", "order_type": ORDER_TYPE_ALPHA}
]

"""
*** classify which bullet regex contain roman bullet in srpe_document_parser_pl.py
    e.g. (i) can be in series (a)...(z) but also in series (i), (ii), (iii)...
"""

PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS = [
    {"regex":  r"^\([a-z]\)",     "code": "PARA_BC_30", "code_type": "PARA_BC_30", "order_type": ORDER_TYPE_ALPHA, "search_flag": 0, "dev_ids": [8085]},       
    {"regex":  r"^\(a[a-z]{1,2}\)",     "code": "PARA_BC_31", "code_type": "PARA_BC_30", "order_type": ORDER_TYPE_ALPHA, "search_flag": 0, "dev_ids": [8085]},       
    {"regex":  r"^\([a-z][0-9]{0,1}\)",     "code": "PARA_BC_29", "code_type": "PARA_BC_29", "order_type": ORDER_TYPE_ALPHANUMERIC, "search_flag": 0, "dev_ids": [5185, 5965]},     
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_21", "code_type": "PARA_BC_21", "order_type": ORDER_TYPE_ALPHA_2, "dev_ids": [6065]},                    
    {"regex":  r"^\([ ]{0,3}[a-z]\)",               "code": "PARA_BC_06", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^[a-z]\.",                 "code": "PARA_BC_07", "code_type": "PARA_BC_07", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"^[a-z][ ]{0,1}\)",                 "code": "PARA_BC_08", "code_type": "PARA_BC_08", "order_type": ORDER_TYPE_ALPHA},         
    {"regex":  r"^\([z][a-z]{0,2}\)",       "code": "PARA_BC_09", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},        
]


"""
*** classify which bullet in symbol type e.g. -, .
"""
 
PATTERN_PARA_BULLET_SYMBOLS = [  
    {"regex":  r"^[\u2022]",                "code": "PARA_BC_14", "code_type": "PARA_BC_14", "order_type": ORDER_TYPE_SYMBOL},      
]
