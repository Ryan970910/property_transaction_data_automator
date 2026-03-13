import os
import tempfile
import shutil
import time
import logging
import traceback
import pdfplumber
import re
import sys
import win32com.client
import json
import pycld2 as cld2
import subprocess

from typing import Dict
from utils import extract_pages_from_pdf, check_empty_str, convert_full_date_format_to_datetime, correct_cid_char_pattern
from anytree import AnyNode, RenderTree, Walker, PreOrderIter
from anytree.exporter import DictExporter, JsonExporter
from anytree.importer import JsonImporter
from datetime import datetime, timedelta
from collections import defaultdict
from providers import RtDbConnector, SrpeDevDoc
from providers import DOC_TYPE_TRANSACTIONS, DOC_TYPE_PRICE_LIST, FILE_CONV_STATUS_ERROR, FILE_CONV_STATUS_COMPLETE
from providers import REMARK_PARSER_TEXT, REMARK_PARSER_WORD, PATTERN_CLEAR_CID_CHAR
from providers.constant_sales_managers import *
from .base_doc_parser import BaseDocParser
from .srpe_text_parser import SrpeTextParser
from .pseudo_word import PseudoWordDoc

import json

DIR_REMARK = 'remark'
TAB_TO_SPACE_COUNT = 36
INDENT_THREHOLD_01 = 0.5

ACTION_FIELD_PARA_TEXT = 'text'
ACTION_FIELD_BULLET_TEXT = 'bullet'
ACTION_RESET_BULLET = 'reset_bullet'

# PATTERN_PARA_PAYMENT_PLAN_REGEX_01 = r'(付款計劃|Payment Method)'
# PATTERN_PARA_PAYMENT_PLAN_CODE_01 = 'PARA_PM_01'
# PATTERN_PARA_PAYMENT_PLAN = [
#     {"regex":  PATTERN_PARA_PAYMENT_PLAN_REGEX_01, "code": PATTERN_PARA_PAYMENT_PLAN_CODE_01},    
# ]
# PATTERN_PARA_BULLET_1ST_LEVEL_REGEX_01 = r'^\([0-9]{1,3}\)'
# PATTERN_PARA_BULLET_1ST_LEVEL_CODE_01 = 'PARA_BLF_01'
# PATTERN_PARA_BULLET_1ST_LEVEL = [
#     {"regex":  PATTERN_PARA_BULLET_1ST_LEVEL_REGEX_01, "code": PATTERN_PARA_BULLET_1ST_LEVEL_CODE_01},    
# ]
# PATTERN_PARA_BULLET_COMMON_REGEX_01 = r'^\([A-Z][0-9]{1,2}\)'
# PATTERN_PARA_BULLET_COMMON_CODE_01 = 'PARA_BC_01'
# PATTERN_PARA_BULLET_COMMON_REGEX_02 = r'^\d{1,2}\.'
# PATTERN_PARA_BULLET_COMMON_CODE_02 = 'PARA_BC_02'
# PATTERN_PARA_BULLET_COMMON_REGEX_03 = r'^\([0-9]{1,3}\)'
# PATTERN_PARA_BULLET_COMMON_CODE_03 = 'PARA_BC_03'
# PATTERN_PARA_BULLET_COMMONS = [
#     {"regex":  PATTERN_PARA_BULLET_COMMON_REGEX_01, "code": PATTERN_PARA_BULLET_COMMON_CODE_01},
#     {"regex":  PATTERN_PARA_BULLET_COMMON_REGEX_02, "code": PATTERN_PARA_BULLET_COMMON_CODE_02},
#     {"regex":  PATTERN_PARA_BULLET_COMMON_REGEX_03, "code": PATTERN_PARA_BULLET_COMMON_CODE_03}
# ]
# PATTERN_PARA_BULLET_A_FALSE_PARA_REGEX_01 = r'(sum of|preliminary deposit|further deposit)'
# PATTERN_PARA_BULLET_A_FALSE_PARA_CODE_01 = 'PARA_BAFP_01'
# PATTERN_PARA_BULLET_A_FALSE_PARAS = [ 
#     {"regex":  PATTERN_PARA_BULLET_A_FALSE_PARA_REGEX_01, "code": PATTERN_PARA_BULLET_A_FALSE_PARA_CODE_01}
# ]
# PATTERN_PARA_NOTES_REGEX_01 = r'^(備註 :  Note|Note)'
# PATTERN_PARA_NOTES_CODE_01 = r'PARA_NOTE_01'

PARA_PART3_REMARK = '第三部份：備註 Part 3: Remarks'

ORDER_TYPE_ALPHA = "alpha"
ORDER_TYPE_ALPHA_2 = "alpha_2"
ORDER_TYPE_Z_ALPHA = "z_alpha"
ORDER_TYPE_NUMERIC = "numeric"
ORDER_TYPE_NUMERIC_ALPHA = "numeric_alpha"
ORDER_TYPE_ROMAN = "roman"
ORDER_TYPE_ALPHANUMERIC = "alphanumeric"
ORDER_TYPE_SYMBOL = "symbol"

TRIM_CHARS = " \t\r\x07"
TRIM_BULLET = r"[ \t\r\x07\']"

DEV_ID_NOT_RESOLVED_BULLET_INSIDE = [8907]
DEV_ID_SEARCH_UPPER_BULLET_IF_NOT_SEQ = [9025]
DEV_ID_NO_ROMAN_AFTER_1ST_BULLET =  {"7306": 6}

PATTERN_EMPTY = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}

# add 先租後買計劃 for Villa Lucca
PATTERN_PARA_PAYMENT_PLAN = [
    {"regex":  r"(付款計劃|Payment Method|Payment Plan|建築期付款|付\s劃|先租後買計劃)", "code": 'PARA_PM_01'},    
]

# PARA_BLF_07 add new devid is added. Pls add into PATTERN_PARA_BULLET_COMMONS too
PATTERN_PARA_BULLET_1ST_LEVEL = [
    {"regex":  r"^\(\d+\)", "code": "PARA_BLF_09", "code_type": "PARA_BLF_09", "order_type": ORDER_TYPE_NUMERIC, "sales_manager": [ SALES_MANAGER_GRAND_MING, SALES_MANAGER_WING_TAI ]},
    {"regex":  r"^\d{1,2}[A-Z]{0,1}\.",               "code": "PARA_BLF_08", "code_type": "PARA_BLF_08", "order_type": ORDER_TYPE_NUMERIC_ALPHA, "dev_ids": [5185, 5965]},        
    {"regex":  r"^\d{1,2}\.",               "code": "PARA_BLF_05", "code_type": "PARA_BLF_05", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365]},        
    {"regex":  r"^\d{1,2}\s+",              "code": "PARA_BLF_06", "code_type": "PARA_BLF_05", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365, 7865]},            
    {"regex":  r"^\d{1,2}$",                "code": "PARA_BLF_07", "code_type": "PARA_BLF_05", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365]},            
    {"regex":  r"^\(\d{1,3}\)", "code": "PARA_BLF_01", "code_type": "PARA_BLF_01", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [9265]},   
    {"regex":  r"^\d{1,3}\)", "code": "PARA_BLF_05", "code_type": "PARA_BLF_01", "order_type": ORDER_TYPE_NUMERIC},       
    {"regex":  r"^\d{1,3}\.", "code": "PARA_BLF_02", "code_type": "PARA_BLF_02", "order_type": ORDER_TYPE_NUMERIC},            
    {"regex":  r"^\d{1,3}[ \t]", "code": "PARA_BLF_03", "code_type": "PARA_BLF_03", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_KERRY]},        
    {"regex":  r"^\d{1,3}$", "code": "PARA_BLF_04", "code_type": "PARA_BLF_03", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_KERRY]},            
    {"regex":  r"^附錄\s*\d+", "code": "PARA_BLF_06_APPX", "code_type": "PARA_BLF_06_APPX", "order_type": ORDER_TYPE_SYMBOL, "dev_ids": [8686, 9265]},                    
]

    # {"regex":  r"^附錄\s*\d+\s*\([a-z]\)", "code": "PARA_BLF_05_APPX", "code_type": "PARA_BLF_05_APPX", "order_type": ORDER_TYPE_SYMBOL, "dev_ids": [7306]},                

    # {"regex":  r"^\([0-9]{1,3}\)", "code": 'PARA_BLF_01'},    
    # {"regex":  r"^[0-9]{1,3}$", "code": 'PARA_BLF_02'},        
    # {"regex":  r"^[0-9]{1,3}\.$", "code": 'PARA_BLF_03'},         
    
PATTERN_PARA_BULLET_1ST_LEVEL_EXCEPT = [
    {"regex":  r"^上述有聯繫法團",  "code": "PARA_BLFE_01", "code_type": "PARA_BLFE_01", "order_type": None},        
    {"regex":  r"(優惠。{0,1}|回贈。{0,1}|繳付。{0,1})$", "code": "PARA_BLFE_02", "dev_ids": [9265]},                
    {"regex":  r"^\d+\.\s*(買方須於簽署|樓價\s*\d+)", "code": "PARA_BLFE_03", "dev_ids": [7306]},                    
    {"regex":  r"^\d+\.\s*.{1,10}有限公司", "code": "PARA_BLFE_04", "sales_managers": [SALES_MANAGER_WHEELOCK]},                    
    {"regex":  r"^\d+\.\s*(受香港|受脊醫|受輔助|香港醫院)", "code": "PARA_BLFE_05", "dev_ids": [8666]},                        
    {"regex":  r"^\(\d+\)\s*(買方須於|成交金額|買方簽署)", "code": "PARA_BLFE_06", "sales_managers": [SALES_MANAGER_GRAND_MING]},                    
]       

PATTERN_PARA_FALSE_BULLETS = [
    {"regex": r"^(?P<pay_plan>\([A-Z][.0-9]{0,2}\))", "code" : "PARA_BPP_01", "code_type" : "PARA_BPP_01"}        
]

PATTERN_PARA_BULLET_PAYMENT_PLANS = [
    {"regex": r"^(\([A-Z]{1,2}[.0-9]{0,3}\))", "code" : "PARA_BPP_01", "code_type": "PARA_BPP_01", "order_type": ORDER_TYPE_ROMAN, "not_dev_ids": [6365, 5185, 5965]},
    {"regex": r"^(\([A-Z0-9]{1,3}\-[A-Z0-9]{1,3}\))", "code" : "PARA_BPP_02", "code_type": "PARA_BPP_01", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [8907]}
]

# {"regex": r"^(?P<pay_plan>\([A-Z]{1,2}[.0-9]{0,3}\))", "code" : "PARA_BPP_01", "code_type" : "PARA_BPP_01"}    
# 24/2/9 TEST 6365 for V missing 7(c)(V)   
PATTERN_PARA_BULLET_ROMANS = [
    {"regex":  r"^[ ]{0,2}\([ivxIVX]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_23", "code_type": "PARA_BC_23", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6365]},                
    {"regex":  r"^[ ]{0,2}[ivx]{1,9}\.",   "code": "PARA_BC_13", "code_type": "PARA_BC_13", "order_type": ORDER_TYPE_ROMAN},                
    {"regex":  r"^[ ]{0,2}\([ivxl]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_28", "code_type": "PARA_BC_04", "force_bullet_regex": "^\([ivxl]*\)\s*(?:\(A1\)\s*120\s*天現金優惠付款計劃 120-day Cash Payment Plan)", "order_type": ORDER_TYPE_ROMAN, "sales_managers": [SALES_MANAGER_GREAT_EAGLE]},
    {"regex":  r"^[ ]{0,2}\([ivx]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_04", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r"^[ ]{0,2}\([ivxl]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_24", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6425]},    
    {"regex":  r"^[ ]{0,2}\([ivxl]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_28", "code_type": "PARA_BC_04", "force_bullet_regex": "^\([ivxl]*\)\s*(?:支付條款|付款計劃)", "order_type": ORDER_TYPE_ROMAN, "sales_managers": [SALES_MANAGER_GREAT_EAGLE]},
    {"regex":  r"^[ ]{0,2}[ivx]{1,9}\){0,1}",   "code": "PARA_BC_05", "code_type": "PARA_BC_05", "order_type": ORDER_TYPE_ROMAN},    
    {"regex":  r"^\s*\(\s{0,2}[IVX]{1,9}\s{0,2}\)", "code": "PARA_BC_22", "code_type": "PARA_BC_22", "order_type": ORDER_TYPE_ROMAN},
]

PATTERN_PARA_BULLET_ROMANS_INSIDE = [
    {"regex":  r"[ ]{0,2}\([ivxIVX]{1,9}[ ]{0,1}\){0,1}",   "code": "PARA_BC_23", "code_type": "PARA_BC_23", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6365]},                
    {"regex":  r"[ ]{0,2}[ivx]{1,9}\.",   "code": "PARA_BC_13", "code_type": "PARA_BC_13", "order_type": ORDER_TYPE_ROMAN},            
    {"regex":  r"[ ]{0,2}\([ivx]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_04", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r"[ ]{0,2}[ivx]{1,9}\){0,1}",   "code": "PARA_BC_05", "code_type": "PARA_BC_05", "order_type": ORDER_TYPE_ROMAN},    
]

PATTERN_PARA_BULLET_ROMANS_INSIDE_CODES = ["PARA_BC_04", "PARA_BC_05", "PARA_BC_13", "PARA_BC_23"]
PATTERN_PARA_BULLET_ROMANS_CAN_MISS_BRACKET_CODES = ["PARA_BC_04", "PARA_BC_05", "PARA_BC_23"]

  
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

    # {"regex":  r"^\([a-z]{1,3}\)",     "code": "PARA_BC_30", "code_type": "PARA_BC_30", "order_type": ORDER_TYPE_ALPHA, "search_flag": 0, "dev_ids": [8085]},       

# exclude s as some wording in plural form e.g. voucher(s)
# not add [ ]{0,3} PARA_BC_06 and need further testing
PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS_INSIDE = [
    {"regex":  r"[ ]{1,}\([a-rt-z]\)",               "code": "PARA_BC_06", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"[ ]{1,}[a-z]\.",                 "code": "PARA_BC_07", "code_type": "PARA_BC_07", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"[ ]{1,}[a-z][ ]{0,1}\)",                 "code": "PARA_BC_08", "code_type": "PARA_BC_08", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"[ ]{1,}\([z][a-rt-z]{0,2}\)",       "code": "PARA_BC_09", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"^[A-Z]\.",                 "code": "PARA_BC_10", "code_type": "PARA_BC_10", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"^[A-Z]\)",                 "code": "PARA_BC_11", "code_type": "PARA_BC_11", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"^\([A-Z]\)",               "code": "PARA_BC_12", "code_type": "PARA_BC_12", "order_type": ORDER_TYPE_ALPHA}
]
  
PATTERN_PARA_BULLET_SYMBOLS = [  
    {"regex":  r"^[\u2022]",                "code": "PARA_BC_14", "code_type": "PARA_BC_14", "order_type": ORDER_TYPE_SYMBOL},      
]
        
