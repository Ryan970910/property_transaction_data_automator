from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *


"""
*** Pattern to recognize and extract 1st Level of Bullet ***
Case 1)
    source: KT MARINA 1_啟德海灣 1_PHASE 1-1D-01736240609002PR.pdf
    wording:
        (1) 準買家應參閱期數的售樓說明書，以了解該期數的資料。
        (2) 根據《一手住宅物業銷售條例》第 52(1)條及第 53(2)及(3)條， -        
        (3) 實用面積及屬該住宅物業其他指明項目的面積是按《一手住宅物業銷售條例》第 8 條及附表二第 2 部的計算得出的。
        (4) 註:在第(4)段中: (a)「售價」指本價單第二部份中所列之住宅物業的售價...
        (5) 賣方已委任地產代理在期數中的指明住宅物業的出售過程中行事：
        (6) 賣方就期數指定的互聯網網站的網址爲：www.ktmarina.com.hk

Case 2)
    source: KOKO MARE_3B-5I-15294240621005PR.pdf
    wording:
        (1) 準買家應參閱期數的售樓說明書，以了解該期數的資料。
        (2) 根據《一手住宅物業銷售條例》第52(1)條及第53(2)及(3)條， -        
        (3) 實用面積及屬該住宅物業其他指明項目的面積是按《一手住宅物業銷售條例》第8條及附表二第2部的計算得出的。        
        (4)(i) 註:在本第(4)段中，『售價』指本價單第二部份中所列之住宅物業的售價...
            ...
            1. 會德豐有限公司 Wheelock and Company Limited 或 or;
            2. 會德豐地產有限公司 Wheelock Properties Limited 或 or;
            3. 會德豐地產(香港)有限公司 Wheelock Properties (Hong Kong) Limited 或 or;
            4. 隆豐國際發展有限公司 Wheelock Corporate Services Limited 或 or;
            5. 九龍倉集團有限公司 The Wharf (Holdings) Limited 或 or;
            6. 九龍倉置業地產投資有限公司Wharf Real Estate Investment Company Limited或 or;
            7. 夏利文物業管理有限公司 Harriman Property Management Limited 或 or;
            8. 海港企業有限公司 Harbour Centre Development Limited 或 or;
            9. 現代貨箱碼頭有限公司 Modern Terminals Limited
            ...
        (5) 賣方已委任地產代理在期數中的指明住宅物業的出售過程中行事：            
        (6) 賣方就期數指定的互聯網網站的網址爲：https://www.monacomarine.hk

Rule 1) PATTERN_PARA_BULLET_1ST_LEVEL
- recognize and extract 1st level bullet
- field "regex" to determine bullet to extract
- field "force_bullet_regex" to ensure the whole sentence should match to avoid discrepancy
- field "code" of suffix
    i) APPX - for appendix classification and logic
    ii) BENE - for 優惠提供 classification and logic  
- field "order_type" to translate bullet to number to in order to trace the pattern consecutive number pattern if applicable     
    e.g. A -> 1, i) -> 1 and etc
    
Rule 2) PATTERN_PARA_BULLET_1ST_LEVEL_EXCEPT   
- pattern to ignore bullet which recognized as 1st level bullet
e.g. "1. 會德豐有限公司 Wheelock and Company Limited 或 or" will be ^\d+\.\s*.{1,10}有限公司
"""

