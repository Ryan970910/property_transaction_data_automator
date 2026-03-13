from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *

"""
*** Pattern to recognize Payment Plan in para_text (Rule 1+2+3) ***
Example: 
Case 1)
    source: AFTER THE RAIN (ATR)_雨後-2F-77194240103002PR.pdf
    wording:    
        (a) 45天付款計劃 D1 : 依照售價減1.5% (即售價的98.5%)
        45-day Payment Plan D1: 1.5% discount from the price (i.e. 98.5% of the Price)
    
Case 2)
    source: GRAND JETÉ PHASE 2_飛揚第2期_PHASE 2-2D-44461240426002PR.pdf    
    wording: 
        (a) 《現金回贈》優惠 (只適用於《自由選》建築期付款計劃 )
    
Rule 1) PATTERN_PARA_BULLET_PAYMENT_PLANS
- define which bullet format available for payment plan e.g. (a) in case 2)

Rule 2) PATTERN_PARA_PAYMENT_PLAN
- define pattern for payment plan wording e.g. 付款計劃 in case 1)

Rule 3) PATTERN_PARA_PAYMENT_PLAN_EXCEPT
- define pattern that payment plan wording should not contain e.g. 付款計劃 in case 2)
  by regex ^\([a-z]\)\s*(.{1,10}(優惠|按揭貸款|現金回贈))\s*.*只適用.*付款計劃

"""

# ᶨ for cid problem in dev_id=6505 price_list 3G
PATTERN_PARA_BULLET_PAYMENT_PLANS = [
    {   "regex": r"^\([a-z]\)", "code" : "PARA_BPP_04", "code_type": "PARA_BPP_04", "order_type": ORDER_TYPE_ALPHA, 
        "sales_managers": [ SALES_MANAGER_EASYKNIT, SALES_MANAGER_STAR_PROPERTIES, SALES_MANAGER_CHINA_RESOURCES, 
                            SALES_MANAGER_LOFTER_GROUP, SALES_MANAGER_ASCEND_SPEED_LIMITED, SALES_MANAGER_NO_1_TEAM, SALES_MANAGER_HIP_SHING_HONG]
    },        
    {   "regex": r"^(\([A-Z]{1,2}[.0-9]{0,3}\))", "code" : "PARA_BPP_01", "code_type": "PARA_BPP_01", "order_type": ORDER_TYPE_ALPHANUMERIC, 
        "not_dev_ids": [6365]
    },
    {   "regex": r"^(\([A-Z0-9]{1,3}\-[A-Z0-9]{1,3}\))", "code" : "PARA_BPP_02", "code_type": "PARA_BPP_01", "order_type": ORDER_TYPE_ALPHANUMERIC, 
        "dev_ids": [8907]
    },
    {   "regex": r"^[A-Z]{1,2}[0-9]{0,3}\.\s+", "code" : "PARA_BPP_03", "code_type": "PARA_BPP_03", "order_type": ORDER_TYPE_ALPHANUMERIC
    },    
    {   "regex": r"^\([0-9一二三四五六七八九十]\)\s+", "code" : "PARA_BPP_05", "code_type": "PARA_BPP_05", "order_type": ORDER_TYPE_NUMERIC, 
        "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE, SALES_MANAGER_CK, SALES_MANAGER_NAN_FUNG]
    },
    {   "regex": r"^\([ᶨ]\)\s+", "code" : "PARA_BPP_06", "code_type": "PARA_BPP_05", "order_type": ORDER_TYPE_SYMBOL, 
        "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE]
    },
]

PATTERN_PARA_PAYMENT_PLAN = [
    {"regex":  r"(付款計劃|天付款辦法|Payment Method|Regular Payment|Payment Plan|建築期付款|付\s劃|按揭計劃|無此編號之支付條款|天(?:備用.{0,4}|現金優惠)付款辦法|價”付款辦法|備用一按付款辦法|付款優惠計劃|成交期計劃|(按揭|分期|成交期|免供.{0,10})付款辦法|\d+ 即供付款|\d+ Immediate Mortgage Payment|現金付款|BSD Payment|按揭付款|靈活成交計劃|「供款假期」.{0,5}計劃)|換樓.{0,5}優惠計劃", "code": 'PARA_PM_01'},    
    {"regex":  r"Relax \d+ [@\- ]+[0-9\.%]+", "code": 'PARA_PM_02', "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE]},    
]

PATTERN_PARA_PAYMENT_PLAN_EXCEPT = [
    {"regex":  r"\(此安排只適用於選擇第\s*\(4\)\(i\)\s*段中\s*\(E\)\s*120天八成按揭即供付款計劃之買方\)", "code": 'PARA_PME_01', "dev_ids": [9406]},    
    {"regex":  r"(付款計劃折扣|Payment Plan Discount|家具折扣優惠|Furniture Discount Offer|賣方將應用相等於認購價)", "code": 'PARA_PME_02'},    
    {"regex":  r"\(\w\)\s*.{1,30}折扣優惠\s*\(僅適用於選擇第.*段的付款計劃", "code": 'PARA_PME_03', "remark": "for 8885/9870 "},        
    {"regex":  r"\([A-Z]\)\s*(首\s*\w+\s*年|.{1,5}第[一二]).{1,30}按揭貸款\s*.*只適用.*付款計劃",  "code": "PARA_PME_04", "code_type": "PARA_BCE_22", "order_type": None, "remark": "for central 8 1E 5685/7846 ", "sales_managers": [SALES_MANAGER_EMPEROR, SALES_MANAGER_YU_TAI_HING]},                
    {"regex":  r"\([A-Z]\)\s*(.{1,10}先住後付優惠)\s*.*只適用.*付款計劃",  "code": "PARA_PME_05", "code_type": "PARA_PME_05", "order_type": None, "remark": "for central 8 1E 5685/7846 ", "sales_managers": [SALES_MANAGER_EMPEROR, SALES_MANAGER_YU_TAI_HING]},                
    {"regex":  r"^\([a-z]\)\s*(.{1,10}(優惠|按揭貸款|現金回贈))\s*.*只適用.*付款計劃",  "code": "PARA_PME_06", "code_type": "PARA_PME_06", "order_type": None, "remark": "MADERA GARDEN_芳菲-2A (7765/12602) ", "sales_managers": [SALES_MANAGER_HIP_SHING_HONG]},                    
    {"regex":  r"^\([A-Z]\)\s* .{0,10}(供款假期.{0,10}|按揭貸款.{0,10}優惠)\s*.*只適用.*供款假期.{0,10}計劃",  "code": "PARA_PME_07", "code_type": "PARA_PME_06", "order_type": None, "remark": "PARKER33_柏匯-7D (2465/11470) ", "sales_managers": [SALES_MANAGER_HENDERSON]},                        
]