# PARA_BC_26 for Chill residence (8906) for (ea) around page 20   
# PARA_BC_18 for code_type such match with 1ST_BULLET settting by same dev_id  
PATTERN_PARA_BULLET_COMMONS = [
    {"regex":  r"^\([a-z]\)",     "code": "PARA_BC_30", "code_type": "PARA_BC_30", "order_type": ORDER_TYPE_ALPHA, "search_flag": 0, "dev_ids": [8085]},       
    {"regex":  r"^\(a[a-z]{1,2}\)",     "code": "PARA_BC_31", "code_type": "PARA_BC_30", "order_type": ORDER_TYPE_ALPHA, "search_flag": 0, "dev_ids": [8085]},    
    {"regex":  r"^\([a-z][0-9]{0,1}\)",     "code": "PARA_BC_29", "code_type": "PARA_BC_29", "order_type": ORDER_TYPE_ALPHANUMERIC, "search_flag": 0, "dev_ids": [5185, 5965]},    
    {"regex":  r"^\d{1,2}[A-Z]{0,1}\.",     "code": "PARA_BC_32", "code_type": "PARA_BC_32", "order_type": ORDER_TYPE_NUMERIC_ALPHA, "dev_ids": [5185, 5965]},            
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_17", "code_type": "PARA_BC_17", "order_type": ORDER_TYPE_ALPHA, "dev_ids": [7306]},        
    {"regex":  r"^\d{1,2}\.",               "code": "PARA_BC_18", "code_type": "PARA_BC_18", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365, 7865]},        
    {"regex":  r"^\d{1,2}\s+",              "code": "PARA_BC_19", "code_type": "PARA_BC_18", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365, 7865]},            
    {"regex":  r"^\d{1,2}$",                "code": "PARA_BC_20", "code_type": "PARA_BC_18", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [6365]},            
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_21", "code_type": "PARA_BC_21", "order_type": ORDER_TYPE_ALPHA_2, "dev_ids": [6065]},            
    {"regex":  r"^[ ]{0,2}\([ivxIVX]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_23", "code_type": "PARA_BC_23", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6365]},                
    {"regex":  r"^\s*(「入伙置業賞」優惠|「減辣上車」優惠|「迎中秋 置業賞」優惠)", "code": "PARA_BC_27", "code_type": "PARA_BC_27", "order_type": None, "dev_ids": [7886]},                    
    {"regex":  r"^\([A-Z][0-9]{1,2}\)",     "code": "PARA_BC_01", "code_type": "PARA_BC_01", "order_type": ORDER_TYPE_ALPHANUMERIC, "not_dev_ids": [5185, 5965]},
    {"regex":  r"^\d{1,2}\.",               "code": "PARA_BC_02", "code_type": "PARA_BC_02", "order_type": ORDER_TYPE_NUMERIC},
    {"regex":  r"^\([']{0,1}[0-9]{1,3}\)",  "code": "PARA_BC_03", "code_type": "PARA_BC_03", "order_type": ORDER_TYPE_NUMERIC},
    {"regex":  r"^[0-9]{1,3}\)",            "code": "PARA_BC_25", "code_type": "PARA_BC_03", "order_type": ORDER_TYPE_NUMERIC, "dev_ids": [9265]},
    {"regex":  r"^\([ ]{0,3}[a-z]\)",       "code": "PARA_BC_06", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA, "force_bullet_regex": "\(i\)\s*優先認購一個車位", "dev_ids": [6345]},
    {"regex":  r"^\([ ]{0,3}[a-z]\)",       "code": "PARA_BC_06", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^\([z][a-z]{0,2}\)",       "code": "PARA_BC_09", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_26_01", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA, "dev_ids": [8906, 7306]},    
    {"regex":  r"^\([a-z][a-z]{0,1}\)",     "code": "PARA_BC_26_02", "code_type": "PARA_BC_06", "order_type": ORDER_TYPE_ALPHA, "sales_managers": [SALES_MANAGER_GREAT_EAGLE]},
    {"regex":  r"^[a-z]\.",                 "code": "PARA_BC_07", "code_type": "PARA_BC_07", "order_type": ORDER_TYPE_ALPHA},        
    {"regex":  r"^[a-z]\)",                 "code": "PARA_BC_08", "code_type": "PARA_BC_08", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^[A-Z]\.",                 "code": "PARA_BC_10", "code_type": "PARA_BC_10", "order_type": ORDER_TYPE_ALPHA},        
    {"regex":  r"^[A-Z]\)",                 "code": "PARA_BC_11", "code_type": "PARA_BC_11", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^\([A-Z]\)",               "code": "PARA_BC_12", "code_type": "PARA_BC_12", "order_type": ORDER_TYPE_ALPHA},    
    {"regex":  r"^[ ]{0,2}[ivx]{1,9}\.",   "code": "PARA_BC_13", "code_type": "PARA_BC_13", "order_type": ORDER_TYPE_ROMAN},            
    {"regex":  r"^[ ]{0,2}\([ivx]{1,9}[ ]{0,1}\)", "code": "PARA_BC_04", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r"^[ ]{0,2}\([ivxl]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_24", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN, "dev_ids": [6425]},     
    {"regex":  r"^[ ]{0,2}\([ivxl]{1,9}[ ]{0,1}\){0,1}", "code": "PARA_BC_28", "code_type": "PARA_BC_04", "order_type": ORDER_TYPE_ROMAN, "sales_managers": [SALES_MANAGER_GREAT_EAGLE]},
    {"regex":  r"^[ ]{0,2}[ivx]{1,9}\)",   "code": "PARA_BC_05", "code_type": "PARA_BC_05", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r"^[\u2022]",                "code": "PARA_BC_14", "code_type": "PARA_BC_14", "order_type": ORDER_TYPE_SYMBOL},    
    {"regex":  r"^\d{1,3}[ \t]",                 "code": "PARA_BC_15", "code_type": "PARA_BC_15", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_KERRY]},
    {"regex":  r"^\d{1,3}$",                 "code": "PARA_BC_16", "code_type": "PARA_BC_15", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_KERRY]},
    {"regex":  r"^附錄\s{0,1}[1-9A-Z]",           "code": "PARA_BC_17", "code_type": "PARA_BC_17", "order_type": None, "dev_ids": [8686, 9265]},
    {"regex":  r"^\s*\(\s{0,2}[IVX]{1,9}\s{0,2}\)", "code": "PARA_BC_22", "code_type": "PARA_BC_22", "order_type": ORDER_TYPE_ROMAN},
]
    # {"regex":  r"^附錄\s*\d+\s*\([a-z]\)",           "code": "PARA_BC_28", "code_type": "PARA_BC_28", "order_type": None, "dev_ids": [7306]},        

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
# PARA_PCE 28-29 - unknow contain and make lead char first
# PARA_BCE_30 - For CHILL RESIDENCE_朗譽(8906)
PATTERN_PARA_BULLET_COMMONS_EXCEPT = [
    {"regex":  r"^\s*\({0,1}(p\.a|i\.e.)",          "code": "PARA_BCE_01", "code_type": "PARA_BCE_01", "order_type": None},        
    {"regex":  r"^\(P\)(?:.{0,30}\d\%|\s+quoted)",  "code": "PARA_BCE_02", "code_type": "PARA_BCE_02", "order_type": None, "search_flag": 0},  
    {"regex":  r"^\d\.{0,1}\d{0,2}[ ]{0,}\% (?:Discount|of)",  "code": "PARA_BCE_03", "code_type": "PARA_BCE_03", "order_type": None},
    {"regex":  r"^[\*\#\uf06c\-]",  "code": "PARA_BCE_04", "code_type": "PARA_BCE_04", "order_type": None},
    {"regex":  r"^\({0,1}i[a-gj-uwz][^\)]",  "code": "PARA_BCE_05", "code_type": "PARA_BCE_05", "order_type": None},   
    {"regex":  r"^\({0,1}v[a-gj-uwz][^\)]",  "code": "PARA_BCE_16", "code_type": "PARA_BCE_16", "order_type": None},   
    {"regex":  r"^\({0,1}x[a-gj-uwz][^\)]",  "code": "PARA_BCE_17", "code_type": "PARA_BCE_17", "order_type": None, "not_sales_managers": [SALES_MANAGER_GREAT_EAGLE]},
    {"regex":  r"^\([GH]\)[ ]{0,2}(欄|欄|㪬|\s*的\s*付條|\.\s*\"Transaction Price\")",  "code": "PARA_BCE_06", "code_type": "PARA_BCE_06", "order_type": None},   
    {"regex":  r"^[ ]{0,2}min",  "code": "PARA_BCE_07", "code_type": "PARA_BCE_07", "order_type": None},       
    {"regex":  r"^[ ]{0,2}impl",  "code": "PARA_BCE_08", "code_type": "PARA_BCE_08", "order_type": None},    
    {"regex":  r"^\(H\)潫",  "code": "PARA_BCE_09", "code_type": "PARA_BCE_09", "order_type": None},
    {"regex":  r"^\d+ (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec).{0,20} \d{2,4}",  "code": "PARA_BCE_10", "code_type": "PARA_BCE_10", "order_type": None},
    {"regex":  r"^\d+.{0,5}(?:天|day)",  "code": "PARA_BCE_11", "code_type": "PARA_BCE_11", "order_type": None},    
    {"regex":  r"^\([a-z]\)\s*(?:below|段)",  "code": "PARA_BCE_12", "code_type": "PARA_BCE_12", "order_type": None},        
    {"regex":  r"^\(if",  "code": "PARA_BCE_13", "code_type": "PARA_BCE_13", "order_type": None},  
    {"regex":  r"^\d{2,3}\s+Occupy.{0,20}(?:Payment Plan)",  "code": "PARA_BCE_14", "code_type": "PARA_BCE_14", "order_type": None},                  
    {"regex":  r"^\d+(?:\.{0,1}\d*){0,1}\%",  "code": "PARA_BCE_15", "code_type": "PARA_BCE_15", "order_type": None},  
    {"regex":  r"\([a-z]\)\s*\d+\%",  "code": "PARA_BCE_21", "code_type": "PARA_BCE_21", "order_type": None, "dev_ids": [5185, 5965]}, 
    {"regex":  r"^[A-Z]\.\s*[A-Za-z]{0,10}\s*\d+",  "code": "PARA_BCE_18", "code_type": "PARA_BCE_18", "order_type": None, "search_flag": 0, "dev_ids": [8085]},                              
    {"regex":  r"^\([a-z]\)\s* the",  "code": "PARA_BCE_19", "code_type": "PARA_BCE_19", "order_type": None, "search_flag": 0, "dev_ids": [8686]},     
    {"regex":  r"^\d+\.\s*(買方須於簽署|樓價\s*\d+)", "code": "PARA_BCE_20", "code_type": "PARA_BCE_20", "dev_ids": [7306]},                        
    {"regex":  r"^\([a-z]\)\s*The following is applicable for\s*(?:Terms of Payments|Payment Plan)", "code": "PARA_BCE_22", "code_type": "PARA_BCE_22", "sales_managers": [SALES_MANAGER_GREAT_EAGLE]},
    {"regex":  r"^\([ivx]+\)\s*接納書的日期", "code": "PARA_BCE_23", "code_type": "PARA_BCE_23", "sales_managers": [SALES_MANAGER_GREAT_EAGLE]},
    {"regex":  r"^(\(i\) 贈送免費傢俬組合優惠 Free Furniture Package Benefit|\(ii\) 送贈傢俬優惠 Gift Furniture Benefit)\s*$", "code": "PARA_BCE_24", "code_type": "PARA_BCE_24", "dev_ids": [8085]},                        
    {"regex":  r"^\(ii\) fully observe all terms and conditions", "code": "PARA_BCE_25", "code_type": "PARA_BCE_25", "sales_manager": [SALES_MANAGER_GRAND_MING]},                        
    {"regex":  r"^\([i]+\)\s*(?:賣方將會|可供出售)", "code": "PARA_BCE_26", "code_type": "PARA_BCE_26", "dev_ids": [6345]},                            
    {"regex":  r"^\([a-f]\)\s*(?:首20個月, 相等於樓價|首\d+個月利息|由第\d+個月|如在物業按揭貸|如在前分段)", "code": "PARA_BCE_27", "code_type": "PARA_BCE_27", "dev_ids": [5925]},                            
    {"regex":  r"^第\d+(?:\([a-z]+\))+\s*段", "code": "PARA_BCE_28", "code_type": "PARA_BCE_28"},                            
    {"regex":  r"^paragraph\s*\d+(?:\([a-z]+\))+(?:\s+|\.)", "code": "PARA_BCE_29", "code_type": "PARA_BCE_29"},                            
    {"regex":  r"^A[\.]{0,1} Interest", "code": "PARA_BCE_30", "code_type": "PARA_BCE_30"},                                
]    
    # {"regex":  r"^\(P\).*\d\%",  "code": "PARA_BCE_03", "code_type": "PARA_BCE_03", "order_type": None},  
    # {"regex":  r"\d+ (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec).{0,20} \d{2,4}",  "code": "PARA_BCE_11", "code_type": "PARA_BCE_11", "order_type": None},
    # {"regex":  r"^[\*\#\uf06c]",  "code": "PARA_BCE_05", "code_type": "PARA_BCE_05", "order_type": None},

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
    # {"regex": r"(?P<bullet_text>\(x[a-z]{1,}\))\s*", "code": "PARA_BNL_18", "code_type": "PARA_BNL_18", "order_type": None, "dev_ids": [7306]},  
    # {"regex": r"」優惠：\s*(?P<bullet_text>\(.*\))\s*每個", "code": "PARA_BNL_07", "code_type": "PARA_BNL_07", "order_type": None, "dev_ids": [4025]}, 

    # {"regex": r"日\)(?P<bullet_text>\s+)", "code": "PARA_BNL_18", "code_type": "PARA_BNL_18", "order_type": None, "dev_ids" : [7745]},   
    # {"regex": r";\s*or\s*(?P<bullet_text>\(.*\))\s*a\smanager", "code": "PARA_BNL_03", "code_type": "PARA_BNL_03", "order_type": None},    
    # {"regex": r"person\sis\s*(?P<bullet_text>\(.*\))\s*a\sparent", "code": "PARA_BNL_01", "code_type": "PARA_BNL_01", "order_type": None},        
    # {"regex": r";\s*(?P<bullet_text>\(.*\))\s*an\sassociate", "code": "PARA_BNL_02", "code_type": "PARA_BNL_02", "order_type": None},


# PARA_BAFP_03 for 6766_AQUILA.SQUARE MILE_利奧坊‧曦岸   
# PARA_BAFP_04(tenderer) for 9165 THE KNIGHTSBRIDGE_天瀧
    # {"regex":  r"(sum of|preliminary deposit|further deposit|balance)", "code": "PARA_BAFP_01", "code_type": "PARA_BAFP_01"},

PATTERN_PARA_BULLET_A_FALSE_PARAS = [ 
    {"regex":  r"(sum of|preliminary deposit|further deposit|balance)", "code": "PARA_BAFP_01", "code_type": "PARA_BAFP_01"},
    {"regex":  r"\d[\.]{0,1}\d{0,2}% discount", "code": "PARA_BAFP_02", "code_type": "PARA_BAFP_02"}, 
    {"regex":  r"Licence Agreement", "code": "PARA_BAFP_03", "code_type": "PARA_BAFP_03"},     
    {"regex":  r"tenderer", "code": "PARA_BAFP_04", "code_type": "PARA_BAFP_04"},     
]

PATTERN_PARA_BULLET_A_TRUE_PARAS = [ 
    {"regex":  r"to a vendor if ([a-z]\.)", "code": "PARA_BATP_01", "code_type": "PARA_BATP_01", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r"to a vendor if ([a-z]\.)", "code": "PARA_BATP_02", "code_type": "PARA_BATP_02", "order_type": ORDER_TYPE_ALPHA},
    {"regex":  r";[ ]{0,2}([iv]{1,3}\))", "code": "PARA_BATP_03", "code_type": "PARA_BATP_03", "order_type": ORDER_TYPE_ROMAN},
    {"regex":  r";[ ]{0,2}or[ ]{0,2}([iv]{1,3}\))", "code": "PARA_BATP_04", "code_type": "PARA_BATP_04", "order_type": ORDER_TYPE_ROMAN}
]                                    

PATTERN_PARA_NOTES = [ 
    {"regex":  r"^(備註[ ]{0,}:[ ]{0,}Note|Note)", "code": "PARA_NOTE_01"}
]

# for Vau Residence (7725). Accuracy of English is better than Chinese
PATTERN_PASP_DATE_RANGE = [
    {"regex":  r"PASP dated on(?P<date_from>[0-9A-Za-z\s]*)to(?P<date_to>[0-9A-Za-z\s]*)[()]", "code": "PARA_PASP_DATE_RANGE_01", "date_type": "pasp", "date_format": "%d %B %Y"},
    {"regex":  r"PASP dated between(?P<date_from>[0-9A-Za-z\s]*)and(?P<date_to>[0-9A-Za-z\s]*)[,()]", "code": "PARA_PASP_DATE_RANGE_02", "date_type": "pasp", "date_format": "%d %B %Y"},
    {"regex":  r"PASP is dated from(?P<date_from>[0-9A-Za-z\s]*)to(?P<date_to>[0-9A-Za-z\s]*)$", "code": "PARA_PASP_DATE_RANGE_03", "date_type": "pasp", "date_format": "%d %B %Y"}, 
]

PATTERN_PASP_DATE_RANGE_INCL = [
    {"regex":  r"適用於(?P<date_from>.*)或之後但在(?P<date_to>.*)或之前簽署", "code": "PARA_PASP_DATE_RANGE_05", "date_type": "pasp", "date_format": "%Y年%m月%d日", "dev_ids": [7725]},     
    {"regex":  r"on\s*or\s*after\s(?P<date_from>[0-9\-\s]*)but\s*on\s*or\s*before\s*(?P<date_to>[0-9\-\s]*)", "code": "PARA_PASP_DATE_RANGE_04", "date_type": "pasp", "date_format": "%d-%m-%Y"}, 
]    

PATTERN_PASP_DATE_ON_AND_AFTER = [
    {"regex":  r"適用於(?P<date_on_and_after>.*)或之後簽署", "code": "PARA_PASP_DATE_FROM_04", "date_type": "pasp", "date_format": "%Y年%m月%d日", "dev_ids": [7725]},     
    {"regex":  r"PASP dated on or after(?P<date_on_and_after>[0-9A-Za-z\s]*)[()]", "code": "PARA_PASP_DATE_FROM_01", "date_type": "pasp", "date_format": "%d %B %Y"}, 
    {"regex":  r"PASP is dated from(?P<date_on_and_after>[0-9A-Za-z\s]*)onward", "code": "PARA_PASP_DATE_FROM_02", "date_type": "pasp", "date_format": "%d %B %Y"}, 
    {"regex":  r"signed\s*on\s*or\s*after\s*(?P<date_on_and_after>[0-9A-Za-z\s\-]*)\)", "code": "PARA_PASP_DATE_FROM_03", "date_type": "pasp", "date_format": "%d-%m-%Y"} ,  
]

PATTERN_PASP_DATE_BEFORE = [
    {"regex":  r"PASP dated before\s*(?P<date_before>[0-9A-Za-z\s]*)[()]", "code": "PARA_PASP_DATE_TO_01", "date_type": "pasp", "date_format": "%d %B %Y"}, 
]

# signed on or before 14-07-2023)
PATTERN_PASP_DATE_BEFORE_INCL = [
    {"regex":  r"適用於(?P<date_on_and_before>.*)或之前簽署", "code": "PARA_PASP_DATE_TO_03", "date_type": "pasp", "date_format": "%Y年%m月%d日", "dev_ids": [7725]},     
    {"regex":  r"on\s*or\s*before\s(?P<date_on_and_before>[0-9\-\s]*)\)", "code": "PARA_PASP_DATE_TO_02", "date_type": "pasp", "date_format": "%d-%m-%Y"}   
]

PATTERN_PARA_RESET_BULLET = [
    {"regex":  r"^The transactions in which the purchaser is", "code": "PARA_RESET_B_01"}
]

PATTERN_REPLACE_MULTI_SPACE_TO_SINGLE_SPACE = '[\t\v ]+'
PATTERN_CLEAN_TABLE_STR_TO_SINGLE_SPACE = '[\r\n\t\v\x07 ]+'