PATTERN_PARA_BULLET_1ST_LEVEL = [
    {"regex":  r"^\(\d+\)", "force_bullet_regex": r"^\(\d+\)\s*(?:準買家應參閱|根據《一手住宅物業銷售條例》|實用面積及屬該住[宅宅]物業|註:在第\(4\)段中|註: 於本第|賣方已委任地產代|賣方就發展項目指定的.{0,10}網站|買方須為就買賣發展項目|誰人負責支付買賣|賣方指派之地產代理名稱附表)", "code": "PARA_BLF_01", "code_type": "PARA_BLF_01", "order_type": ORDER_TYPE_NUMERIC},   
    {"regex":  r"^\d+\)", "force_bullet_regex": r"^\d+\)\s*(?:準買家應參閱|根據《一手住宅物業銷售條例》|實用面積及屬該住[宅宅]物業|註:在第\(4\)段中|註: 於本第|賣方已委任地產代|賣方就發展項目指定的.{0,10}網站|買方須為就買賣發展項目|誰人負責支付買賣|賣方指派之地產代理名稱附表)", "code": "PARA_BLF_02", "code_type": "PARA_BLF_02", "order_type": ORDER_TYPE_NUMERIC},   
    {"regex":  r"^\(\d+\)", "force_bullet_regex": r"^(\(1\) Prospective purchaser|\(2\) 52\(1\) 53\(2\) \(3\) \-|\(3\) 8 2|\(4\)\(i\)|\(4\)\(ii\)|\(4\)\(iii\)|\(5\) Who is liable to pay|\(6\) The Vendor has appointed)$", "code": "PARA_BLF_03", "code_type": "PARA_BLF_03", "order_type": ORDER_TYPE_NUMERIC},   
    {"regex":  r"^\d+\.", "force_bullet_regex": r"^\d+\.\s*(?:準買家應參閱|根據《一手住宅物業銷售條例》|實用面積及屬該住[宅宅]物業|註:在第\(4\)段中|註: 於本第|賣方已委任地產代|賣方就發展項目指定的.{0,10}網站|買方須為就買賣發展項目|誰人負責支付買賣|賣方指派之地產代理名稱附表)", "code": "PARA_BLF_04", "code_type": "PARA_BLF_04", "order_type": ORDER_TYPE_NUMERIC},       
    {"regex":  r"^\d+\)", "force_bullet_regex": r"\d+\)\s*(?:準.{0,7}發展項目|.{0,5}一手.{0,5}物業銷售條例|實用面積及屬該.{0,5}物業|註:在第\(4\)段中|註: 於本第|賣方已委任地產代|賣方就發展項目期數指定.{0,10}網站|買方須為就買賣發展項目|誰人負責支付買賣|賣方指派之地產代理名稱附表)", "code": "PARA_BLF_05", "code_type": "PARA_BLF_05", "order_type": ORDER_TYPE_NUMERIC},   
    {"regex":  r"^附錄\s*[0-9A-Z]+\s+", "force_bullet_regex":  r"^附錄\s*[0-9A-Z]+\s+", "code": "PARA_BLF_06_APPX", "code_type": "PARA_BLF_06_APPX", "order_type": ORDER_TYPE_SYMBOL},                        
    {"regex":  r"^附錄\s*[0-9A-Z]", "force_bullet_regex":  r"^附錄\s*[0-9A-Z]$", "code": "PARA_BLF_06_APPX", "code_type": "PARA_BLF_06_APPX", "order_type": ORDER_TYPE_SYMBOL},                        
    {"regex":  r"^優惠提供", "force_bullet_regex":  r"^優惠提供", "code": "PARA_BLF_07_BENE", "code_type": "PARA_BLF_07_BENE", "order_type": ORDER_TYPE_SYMBOL},                        
    {"regex":  r"^\d+\)", "force_bullet_regex": r"\d+\)\.\s*(?:\([ivx]+\))", "code": "PARA_BLF_08", "code_type": "PARA_BLF_05", "order_type": ORDER_TYPE_NUMERIC},   
    {"regex":  r"^附錄：", "force_bullet_regex":  r"^^附錄：關於", "code": "PARA_BLF_09_APPX", "code_type": "PARA_BLF_09_APPX", "order_type": ORDER_TYPE_SYMBOL},                        
    {"regex":  r"^\d+\)", "force_bullet_regex": r"^\d+\)\s*(?:㸾屟⭞ㅱ⍫教䘤|㟡㒂<<ᶨㇳỷ⬭䈑岋㕡⶚⥼ả|岋㕡⶚⥼ả|岋㕡⯙䘤⯽枭䚖㊯⭂䘬|⮎䓐朊䧵⍲Ⱄ娚ỷ⬭䈑)", "code": "PARA_BLF_10", "code_type": "PARA_BLF_10", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE]},      
    {"regex":  r"^\(\d+\)", "force_bullet_regex": r"^\(\d+\)\s*(?:The Vendor has appointed estate agents|www\.[a-z]+\.com\.hk)", "code": "PARA_BLF_11", "code_type": "PARA_BLF_11", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_VANKE]},      
    {"regex":  r"^\d+\)", "force_bullet_regex": r"", "code": "PARA_BLF_12", "code_type": "PARA_BLF_12", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_CK]},   
    {"regex":  r"^\(\d+\) ", "force_bullet_regex": r"\(\d+\) (Who is liable to pay the solicitors' fees and stamp duty|The Vendor has appointed estate agents to act in the sale)", "code": "PARA_BLF_12", "code_type": "PARA_BLF_12", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_VANKE]},   
    {"regex":  r"^\(\d+\) ", "force_bullet_regex": r"^\(\d+\) ", "code": "PARA_BLF_13", "code_type": "PARA_BLF_13", "order_type": ORDER_TYPE_NUMERIC, "sales_managers": [SALES_MANAGER_CHEER_YIELD_DEVELOPMENT_LIMITED]},      
]       
    
PATTERN_PARA_BULLET_1ST_LEVEL_EXCEPT = [
    {"regex":  r"^上述有聯繫法團",  "code": "PARA_BLFE_01", "code_type": "PARA_BLFE_01", "order_type": None},        
    {"regex":  r"(優惠。{0,1}|回贈。{0,1}|繳付。{0,1})$", "code": "PARA_BLFE_02", "dev_ids": [9265]},                
    {"regex":  r"^\d+\.\s*.{1,10}有限公司", "code": "PARA_BLFE_04", "sales_managers": [SALES_MANAGER_WHEELOCK]},                        
]     

"""
*** Pattern to recognize and extract 1st Level of Bullet ***
"""