#Residential Packing Space" for 9165_THE KNIGHTSBRIDGE_天瀧-
PATTERN_HENDERSON_NOT_EXPAND_BEGIN = [
    {"regex":  r"the Property to the Purchaser[\.;]{1,}$", "code": "PARA_HLD_NEEB_01", "sales_managers": [SALES_MANAGER_HENDERSON]},    
    {"regex":  r"days after signing of the Preliminary Agreement[\.;]{1,}$", "code": "PARA_HLD_NEEB_02", "not_dev_ids": [2985]},
    {"regex":  r"Remarks:$", "code": "PARA_HLD_NEEB_03", "sales_managers": [SALES_MANAGER_HENDERSON]},    
    {"regex":  r"Residential Packing Space$", "code": "PARA_HLD_NEEB_04", "dev_ids": [9165]},
    {"regex":  r"according to Section 4 in the Tender Form, provided that:$", "code": "PARA_SINO_NEEB_01", "dev_ids": [6685]},
    {"regex":  r"^Any early repayment", "code": "PARA_OTHER_NEEB_01", "dev_ids": [7865]},
    {"regex":  r"^\([ivx]{1,7}\)\s*.{0,10}(按揭貸款\s*\(只{0,1}適用|車位認購權|額外售價折扣|買方簽署臨時買賣合约|助金優惠|津貼優惠|<搶人才> 先入住)", "code": "PARA_OTHER_NEEB_02", "dev_ids": [7745]},    
    {"regex":  r"Early\s*Settlement\s*Cash\s*Rebate\s*Benefit$", "code": "PARA_OTHER_NEEB_03", "dev_ids": [8565]},        

    {"regex":  r"^(\([a-ghj-uwyz][a-z]{0,1}\)|\([i][a-z]{0,1}\)\s*相關價單中|\([xv][a-z]{0,1}\).{0,10}買方|7\.\s*\(a\))", "code": "PARA_OTHER_NEEB_04", "dev_ids": [7306]},            
    {"regex":  r"^附錄 1", "code": "PARA_OTHER_NEEB_11", "dev_ids": [7306]}, 
    {"regex":  r"^\(h\)\s*「", "code": "PARA_OTHER_NEEB_05", "dev_ids": [9066]}, 

    {"regex":  r"^\([a-z0-9]{1,5}\)\s*(支付條款|.{1,10}貸款計劃」\(只適用|先住後付優|現有租客折扣優惠|租約優惠|.{1,20}付款計劃|先租後買|僱員|買方可於物業|相關價單中|相關招標文件|「|\(只適用於)", "code": "PARA_OTHER_NEEB_12", "dev_ids": [5185, 5965]},
    {"regex":  r"^\([a-z0-9]{1,7}\)\s*(相關價單|支付條款|.{1,25}付款計劃|.{1,25}payment plan|可就購買發展項目|首\s*\d+\s個月|.{1,10}備用第一按揭貸款|.{1,20}」優惠|.{1,20}組合優惠|.{1,20}傢俬優惠|.{1,50}Property Benefit|售價獲得折扣的基礎|.{1,20}\"優惠|.{1,20}津貼優惠|.{1,20}置業.{0,1}優惠|相關招標文件中)", "code": "PARA_OTHER_NEEB_13", "dev_ids": [8085]},
    {"regex":  r"^\(\d+\)\s*(適用於|贈送|「成交|「提前|「\d+)", "code": "PARA_OTHER_NEEB_14", "dev_ids": [8085]}, 
    {"regex":  r"(terms and conditions :-|main terms are as follows:)$", "code": "PARA_OTHER_NEEB_15", "dev_ids": [8085]},  
    {"regex":  r"^\([a-z]{1,5}\s{0,2}\)\s*(支付條款|.{0,20}付款計劃|.{0,25}按揭計劃|「.{1,30}」優惠$|現金回贈」優惠$|「優才折扣」|「印花稅津貼」|「限時折扣」|相關價單中|「恒地會」|送贈|.{0,30}買入該物業的融資申請以下其中一項:)", "code": "PARA_OTHER_NEEB_16", "dev_ids": [4025]},   
]

    # {"regex":  r"付款計劃(」\)){0,1}$", "code": "PARA_OTHER_NEEB_04", "dev_ids": [7306]},            
    # {"regex":  r"\([a-z]+\) 買方簽署臨時買賣合約", "code": "PARA_OTHER_NEEB_05", "dev_ids": [7306]},            
    # {"regex":  r"^\([z][a-z]+\)\s*(買方|受制)", "code": "PARA_OTHER_NEEB_05A", "dev_ids": [7306]},            

# ^(\([a-ghj-uwyz][a-z]{0,1}\)|\([i][a-z]{0,1}\)\s*相關價單中|\(x[a-z]{0,1}.{0,10}買方|7\.\s*\(a\))
    # {"regex":  r"^\([a-gj-z]+\)\s*(\(只適用於|買方|付款計劃」\){0,1}$)", "code": "PARA_OTHER_NEEB_04", "dev_ids": [7306]},            


    # {"regex":  r"^\([a-z0-9]{1,7}\)\s*(相關價單|支付條款|.{1,25}付款計劃|.{1,25}payment plan|可就購買發展項目|首\s*\d+\s個月|.{1,10}備用第一按揭貸款|.{1,20}」優惠|.{1,50}Property Benefit)", "code": "PARA_OTHER_NEEB_13", "dev_ids": [8085]},
    # {"regex":  r"^\([a-z0-9]{1,7}\)\s*(相關價單|支付條款|.{1,25}付款計劃|.{1,25}payment plan|可就購買發展項目|.{1,25}按揭貸款|.{1,20}優惠|.{1,50}Property Benefit)", "code": "PARA_OTHER_NEEB_13", "dev_ids": [8085]},

    # {"regex":  r"^\s*.{1,10}按揭貸款\s*\(.{0,3}適用", "code": "PARA_OTHER_NEEB_02", "dev_ids": [7745]},    
    # {"regex":  r"^\([a-z0-9]{1,5}\)\s*(.{1,10}貸款計劃」\(只適用|先住後付優|現有租客折扣優惠|租約優惠|105|先租後買|僱員|買方可於物業|「)", "code": "PARA_OTHER_NEEB_12", "dev_ids": [5185]},  

    # {"regex":  r"^投標者可提出", "code": "PARA_HLD_NEEE_04", "sales_managers": [SALES_MANAGER_HENDERSON]},    


# 付款計劃[\sA-Z\(\)0-9]{1,5}-
# 住宅停車位的權利。for 9165_THE KNIGHTSBRIDGE_天瀧- 
# for PARA_HLD_NEEE_04, change to match "part payment of [the] balance of [the] Purchase Price as aforesaid"
# PARA_SINO_NEEE_01 add \s* as the line is breakdown into next line
PATTERN_HENDERSON_NOT_EXPAND_END = [
    {"regex":  r"付款計劃.{1,8}\s*[-–]", "code": "PARA_HLD_NEEE_01"},
    {"regex":  r"\(d\)\s相關.*招標文件中可就購買.*指明住宅物業而連帶獲得的任何贈品", "code": "PARA_HLD_NEEE_03", "sales_managers": [SALES_MANAGER_HENDERSON]},
    {"regex":  r"part payment of\s*.{0,10}\s*balance\s*of\s*.{0,10}\s*Purchase Price as aforesaid.$", "code": "PARA_HLD_NEEE_04", "sales_managers": [SALES_MANAGER_HENDERSON]},
    {"regex":  r"tenderer does not offer to purchase any Residential Parking Space", "code": "PARA_HLD_NEEE_07", "dev_ids": [9165]},
    {"regex":  r"The arranged finance company(ies) reserve(s) the final decision of the approval of mortgage loan(s).", "code": "PARA_HLD_NEEE_10", "dev_ids": [6766]},
    {"regex":  r"^下述互聯網可連結到此發展項目", "code": "PARA_HLD_NEEE_10", "sales_managers": [SALES_MANAGER_HENDERSON]},   
    {"regex":  r"^.{0,10}\s*下述互聯網可連結到此發展項目", "code": "PARA_HLD_NEEE_11", "dev_ids" : [6065, 7865, 7745]},   
    {"regex":  r"“Ad Valorem Stamp Duty” Benefit$", "code": "PARA_SINO_NEEE_01", "dev_ids": [6685]},    
    {"regex":  r"any full or partial prepayment", "code": "PARA_OTHER_NEEE_01", "dev_ids": [7865]},  
    {"regex":  r"^\([ivx]{1,7}\)\s*.{0,10}(按揭貸款\s*\(只{0,1}適用|車位認購權|額外售價折扣|買方簽署臨時買賣合约|助金優惠|津貼優惠|<搶人才> 先入住)", "code": "PARA_OTHER_NEEE_02", "dev_ids": [7745]},         
    {"regex":  r"other\s*terms\s*and\s*conditions\.\s*$", "code": "PARA_OTHER_NEEE_08", "dev_ids": [8565]},            

    {"regex":  r"^(\([a-ghj-uwyz][a-z]{0,1}\)|\([i][a-z]{0,1}\)\s*相關價單中|\([xv][a-z]{0,1}\).{0,10}買方|7\.\s*\(a\))", "code": "PARA_OTHER_NEEE_09", "dev_ids": [7306]},            
    {"regex":  r"^附錄 1", "code": "PARA_OTHER_NEEE_11", "dev_ids": [7306]},                        
    {"regex":  r"must be a “Club Wheelock” member", "code": "PARA_OTHER_NEEE_10", "dev_ids": [9066]}, 
    {"regex":  r"賣方就發展項目指定的互聯網網站", "code": "PARA_OTHER_NEEE_12", "dev_ids": [7306]}, 
    {"regex":  r"^\([a-z0-9]{1,5}\)\s*(支付條款|.{1,10}貸款計劃」\(只適用|先住後付優|現有租客折扣優惠|租約優惠|.{1,20}付款計劃|先租後買|僱員|買方可於物業|相關價單中|相關招標文件|「|\(只適用於)", "code": "PARA_OTHER_NEEE_13", "dev_ids": [5185, 5965]},  
    {"regex":  r"(^7[A-C]\.|^8.\s*下述互聯網可連結到此)", "code": "PARA_OTHER_NEEE_14", "dev_ids": [5185, 5965]}, 
    {"regex":  r"^\([a-z0-9]{1,7}\)\s*(相關價單|支付條款|.{1,25}付款計劃|.{1,25}payment plan|可就購買發展項目|首\s*\d+\s個月|.{1,10}備用第一按揭貸款|.{1,20}」優惠|.{1,20}組合優惠|.{1,20}傢俬優惠|.{1,50}Property Benefit|售價獲得折扣的基礎|.{1,20}\"優惠|.{1,20}津貼優惠|.{1,20}置業.{0,1}優惠|相關招標文件中)", "code": "PARA_OTHER_NEEE_15", "dev_ids": [8085]}, 
    {"regex":  r"^\(\d+\)\s*(適用於|贈送|「成交|「提前|「\d+)", "code": "PARA_OTHER_NEEE_16", "dev_ids": [8085]},
    {"regex":  r"^8\.\s下述互聯網可連結", "code": "PARA_OTHER_NEEE_17"}, 
    {"regex":  r"^\([a-z]{1,5}\s{0,2}\)\s*(支付條款|.{0,20}付款計劃|.{0,25}按揭計劃|「.{1,30}」優惠$|現金回贈」優惠$|「優才折扣」|「印花稅津貼」|「限時折扣」|相關價單中|「恒地會」|送贈|.{0,30}買入該物業的融資申請以下其中一項:|相關招標文件中)", "code": "PARA_OTHER_NEEE_18", "dev_ids": [4025]},                              
]

    # {"regex":  r"付款計劃(」\)){0,1}$", "code": "PARA_OTHER_NEEE_09", "dev_ids": [7306]},
    # {"regex":  r"\([a-z]+\) 買方簽署臨時買賣合約", "code": "PARA_OTHER_NEEE_10", "dev_ids": [7306]},                
    # {"regex":  r"^\([z][a-z]+\)\s*(買方|受制)", "code": "PARA_OTHER_NEEB_10A", "dev_ids": [7306]},            

    # {"regex":  r"^\([a-gj-z]+\)\s*(\(只適用於|買方|付款計劃」\){0,1}$)", "code": "PARA_OTHER_NEEE_09", "dev_ids": [7306]},                
    # {"regex":  r", the said day shall fall on the next working day.", "code": "PARA_HLD_NEEE_08", "dev_ids": [4025]},
    # {"regex":  r"part payment of the balance of the Purchase Price.", "code": "PARA_HLD_NEEE_09", "dev_ids": [4025]},


    # {"regex":  r"^\s*\([ivx]{1,7}\)\s*.{1,10}按揭貸款\s*\(只{0,1}適用", "code": "PARA_OTHER_NEEB_02", "dev_ids": [7745]},        
    # {"regex":  r"^\s*\([ivx]{1,7}\)\s*.{1,10}車位認購權", "code": "PARA_OTHER_NEEE_03", "dev_ids": [7745]},        
    # {"regex":  r"^\s*\([ivx]{1,7}\)\s*.{1,10}額外售價折扣", "code": "PARA_OTHER_NEEE_04", "dev_ids": [7745]},        
    # {"regex":  r"^\s*\([ivx]{1,7}\)\s*.{1,10}買方簽署臨時買賣合约", "code": "PARA_OTHER_NEEE_05", "dev_ids": [7745]},        
    # {"regex":  r"^\s*\([ivx]{1,7}\)\s*.{1,10}助金優惠", "code": "PARA_OTHER_NEEE_06", "dev_ids": [7745]},        
    # {"regex":  r"^\s[ixv\(\))]*\s(xiii)	<搶人才> 先入住", "code": "PARA_OTHER_NEEE_07", "dev_ids": [7745]},  
    
    # {"regex":  r"^\([a-z0-9]{1,5}\)\s*(支付條款|.{1,10}貸款計劃」\(只適用|先住後付優|現有租客折扣優惠|租約優惠|105|先租後買|僱員|買方可於物業|相關價單中|「)", "code": "PARA_OTHER_NEEE_13", "dev_ids": [5185, 5965]},  

    # {"regex":  r"the\s*last\s*day\s*of\s*that\s*period.", "code": "PARA_SINO_NEEE_01", "dev_ids": [6685]},
    # {"regex":  r"\([a-z]\)\s首\s*\d+\s個月免息按揭貸款", "code": "PARA_OTHER_NEEE_01", "dev_ids": [7865]},
    # {"regex":  r"\(B1\).*200", "code": "PARA_HLD_NEEE_02", "dev_ids": [8325], "replace": "付款計劃(B1) – 現金付款計劃 – 200 天成交"},    
    # {"regex":  r"\(A1\)\s[-–]\s90", "code": "PARA_HLD_NEEE_05", "dev_ids": [8786], "replace": "付款計劃(A1) – 90天現金付款計劃"},    
    # {"regex":  r"\(C1\)\s*[-–]\s*[-–]\s*240", "code": "PARA_HLD_NEEE_06", "dev_ids": [8786], "replace": "付款計劃(C1) – 「換樓易」付款計劃 - 240天成交"},    

PATTERN_BULLET_CUSTOM_NEXT_LEVEL = [

]
# {"regex":  r"於簽署臨時合約時已下載及登記「嘉多一點」手機應用程式;", "force_roman_bullet": True, "code": "PARA_BMNL_01", "dev_ids": [9066]},    