PATTERN_CUSTOM_LEVEL = [
    {"regex": r"4\)\s*(\([ivx]+\))\s*(售價獲得折扣的基礎|可就購買發展項目中|可就購買期數中|誰人負責支付買賣|買方須為{0,1}就買賣該{0,1}(?:發展){0,1}項目|可就購買該項目中)", "custom_level": 2, "sales_managers": [SALES_MANAGER_CK]},    
    {"regex": r"(\([ivx]+\))\s*(售價獲得折扣的基礎|可就購買發展項目中|可就購買期數中|誰人負責支付買賣|買方須為{0,1}就買賣該{0,1}(?:發展){0,1}項目|可就購買該項目中)", "custom_level": 2, "sales_managers": [SALES_MANAGER_WING_TAI, SALES_MANAGER_KWAH, SALES_MANAGER_CHINACHEM, SALES_MANAGER_COUNTRY_GARDEN, SALES_MANAGER_NEW_WORLD]},
    {"regex": r"(\([ivx]+\))\s*(售價獲得折扣的基礎|可就購買發展項目中|可就購買期數中|誰人負責支付買賣|買方須為{0,1}就買賣該{0,1}(?:發展){0,1}項目|可就購買該項目中)", "custom_level": 2, "sales_managers": [SALES_MANAGER_WING_TAI, SALES_MANAGER_KWAH, SALES_MANAGER_CHINACHEM, SALES_MANAGER_COUNTRY_GARDEN, SALES_MANAGER_NEW_WORLD]},
    {"regex": r"(\([ivx]+\))\s*(售價獲得折扣的基礎|可就購買該項目中|ⓖ₡䌚⼿㉀㈋䘬➢|⎗⯙岤屟娚枭䚖ᷕ䘬㊯㖶ỷ⬭䈑)", "custom_level": 2, "sales_managers": [SALES_MANAGER_HENDERSON]},    
    {"regex": r"(\(\d+\))\s*(Regular Payment|\d+\-Day Cash Payment Plan|[A-Za-z0-9 ]{1,20}Days Payment Plan\s*\-)", "custom_level": 3, "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE]},    
    {"regex": r"(\(\d+\))\s*(.{1,30}Payment Plan)", "custom_level": 3, "dev_ids": [7227]},    
    {"regex": r"(\(\d+\))\s*(Super|Best).{1,30}(Payment Plan|Standby)", "custom_level": 3, "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE]},    
    {"regex": r"\(i\)\s*支付條款 Terms of Payment", "custom_level": 2, "sales_managers": [SALES_MANAGER_KOWLOON_DEV]},
    {"regex": r"\(XX\)\s*選擇.{1,30}付款辦法之買方.*申請.*提前入住", "custom_level": 2, "remark": "only apply on henderson but not for dev id 4025", "old_dev_ids": [7265, 7666, 8786], "not_dev_ids": [4025], "sales_managers": [SALES_MANAGER_HENDERSON]},    
    {"regex": r"^備註 Note", "custom_level": 3, "sales_managers": [SALES_MANAGER_KOWLOON_DEV]},                      
    {"regex": r"^\([ivx]+\)\s*(支付條款|售價獲得折扣的基礎|可就購買該發展項目中的指明住宅物業|誰人負責支付買賣該項目中的指明住宅物業|買方須爲就買賣該項目中的指明住宅物業)", "custom_level": 2, "sales_managers": [SALES_MANAGER_CHEVALIER]},
    {"regex": r"^\([a-d]+\)\s*(?:A Purchaser who signs the preliminary agreement for sale and purchase to)", "custom_level": 3, "dev_ids": [7227]},
    {"regex": r"^\([a]+\)\s*(?:.*Benefit)", "custom_level": 3, "remark": "For Grand Jete Ph2 9145/8245 ",  "sales_managers": [SALES_MANAGER_CK]},
    {"regex": r"^\([a-d]+\)\s*(?:The arrangement of.{1,20}mortgage.{1,40}\s*Transaction Price@”)", "custom_level": 3, "sales_managers": [SALES_MANAGER_CK]},
    {"regex": r"^\(\d+\)\s*The interest rate of the first mortgage loan shall be calculate", "custom_level": 4, "sales_managers": [SALES_MANAGER_VANKE]},
    {"regex": r"^(\([a-z]\)|)\([ivx]+\)\s*備用.{1,10}按揭貸款\(「第.{1,10}按揭貸款」\)", "custom_level": 4, "dev_ids": [2925]},
    {"regex": r"^(\(\d+\)) 青年/指定輸入人才計劃人士置業現金回贈", "custom_level": 5, "dev_ids": [7306]},
    {"regex": r"^\(\d+\) 賣方已委任地產代理在該發展項目中的指明住宅物業", "custom_level": 1, "dev_ids": [7306]},              
] 

"""
*** PATTERN to be obsolete 
"""
PATTERN_BULLET_CUSTOM_NEXT_LEVEL = [

]