# PARA_RWP_01 handle wrong bullet c) instad of C) for Grand Homm(6365)
PATTERN_REPLACE_WRONG_PARA_TEXT_BULLET = [
    {"regex":  r"^4\)\s+\(B1\)\s+輕鬆置業建築期付款計劃", "code": "PARA_RWP_07", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(4) (B1) 輕鬆置業建築期付款計劃", "dev_ids": [9265]},            
    {"regex":  r"^\(c\) 買方須於臨時買賣合約", "code": "PARA_RWP_01", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(C) 買方須於臨時買賣合約", "dev_ids": [6365]},                    
    {"regex":  r"^\(V\)\s*90天現金付款計劃", "code": "PARA_RWP_02", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(v) 90天現金付款計劃", "dev_ids": [6365]},
    {"regex":  r"^\(O\)\s*「限時折扣」優惠", "code": "PARA_RWP_04", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(o)「限時折扣」優惠", "dev_ids": [8965]},
    {"regex":  r"^\(P\)\s*720\s*天先住後付優惠", "code": "PARA_RWP_05", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(p) 720 天先住後付優惠", "dev_ids": [8965]},
    {"regex":  r"^Gifts, financial advantage and benefits", "code": "PARA_RWP_03", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "(d) Gifts, financial advantage and benefits", "dev_ids": [6365]},    
    {"regex":  r"簽署臨時買賣合約購買本價單所", "code": "PARA_RWP_06", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "An extra 3% discount of the Purchase Price 簽署臨時買賣合約購買本價單所", "dev_ids": [6505]},    
    
]
    # {"regex":  r"^「印花稅津貼」優惠$", "this_node_bullet_text":  r"(iv)", "code": "PARA_CB_06", "action_field": ACTION_RESET_BULLET, "dev_ids": [8345] }                        
    # {"regex":  r"\(B1\)\s[-–]\s180", "code": "PARA_HLD_RWP_05", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "付款計劃(B1) – 180天現金付款計劃", "dev_ids": [8825]},        
    # {"regex":  r"^付款計劃	天現金付款計劃", "code": "PARA_HLD_RWP_06", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "", "dev_ids": [8825]},  
    # {"regex":  r"\(B1\).*200", "code": "PARA_HLD_RWP_01", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "付款計劃(B1) – 現金付款計劃 – 200 天成交", "dev_ids": [8325]},    
    # {"regex":  r"^付款計劃 現金付款計劃 天成交", "code": "PARA_HLD_RWP_02", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "", "dev_ids": [8325]},    
    # {"regex":  r"\(A1\)\s[-–]\s90", "code": "PARA_HLD_RWP_03", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "付款計劃(A1) – 90天現金付款計劃", "dev_ids": [8786]},    
    # {"regex":  r"^付款計劃 天現金付款計劃", "code": "PARA_HLD_RWP_04", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "", "dev_ids": [8786]},    
    # {"regex":  r"\(C1\)\s*[-–]\s*[-–]\s*240", "code": "PARA_HLD_RWP_05", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "付款計劃(C1) – 「換樓易」付款計劃 - 240天成交", "dev_ids": [8786]},        
    # {"regex":  r"^付款計劃 「換樓易」付款計劃 天成交", "code": "PARA_HLD_RWP_06", "action_field": ACTION_FIELD_PARA_TEXT, "replace": "", "dev_ids": [8786]},        


    # {"regex":  r"^建築期付款計劃C", "code": "PARA_CB_01", "action_field": ACTION_FIELD_BULLET_TEXT, "replace": "(iii)", "dev_ids": [8686] },
    # {"regex":  r"^45天付款計劃 D1 ", "code": "PARA_CB_02", "action_field": ACTION_FIELD_BULLET_TEXT, "replace": "(iv)", "dev_ids": [8686] },
    # {"regex":  r"^90天付款計劃 D2 ", "code": "PARA_CB_03", "action_field": ACTION_FIELD_BULLET_TEXT, "replace": "(v)", "dev_ids": [8686] },
    # {"regex":  r"^180天付款計劃 E", "code": "PARA_CB_04", "action_field": ACTION_FIELD_BULLET_TEXT, "replace": "(vi)", "dev_ids": [8686] },                   
    # {"regex":  r"^360 先住後付付款計劃 F", "code": "PARA_CB_05", "action_field": ACTION_FIELD_BULLET_TEXT, "replace": "(vii)", "dev_ids": [8686], 'occurence_position': [1] },                

    # {"regex":  r"住宅停車位的權利。", "code": "PARA_HLD_NEEE_07", "sales_managers": [SALES_MANAGER_HENDERSON]},

    # {"regex":  r"\(d\)\s相關.*招標文件中可就購買.*指明住宅物業而連帶獲得的任何贈品", "code": "PARA_HLD_NEEE_03", "dev_ids": [8325, 7666, 8345]},            
    # {"regex":  r"part payment of the balance of the Purchase Price as aforesaid.$", "code": "PARA_HLD_NEEE_04", "dev_ids": [8325, 7666, 8345]},            

    # {"regex":  r"\(d\)\s相關價單或招標文件中可就購買該期數中的指明住宅物業而連帶獲得的任何贈品", "code": "PARA_HLD_NEEE_03", "dev_ids": [8325, 7666]},        
    # {"regex":  r"Remarks:\s*$", "code": "PARA_HLD_NEEE_02"}    
    # {"regex":  r"please consult the staff of Henderson Property Agency Limited.", "code": "PARA_HLD_NEEE_03", "dev_id": 8325},     
    
# *如{0,1}投標者" happens in dev_id 9165

PATTERN_CUSTOM_LEVEL = [
    {"regex": r"\([a-z]\) For column \(G\),", "custom_level": 2, "sales_managers": [SALES_MANAGER_SINO]},    
    {"regex": r"\([ivx]+\)\s*住宅停車位", "custom_level": 3, "dev_id": [9165]},
    {"regex": r"\([ivx]+\)\s*如{0,1}投標者", "custom_level": 4, "dev_id": [9165]},
]
       
PATTERN_HENDERSON_NOT_EXPAND_POST_CONDITION = [
    {"regex":  r"the Property to the Purchaser\$", "code": "PARA_HLD_NETE_01"}
]

# replace incorrect extract_text parsing by the following pattern
PATTERN_PAGE_TEXT_REPLACE = [
    {
        "regex": r"(?P<line1>\d+.*\s*Price)\s*(?P<line2>Within.*\s*of\s*the)\s*\n(?P<line3>preliminary\s*.*purchase)", 
        "replace_pos": [2, 3, 1],
        "dev_ids": [7306]
    }
]

class SrpeDocumentParser(BaseDocParser):
    def __init__(self, db_service: RtDbConnector, parser_config):
        parser_config['srpe_path'] = parser_config['srpe_path'].replace("/","\\")
        super().__init__(db_service, parser_config) 
        self.word_app = None
        self.indent_threhold = INDENT_THREHOLD_01
        self.payment_plan_bullet_count = 0
        self.payment_plan_depth = 0
        self.skip_bullet_not_expand_begin = False
        # set as 0 instead
        self.this_table_id = 0
        timestamp_for_tree_folder = datetime.strftime(datetime.now(), '%Y%m%d_%H%M%S')
        self.doc_tree_folder = os.path.join(os.getcwd(), "data", "remark_structure", timestamp_for_tree_folder)
        
    def destroy(self):
        super().destroy()  
        if self.word_app is not None:
            self.word_app.Quit()
        
        
    def log_msg(self, msg, level='info'):
        func_name = sys._getframe().f_code.co_name
        
        if level == 'error':
            self.logger.error(msg)
        elif level == 'table':
            try:
                if type(msg) is list:
                    for table in msg:
                        for rows in table:
                            text = ''
                            for col in rows:
                                text = " | ".join([text, col])
                            print(f'[ {text} ]')                
                self.logger.info(msg)   
            except Exception as err:
                self.logger.error(f'{func_name}: Error: {err}')
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                
        # remove from parsing paragraph show in console                                
        # else:            
        #     self.logger.debug(msg)   
    
    def roman_to_integer(self, roman_numeral):
        roman_values = {'i': 1, 'v': 5, 'x': 10, 'l': 50, 'c': 100, 'd': 500, 'm': 1000}

        result = 0
        prev_value = 0

        for char in roman_numeral:
            value = roman_values.get(char.lower(), 0)
            if value > prev_value:
                result += value - 2 * prev_value
            else:
                result += value
            prev_value = value

        return result
    
    def detect_lang(self, text):
        func_name = sys._getframe().f_code.co_name
                
        langs = []
        try:
            res = cld2.detect(text)
            for x in res[2]:
                if x[1] != 'un':
                    lang = {'lang': x[1], 'score':x[2]}
                    langs += [lang]

        except Exception as err:
            # explicit convert to str to prevent "expected string or byte-like array"
            match_error_as_info = re.search(r'input contains invalid UTF-8', str(err))
            if match_error_as_info is not None:
                self.logger.info(f"{func_name}: warning: {err}, text: {text}")
            else:            
                self.logger.error(f"{func_name}: Error: {err}, text: {text}")
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                        
        return langs        

    
    def detect_node_lang(self, node):
        
    # , max_walk_level=2  
    #     while start_node.depth <= max_walk_level:
    #         start_node = start_node.parent
        result, lang_data = [], []
                
        start_node = node

        total_score, total_count = 0, 0
        for i, p_node in enumerate(PreOrderIter(start_node)):           
            for text in p_node.paragraphs:
                if 'langs' in text:
                    lang_data.extend(text['langs'])
              
        lang_scores = defaultdict(lambda: {'total_score':0, 'count': 0})

        for item in lang_data:
            lang = item['lang']
            lang_scores[lang]['total_score'] += item['score']
            lang_scores[lang]['count'] += 1
            total_score += item['score']
            total_count += 1
            
        for lang, scores in lang_scores.items():
            scores['avg_score'] = round(scores['total_score'] / total_count, 2)
            result.append({'lang': lang, 'total_score': scores['total_score'], 'count': scores['count'] ,'avg_score': scores['avg_score']})
            
        result = sorted(result, key=lambda x: x['count'], reverse=True)
        
        return result

        
    def get_bullet_order(self, value, order_type):
        func_name = sys._getframe().f_code.co_name
        
        value = re.sub(r"[ ()\.\']+", '', value)

        if order_type == ORDER_TYPE_ALPHA:
            if value.isupper():
                return ord(value) - ord('A') + 1  # 26+1
            elif len(value) == 1:
                return ord(value) - ord('a') + 1
            elif len(value) == 2 and value[:1] == 'z':
                return ord(value[:1]) +  ord(value[1:2]) - ord('a') * 2 + 2
            # handle ab (1.02), bb (2.02), bc (2.03) ordering format
            elif len(value) == 2 and (ord('a') <= ord(value[:1]) <= ord('y')) :
                return ord(value[:1])-ord('a') + 1 + (ord(value[1:2])-ord('a') + 1)/ 100 
            elif len(value) == 3 and value[:1] == 'z':
                return ord(value[:1]) +  ord(value[1:2]) + ord(value[1:2]) - ord('a') * 3 + 3
        elif order_type == ORDER_TYPE_ALPHA_2:
            if value.isupper():
                return ord(value) - ord('A') + 1  # 26+1
            elif len(value) == 1:
                return ord(value) - ord('a') + 1
            elif len(value) == 2:
                # handle for aa=27,ab=28, ba=52+1=53
                return (ord(value[:1]) - ord('a') + 1) * 26 + ord(value[1:2]) - ord('a') + 1
        elif order_type == ORDER_TYPE_NUMERIC:
            return int(value)
        elif order_type == ORDER_TYPE_NUMERIC_ALPHA:
            int_value, decimal_value = 0, 0
            match_int = re.search('^\d+', value)
            if match_int is not None:
                int_value = int(match_int.group(0))
                match_alpha = re.search('[A-Z]+', value)
                if match_alpha is not None:
                    decimal_value = self.get_bullet_order(match_alpha.group(0), ORDER_TYPE_ALPHA)
            
            return int_value + decimal_value/100
        elif order_type == ORDER_TYPE_ROMAN:
            return self.roman_to_integer(value)    
        elif order_type == ORDER_TYPE_ALPHANUMERIC:
            float_value = -1
            prefix_value =  ord(value[:1].upper()) - ord('A') + 1 
            try:
                float_value = float(f"{prefix_value}.{value[1:]}")
            except Exception as err:
                self.logger.error(f'{func_name}: Error: {err}')
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                                
            return float_value
        
        return -1

    def search_custom_level_pattern(self, patterns, value, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name
        custom_level = 0
        try:    
            for pattern in patterns:    
                if 'not_dev_ids' in pattern:
                    if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                        continue
                
                if 'dev_ids' in pattern:
                    if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                        continue

                if 'sales_managers' in pattern:
                    if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                        continue

                if 'not_sales_managers' in pattern:
                    if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                        continue
                    
                match = re.search(pattern['regex'], value)
                if match is not None:
                    custom_level = pattern['custom_level']
                    break

        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, Pattern: {pattern}, value: {value}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            
        return custom_level
        
    def replace_page_text(self, patterns, value, search_method=0, dev_id=None, sales_manager=None):
        if value is None:
            return None
        
        value_adj = value
        for pattern in patterns:    
            if 'not_dev_ids' in pattern:
                if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                    continue
            
            if 'dev_ids' in pattern:
                if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                    continue

            if 'sales_managers' in pattern:
                if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                    continue
                
            if 'not_sales_managers' in pattern:
                if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                    continue
                                
            if 'search_flag' in pattern:
                match = re.search(pattern['regex'], value, flags=pattern['search_flag'])
            else:                    
                match = re.search(pattern['regex'], value, flags=search_method)
                
            if (match is not None):        
                before_text = value[:match.start()]
                after_text = value[match.end():]
                value_adj = before_text
                match_str = ''
                for pos in pattern['replace_pos']:
                    match_str = " ".join( [match_str, match.group(pos)] )
                value_adj += match_str.strip()                    
                value_adj += after_text
        
        return value_adj                
        
    def search_regex_pattern(self, patterns, values, group_index=0, search_method=0, dev_id=None, sales_manager=None):
        func_name = sys._getframe().f_code.co_name
        
        result = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
        
        # print(f'regex: {patterns}, values: {values}')
        # if pass as string => change to list instead
        if isinstance(values, str):
            values = [values] 
        
        try:    
            for index, value in enumerate(values):
                for pattern in patterns:    
                    if 'not_dev_ids' in pattern:
                        if (dev_id is not None) and (dev_id in pattern['not_dev_ids']):
                            continue
                    
                    if 'dev_ids' in pattern:
                        if (dev_id is not None) and (dev_id not in pattern['dev_ids']):
                            continue

                    if 'sales_managers' in pattern:
                        if (sales_manager is not None) and (sales_manager not in pattern['sales_managers']):
                            continue
                        
                    if 'not_sales_managers' in pattern:
                        if (sales_manager is not None) and (sales_manager in pattern['not_sales_managers']):
                            continue
                        
                    if 'search_flag' in pattern:
                        match = re.search(pattern['regex'], value, flags=pattern['search_flag'])
                    else:                    
                        match = re.search(pattern['regex'], value, flags=search_method)
                        
                    if (match):
                        result['code'] = pattern['code']
                        result['code_type'] = pattern['code_type'] if 'code_type' in pattern else pattern['code']
                        result['regex'] = pattern['regex']
                        result['match'] = match
                        result['value_index'] = index
                        result['value_matched'] = value
                        result['bullet_order'] = self.get_bullet_order(match.group(group_index), pattern['order_type']) if 'order_type' in pattern else -1
                        result['force'] = False
                        
                        if 'force_bullet_regex' in pattern:
                            match_force = re.search(pattern['force_bullet_regex'], value)
                            if (match_force):
                                result['force'] = True
                            
                        if 'replace' in pattern:
                            result['replace'] = pattern['replace']                                                
                        if 'action_field' in pattern:
                            result['action_field'] = pattern['action_field']                                                
                        if 'regex_prev_para_text' in pattern:
                            result['regex_prev_para_text'] = pattern['regex_prev_para_text']                           
                        if 'this_node_bullet_text' in pattern:
                            result['this_node_bullet_text'] = pattern['this_node_bullet_text']                           
                        if 'force_roman_bullet' in pattern:
                            result['force_roman_bullet'] = pattern['force_roman_bullet']                                                                                   
                        if 'occurence_position' in pattern:
                            result['occurence_position'] = pattern['occurence_position']                                                                                                               

                        return result
        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, Pattern: {pattern['regex']}, value: {value}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            
            print(f'err: {err}, regex: {patterns}, values: {values}')                            
        return result
                
    def search_page_index(self, pdf, patterns, start_page_index, end_page_index):
        srch_page_index = 0
        if start_page_index > end_page_index:
            for page_index in range(end_page_index, max(start_page_index-1,0), -1):
                page = pdf.pages[page_index]
                text = page.extract_text()
                for pattern in patterns:
                    if re.search(pattern, text, re.IGNORECASE):
                        srch_page_index = page_index
                        return srch_page_index                        

            # if cannot search end page by pattern, return end page index                    
            if page_index <= start_page_index:
                return end_page_index                 
                    
        else:            
            for page_index in range(start_page_index, end_page_index+1):
                page = pdf.pages[page_index]
                text = page.extract_text()

                for pattern in patterns:
                    if re.search(pattern, text, re.IGNORECASE):
                        srch_page_index = page_index
                        return srch_page_index

            srch_page_index = page_index                   
        return srch_page_index
                
    def open_word_file(self, file_name):
        
        if self.word_app is None:
            self.word_app = win32com.client.Dispatch("Word.Application")
            
        doc = None            
        if os.path.exists(file_name):           
            doc=self.word_app.Documents.Open(file_name)
        else:
            self.logger.error("file name: {file_name} is not found")            
        
        return doc        
                        
    def convert_pdf_to_word(self, pdf_file, word_file, visible=True, close=False):
        if self.word_app is None:
            self.word_app = win32com.client.Dispatch("Word.Application")
        
        doc = self.word_app.Documents.Open(pdf_file)
        # display in order to know word is running
        self.word_app.Visible = True
        # Save as Word document
        doc.SaveAs2(word_file, FileFormat=16)  # FileFormat 16 corresponds to .docx
        if self.word_app.Visible:
            self.word_app.Visible = False
            
        if close:            
            doc.Close()            
            doc = None
        return doc            
                         
    def get_rt_remark_pdf_file_location(self, pdf_rec):
        return os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK, f"{pdf_rec['file_name'][:-4]}_remark.pdf")

    def get_rt_remark_pdf_file_folder(self, pdf_rec):
        return os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK)                                 
    
    def get_rt_remark_word_file_location(self, pdf_rec):
        return os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK, f"{pdf_rec['file_name'][:-4]}_remark.docx")
    
    def get_rt_remark_text_file_location(self, pdf_rec):
        return os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], DIR_REMARK, f"{pdf_rec['file_name'][:-4]}_remark.txt")
    
    def extract_part3_remark_to_text(self, pdf_rec, file_name, start_page_index):
        func_name = sys._getframe().f_code.co_name

        remark3_start_page_index, remark3_end_page_index, text_file_name = start_page_index, 0, '' 

        pdf = pdfplumber.open(file_name)
        end_page_index = len(pdf.pages)         
        
        remark3_end_page_index = end_page_index

        self.logger.info(f"Scan page starting from page index {start_page_index} for Part 3 remark keyword")
        
        # pattern for remark 3 start/end
        patterns_remark3_start = [ 
            r'Part[ ]{1,3}3', r'第三部份(：|:)備註', 
            r'For\s*column\s*\(G\),\s*the\s*terms\s*of\s*payment\s*include\s*any\s*discount' 
        ]       
        patterns_remark3_end = [ 
            r'Date & Time of update', 
            r'更新日期及時間', r'Da te & Time of update', 
            r'更新日期及', r'Date & Time of' 
        ]
        
        page_texts = []
        start_capture_text, process_capture_text = False, True
        for page_index in range(start_page_index, end_page_index):
            if not process_capture_text:
                break
            
            page = pdf.pages[page_index]
            args = {}
            # if pdf_rec['dev_id'] == 7606:
            #     args = {'x_tolerance' : 7}
            # if page_index == 42:
            #     print('hell')                
            # page_text = page.extract_text(**args)
            page_text = page.extract_text()            
            if not start_capture_text:
                for pattern in patterns_remark3_start:
                    if re.search(pattern, page_text, re.IGNORECASE):
                        remark3_start_page_index = page_index
                        start_capture_text = True
                        temp_page = ""
                        remark_start = False
                        # if remark page wording start middle of the page, ignore line before Remark 3 wording
                        for line in page_text.split('\n'):
                            if re.search(pattern, line, re.IGNORECASE):
                                remark_start = True
                            
                            if remark_start:
                                temp_page = "\n".join([temp_page, line]).strip('\n')
                        page_text = temp_page                                
                        self.logger.info(f'{func_name}: Start capturing remark 3 on page {page_index+1}')                    
                        break
                    
            if start_capture_text:
                
                page_text = correct_cid_char_pattern(page_text, dev_id=pdf_rec['dev_id'])
                                    
                text_lines = page_text.split('\n')
                
                # pattern_clear_cid_char = [ 
                #     {'regex': r'\(cid:\d+\)', 'replace': 'X'},
                # ]
                                
                # replace cid char (cid:xxxx) pattern
                # for index, text in enumerate(text_lines):
                #     for pattern in PATTERN_CLEAR_CID_CHAR:
                #         text_lines[index] = re.sub(pattern['regex'], pattern['replace'], text)
                
                # remove last line of page which is page no pattern
                last_line_idx = len(text_lines)-1
                
                # remove page no, property name in footer
                pattern_page_footers = [
                    r'^\d+$',
                    r'^Page\s*\d+\s*of\s*\d+$'
                ]
                fields = ['dev_name_en', 'dev_name_tc', 'phase_name_en', 'phase_name_tc']                
                for field in fields:
                    if not check_empty_str(pdf_rec[field]):
                        pattern = rf"(^{pdf_rec[field]}|{pdf_rec[field]}$|{pdf_rec[field]}\s*\d+$)"
                        pattern_page_footers.append(pattern)
                
                # 3 is buffer used
                max_len_footer = len(pdf_rec['dev_name_en'] if pdf_rec['dev_name_en'] is not None else '') + len(pdf_rec['phase_name_en'] if pdf_rec['phase_name_en'] is not None else '') + 3 
                for idx in range(last_line_idx, max(last_line_idx-4,0)-1, -1 ):
                    if len(text_lines[idx]) <= max(50, max_len_footer):
                        for pattern in pattern_page_footers:
                            match = re.search(pattern, text_lines[idx], flags=re.IGNORECASE)
                            if match is not None:
                                text_lines.pop(idx)
                                break
                            
                last_line_idx = len(text_lines)-1
                pattern_page_headers = [
                    r'\(P\.\d+\)$'
                ]

                for idx in range(min(last_line_idx, 2), -1, -1):
                    if len(text_lines[idx]) <= max(50, max_len_footer):
                        for pattern in pattern_page_headers:
                            match = re.search(pattern, text_lines[idx], flags=re.IGNORECASE)
                            if match is not None:
                                print(idx)
                                text_lines.pop(idx)
                                break
                    
                self.logger.info(f'{func_name}: Complete extract page {page_index+1}')                                
                page_texts.extend(text_lines)
            
            for pattern in patterns_remark3_end:
                if re.search(pattern, page_text, re.IGNORECASE):
                    remark3_end_page_index = page_index
                    start_capture_text = False
                    process_capture_text = False
                    self.logger.info(f'{func_name}: Exit capturing remark 3 on page {page_index+1}')
                    break

        dev_pdf_dir = os.path.dirname(file_name)
        def_pdf_name = os.path.basename(file_name)
        text_file_name = os.path.join(dev_pdf_dir, DIR_REMARK, f"{def_pdf_name[:-4]}_{DIR_REMARK}.txt")

        # hard code here 
        page_str = "\n".join(page_texts)
        page_str = self.replace_page_text(PATTERN_PAGE_TEXT_REPLACE, page_str, re.IGNORECASE, dev_id=pdf_rec['dev_id'], sales_manager=pdf_rec['sales_manager'])
                         
        with open(text_file_name, "w", encoding='utf-8') as f:
            f.write(page_str)
            f.close()
            
        self.logger.info(f'{func_name}: Complete to write {text_file_name}')                                
            
        return {
            'start_page_index': remark3_start_page_index,
            'end_page_index': remark3_end_page_index, 
            'remark_text_file': text_file_name
        }                              
        
        
    def extract_part_remark_pdf_page(self, pdf_rec:Dict, start_page_field='doc_part_2_last_page'):
        
        result = {'term_start_page_index': None, 'term_end_page_index': None, 'remark_word_file': None, 'remark_pdf_file': None}
        
        source_pdf_file = os.path.join(self.parser_config['srpe_path'], str(pdf_rec['dev_id']), pdf_rec['doc_type'], pdf_rec['file_name'])
        remark_pdf_dir = self.get_rt_remark_pdf_file_folder(pdf_rec)
        if not os.path.exists(remark_pdf_dir):
            os.makedirs(remark_pdf_dir)    

        remark_pdf_file = os.path.join(remark_pdf_dir, f"{pdf_rec['file_name'][:-4]}_remark.pdf")
        remark_word_file = f'{remark_pdf_file[:-4]}.docx'

        start_page_index = 0
        if pdf_rec[start_page_field] is not None:
            start_page_index = pdf_rec[start_page_field]-1 
                    
        remark3_result = self.extract_part3_remark_to_text(pdf_rec, source_pdf_file, start_page_index)
        remark3_result['remark_word_file'] = None
        remark3_result['remark_pdf_file'] = None

        if pdf_rec[start_page_field] is None:
            pdf_rec[start_page_field] = max(0, remark3_result['start_page_index'])
                
        # Only convert to word if word parser is used as ONTOLO (6205) extract blank page from p172 to p205 from ONTOLO_朗濤-07422240319001RT.pdf               
        # and create error when convert pdf to word
        if pdf_rec['remark_parser_rt'] == REMARK_PARSER_WORD:
            if self.word_app is None:
                self.word_app = win32com.client.Dispatch("Word.Application")
        
            try:
                self.logger.info(f"Extract page from {remark3_result['start_page_index']+1} to {remark3_result['end_page_index']+1} to {remark_pdf_file}")
                extract_pages_from_pdf(source_pdf_file, remark_pdf_file, remark3_result['start_page_index'], remark3_result['end_page_index'])
                self.logger.info(f'Remark file [{remark_pdf_file}] is extracted successfully.')
                # False to make convert word not done
                convert_word_succeed = False
                for word_try_count in range(0,3):
                    try:
                        # convert pdf to text too.                    
                        pdf_file = self.get_rt_remark_pdf_file_location(pdf_rec)
                        doc = self.convert_pdf_to_word(remark_pdf_file, remark_word_file)                    
                        self.logger.info(f"Complete to generate remark word file [{remark_word_file}] from [{remark_pdf_file}]")

                        if doc is not None:
                            doc.Close()
                            doc = None
                            
                        convert_word_succeed = True
                        self.logger.info(f'Part 3 Remark word file [{remark_word_file}] is generated successfully.')
                    except Exception as err:
                        self.logger.error(f'err: {err}')
                        self.logger.error(f'trace: {traceback.format_exc()}')
                        self.logger.error(f'Error in retry count {word_try_count}')
                        
                    if convert_word_succeed:
                        break
                                            
            except Exception as err:
                self.logger.error(f'err: {err}')
                self.logger.error(f'trace: {traceback.format_exc()}')
                
            if not os.path.exists(remark_word_file):
                with open(remark_word_file[:-4] + 'no-payterm.txt', 'w') as file:
                    pass
                self.logger.error(f'No payment term word file {remark_word_file} is created.')
            else:
                self.logger.info(f'Payment term word file {remark_word_file} is created.')
                
            if not check_empty_str(remark_word_file):
                remark3_result['remark_word_file'] = remark_word_file    
                remark3_result['remark_pdf_file'] = remark_pdf_file    

        return remark3_result
    
    def read_para_text_info(self, bullet_text, para_text, line_indent_setting, paragraph=None):
        # no_of_space_for_tab kept no of space equaivalent to tab for visual debuging purpose        
        no_of_space_for_tab = 0
        result = {'no_of_space': None, 'tab_stops' : []}

        # no_of_space is for visual debuging purpose        
        if bullet_text == '':
            no_of_space = int(line_indent_setting['total'])  
        else:
            no_of_space = int(line_indent_setting['left'])

        tab_stops = []
        if paragraph is not None:
            try:
                # change range to Range
                for tab_stop in paragraph.Range.ParagraphFormat.TabStops:
                    # tab_stops.append(f"Position: {tab_stop.Position}, Alignment: {tab_stop.Alignment}")
                    tab_stops.append(tab_stop.Position)
            except Exception as err:
                self.logger.error(f'err: {err}')
                self.logger.error(f'trace: {traceback.format_exc()}')
            
            for index, char in enumerate(para_text):
                if char == '\t': 
                    if (index+1) <= len(tab_stops):
                        no_of_space_for_tab += tab_stops[index]
                    else:
                        no_of_space_for_tab += TAB_TO_SPACE_COUNT
                else:
                    break
              
        no_of_space = no_of_space + int(no_of_space_for_tab)

        result['no_of_space'] = no_of_space               
        result['tab_stops'] = tab_stops
        
        return result
    
    def decode_para_table_to_matrix(self, tables):
        table_str, row_str = '', ''
        result, tables_elem = {'matrix': None, 'table_str': None, 'row_count': None, 'col_count': None}, []
        for tbl in tables:
            rows = []
            row_str = ''
            for i in range(1, tbl.Rows.Count+1):
                row = []
                for j in range(1, tbl.Columns.Count+1):
                    cell_text = ''
                    # catch exception for vertical/hortizontal merge cell when refering the cell not exist 
                    try:
                        cell_text = tbl.Cell(i,j).Range.text
                        cell_text = cell_text.strip(TRIM_CHARS)
                        cell_text = re.sub(PATTERN_CLEAN_TABLE_STR_TO_SINGLE_SPACE, ' ', cell_text).strip()
                    except:
                        pass                        
                    row.append(cell_text)
                    row_str = ','.join([row_str, cell_text])
                rows.append(row)
            table_str = '|'.join([table_str, row_str])
            tables_elem.append(rows)
        
        result['matrix'] = tables_elem    
        result['table_str'] = table_str
        result['row_count'] = tbl.Rows.Count
        result['col_count'] = tbl.Columns.Count
        
        
        return result
    
    def resolve_bullet_a_false_para_text(self, bullet_text, para_text, dev_id, sales_manager):
        bullet_a_false = False
        search_bullet_a_false_para = self.search_regex_pattern(PATTERN_PARA_BULLET_A_FALSE_PARAS, [para_text], dev_id=dev_id, sales_manager=sales_manager)        
        if bullet_text == 'a':
            bullet_a_false = True
        elif bullet_text in ('A','A)') and (search_bullet_a_false_para['regex'] is not None):
            bullet_a_false = True

        if bullet_a_false:
            para_text = f'{bullet_text} {para_text.strip()}' 
            bullet_text = ''
                
        return bullet_a_false, bullet_text, para_text
    
    def detect_payment_plan_bullet(self, bullet_text, para_text, dev_id, sales_manager):
        search_p_payplan = self.search_regex_pattern(PATTERN_PARA_PAYMENT_PLAN, [para_text], dev_id=dev_id, sales_manager=sales_manager)            
        search_b_payplan = self.search_regex_pattern(PATTERN_PARA_BULLET_PAYMENT_PLANS, [bullet_text, para_text], dev_id=dev_id, sales_manager=sales_manager)
        if search_p_payplan['code'] is not None and search_b_payplan['code'] is not None:
            return search_b_payplan
        
        return {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
    
    def validate_next_level_for_roman_bullet(self, this_node, search_b_alpha_roman_common, search_b_roman, search_b_common_except):
        # handle for ontolo(6205)
        if (search_b_common_except['code'] is not None):
            return False

        # (b)   PARA_BC_06(2)
        # (c)   PARA_BC_06(3)
        #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)            
        
        return this_node.pattern['code'] == search_b_alpha_roman_common['code'] and \
            (search_b_roman['bullet_order'] == 1) and (len(this_node.children) == 0)

    def clean_and_update_para_bullet_id(self, root_node: AnyNode, dev_id, sales_manager):
        i = 1
        w = Walker()
        node: AnyNode = None
        for pre, _, node in RenderTree(root_node):                    
            bullet_id = ""
            bullet_id_related = []
            node.bullet_text = re.sub(TRIM_BULLET, "", node.bullet_text)
            node.date_regex_code, node.date_from, node.date_to = None, None, None
            
            stats = self.detect_node_lang(node)

            node.lang = stats[0]['lang'] if len(stats) > 0 else None
            node.score = stats[0]['avg_score'] if len(stats) > 0 else None
            node.child_count = len(node.children)
            
            for paragraph in node.paragraphs:
                # before_text = paragraph['text']
                paragraph['text'] = re.sub(PATTERN_REPLACE_MULTI_SPACE_TO_SINGLE_SPACE, ' ', paragraph['text'])
                # if paragraph['text'] != before_text:
                #     print('hello')
                    
            exit_para_for_met = False

            prev_text, pattern = '', ''
            for paragraph in node.paragraphs:
                if exit_para_for_met:
                    break
                try:
                    text_extract = f"{prev_text} {paragraph['text']}"
                    for pattern in PATTERN_PASP_DATE_RANGE:
                        match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                        if match is not None:
                            # node.date_from = match.group('date_from').strip()
                            # node.date_to = match.group('date_to').strip()
                            node.date_from = convert_full_date_format_to_datetime(match.group('date_from').strip(), pattern['date_format'])
                            node.date_to = convert_full_date_format_to_datetime(match.group('date_to').strip(), pattern['date_format'])
                            node.date_type = pattern['date_type']
                            node.date_regex_code = pattern['code']
                            exit_para_for_met = True
                            break

                    if node.date_regex_code is None:
                        for pattern in PATTERN_PASP_DATE_RANGE_INCL:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                # node.date_from = match.group('date_from').strip()
                                # node.date_to = match.group('date_to').strip()
                                node.date_from = convert_full_date_format_to_datetime(match.group('date_from').strip(), pattern['date_format'])
                                node.date_to = convert_full_date_format_to_datetime(match.group('date_to').strip(), pattern['date_format'])
                                node.date_type = pattern['date_type']
                                node.date_regex_code = pattern['code']
                                exit_para_for_met = True
                                break                    

                    if node.date_regex_code is None:
                        for pattern in PATTERN_PASP_DATE_BEFORE:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                if not check_empty_str(match.group('date_before').strip()):
                                    node.date_to = convert_full_date_format_to_datetime(match.group('date_before').strip(), pattern['date_format']) + timedelta(days=-1)
                                    # node.date_to = datetime.strftime(node.date_to, pattern['date_format'])
                                    # node.date_to = datetime.strftime(node.date_to, '%d %B %Y')
                                    node.date_type = pattern['date_type']                        
                                    node.date_regex_code = pattern['code']
                                    exit_para_for_met = True
                                break
                                        
                    if node.date_regex_code is None:
                        for pattern in PATTERN_PASP_DATE_BEFORE_INCL:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                node.date_to = convert_full_date_format_to_datetime(match.group('date_on_and_before').strip(), pattern['date_format'])
                                # node.date_to = datetime.strftime(node.date_to, pattern['date_format'])
                                # node.date_to = datetime.strftime(node.date_to, '%d %B %Y')
                                node.date_type = pattern['date_type']                        
                                node.date_regex_code = pattern['code']
                                exit_para_for_met = True
                                break
                                                                
                    if node.date_regex_code is None:
                        for pattern in PATTERN_PASP_DATE_ON_AND_AFTER:
                            match = re.search(pattern['regex'], text_extract, re.IGNORECASE)
                            if match is not None:
                                node.date_from = convert_full_date_format_to_datetime(match.group('date_on_and_after').strip(), pattern['date_format']) 
                                node.date_regex_code = pattern['code']
                                node.date_type = pattern['date_type']                        
                                exit_para_for_met = True
                                break
                except Exception as err:
                    self.logger.error(f'Error: {err}, text_extract: {text_extract}')
                    self.logger.error(f'Pattern: {pattern}')
                    self.logger.error(f'Traceback: {traceback.format_exc()}')
                                                
                    prev_text = paragraph['text']
                
            path = w.walk(root_node, node)
            for nodes in path:
                if type(nodes) is tuple:
                    for p_node in nodes:
                        if sales_manager not in [SALES_MANAGER_HENDERSON]:
                            bullet_text = re.sub(r"\.", "", p_node.bullet_text)
                            if p_node.depth == 1:
                                # replace (1) to 1 for first level bullet e.g. THE GRANDS(8965)
                                bullet_text = re.sub('[()]', '', bullet_text)
                        else:                            
                            bullet_text = p_node.bullet_text
                        match_appx = re.search('附錄', bullet_id)
                        if match_appx is not None:
                            bullet_id = f"{bullet_id}.{bullet_text}"

                        # hardcode for problem of panoharbour inconsistent format i.e. 8(e) but 7d                            
                        elif (dev_id == 8865) and (bullet_id=="8"):                            
                            bullet_id = f"{bullet_id}({bullet_text})"                              
                        else:                            
                            bullet_id = f"{bullet_id}{bullet_text}"
                        
                        if not check_empty_str(bullet_id):
                            bullet_id_related.append(bullet_id)                            
                elif type(nodes) is AnyNode:  
                    bullet_text = re.sub(r"\.", "", nodes.bullet_text)
                    bullet_id = f"{bullet_id}{bullet_text}"
                    if not check_empty_str(bullet_id):
                        bullet_id_related.append(bullet_id)                        
                                                

            node.bullet_id = bullet_id
            node.bullet_level = node.depth
            node.bullet_id_related = bullet_id_related
                    
            # print(f"{i}, {bullet_id}, {node.bullet_id}, {node.bullet_text}")
            i += 1
                    
    def field_selector(self, attrs):
        values = []
        for k, v in attrs:
            if k in ['bullet_id', 'bullet_level', 'bullet_text', 'bullet_order', 'children', 'date_from', 'date_to', 'date_type', 'date_regex_code', 'langs', 'lang', 'score', 'child_count']:
                values.append((k, v))
            elif k == 'bullet_id_related':
                remark_related_items = []
                for level, item in enumerate(v):
                    remark_related_items.append({'bullet_level': level+1, 'bullet_id': item})
                values.append(('remark_related_items', remark_related_items)) 
            elif k == 'pattern':
                values.append(('regex_code', v['code']))
            elif k =='paragraphs':                
                para_items = []
                for item in v:
                    data_type, data_type_regex_code, table_list, para_text = 'str', None, None, None
                    lang_code_1, lang_code_2, lang_score_1, lang_score_2 = None, None, None, None
                    if type(item) == dict:
                        if 'table_list' in item:
                            table_list = f"{item['table_list']}" if item['table_list'] is not None else None
                        if 'langs' in item:
                            if isinstance(item['langs'], list):
                                for i, lang in enumerate(item['langs']):
                                    if i == 0:
                                        lang_code_1, lang_score_1 = lang['lang'], lang['score']
                                    elif i == 1:
                                        lang_code_2, lang_score_2 = lang['lang'], lang['score']
                                        
                        para_text = item['text']                           
                    elif type(item) == str:
                        para_text = item

                    if para_text is not None:                        
                        match_json = re.search('"regex_code"', para_text)
                        if match_json is not None:
                            item_text_dict = json.loads(para_text)
                            para_text = f"{item_text_dict['table_dict']}"
                            data_type = 'list'
                            data_type_regex_code = item_text_dict['regex_code'] 
                                                        
                    para_items.append({'para_text': para_text, 'table_list': table_list, 
                                       'data_type': data_type, 'data_type_regex_code': data_type_regex_code,                                       
                                       'lang_code_1': lang_code_1, 'lang_score_1': lang_score_1,
                                       'lang_code_2': lang_code_2, 'lang_score_2': lang_score_2})                                      

                values.append(('para_items', para_items))
        
        return values

                    
    def export_para_data_to_dict(self, root_node):
        # exporter = DictExporter(attriter=lambda attrs: [(k, v) for k, v in attrs if k in ['bullet_id', 'bullet_text', 'bullet_order', 'text', 'paragraphs', 'pattern']])                    

        exporter = DictExporter(attriter=lambda attrs: self.field_selector(attrs))                    
        exported_data = exporter.export(root_node)
        return exported_data
    
    def export_para_data_to_json(self, root_node):
        
        # clear object which cannot be exported
        for node in PreOrderIter(root_node):
            # if hasattr(node, 'left_ident'):
            #     del node.left_ident
            # if hasattr(node, 'left_ident_from'):
            #     del node.left_ident_from
            # if hasattr(node, 'left_ident_to:'):
            #     del node.left_ident_to
            # if hasattr(node, 'indent:'):
            #     del node.indent  
            # if hasattr(node, 'first_line_indent:'):
            #     del node.first_line_indent
                
            if hasattr(node, 'pattern'):
                if 'match' in node.pattern:
                    del node.pattern['match']
        
        exporter = JsonExporter()
        exported_data = exporter.export(root_node)
        return exported_data
    
    def save_para_data_json_file(self, data, file_name):
        func_name = sys._getframe().f_code.co_name
        try:
            with open(file_name, 'w', encoding="utf-8") as file:
                file.write(data)
                file.close()           
        except Exception as error:
            self.logger.error(f'{func_name}:Error: {error}')
            self.logger.error(f'{func_name}:Traceback: {traceback.format_exc()}')   
    
    def read_para_data_json_to_tree(self, file_name):
        func_name = sys._getframe().f_code.co_name
        
        root_node = None
        try:
            importer = JsonImporter()        
            file_handle = open(file_name, 'r', encoding="utf-8")
            root_node = importer.read(file_handle)
        except Exception as error:
            self.logger.error(f'{func_name}:Error: {error}')
            self.logger.error(f'{func_name}:Traceback: {traceback.format_exc()}')               
        return root_node    
            
    def resolve_para_structure(self, doc_type, bullet_text, para_text, table_list, line_indent_setting, root_node, parent_node, this_node, dev_id=None, sales_manager=None, custom_next_level=False, force_roman_bullet=False, custom_level=0):
        func_name = sys._getframe().f_code.co_name

        para_item, left_indent_threshold, guess_bullet_text = None, 0, ''
        para_text_combine = f"{bullet_text} {para_text}".strip()
        
        this_first_line_indent, this_left_indent, this_indent = line_indent_setting['first_line'], line_indent_setting['left'], line_indent_setting['total']  
        search_b_payplan = self.detect_payment_plan_bullet(bullet_text, para_text, dev_id=dev_id, sales_manager=sales_manager)
        # search_b_firstlevel = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL, [bullet_text, para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_firstlevel = self.search_bullet_first_level([bullet_text, para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [bullet_text, para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_common_text_combine = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [para_text_combine], dev_id=dev_id, sales_manager=sales_manager)
        # add combine of bullet & paragraph text for false bullet matching
        search_b_common_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [bullet_text, para_text], search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
        search_b_common_except_text_combine = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [para_text_combine], search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
        
        search_b_symbol =  self.search_regex_pattern(PATTERN_PARA_BULLET_SYMBOLS, [bullet_text], dev_id=dev_id, sales_manager=sales_manager)
        # search_bullet_a_false_para = self.search_regex_pattern(PATTERN_PARA_BULLET_A_FALSE_PARAS, para_text)
        false_bullet_result = self.resolve_bullet_a_false_para_text(bullet_text, para_text, dev_id=dev_id, sales_manager=sales_manager)     
        # search_b_roman = self.search_regex_pattern(PATTERN_PARA_BULLET_ROMANS, [bullet_text, para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_roman = self.search_regex_pattern(PATTERN_PARA_BULLET_ROMANS, [f"{bullet_text.strip()} {para_text.strip()}"], dev_id=dev_id, sales_manager=sales_manager)
        search_b_alpha_roman_common = self.search_regex_pattern(PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS, [bullet_text, para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_notes = self.search_regex_pattern(PATTERN_PARA_NOTES, para_text, dev_id=dev_id, sales_manager=sales_manager)
        search_reset_bullet = {'code': None, 'regex': None}        
        
        # to prevent next level generation roman bullet for specific dev_id
        if f'{dev_id}' in DEV_ID_NO_ROMAN_AFTER_1ST_BULLET:
            if DEV_ID_NO_ROMAN_AFTER_1ST_BULLET[f'{dev_id}'] < len(root_node.children):
                search_b_roman = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
                
        if hasattr(this_node, 'paragraphs') and len(this_node.paragraphs) > 0:
            search_reset_bullet = self.search_regex_pattern(PATTERN_PARA_RESET_BULLET, [this_node.paragraphs[-1]['text']], re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
            # self.search_regex_pattern(PATTERN_PARA_RESET_BULLET, [para_text], re.IGNORECASE)

        if search_b_payplan['code'] is not None:
            search_b_common = search_b_payplan

        combine_para_text, clear_search = False, False
            
        # bullet Para_text   single	combine		
        # G)    XXX 	    	Y	        need reset search	can combine
        # A)	G) XXX	        Y	    Y	cannot reset search	cannot combine
        # 	    G) XXX	        Y	    Y	need reset search	can combine
        # this condition in same line and bullet_text = (a), para_text = (G)欄所指的... => don't clear search condition
        # 7. 	(a) (G)欄所指的支付條款包括售價的任何折扣
        # (G)欄 => bullet_text= '(G)', para_text='欄' or (G)欄 => bullet_text= '', para_text='(G) 欄' => clear search_common_match and combine bullet & para text 
        
         
        # if search_b_common_except['code'] is not None or search_b_common_except_text_combine['code'] is not None:
        #     clear_search = True  # e.g. (a)(G)欄 => bullet_text= '(a)', para_text='(G)欄'
        #     if search_b_common_except['code'] is not None and search_b_common_except_text_combine['code'] is not None and bullet_text.strip(TRIM_CHARS) != '' :
        #         clear_search = False    
        # 2024-02-13 testing the code for replace
        if search_b_common_except_text_combine['code'] is not None:
            clear_search = True        
                    
        # it is false bullet e.g. A 0.5 discount                
        if false_bullet_result[0]:
            clear_search = True               
                
        if clear_search:
            search_b_common = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
            search_b_roman = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
            bullet_text = ''
            para_text = para_text_combine            

        if (search_b_common_text_combine['force']):
            search_b_roman = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
            
        if force_roman_bullet or (search_b_roman['force']):
            search_b_common = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
            
        next_level = False
    
        # if bullet_text == '6.':
        #     print('hello')

# *** begin version 2 ****
#         if (search_b_roman['code'] is not None):
#             if (search_b_alpha_roman_common['code'] is not None):
#             # handle next level for the line
#             # (b)   PARA_BC_06(2)
#             # (c)   PARA_BC_06(3)
#             #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)
#                 if this_node.pattern['code'] == search_b_alpha_roman_common['code'] and\
#                     this_node.bullet_order != (search_b_alpha_roman_common['bullet_order'] - 1):
#                     search_b_common = search_b_roman                   
#                     next_level = True
#             elif this_node.pattern['code'] == search_b_roman['code']:
#             # handle next level for the line
#             # (iii)   PARA_BC_04(3)
#             # (iv)    PARA_BC_04(4)
#             # (v)     PARA_BC_06(9)  & PARA_BC_04(1)
#                 search_b_common = search_b_roman
#                 next_level = False
# *** end version 2 ****
        must_next_level = False
        
        # handle for pt 6 for henderson with a, b, c of tc and a,b,c of en pattern
        search_upper_bullet = False
        if search_reset_bullet['code'] is not None and search_b_common['bullet_order'] == 1:
            search_node = this_node
            found = False
            while search_node.depth >= 1:
                print(search_node.depth, search_node)
                if search_node.pattern['code_type'] == search_b_common['code_type']:
                    found = True
                    break
                search_node = search_node.parent
                
            if found:
                lang_stats = self.detect_node_lang(search_node.parent)
                print(lang_stats, search_node.parent)
                if len(lang_stats) > 0:
                    if lang_stats[0]['avg_score'] > 80 and lang_stats[0]['lang'] != 'en':
                        search_upper_bullet = True
                        parent_node = search_node.parent
                        parent_changed = True            
      
        search_previous_alpha_node = None
        if (search_upper_bullet): 
            pass
        # handling for this case
        # h) 'PARA_BC_05
        #   (i)       
        #   (ii) PARA_BC_04(2)
        # i) 'PARA_BC_05(1) & PARA_BC_08(alpha)
        
        # and not
        # h) 'PARA_BC_05
        # i) 'PARA_BC_05
        elif (search_b_roman['bullet_order'] == 1) and \
            not ((this_node.pattern['code_type'] == search_b_common['code_type']) and (this_node.pattern['bullet_order'] == search_b_common['bullet_order']-1)) and\
            ((this_node.pattern['code_type'] != search_b_common['code_type'] or this_node.pattern['code_type'] != search_b_roman['code_type'])):
            match_roman, match_alpha =  False, False                               
            for i in range(1, this_node.depth-1):
                parant_node_search = this_node.parent                
                match_roman = parant_node_search.pattern['code_type'] == search_b_roman['code_type'] and parant_node_search.pattern['bullet_order']==search_b_roman['bullet_order']-1
                match_alpha = parant_node_search.pattern['code_type'] == search_b_common['code_type'] and parant_node_search.pattern['bullet_order']==search_b_common['bullet_order']-1
                if match_roman:
                    search_b_common = search_b_roman
                    must_next_level= False                                                        
                    break
                elif match_alpha:
                    must_next_level= False                                                        
                    break
            
            if not match_roman and not match_alpha:
                must_next_level= True
                next_level = True                                                        
                if search_b_roman['bullet_order'] == 1:
                    search_b_common = search_b_roman  
                                                                          
        # either search_b_common or search_b_roman is first node i.e. bullet_order=1. it must be next level        
        # or search_b_common['code_type'][:8] == 'PARA_BPP') add for 8907 Bal residence for 7d.(a)(A)
        # or  (search_b_common['code_type'] is not None and search_b_common['code_type'][:8] == 'PARA_BPP')
        elif (this_node.pattern['code_type'] != search_b_common['code_type']) \
            and (search_b_common['bullet_order'] == 1 or search_b_roman['bullet_order'] == 1 ):
            # (7)   PARA_BC_03(7)
            # (8)   PARA_BC_06(8)
            #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)
                
            next_level = True                                          
            must_next_level = True
            if search_b_roman['bullet_order'] == 1:
                search_b_common = search_b_roman      
        elif (search_b_roman['code'] is not None) and search_b_alpha_roman_common['code'] is not None:
            # handle next level for the line
            # (b)   PARA_BC_06(2)
            # (c)   PARA_BC_06(3)
            #     (i)   PARA_BC_06(9)  & PARA_BC_04(1)
            if this_node.pattern['code'] == search_b_alpha_roman_common['code'] and\
                this_node.bullet_order != (search_b_alpha_roman_common['bullet_order'] - 1):
                search_b_common = search_b_roman                   
                next_level = True
            # handle next level for the line
            # a.   PARA_BC_07(2)
            # b.   PARA_BC_07(3)
            #     i)   PARA_BC_08(9)  & PARA_BC_05(1)
            elif this_node.pattern['code'] != search_b_alpha_roman_common['code'] and\
                (search_b_roman['bullet_order'] == 1) and (len(this_node.children) == 0):               
                search_b_common = search_b_roman
                next_level = True                              
            elif this_node.pattern['code'] == search_b_roman['code']:
                search_b_common = search_b_roman
                next_level = False
            # handle next level for the line
            # (iii)   PARA_BC_04(3)
            # (iv)    PARA_BC_04(4)
            # (v)     PARA_BC_06(9)  & PARA_BC_04(1)
        elif this_node.pattern['code'] is not None and search_b_roman['code'] is not None and this_node.pattern['code'] == search_b_roman['code']:            
            search_b_common = search_b_roman
            next_level = False                            
        # extract bullet from text
        # e.g. bullet_text = '', para_text = '(xxv) 270ġ⣑䎦慹⃒よẀ㫦妰∫ġ270-day Cash Payment Plan ĩ䄏ⓖ₡㷃6%) (6% discount from the Price)'                            
        if bullet_text.strip() == '' and search_b_common['code'] is not None:
            bullet_text = search_b_common['match'].group(0)
            para_text = para_text[search_b_common['match'].end(): ].strip()

        if search_b_roman['code'] is not None:
            if bullet_text[-1:] != ')' and search_b_roman['code'] in PATTERN_PARA_BULLET_ROMANS_CAN_MISS_BRACKET_CODES:
                bullet_text = f'{bullet_text})'
        # 24/2 not revolved here 
        resolve, bullet_text_new, para_text_new = self.resolve_bullet_a_false_para_text(bullet_text, para_text, dev_id=dev_id, sales_manager=sales_manager)
        if resolve:
            self.logger.info(f'False Bullet and Paragraph is resolved from {bullet_text} to {bullet_text_new} and {para_text} to {para_text_new} ')
            bullet_text = bullet_text_new 
            para_text = para_text_new
        elif (search_b_common) and (search_b_common['value_index'] == 1) and this_first_line_indent <= left_indent_threshold and \
            ((para_item is not None) and (para_item['left_ident_from'] <= this_left_indent <= para_item['left_ident_to'])):
            # handle the following case
            # [001] [(1) ]-14.75/ 17.65                 | (5)  付款辦法 - 歡迎選
            # [025] [    ] -0.50/ 17.80                 | (A1) 現金付款計劃 - 90天成交                
            next_level = True

            bullet_text = search_b_payplan['match'].group('pay_plan')
            para_text = para_text[search_b_payplan['match'].end(): ].strip()
        # elif (search_b_payplan['code'] is not None) and (search_p_payplan['code'] is not None):
        #     bullet_text = search_b_payplan['match'].group('pay_plan')
        #     para_text = para_text[search_b_payplan['match'].end(): ].strip()
        # before node is Part 3 Remark
        # and next line with bullet
        # elif (this_node==root_node) and bullet_text != '':
        elif (len(this_node.children) == 0) and (self.payment_plan_bullet_count == 0) and (search_b_payplan['code'] is not None):
            self.payment_plan_bullet_count += 1
            self.payment_plan_depth = this_node.depth + 1
            next_level = True
            must_next_level = True
        elif (search_b_common['code'] is not None) and (search_b_common['bullet_order'] == 1):
            next_level = True
        elif (this_node.pattern['code']==search_b_common['code'] and ('bullet_order' in this_node.pattern) and (this_node.pattern['bullet_order']==search_b_common['bullet_order']-1)):
            next_level = True
            must_next_level = True
        # handle for after the rain 7(c)(vii) (1) to (4) but 7(c)(viii) from (5) to (8) e.g. AFTER THE RAIN (ATR)_雨後-77194240224002RT.pdf
        # this_node.parent = 7(c), this_node.parent.children[0]=7(c)(vii), this_node.parent.children[0].children[0]=7(c)(vii)(1)
        elif dev_id in PATTERN_DEV_ID_FIRST_BULLET_NOT_START_FROM_ONE_BUT_SIMILAR_WITH_PREVIOUS_NODE and\
            (this_node.depth >= 3) and ((len(this_node.parent.children)-2) >=1) and (len(this_node.parent.children[len(this_node.parent.children)-2].children) >=1) and\
            (this_node.parent.children[len(this_node.parent.children)-2].children[0].pattern['code_type'] == search_b_common['code_type']):           
            next_level = True
            must_next_level = True                
        elif (this_node.is_root):
            next_level = True
    
        if bullet_text != '':

            
            # if doc_type == DOC_TYPE_TRANSACTIONS:

            if bullet_text == '(c)' and this_node.parent.bullet_text == '7.':
                print('hello')
            # move up tree to find parent if this node ident (6.4) > comming indent and this node bullet format not same with comming node               
            # e.g
            # (xxiii)	120ġ⣑䎦慹⃒よẀ㫦妰∫ġ120
            #           ....
            #  (xxv) 270ġ⣑䎦慹⃒よẀ㫦妰∫ġ270-day Cas
            # existing node indent (34.65) larger than detected (e.g. 17.3)            
            # this_node.depth >= 3 for KOKO HILLS_1-95049231201001RT_remark.docx
            # (xxix) level 3
            #   (d) level 2
            
            parent_changed = False
            
            search_upper_parent_in_tree = ((this_node.indent > this_indent) or this_node.depth >= 3)
            
            # if custom_next_level== True, pass by any trace up or down to tree
            # e.g. KT MARINA 1_啟德海灣 1_PHASE 1 (dev_id:9066)
            #  (h)	「星級發展商 FANS 折扣...
            #        (i)	於簽署臨時合約...  <- it should be next level instead
            #        (ii)	於簽署臨時合約時已
            #        (iii)  於簽署臨時合
            #  (j)	「提前付清樓價現金回贈」 “Early ...
            # 
            if (not custom_next_level) and (not must_next_level) and search_upper_parent_in_tree:
                # for VICTORIA COAST (9025) for wrong generation of  7(e)(7)(f) instead of 7(f) at teh same level of 7(e) VICTORIA COAST-87960231024001RT_remark.pdf
                if (dev_id in DEV_ID_SEARCH_UPPER_BULLET_IF_NOT_SEQ) and (this_node.pattern['code_type'] == search_b_common['code_type']) and (this_node.pattern['bullet_order'] != (search_b_common['bullet_order']-1)):
                    search_node = this_node.parent
                    while (search_node.depth >= 1):
                        if (search_node.pattern['code_type'] == search_b_common['code_type']) and (search_node.pattern['bullet_order'] == (search_b_common['bullet_order']-1)) :
                            parent_node = search_node.parent
                            parent_changed = True
                            search_upper_parent_in_tree = False
                            next_level = False
                            break                                    
                        search_node = search_node.parent                                            
                elif (this_node.pattern['code_type'] != search_b_common['code_type']):
                    search_node = this_node.parent
                    for i in range(0, 9):    
                        # if none or first level i.e. 1. 2. 3. but not in same pattern e.g. 1. vs b)
                        if (search_node is None) or (search_node.depth == 1 and (search_node.pattern['code'] != search_b_common['code'])):
                            break

                        # this is for (iv) to (v)  as (v) is alpha bullet and roman bullet                            
                        # (iv)
                        #     (1)
                        #     (2)
                        #     (3)
                        # (v)                             
                        if (search_node.pattern['code'] == search_b_roman['code']) and search_b_roman['bullet_order'] > search_node.pattern['bullet_order']:
                            # correct bullet searched
                            search_b_common = search_b_roman
                            parent_node = search_node.parent
                            # prevent set parent in next comming line
                            # parent_node = this_node
                            parent_changed = True
                            search_upper_parent_in_tree = False
                            next_level = False
                            break                                    
                                                                                        
                        # if (search_node.indent <= this_indent) or (search_node.pattern['reason'] == search_b_common['reason']):
                        # indent only apply bullet_text not empty
                        if ((search_node.indent <= this_indent) and (len(bullet_text) == 0) and (search_b_firstlevel['code'] is None)) or \
                            ((search_node.pattern is not None) and (search_node.pattern['code_type'] == search_b_common['code_type'])):
                            parent_node = search_node.parent
                            parent_changed = True
                            break

                        search_node = search_node.parent
                              
            bullet_order = search_b_common['bullet_order'] if 'bullet_order' in search_b_common else -1
            # old_bullet_text = bullet_text
            bullet_text = re.sub(TRIM_BULLET, "", bullet_text)
            # if old_bullet_text != bullet_text:
            #     print('hello')
            para_item = {
                'bullet_text': bullet_text, 
                'bullet_order': bullet_order,
                'paragraphs': [], 
                'first_line_indent': this_first_line_indent, 
                'left_ident': this_left_indent,
                'left_ident_from': this_left_indent - self.indent_threhold,
                'left_ident_to': this_left_indent + self.indent_threhold,
                'indent': this_indent,
                'pattern': search_b_common 
            }
            
            if custom_level > 0:
                search_node = root_node
                while search_node is not None:
                    if search_node.depth == (custom_level-1) or (search_node.children == 0):
                        parent_node = search_node
                        break
                    
                    last_node_index = len(search_node.children) - 1
                    search_node = search_node.children[last_node_index]                    
            # if set as custom_next_level -> passby all upward search:                   
            elif (custom_next_level):
                parent_node = this_node
            elif (not parent_changed) and \
                (this_node is not None) and (this_node.pattern['code'] is not None) and (this_node.pattern['code_type'] == search_b_common['code_type']):
            #  this node : alpha -> number vs search_b_common -> alpha -> number in consective sequence               
                if this_node.bullet_order == (bullet_order-1):
                    parent_node = this_node.parent
            # pattern code between this node and previous node not the same
            # e.g. KOKO MARE_3B-15294231229001RT_remark.docx -> 6. vs b.                                
            elif (not parent_changed) and \
                ((next_level) or (not search_upper_parent_in_tree)) :
                parent_node = this_node
            # for ST. GEORGE'S MANSIONS-67206231211001RT_remark.pdf                
            # need to check 2024/01/26
            elif (search_b_symbol['code'] is not None) and (search_b_symbol['code'] != this_node.pattern['code']) and this_indent > this_node.indent:
                parent_node = this_node                                    
            this_node = AnyNode(**para_item, parent=parent_node)
            # reset payment_plan_dept & bullet_count for 8907_BAL RESIDENCE
            if this_node.depth < self.payment_plan_depth:
                self.payment_plan_depth = 0
                self.payment_plan_bullet_count = 0
            
        # if doc_type == DOC_TYPE_TRANSACTIONS:
        #     # split (a) \t(G)欄所指的支付條款包括售價的任何折扣，及就該項購買而連帶的贈 into (a) and (G) 欄所指的支付條款包
        #     search_bullet_in_str =  self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [para_text])
        #     if search_bullet_in_str['code'] is not None and this_node.depth in (1,2) and \
        #         ((not check_empty_str(this_node.bullet_text) and this_node.bullet_text in ('7.')) or \
        #         (not check_empty_str(this_node.parent.bullet_text) and this_node.parent.bullet_text in ('7.'))):
                
        #         # if (this_node.bullet_order == 1) and (this_node.parent.bullet_order == 7)                     
        #         bullet_text = search_bullet_in_str['match'].group(0)
        #         para_text = para_text[search_bullet_in_str['match'].end():]
        #         parent_node = this_node
        #         bullet_order = search_bullet_in_str['bullet_order'] if 'bullet_order' in search_b_common else None
          
        #         para_item = {
        #             'bullet_text': bullet_text,
        #             'bullet_order': bullet_order,
        #             'paragraphs': [], 
        #             'first_line_indent': this_first_line_indent, 
        #             'left_ident': this_left_indent,
        #             'left_ident_from': this_left_indent - self.indent_threhold,
        #             'left_ident_to': this_left_indent + self.indent_threhold,
        #             'indent': this_indent,
        #             'pattern': search_bullet_in_str 
        #         }
        #         this_node = AnyNode(**para_item, parent=parent_node) 
            
        # table_list can be list of list but para_text is empty
        para_text = para_text.strip()
        if (len(para_text) > 0) or (table_list is not None):
            self.add_text_to_paragraphs(this_node, para_text, table_list, this_left_indent )
            # langs = self.detect_lang(para_text)
            # para_row = {"text": para_text, "table_list": table_list, "left_indent": this_left_indent, 'langs': langs} 
            # this_node.paragraphs.append(para_row)
            
        elif (table_list is not None):
            self.logger.warn(f'**** tablelist is {table_list}')
        # if not (this_node.left_ident_from <= this_left_indent <= this_node.left_ident_to):
        #     self.logger.warn(f"left_indent threshold exceed limit [{this_node.left_ident_from} <= {this_left_indent}<= {this_node.left_ident_to}] Need to inspect {para_row} contain specific case")

        return parent_node, this_node
    
    def resolve_bullet_begin(self, p_para_text, dev_id=None, sales_manager=None):
        p_bullet_text = ''
        search_b_common_para_text_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [p_para_text], dev_id=dev_id, sales_manager=sales_manager) 
        search_b_common_para_text = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [p_para_text], dev_id=dev_id, sales_manager=sales_manager)
        if p_bullet_text.strip() == '' and search_b_common_para_text['code'] is not None and search_b_common_para_text_except['code'] is None:
            p_bullet_text = p_para_text[:search_b_common_para_text['match'].end()].strip(TRIM_CHARS)
            p_para_text = p_para_text[search_b_common_para_text['match'].end(): ].strip(TRIM_CHARS)

        return p_bullet_text, p_para_text    
    
    def resolve_bullet_inside(self, para_text, dev_id=None, sales_manager=None):
        # change bullet = (v), para = (a) 優越置業一按貸款 (「第一按揭貸款」) Supreme 
        search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_common_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [para_text], dev_id=dev_id, sales_manager=sales_manager)
        search_b_next_line = self.search_regex_pattern(PATTERN_PARA_BULLET_NEXT_LINE, [para_text], dev_id=dev_id, sales_manager=sales_manager)
        
        # if search_b_common_except['code'] is not None:
        #     # handle for (4)	(A) 	120 天現金付款計劃 for High Park 1 (9265)
        #     if search_b_common_except['match'].start() > 0:
        #           search_b_common_except['code'] = None
                  
        prev_para_text, bullet_text, next_para_text = '', '', ''
        # resolved bullet shold not contain except case specified
        if search_b_common['code'] is not None and search_b_common_except['code'] is None:
            bullet_text = para_text[search_b_common['match'].start(): search_b_common['match'].end()].strip(TRIM_CHARS)
            next_para_text = para_text[search_b_common['match'].end(): ].strip(TRIM_CHARS)
        elif search_b_next_line['code'] is not None:
            prev_para_text = para_text[:search_b_next_line['match'].start('bullet_text')].strip(TRIM_CHARS)
            bullet_text = para_text[search_b_next_line['match'].start('bullet_text'): search_b_next_line['match'].end('bullet_text')].strip(TRIM_CHARS)
            next_para_text = para_text[search_b_next_line['match'].end('bullet_text'): ].strip(TRIM_CHARS)
        return prev_para_text, bullet_text, next_para_text
    
    def add_text_to_paragraphs(self, node, para_text, table_list=None, left_indent=None):
        langs = self.detect_lang(para_text)
        para_row = {"text": para_text, "table_list": table_list, "left_indent": left_indent, 'langs': langs} 
        node.paragraphs.append(para_row)
        
    def search_bullet_first_level(self, texts, dev_id=None, sales_manager=None):
        search_b_firstlevel = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL, texts, dev_id=dev_id, sales_manager=sales_manager)
        search_b_firstlevel_except = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL_EXCEPT, texts, dev_id=dev_id, sales_manager=sales_manager)
        
        if search_b_firstlevel_except['code'] is not None:
            search_b_firstlevel = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
            
        return search_b_firstlevel
        
    def convert_word_para_tree(self, doc, doc_type, dev_id=None, sales_manager=None, dev_doc_id=None):
        func_name = sys._getframe().f_code.co_name
        
        para_item, para_items, bullet_texts = None, [], []
        last_non_empty_para_text, para_text = '', ''
        left_indent_threshold = 0
        skip_table = False
        root_node, parent_node, this_node = None, None, None
        self.payment_plan_bullet_count = 0
        self.skip_bullet_not_expand_begin = False
        self.correct_bullet_occurences = {}
        
        self.this_table_id = 0
        try:   

            for row_index, paragraph in enumerate(doc.Paragraphs):

                if len(para_text.strip()) > 0:
                    last_non_empty_para_text = para_text.strip()
                bullet_text = (paragraph.Range.ListFormat.ListString).strip()
                para_text = (paragraph.Range.Text).strip()
                table_info = {'matrix': None}
                
                # if row_index in [279]:
                #     print('hello')
                    
                # proceed_replace logic to handle replace wrong pattern for same pattern e.g. 360 先住後付付款計劃 F: 依照售價加5.5% (照售價的105.5%) in AFTER THE RAIN (ATR)_雨後-77194240224002RT.pdf                   
                # only record first match only in this case
                search_pattern_replace = self.search_regex_pattern(PATTERN_REPLACE_WRONG_PARA_TEXT_BULLET, para_text, search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
                proceed_replace = True
                if 'occurence_position' in search_pattern_replace:
                    self.correct_bullet_occurences[ search_pattern_replace['code'] ] = self.correct_bullet_occurences[ search_pattern_replace['code'] ] + 1 if search_pattern_replace['code'] in self.correct_bullet_occurences else 1
                    if self.correct_bullet_occurences[ search_pattern_replace['code'] ] != search_pattern_replace['occurence_position']:
                        proceed_replace = False
                if (proceed_replace) and (search_pattern_replace['code'] is not None):
                    if search_pattern_replace['action_field'] == ACTION_FIELD_PARA_TEXT:
                        para_text = f"{para_text[:search_pattern_replace['match'].start()]}{search_pattern_replace['replace']}{para_text[search_pattern_replace['match'].end():]}"
                    elif search_pattern_replace['action_field'] == ACTION_FIELD_BULLET_TEXT:
                        bullet_text = search_pattern_replace['replace']
                    elif search_pattern_replace['action_field'] == ACTION_RESET_BULLET:
                        reset_bullet = False
                        if 'regex_prev_para_text' in search_pattern_replace:
                            match = re.search(search_pattern_replace['regex_prev_para_text'], last_non_empty_para_text)
                            if match is not None:  # retry twice as first execution without event
                                reset_bullet = True
                        if 'this_node_bullet_text' in search_pattern_replace:
                            match = re.search(search_pattern_replace['this_node_bullet_text'], this_node.bullet_text)
                            if match is not None:  # retry twice as first execution without event
                                reset_bullet = True
                            
                        if reset_bullet:
                            # need to apply twice to work                                
                            paragraph.Range.ListFormat.ApplyListTemplate(paragraph.Range.ListFormat.ListTemplate, False)
                            paragraph.Range.ListFormat.ApplyListTemplate(paragraph.Range.ListFormat.ListTemplate, False)
                            # read bullet text again
                            bullet_text = (paragraph.Range.ListFormat.ListString).strip()

                line_indent_setting = {}
                line_indent_setting['first_line'] = round(paragraph.FirstLineIndent, 2)
                line_indent_setting['left'] = round(paragraph.LeftIndent, 2)                
                line_indent_setting['total'] = round(paragraph.FirstLineIndent+paragraph.LeftIndent, 2)
                        
                this_first_line_indent, this_left_indent, this_indent = \
                    line_indent_setting['first_line'], line_indent_setting['left'], line_indent_setting['total']

                if row_index == 0:
                    # normally start with Part 3 : Remarks without bullet
                    if bullet_text == '':
                        root_item = { 
                                'bullet_order': -1,
                                'bullet_text': bullet_text, 'paragraphs': [{'text': para_text, 'table_list': None}], \
                                'first_line_indent':this_first_line_indent, 'left_indent': this_left_indent, 'indent': this_indent, \
                                'pattern': {'code': None, 'code_type': None, 'bullet_order': -1, 'force': False}
                            }
                        root_node = AnyNode(**root_item)
                        parent_node = root_node
                        this_node = root_node
                        continue
                    else:
                        # IN ONE_瑜一_PHASE IB-82100230529001RT_remark.docx with Part 3 Remark and pt 1-6
                        # Dummy create Part 3: Remark as Root and proceed pt 7 handling
                        root_item = { 
                                'bullet_order': -1,
                                'bullet_text': '', 'paragraphs': [{'text': PARA_PART3_REMARK, 'table_list': None}], \
                                'first_line_indent':this_first_line_indent, 'left_indent': this_left_indent, 'indent': this_indent, \
                                'pattern': {'code': None, 'code_type': None, 'bullet_order': -1, 'force': False}
                            }
                        root_node = AnyNode(**root_item)
                        parent_node = root_node
                        this_node = root_node
                # else:


                if check_empty_str(bullet_text) and check_empty_str(para_text):
                    continue
                 
                para_info = self.read_para_text_info(bullet_text, para_text, line_indent_setting, paragraph)
                is_table_w_term = False
                tables = paragraph.Range.Tables
                if tables.Count > 0: # not sure how to reference is changed fromn one tble to two table
                    is_table_wo_term = True
                    if tables[0].id is not None:
                        # as tables[0].id is string , convert to string for comparation
                        if tables[0].id == str(self.this_table_id):
                            continue
                        else:
                            self.this_table_id += 1
                            tables[0].id = self.this_table_id
                            table_info = self.decode_para_table_to_matrix(tables)
                            self.previous_table_info = table_info
                        
                    # as the first line of table may not contain bullet, check next 2 cell have bullet pattern
                    if len(table_info['matrix'][0]) > 1 and len(table_info['matrix'][0][0]) > 1:
                        for i in range(0, min(table_info['row_count'], 10)):
                            guess_bullet_text = table_info['matrix'][0][i][0]
                            guess_para_text = table_info['matrix'][0][i][1]
                            
                            search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [guess_bullet_text, guess_para_text], dev_id=dev_id, sales_manager=sales_manager)
                            search_b_common_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [guess_bullet_text, guess_para_text], dev_id=dev_id, sales_manager=sales_manager)
                            if search_b_common['code'] is not None and search_b_common_except['code'] is None:
                                is_table_w_term = True
                                self.previous_table_info = table_info
                                break
                    else:
                        self.previous_table_info = table_info                        
                        continue
                    
                    self.previous_table_info = table_info                   
                else:
                    self.previous_table_info = None
                    
                if tables.Count == 0:
                    self.log_msg(f"[{str(row_index).zfill(3)}] [{str(bullet_text + '    ')[:-3]}]{'   {0:.2f}'.format(line_indent_setting['first_line'])[-6:]}/{'    {0:.2f}'.format(line_indent_setting['left'])[-6:]}{' '*para_info['no_of_space']}| {bullet_text + ' ' if bullet_text != '' else bullet_text}{para_text.strip()}")
                else:
                    self.log_msg(f"[{str(row_index).zfill(3)}] [{str(bullet_text + '    ')[:-3]}]{'   {0:.2f}'.format(line_indent_setting['first_line'])[-6:]}/{'    {0:.2f}'.format(line_indent_setting['left'])[-6:]}{' '*para_info['no_of_space']}| {bullet_text + ' ' if bullet_text != '' else bullet_text}")
                    self.log_msg(table_info['matrix'], level='table')
                
                process_items = []
                if (tables.Count > 0 )and (not is_table_w_term):
                    process_item = {'bullet_text': '', 'para_text': table_info['table_str'], 'table_list': table_info['matrix']}
                    process_items.append(process_item)

                elif is_table_w_term:
                    for table in table_info['matrix']:
                        for row in table:
                            if len(row) > 2 or len(row[0]) >= 5:
                                bullet_text = ""
                                para_text = "\t".join([re.sub("[\x07 ]+", " ", row[i]) for i in range(0, len(row))])    
                            else:                                
                                bullet_text = row[0]
                                bullet_text= re.sub("[\r\x07]", "", bullet_text)
                                para_text = " ".join([row[i] for i in range(1, len(row))])
                                
                            process_item = {'bullet_text': bullet_text, 'para_text': para_text}
                            process_items.append(process_item)
                    # clear table_info as information already parsed and no need keep in db for storage issue                             
                    table_info = {'matrix': None}
                else:
                    bullet_text= re.sub("[\r\x07]", "", bullet_text)
                    process_item = {'bullet_text': bullet_text, 'para_text': para_text}
                    process_items.append(process_item) 
                               
                if len(process_items) > 0:
                    for process_item in process_items:
                        p_para_text, p_bullet_text = process_item['para_text'], process_item['bullet_text']

                        # finished to skip to expand bullet inside if specific defined pattern is matched                        
                        if self.skip_bullet_not_expand_begin:
                            search_hld_bullet_not_expand_end = self.search_regex_pattern(PATTERN_HENDERSON_NOT_EXPAND_END, f'{p_bullet_text} {p_para_text}'.strip(), search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
                            if 'replace' in search_hld_bullet_not_expand_end:
                                p_para_text = f"{p_para_text[:search_hld_bullet_not_expand_end['match'].start()]}{search_hld_bullet_not_expand_end['replace']}{p_para_text[search_hld_bullet_not_expand_end['match'].end():]}"
                                
                            if search_hld_bullet_not_expand_end['code'] is not None:
                                self.skip_bullet_not_expand_begin = False
                            else:
                                temp_para_text = f'{p_bullet_text.strip(TRIM_CHARS)} {p_para_text.strip(TRIM_CHARS)}'.strip(TRIM_CHARS)
                                self.add_text_to_paragraphs(this_node, temp_para_text, None, this_left_indent)
                                # proceed with next loop
                                continue
                            
                        p_table_list = process_item['table_list'] if 'table_list' in process_item else None
                        is_false_bullet, bullet_text_new, para_text_new = self.resolve_bullet_a_false_para_text(p_bullet_text, p_para_text, dev_id=dev_id, sales_manager=sales_manager)
                        if is_false_bullet:
                            self.logger.info(f'False Bullet and Paragraph is resolved from {p_bullet_text} to {bullet_text_new} and {p_para_text} to {para_text_new} ')
                            p_bullet_text = bullet_text_new 
                            p_para_text = para_text_new
                        
                        # ? return this node ? parent node
                        # search_b_firstlevel = self.search_regex_pattern(PATTERN_PARA_BULLET_1ST_LEVEL, [p_bullet_text, p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_firstlevel = self.search_bullet_first_level([p_bullet_text, p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_common = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS, [p_bullet_text, p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_alpha_roman_common = self.search_regex_pattern(PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS, [p_bullet_text, p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_roman = self.search_regex_pattern(PATTERN_PARA_BULLET_ROMANS, [p_bullet_text, p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                        search_b_common_except = self.search_regex_pattern(PATTERN_PARA_BULLET_COMMONS_EXCEPT, [f"{p_bullet_text} {p_para_text}".strip()], dev_id=dev_id, sales_manager=sales_manager)
                        # handle first level here for 1. 2. 3. and etc here only
                        if search_b_firstlevel['code'] is not None:
                            no_of_children_in_root_node = len(root_node.children)
                            if no_of_children_in_root_node > 0:
                                last_bfl_node = root_node.children[no_of_children_in_root_node-1]
                                # for same first bullet order (for dev_id 6365 Gran Hoom) and next bullet order
                                if ((search_b_common['code_type'] == last_bfl_node.pattern['code_type']) and (int((search_b_firstlevel['bullet_order']-last_bfl_node.pattern['bullet_order'])) in (0, 1))) or\
                                    (search_b_firstlevel['code'][-4:] == 'APPX'):
                                # 2024/2/8 kenneth lo code code to code_type for 6365 case of 1. and 7 are same bullet code type
                                # if (search_b_firstlevel['code'] is not None) and (search_b_common['code'] == last_bfl_node.pattern['code']) and (last_bfl_node.pattern['bullet_order'] == (search_b_firstlevel['bullet_order']-1)):
                                    # if p_bullet_text is empty str, search_b_firstlevel come from p_para_text
                                    if len(p_bullet_text.strip()) == 0:
                                        p_bullet_text = search_b_firstlevel['match'].group(0)
                                        p_para_text = p_para_text[search_b_firstlevel['match'].end(0):].strip()

                                    # this_first_line_indent, this_left_indent, this_indent = round(paragraph.FirstLineIndent, 2), round(paragraph.LeftIndent, 2), round(paragraph.FirstLineIndent+paragraph.LeftIndent, 2)                       
                                    
                                    bullet_order = search_b_common['bullet_order'] if 'bullet_order' in search_b_common else None
                                    para_item = {
                                        'bullet_text': p_bullet_text, 
                                        'bullet_order': bullet_order,
                                        'paragraphs': [], 
                                        'first_line_indent': this_first_line_indent, 
                                        'left_ident': this_left_indent,
                                        'left_ident_from': this_left_indent - self.indent_threhold,
                                        'left_ident_to': this_left_indent + self.indent_threhold,
                                        'indent': this_indent,
                                        'pattern': search_b_common 
                                    }
                                    parent_node = root_node
                                    this_node = AnyNode(**para_item, parent=parent_node)
                                    p_bullet_text = ''
                        
                        if p_bullet_text.strip() == '' and not is_false_bullet:
                            p_bullet_text, p_para_text = self.resolve_bullet_begin(p_para_text, dev_id=dev_id, sales_manager=sales_manager)

                        search_p_bullet_a_true =  self.search_regex_pattern(PATTERN_PARA_BULLET_A_TRUE_PARAS, [p_para_text], 1, dev_id=dev_id, sales_manager=sales_manager)
                        para_dicts = []
                        search_bullet = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1, 'force': False}
                        if (search_b_common_except['code'] is None):
                            if this_node.pattern['code'] in PATTERN_PARA_BULLET_ROMANS_INSIDE_CODES:
                                search_bullet = self.search_regex_pattern(PATTERN_PARA_BULLET_ROMANS_INSIDE, [p_para_text], dev_id=dev_id, sales_manager=sales_manager)
                            elif not is_false_bullet:                            
                                # search_bullet = {'code': None, 'code_type': None, 'regex': None, 'match': None, 'value_index': None, 'value_matched': None, 'bullet_order': -1}
                                search_bullet = self.search_regex_pattern(PATTERN_PARA_BULLET_ALPHA_ROMAN_COMMONS_INSIDE, [p_para_text], dev_id=dev_id, sales_manager=sales_manager)                            

                        if search_p_bullet_a_true['code'] is not None:
                            para_dict = {'bullet_text': p_bullet_text, 'para_text': ''}
                            para_dict['para_text'] = p_para_text[ :search_p_bullet_a_true['match'].start(1)]
                            para_dicts.append(para_dict)
                            para_dict = {'bullet_text': '', 'para_text': ''}
                            para_dict['bullet_text'] = p_para_text[search_p_bullet_a_true['match'].start(1):search_p_bullet_a_true['match'].end(1)]                        
                            para_dict['para_text'] = p_para_text[search_p_bullet_a_true['match'].end(1):]                        
                            para_dicts.append(para_dict)
                        elif is_false_bullet:
                            para_dict = {'bullet_text': p_bullet_text, 'para_text': p_para_text}
                            para_dicts.append(para_dict)                                                        
                        else:
                            
                            # handle the following case
                            #  (c)
                            #      (i)(A) here ***
                            next_level_for_roman_bullet = self.validate_next_level_for_roman_bullet(this_node, search_b_alpha_roman_common, search_b_roman, search_b_common_except)                           
                            if next_level_for_roman_bullet:
                                # if (i) is not resolved in bullet, extract it to p_bullet_text
                                if len(p_bullet_text.strip(TRIM_CHARS)) == 0 and search_b_roman['bullet_order'] == 1:
                                    p_bullet_text = p_para_text[:search_b_roman['match'].end()]  
                                    p_para_text = p_para_text[search_b_roman['match'].end(): ].strip(TRIM_CHARS)                            
                            
                            prev_para_text, next_bullet_text, next_para_text = self.resolve_bullet_inside(p_para_text, dev_id=dev_id, sales_manager=sales_manager)
                            # resolve duplicate bullet issue in Bal Residence (dev_id : 8907)
                            if prev_para_text == '' and re.sub(r'[\(\)]+', '', next_bullet_text) in p_bullet_text:
                                next_bullet_text, next_para_text = '', ''
                            
                            if (len(p_bullet_text) > 0 and len(next_bullet_text) > 0) or (len(prev_para_text) > 0 and len(next_para_text) > 0):
# (len(prev_para_text) > 0 and len(next_para_text) > 0) for sino (Grand Victoria)
#  p_bullet_text=''   p_bullet_text='90% of Transaction Price being balance of Transaction Price shall be paid within 14 days after the date of written notification to the Purchaser that the Vendor is in a position validly to assign the residential property in the Phase to the Purchaser. (C)建築期付款計劃 Stage Payment Plan   (照售價減3.5%) (3.5% discount on the Price) (Applicable to PASP dated  on or after 13 March 2022) (只適用於臨時買賣合約日期為2022年3月13日當日或之後)'                             
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': prev_para_text}                                                                
                                para_dicts.append(para_dict)
                                para_dict = {'bullet_text': next_bullet_text, 'para_text': next_para_text}
                                para_dicts.append(para_dict)
                            elif next_level_for_roman_bullet:
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': ''}
                                para_dicts.append(para_dict)
                                para_dict = {'bullet_text': '', 'para_text': p_para_text}
                                para_dicts.append(para_dict)                                
                            elif (search_bullet['code'] is not None) and ('bullet_order' in this_node.pattern) and (search_bullet['code'] == this_node.pattern['code']) and (search_bullet['bullet_order'] - 1 == this_node.pattern['bullet_order']):
                            # handle point 6 in henderson
                            # (b)	where that vendor is an individual, the person is  	(i)	a parent, spouse or child of that vendor; or                                
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': p_para_text[: search_bullet['match'].start()].strip()}
                                para_dicts.append(para_dict)
                                para_dict = {'bullet_text': p_para_text[search_bullet['match'].start(): search_bullet['match'].end()].strip(),
                                                'para_text': p_para_text[search_bullet['match'].end(): ].strip()}                                
                                para_dicts.append(para_dict)                            
                            else:        
                            # no bullet in the first of para_text, add directly e.g
                            #   bullet = '1.', para = 關於臨時買賣合約的資料(即(A), (
                            #   bullet = '', para = Information on the PASPs (i.e. columns (A), (D),                                                         
                                para_dict = {'bullet_text': p_bullet_text, 'para_text': p_para_text }                            
                                para_dicts.append(para_dict)            
                            
                        for para_dict in para_dicts:
                            para_dict['table_list'] = table_info['matrix'] if table_info['matrix'] is not None else None
                            
                            match_custom_next_level =self.search_regex_pattern(PATTERN_BULLET_CUSTOM_NEXT_LEVEL, para_dict['para_text'], dev_id=dev_id, sales_manager=sales_manager)
                            custom_next_level, force_roman_bullet = False, False
                            if dev_id == 6345:
                                if this_node.bullet_text == '(h)' and para_dict['bullet_text'] == '(i)' and check_empty_str(para_dict['para_text']):
                                    force_roman_bullet = True        
                            if match_custom_next_level['code'] is not None:
                                custom_next_level = True
                                force_roman_bullet = match_custom_next_level['force_roman_bullet'] if 'force_roman_bullet' in match_custom_next_level else False

                            custom_level = self.search_custom_level_pattern(PATTERN_CUSTOM_LEVEL, f"{para_dict['bullet_text']} {para_dict['para_text']}".strip(), dev_id=dev_id, sales_manager=sales_manager)                                                                
                            parent_node, this_node = self.resolve_para_structure(doc_type, para_dict['bullet_text'], para_dict['para_text'], para_dict['table_list'], line_indent_setting, 
                                    root_node, parent_node, this_node, dev_id=dev_id, sales_manager=sales_manager, custom_next_level=custom_next_level, force_roman_bullet=force_roman_bullet,
                                    custom_level=custom_level)
                            
                            # begin to skip to expand bullet inside if specific defined pattern is matched
                            if not self.skip_bullet_not_expand_begin:
                                search_hld_bullet_not_expand_begin = self.search_regex_pattern(PATTERN_HENDERSON_NOT_EXPAND_BEGIN, para_text, search_method=re.IGNORECASE, dev_id=dev_id, sales_manager=sales_manager)
                                if search_hld_bullet_not_expand_begin['code'] is not None:
                                    self.skip_bullet_not_expand_begin = True
                        
                else:
                    search_node = this_node.parent                    

                    # 4 is search up no of level max
                    for i in range(0, 4):
                        if (search_node is None):
                            break 
                        
                        if search_node.pattern['code'][0:3] == 'BPP':
                            parent_node = search_node
                            break
                        
                        search_node = this_node.parent

                    para_item = {'bullet_text': '', 'paragraphs': [], 'tables': table_info['matrix'] if tables.Count > 0 else None,
                            'first_line_indent': this_first_line_indent, 
                            'left_ident': this_left_indent,
                            'left_ident_from': round(this_left_indent - self.indent_threhold,2),
                            'left_ident_to': round(this_left_indent + self.indent_threhold, 2),
                            'indent': this_indent,
                            'pattern': None 
                    }                
                    this_node = AnyNode(**para_item, parent=parent_node)                
                        
            # self.logger.info(f'\n{RenderTree(root_node)}')

        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            self.logger.info(f'\n{RenderTree(root_node)}')     
        return root_node
    
    def update_conv_status_to_db(self, pdf_rec, conv_result):
        file_conv_status_part3 = FILE_CONV_STATUS_ERROR
        if (pdf_rec['remark_parser_rt'] == REMARK_PARSER_WORD and conv_result['remark_word_file'] is not None):
            if os.path.exists(conv_result['remark_word_file']):
                file_conv_status_part3 = FILE_CONV_STATUS_COMPLETE
        elif (pdf_rec['remark_parser_rt'] == REMARK_PARSER_TEXT and conv_result['remark_text_file'] is not None):
            if os.path.exists(conv_result['remark_text_file']):
                file_conv_status_part3 = FILE_CONV_STATUS_COMPLETE

        self.logger.info(f"Update pid: {pdf_rec['pid']} of {pdf_rec['file_name']} of file converson status '{file_conv_status_part3}' to SrpeBatchDevDoc")
        items = [{'srpe_dev_doc_id': pdf_rec['srpe_dev_doc_id'], 'file_conv_status_part3': file_conv_status_part3}]

        update_items = self.db_service.create_and_update_objects(items, SrpeDevDoc, ['srpe_dev_doc_id'])
        
    
    def extract_word_remark_to_db(self, doc, pdf_rec):
    
        doc_type, dev_doc_id, dev_id, sales_manager = pdf_rec['doc_type'], pdf_rec['srpe_dev_doc_id'], pdf_rec['dev_id'], pdf_rec['sales_manager']
        self.logger.info('Parse paragraph by microsoft word')                  
        para_root_node = self.convert_word_para_tree(doc, doc_type, dev_id, sales_manager)
        self.logger.info('Clean and update bullet data')          
        self.clean_and_update_para_bullet_id(para_root_node, dev_id, sales_manager)
        self.logger.info('Generate formatted document')          
        text_parser = SrpeTextParser()
        file_name = f"{self.get_rt_remark_text_file_location(pdf_rec)[:-4]}_formatted.txt"
        text_parser.generate_formatted_doc(para_root_node, file_name, pdf_rec)
        self.logger.info('Extract data from document tree')        
        exported_data = self.export_para_data_to_dict(para_root_node)
        # update database
        self.logger.info('Update remark data to database')
        self.db_service.update_dev_doc_remark(exported_data, dev_doc_id)
        self.logger.info('Parsing remark completes')
        
        return para_root_node
        
    def convert_word_remark_to_db(self, pdf_rec):
        # GRAND HOMM
        temp_path, remark_docx = None, ''
        if pdf_rec['remark_parser_rt'] == REMARK_PARSER_TEXT: 
            # pdf_file = self.get_rt_remark_pdf_file_location(pdf_rec)
            text_parser = SrpeTextParser()
            text_file = self.get_rt_remark_text_file_location(pdf_rec)
            doc = text_parser.convert_text_to_pseudo_word(text_file)
        else:            
            remark_docx = self.get_rt_remark_word_file_location(pdf_rec)
            temp_path = tempfile.mkdtemp(prefix = 'srpe_documents_')
            temp_docx = os.path.join(temp_path, os.path.basename(remark_docx))
            shutil.copy(remark_docx, temp_docx)
            self.logger.info(f'copy file {remark_docx} to temp file {temp_docx} for processing')
            doc= self.open_word_file(temp_docx)
            
        if doc is not None:
            # para_root_node = self.extract_word_remark_to_db(doc, pdf_rec['doc_type'], pdf_rec['srpe_dev_doc_id'], pdf_rec['dev_id'], pdf_rec['sales_manager'])
            para_root_node = self.extract_word_remark_to_db(doc, pdf_rec)
            if not os.path.exists(self.doc_tree_folder):
                os.makedirs(self.doc_tree_folder)
                
            result_file_name = os.path.join(self.doc_tree_folder, f"{pdf_rec['dev_id']}_{pdf_rec['file_name'][:-4]}.txt")
            result_file_name_json = os.path.join(self.doc_tree_folder, f"{pdf_rec['dev_id']}_{pdf_rec['file_name'][:-4]}.json")
            with open(result_file_name, 'w', encoding="utf-8") as file:
                file.write(f'{remark_docx}\n')
                content = f'{RenderTree(para_root_node)}'
                file.write(content)
                file.close()
                
            # json_data = srpe_word_parser.export_para_data_to_json(para_root_node)
            # srpe_word_parser.save_para_data_json_file(json_data, result_file_name_json)
            
            if doc is not None:
                doc.Close()
                doc = None

            # clear the word instance after finish conversion
            if self.word_app is not None:
                self.word_app.Quit()
                self.word_app = None

                self.logger.info('before kill winword.exe')                   
                execute = 'taskkill /f /im winword.exe'
                process = subprocess.Popen(execute, shell=False)
                process.wait() 
                self.logger.info('after kill winword.exe')   
                     
            # time to proceed delete if necessary
            if temp_path is not None:
                for _ in range(0, 3):                
                    try:
                        shutil.rmtree(temp_path)  
                        self.logger.info(f'delete temp folder {temp_path} for word parsing.')                                              
                        break
                        time.sleep(1)                
                    except Exception as error:
                        err_msg = error
                        err_traceback = traceback.format_exc()
                        self.logger.error(f'error: {error} for delete {temp_path}')
                        self.logger.error(f'traceback: {traceback.format_exc()}')
