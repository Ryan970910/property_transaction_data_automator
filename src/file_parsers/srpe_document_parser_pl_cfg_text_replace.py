import re
from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *

"""
*** regex to replace text after extraction of text from pdf
"""

PATTERN_PAGE_TEXT_REPLACE = [
    {   "from": r"\ˬ", "to": "《" },   
    {   "from": r"\˭", "to": "》" },   
    {   "from": r"慹額", "to": "金額" },   
    {   "from": r"Ḵ", "to": "二" },                
    {   "from": r"ᶱ", "to": "三" },                
    {   "from": r"⣑", "to": "天" },   
    {   "from": r"\（\s*", "to": "(" },
    {   "from": r"\）", "to": ")" },       
    {
        "from": r"Payment Plan 照", 
        "to": r"Payment Plan (照",
    },
    {
        "from": r"(?i)Ony applicable", 
        "to": r"Only applicable",
        "remarks": "For THE MEDITERRANEAN_逸瓏園-1ZB (2925/11512)",
    },
    {
        "from": r"(?i)Augest", 
        "to": r"August",
        "remarks": "For AFTER THE RAIN (ATR)_雨後-1R, wrong spelling",
    },
    {
        "from": r"\(\s+(\d+)\s+\)", 
        "to": r"(\g<1>)",
    },
    {
        "from": r"([\)\.].*(?:(?:按揭|付款)計劃|建築期付款|付款優惠計劃|即供付款|現金付款|按揭付款|靈活成交計劃)\s*)(.*)(\(依{0,1}照售價[\u4e00-\u9fa5 0-9\.\%]*\)\s*)(.*)", 
        "to": r"\g<1>\g<3>\n\g<2>\g<4>",
        "not_sales_managers" : [SALES_MANAGER_WING_CHEUNG],
        "remark": "[Plan Stmt]TO_DO_LIST add back |付款優惠計劃 after fixing on SABLIER (422/6885) payterm cannot be parsed",        
    },
    {
        "from": r"([\)\.].*(?:(?:按揭|付款)計劃|建築期付款|付款優惠計劃|即供付款|現金付款|按揭付款|靈活成交計劃)\s*)(.*)\n(\(本價.*\))\n(\([0-9\%\.]+.*\))", 
        "to": r"\g<1>\n\g<3>\n\g<2>\n\g<4>",
        "sales_managers": [SALES_MANAGER_HANG_LUNG],   
        "not_sales_managers" : [SALES_MANAGER_WING_CHEUNG],        
        "remark": "[Plan Stmt]TO_DO_LIST add back after fixing on SABLIER (422/6885) payterm cannot be parsed",            
    },
    {
        "from_old": r"([\)\.].*(?:(?:按揭|付款)計劃|建築期付款|付款優惠計劃|即供付款|現金付款|按揭付款|靈活成交計劃)\s*)(\(依{0,1}照售價[\u4e00-\u9fa5 0-9\.\%]*\)[ ]*)(.*Payment (?:Plan|Method)[ ]*)(.*Price\){0,1})",
        "from": r"(?i)([\)\.].*(?:(?:按揭|付款)計劃|建築期付款|付款優惠計劃|即供付款|現金付款|按揭付款|靈活成交計劃)\s*)(\((?:依{0,1}照售價[\u4e00-\u9fa5 0-9\.\%]*|可獲[0-9\%\.]+的售價折扣優惠|照訂價)\))[ ]*(.*Payment (?:Plan|Method)[ ]*)(.*Price\){0,1})",
        "to": r"\g<1>\g<2>\n\g<3>\g<4>",
        "not_sales_managers" : [SALES_MANAGER_WING_CHEUNG],        
        "remark": "[Plan Stmt]TO_DO_LIST add back |付款優惠計劃 after fixing on SABLIER (422/6885) payterm cannot be parsed",
        "samples": [
            "(a) 90天付款計劃 (可獲5%的售價折扣優惠) 90-day Payment Plan (5% discount on price)",
            "(d) 120天一按付款計劃 (照訂價) 120-day First Mortgage Payment Plan (the Price)"
        ]
    },
    {
        "from": r"([\)\.].*(?:(?:按揭|付款)計劃|建築期付款|現金付款|按揭付款)\s*)(.*Payment (?:Plan|Method)[ ]*)([\(\（]照售價[\u4e00-\u9fa5 0-9\.\%]*[\）\)])(.*Price\){0,1})",
        "to": r"\g<1>\g<3>\n\g<2>\g<4>",
        "not_sales_managers" : [SALES_MANAGER_WING_CHEUNG],        
        "remark": "[Plan Stmt]For the highline no 1(9985/9905  )",
    },  
    {
        "from": r"\n(.{1,20}付款計劃) (.{1,20}Payment Plan)\n",
        "to": r"\n\g<1>\n\g<2>\n",
        "remark": "[Plan Stmt]For the highline no 1(9985/9905  )",        
    },      
    {   "from": r"(\s*\/)+\n",  "to": r"",  "sales_managers": [SALES_MANAGER_VANKE] },          
    {   "from": r"\n((?:[0-9,](?:\%|)\s*)+)\n",  "to": r"\n",  "sales_managers": [SALES_MANAGER_VANKE] },    
    {   "from": r"\n(\d+[A-Z]\d+)\n",  "to": r"\n",  "sales_managers": [SALES_MANAGER_VANKE] },
    {   "from": r"\n(\d+\s*[()\"P]+\s*P)\n",  "to": r"\n",  "sales_managers": [SALES_MANAGER_VANKE] },
    {   "from": r"((?:[0-9\.]+\% p.a.|\s*P\s*)+)\n",  "to": r"",  "sales_managers": [SALES_MANAGER_VANKE] },
    {   "from": r"((?:\( \))+ HK\$[0-9,]+)\n",  "to": r"\n",  "sales_managers": [SALES_MANAGER_VANKE] },
    {   "from": r"((\( \)\s*)+)\n",  "to": r"\n",  "sales_managers": [SALES_MANAGER_VANKE] },
    {   "from": r"((?:\d+(?:\.\d+|)\%{0,1}\s*)+\n)",  "to": r"",  "sales_managers": [SALES_MANAGER_VANKE] },    
    {   "from": r"((?:\d+(?:\.\d+|)\%\s*)+\s*(?:(?:\(\s*\)\s*)+))",  "to": r"",  "sales_managers": [SALES_MANAGER_VANKE] }, 
    {   "from": r"(\(\s*\(\d+\)\s*\([ivx]+\)\s*(?:(?:\([A-Z0-9]+\)\s*)+)\))",  "to": r"", "remark": "eg. ( (4)(i) (C1) ) ",  "sales_managers": [SALES_MANAGER_VANKE] },    
    {
        "from": r"\n(附錄\d*(?:.*\n)*)(\(5\)(?:.*\n)*)", 
        "to": r"\n\g<2>\n\g<1>",
        "sales_managers": [SALES_MANAGER_HENDERSON],
    },
    {
        "from": r"\n(附錄\s*\d+(?:.*\n)*)(\(5\)(?:.*\n)*(?:.*))", 
        "to": r"\n\g<2>\n\g<1>",
        "sales_managers": [SALES_MANAGER_MINMETALS_LAND],
    },
    {
        "from": r"(?i)(折扣；)\s*(An extra .{1,20} from the Price;)\s*(或)\s*(Or)", 
        "to": r"\g<1> \g<3>\n\g<2> \g<4>",
        "sales_managers": [SALES_MANAGER_MINMETALS_LAND],
        "remarks": "MONTEGO BAY_蔚藍東岸-1B (7306/4028)",
    },
    {
        "from": r"\n(\(\d+\)){0,1}[ ]*(\([ivx]+\)[ ]*)((?:額外售價|代繳從價印花稅|泊車優惠|備用第二按揭貸款|.{0,6}第一按揭貸款).*)", 
        "to": r"\n\g<1> \g<3>",
        "sales_managers": [SALES_MANAGER_MINMETALS_LAND],
        "remarks": "MONTEGO BAY_蔚藍東岸-1B (7306/4028)",
    },
    {
        "from": r"\n(\(\d+\)) ((?:額外售價|代繳從價印花稅).*)\n(.*)", 
        "to": r"\n\g<1> \g<2>\n\g<1> \g<3>",
        "sales_managers": [SALES_MANAGER_MINMETALS_LAND],
        "remarks": "MONTEGO BAY_蔚藍東岸-1B (7306/4028)",
    }, 
    {
        "from": r"\n(附錄\s*\d+(?:.*\n)*)(\(6\)(?:\s*賣方已委任地產代理.*\n)*(?:(?:.*\n{0,1})+))", 
        "to": r"\n\g<2>\n\g<1>",
        "sales_managers": [SALES_MANAGER_STAR_PROPERTIES],
    },
    {
        "from": r"(paragraph[s]*)\n((?:\([a-z0-9]+\))*)(.*)",
        "to": r"\g<1>\g<2>\g<3>",        
    },
    {
        "from": r"((?:優惠提供)\n(?:.*\n)*)((?:\(6\)\s*(?:.*\n)*))(.*)",
        "to": r"\g<2>\g<3>\n\g<1>",        
    },
    {
        "from": r"((?:\n認購住宅停車位優惠)\n(?:.*\n)*)((?:\(6\)\s*(?:.*\n)*))(.*)",
        "to": r"\g<2>\g<3>\n優惠提供\g<1>",        
        "dev_id": [7265]
    },
    {
        "from": r"(4\)\(i\))\n(註:\s*於本第)(.*)",
        "to": r"\g<1> \g<2>\g<3>",        
    },
    {
        "from": r"(\(只適用.*\))\s*(\(Only.*price list\))",
        "to": r"\g<1>\n\g<2>",        
    },
    {
        "from": r"\n(\([a-z]\) there shall)",
        "to": r" \g<1>",        
    },
    {
        "from": r"(及)\n(\([ivx]+\)\s*擁有人)",
        "to": r" \g<1> \g<2>",        
    },
    {
        "from": r"(?i)(\(NOT)\s*(applicable)\s*(to)\s*(the)\s*(Purchaser)",
        "to": r"\n\g<1> \g<2> \g<3> \g<4> \g<5>",                
        "remarks": "For MONTEGO BAY_蔚藍東岸-1B (7306/4028)",
    },    
    {
        "from": r"\({0,1}(4)\){0,1}(\([ivx]+\))\.{0,1}\s*(售價獲得折扣的基礎|可就購買發展項目中|誰人負責支付買賣|買方須為就買賣該項目)",
        "to": r"\g<1>.\g<2> \g<3>",        
        "sales_managers" : [SALES_MANAGER_GREAT_EAGLE],
    },
    {
        "from": r'\n(\([a-z]+\) the Average Property Price)',
        "to": r' \g<1>',        
        "sales_managers" : [SALES_MANAGER_STAR_PROPERTIES],
    },    
    {
        "from": r'after deducting the "Ad Valorem Stamp Duty" Benefit',
        "to": r'after deducting the "Ad Valorem StampDuty" Benefit',        
        "sales_managers" : [SALES_MANAGER_SINO],
    },
    {
        "from": r'(付款計劃)\n(\([A-Z0-9]+\)\s*或)',
        "to": r'\g<1>\g<2>',        
        "sales_managers" : [SALES_MANAGER_BILLION_DEVELOPMENT],
    },    
    {
        "from": r'(付款計劃)(\s*\(照售價.*\))\n+(\([IVX]+\))\s*',
        "to": r'\g<1>\g<3>\g<2>\n',        
        "sales_managers" : [SALES_MANAGER_BILLION_DEVELOPMENT],
    },    
    {
        "from": r'(sale and purchase-)\n(\([ivx]+\) the preliminary agreement)',
        "to": r'\g<1>\g<2>',        
    },    
    {
        "from": r'(\d+\%)及\n(\([a-z]\)\s*租金)',
        "to": r'\g<1>\g<2>',        
        "sales_managers" : [SALES_MANAGER_BILLION_DEVELOPMENT],
    },    
    {
        "from": r'(Plan)\n(\([A-Z0-9]+\).{1,20}(?:ortgage|oan (?:is|are)|Lease with|in paragraph|designated financing))',
        "to": r'\g<1>\g<2>',        
        "sales_managers" : [SALES_MANAGER_BILLION_DEVELOPMENT],
    },    
    {
        "from": r'(計劃)\n(\([A-Z0-9]+\).{1,20}(?:為成交金額|貸款計劃))',
        "to": r'\g<1>\g<2>',        
        "sales_managers" : [SALES_MANAGER_BILLION_DEVELOPMENT],
    },
    {
        "from": r'\n([A-Z0-9])\n(Tower [0-9A-Z])\s*([0-9%]+)\s*(discount on the price)',
        "to": r'\n\g<2>  \g<1>  \g<3> \g<4>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
    },
    {
        "from": r'(Within the period.*signing of the)\n([0-9\.\%]+ of.{0,20}price)\n(PASP)',
        "to": r'\g<1> \g<3> \g<2>',        
        "sales_managers" : [SALES_MANAGER_KWAH],
    },
    { 
        "from": r'\n(使用本付款計劃的買方可享用.{1,20}安排，該安排詳情見第.{1,20}段)',
        "to": r'\n(99) \g<1>',
        "sales_managers": [SALES_MANAGER_KWAH],
        "remark": "For KT MARINA 4D (9066/9986)",
    },        
    {
        "from": r'(\n4)\s*(\([ivx]+\))\s+(支付條款|售價獲得折扣基礎|可就購買發展項目|誰人負責支付買賣|買方須為買賣發展項目|㓗㓗Ẁ㡅㫦|ⓖⓖ₡䌚⼿㉀|⎗⯙岤屟䘤⯽枭|婘婘Ṣ屈屔㓗|屟㕡枰䁢屟岋䘤)',
        "to": r'\g<1>)\g<2> \g<3>',        
        "sales_managers" : [SALES_MANAGER_CHINA_EVERGRANDE],
    },
    {
        "from": r'(\n4)\s*(\([ivx]+\))\s+(支付條款|售價獲得折扣基礎|可就購買發展項目|誰人負責支付買賣|買方須為買賣發展項目|㓗㓗Ẁ㡅㫦|ⓖⓖ₡䌚⼿㉀|⎗⯙岤屟䘤⯽枭|婘婘Ṣ屈屔㓗|屟㕡枰䁢屟岋䘤)',
        "to": r'\g<1>)\g<2> \g<3>',        
        "sales_managers" : [SALES_MANAGER_CONTINENTAL],
    },
    {
        "from": r'(Ḱ㰺㓞烊⍲)\n(\([ivx]+\)㑩㚱Ṣᶵ⼿⯙娚)',
        "to": r'\g<1> \g<2>',        
        "sales_managers" : [SALES_MANAGER_CHINA_EVERGRANDE],
    },
    {
        "from": r'\(cid:7732\)',
        "to": r'二',        
        "sales_managers" : [SALES_MANAGER_CHINA_EVERGRANDE],
    },    
    {
        "from": r'(\(此付款.*\))(\(\s*This payment plan.*\))',
        "to": r'\g<1>\n\g<2>',        
        "sales_managers" : [SALES_MANAGER_STAR_PROPERTIES],
    },
    {
        "from": r'\n(如果買方於)',
        "to": r'\n(1) \g<1>',        
        "sales_managers" : [SALES_MANAGER_STAR_PROPERTIES],
        "remark": "For 12%/14%售價折扣優惠 in (5)(ii)(e)(1) of AFTER THE RAIN (ATR)_雨後-1H "
    },
    {
        "from": r'\(Only applicable to “(.*)” Payment Plan\)',
        "to": r'(Only applicable to "\g<1> Payment Plan")',
        "sales_managers" : [SALES_MANAGER_CK],
    },
    {
        "from": r'(be eligible for)\s*\n(a \d+)',
        "to": r'\g<1> \g<2>',        
        "sales_managers" : [SALES_MANAGER_STAR_PROPERTIES],
    },
    {
        "from": r'\d+\.\s*(星星集團有限公司 Star Group|該項目“雨後”的)',
        "to": r'\g<1>',        
        "sales_managers" : [SALES_MANAGER_STAR_PROPERTIES],
    },
    {
        "from": r'(\(1\) 如果買方於.*\n)((?:(?!The following units).*\n){1,30})(The following units.{0,10}not eligible.*\n)(.*\n)',
        "to": r'\g<1>\g<3>\g<4>\g<2>',        
        "remark": "for AFTER THE RAIN (ATR)_雨後-1S (8686/11167)",
        "sales_managers" : [SALES_MANAGER_STAR_PROPERTIES],
    },        
    {
        "from": r'(Tenant-to-Owner Support Program Discount)\n(\(\d\))\s*(如果買方於)',
        "to": r'\g<1>\n\g<2>\n\g<1>\n\g<3>',        
        "sales_managers" : [SALES_MANAGER_STAR_PROPERTIES],
    },    
    {   'from': r'\(cid:\d+\)', 'to': '@', "sales_managers" : [SALES_MANAGER_CHINA_EVERGRANDE]},   
    {   'from': r'\n(\(a\))(\s*\(4\)\([ivx]+\))+', 'to': r'\n\g<1>', "sales_managers" : [SALES_MANAGER_VANKE]},   
    {   'from': r'\n(\(\d+\)){0,1}\s*(\(\s*\)\s*)+', 'to': r'\n\g<1>', "sales_managers" : [SALES_MANAGER_VANKE]},   
    { 
        "from": r'([0-9,]+) (\1)(-day)', 
        "to": r'\g<2>\g<3>', 
        "sales_managers": [SALES_MANAGER_VANKE], 
        "remark": "For Vau residence 3S for string (D) 1,230 1,230-day Early Possession e.g. 7725/1869",
    },              
    {
        "from": r'(\(只適用於第)+',
        "to": r'(1) \g<1>',        
        "dev_ids" : [7787],
        "repeat_count": 2,
    },
    {
        "from": r'(支付條款 Terms of Payment)',
        "to": r'(i) \g<1>',        
        "sales_managers" : [SALES_MANAGER_KOWLOON_DEV],
    }, 
    { 
        "from": r'(\n\(4\)\s*\(i\))\s*(註\s*\d+):',
        "to": r'\g<1>\n\g<2> ',        
        "sales_managers" : [SALES_MANAGER_KOWLOON_DEV],
    }, 
    { 
        "from": r'(只適用於以下(?:[^\}]*\n)+)(附錄((?:[^\}]*\n)))',
        "to": r'\g<2>\g<1> ',        
        "sales_managers" : [SALES_MANAGER_KOWLOON_DEV],
    },        
    { 
        "from": r'(.*)(Flat.*on.*\/F of Tower [A-Z0-9]+)(.*)',
        "to": r'\g<1>\g<3>\n\g<2>',        
        "sales_managers" : [SALES_MANAGER_KOWLOON_DEV],
    }, 
    { 
        "from": r'(.{1,10}(?:入住優惠|樓價現金回贈))\s*(.{1,20}(?:Occupancy Offer|Settlement Cash Rebate))\s*(\(.*(?:之買方。|付款計劃))\s*(.*)(\).*)',
        "to": r'\g<1> \g<3>\g<5>\n\g<2> \n\g<4>',        
        "sales_managers" : [SALES_MANAGER_KOWLOON_DEV],
        "remark": "UPPER EAST_環海．東岸-9N (2625/11146)",
        "sample1": "(c) 提前付清樓價現金回贈 Early Settlement Cash Rebate (只適用於選擇1088先住後付付款計劃The benefit is only applicable to those Purchasers who choose “1088 Occupy-Then-Pay Payment Plan”).",
        "sample2": "(b) 提早入住優惠 Early Occupancy Offer (此優惠只適用於選擇「1088先住後付付款計劃」之買方。 The benefit is only applicable to those Purchasers who choose “1088 Occupy-Then-Pay Payment Plan”).",
    },            
    { 
        "from": r'\n\((只適用於選擇第 4\(i\)段中支付條款[A-Z]+ 之買方)\s*(Only applicable to.*)\)',
        "to": r'\n1) \g<2>\n\g<1> ',        
        "sales_managers" : [SALES_MANAGER_CONTINENTAL],
    },            
    { 
        "from": r'(買方於.*期間.*\n)((?:(?!Any purchaser who purchases).*\n){1,5})(Any purchaser who purchase.*\n)',
        "to": r'\g<1>\g<3>\g<2>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
        "remarks" : "chagnge + to {1,5} to restrict nearby movement",
    },    
    { 
        "from": r'\n(提前付清樓價優惠\n)',
        "to": r'\n(ZZ01) \g<1>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
    },         
    { 
        "from": r'\n(首3年保修優惠\n)',
        "to": r'\n(A)\g<1>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
    },     
    { 
        "from": r'\n(認購住宅停車位優惠\n)',
        "to": r'\n(F)\g<1>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
    },    
    { 
        "from": r'\n(「新春置業」優惠\n)',
        "to": r'\n(G)\g<1>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
    },
    {
        "from": 'The Purchaser of Unit J on 12/F of Tower 1 is entitled to have the furniture and chattels currently displayed at the flat. No warranty or representation whatsoever is given by the Vendor or any person on behalf of the Vendor in any respect as regards the\nfurniture and chattels or any of them. In particular, no warranty or representation whatsoever is given as to the physical condition and state, quality or the fitness of any of the furniture and chattels or as to whether any of the furniture and chattels are or will be\nin working condition. The furniture and chattels will be delivered to Purchaser upon completion on an "as is" condition.',
        "to": ' ',
        "sales_managers": [SALES_MANAGER_HENDERSON],
    },
    {
        "from": r'The Purchaser of Unit [A-Z] on \d+/F of Tower [0-9] is entitled to have the furniture and chattels currently displayed at the flat',
        "to": ' ',
        "sales_manager": [SALES_MANAGER_HENDERSON],
    },
    {
        "from": '(for studio unit / 1-bedroom unit) or HK$35,000 (for 2-bedroom unit)',
        "to": ' ',
        "sales_managers": [SALES_MANAGER_KOWLOON_DEV]   
    },
    {
        "from": r'Easy Purchase & Rent Cash Rebate Benefit (?:as |)set out',
        "to": 'Benefit set out',
        "sales_managers": [SALES_MANAGER_WANG_ON]
    },
    {
        "from": r'(Discount) upon the signing of PASP',
        "to": r'\g<1>',
        "sales_managers": [SALES_MANAGER_WANG_ON]
    },
    { 
        "from": r'\n(「恒地會」會員如直接經由.*可獲賣方送贈︰\n)((?:(?!Any \"Henderson Club\" member who).*\n)+)(Any \"Henderson Club\" member who.*\n)',
        "to": r'\n(H)\g<1>\g<3>\g<2>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
    },
    { 
        "from": 'of the purchase price as stated in Formal Agreement for Sale and Purchase as a benefit for the reimbursement',
        "to": r' ',        
        "dev_id" : [6005],
    },
    {
        "from": '(Benefit) (upon the signing of (?:P|p)reliminary (?:A|a)greement for (?:S|s)ale and (?:P|p)urchase)',
        "to": r'\g<1>',
        "sales_managers": [SALES_MANAGER_NEW_WORLD]
    },
    { 
        "from": r'\n(「恒地會」會員如直接經由.*於簽契入伙後可獲贈.*\n)',
        "to": r'\n(H)\g<1>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
    },
    { 
        "from": r'(提前付清樓價優惠 \(此優惠只適用)',
        "to": r'9. \g<1>',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
        "remark": "The Henley I/ 3D (7666/3177)",
    },    
    { 
        "from": r'(For each specified residential property of )(Unit.*Tower [A-Z]) and (Unit.*\/F.*Tower [A-Z])(.*extra [0-9\.]{1,}% discount on the price.*)',
        "to": r'a)\g<1>\g<2> \g<4>\nb)\g<1>\g<3> \g<4>\n',        
        "sales_managers" : [SALES_MANAGER_HENDERSON],
        "remark": "THE HOLBORN-3J (7985/2697)",
    },    
    { 
        "from": r'(\([a-z]\).*Support\n)((?:(?!購買任何).*\n)+)((?:購買任何.*\n)(?:A.*listed above\.\n))',
        "to": r'\g<1>\g<3>\g<2>',        
        "sales_managers" : [SALES_MANAGER_WHEELOCK],
        "remark": "For OASIS KAI TAK-6ZE (5465) implementation",
    }, 
    {
        "from": r'(For each residential) (Unit.*) (of Tower [A-Z]) and (Unit.*), ([A-Z][0-9]) \((\d+\/F)\) (of Tower [A-Z]) (.*purchased : HK\$[0-9,]+(?:\.[0-9]{2})?)',
        "to": r'(1)\g<1> \g<2> \g<3> \g<8>\n(2)\g<1> \g<4> \g<7> \g<8>\n(3)\g<1> Unit \g<5> on \g<6> \g<7> \g<8>',
        "sales_managers": [SALES_MANAGER_HENDERSON],
        "remark": "THE HOLBORN-3J (7985/2697)", 
    },        
    {
        "from": r'(For each residential) (Unit.*Tower [A-Z]) and (Unit.*Tower [A-Z])(.*purchased : HK\$[0-9,]+(?:\.[0-9]{2})?)',
        "to": r'\g<1> \g<2> \g<4>\n\g<1> \g<3> \g<4>\n',
        "sales_managers" : [SALES_MANAGER_HENDERSON],
        "remark": "THE HOLBORN-3J (7985/2697)",     
    },
    {
        "from": r'(For each residential) (Unit [A-Z][0-9]), ([A-Z][0-9]) (.* to .*), ([A-Z][0-9]) (of Tower [A-Z]) (.*purchased : HK\$[0-9,]+(?:\.[0-9]{2})?.*)',
        "to": r'(1)\g<1> \g<2>, \g<5> \g<6> \g<7>\n(2)\g<1> Unit \g<3> \g<4> \g<6> \g<7>',
        "sales_managers" : [SALES_MANAGER_HENDERSON],
        "remark": "THE HOLBORN-3J (7985/2697)", 
    },
    {
        "from": r'Unit E on 12/F , Unit F on 12/F and Unit G on 12/F of Tower 1',
        "to": r'Nuit E on 12F , Nuit F on 12F and Nuit G on 12F of Twoer 1',
        "sales_managers": [SALES_MANAGER_HENDERSON],
        "remark": "THE HENLEY II_PHASE 2 OF THE HENLEY-1H (8325/5745)"
    },
    {
        "from": r'(who has liked the \"Montego Bay\" Facebook Page) (before signing the PASP.)',
        "to": r'\g<1>',
        "sales_managers": [SALES_MANAGER_MINMETALS_LAND],
        "remark": "MONTEGO BAY_蔚藍東岸-1A (7306/4027)"
    },
    {
        "from": r'(Instagram account) (before signing the PASP)',
        "to": r'\g<1>'   
    },
    {
        "from": r'(An (?:extra |)[0-9\.]{1,}% discount on the price would be offered to the purchasers) (who sign.*to purchase a residential property)',
        "to": r'\g<1>',
        "sales_manager": [SALES_MANAGER_COUNTRY_GARDEN],
        "remark": "ALLEGRO_瓏碧-2J (7886/3609)"
    },
    {
        "from": r'(\(4\)\(iii\)\(c\)) (free of charge)',
        "to": r'\g<2> \g<1>',
        "dev_id": [7886],
        'remark': 'ALLEGRO_瓏碧-2J (7886/3609)'
    },
    {
        "from": r'(An extra [0-9\.]{1,}%.*Discount (?:on|from) the Price would be offered to the purchaser) (who signs the preliminary agreement for sale and purchase to purchase a residential property listed in this price list)',
        "to": r'\g<1>',
        "sales_manager": [SALES_MANAGER_EASYKNIT]
    },
    {
        "from": r'(only applicable to purchaser who selects) ([0-9]{2,} Payment Plan)',
        "to": r'\g<1> "\g<2>"',
        "sales_manager": [SALES_MANAGER_EASYKNIT]
    },
    {
        "from": r'(An extra [0-9\.]{1,}%.*Discount (?:on|from) the price would be offered to the purchaser\(s\)) (who sign\(s\) the PASP)',
        "to": r'\g<1>',
        "sales_manager": [SALES_MANAGER_KWAH]  
    },
    {
        "from": 'Rebate Discount',
        "to": 'Discount',
        "dev_id": [9066] 
    },
    {
        "from": r'(An (?:extra |)[0-9\.]{1,}% discount.*)(PASP to purchase.*in this price list)(.*)',
        "to": r'\g<1> \g<3>',
        "dev_id": [8685,6885],
        "remark": "ARUNA_弦岸-1 (8685/7821)"
    },
    {
        "from": r'(VIP Client) (on or before the\ndate of signing of the PASP)',
        "to": r'\g<1>',
        "sales_managers": [SALES_MANAGER_CONTINENTAL]        
    },
    {
        "from": r'(member) (on the date of signing of the PASP)',
        "to": r'\g<1>',
        "sales_manager": [SALES_MANAGER_CHINA_RESOURCES],
        "remark": "PANO HARBOUR_澐璟-1A (8865/8338)"
    },
    {
        "from": r'(Where.*on or before [0-9]{1,2} [A-Za-z]{3,9} \d{4},) (an extra [0-9\.]{1,}% discount.*Price) (and HK\$[0-9,]+(?:\.[0-9]{2})?.*would be offered to the Purchasers)',
        "to": r'(1) \g<1> \g<2>\n(2) \g<1> \g<3>',
        "sales_manager": [SALES_MANAGER_WING_CHEUNG],
        "remark": "GREENRICH MANSION_菁盈雅軒-1O (1225/11274)"
    },
    {
        "from": r'(If the Purchaser signs the preliminary agreement for sale and purchase on or before 31 December 2023 and) (settles the balance of the purchase price)',
        "to": r'\g<1>',
        "sales_manager": [SALES_MANAGER_ASIA_STANDARD_INTL]
    },
    {
        "from": r'(the Special Cash Rebate).*?date of settlement of the balance of the Purchase Price',
        "to": r'\g<1>',
        "sales_manager": [SALES_MANAGER_WING_TAI]
    },
    {
        "from": r'(the(?:\n| )date(?:\n| )of(?:\n| )settlement(?:\n| )of(?:\n| )the balance(?:\n| )of(?:\n| ))(the(?:\n| )purchase(?:\n| )price)',
        "to": r'\g<2>',
        "sales_manager": [SALES_MANAGER_ASIA_STANDARD_INTL]
    },
    {
        "from": r'([0-9\.]{1,}% discount.*)(who signs the PASP)',
        "to": r'\g<1>',
        "sales_manager": [SALES_MANAGER_WANG_ON],
        "remark": "PHOENEXT_薈鳴-5F (9205/8990)"
    },
    {
        "from": r'(Where the Purchaser chooses)',
        "to": r'Only applicable to \g<1>',
        "sales_manager": [SALES_MANAGER_HENDERSON],
        "remark": "EDEN MANOR_高爾夫．御苑-1ZR (4025/5406)"
    },
    { 
        "from": r'\n\(([a-e])\)\s*(第.*單位的買方可獲.*折扣優惠。|受限於相關交易文件條款及條件.*)\n',
        "to": r'\n\g<1>) \g<2>\n',        
        "sales_managers" : [SALES_MANAGER_WHEELOCK],
        "remark": "For OASIS KAI TAK (4665)",
    }, 
    { 
        "from": r'\n低座[A-Z0-9]+座:\s*[0-9]樓[A-Z]單位.*',
        "to": r'',        
        "sales_managers" : [SALES_MANAGER_WHEELOCK],
        "remark": "MONACO MARINE (488/8205)-5075 remove chinese str between two parsed table not making combining into one table",
    }, 
    { 
        "from": r'(Benefit”|買家\))\s*(\(Only applicable to the Purchaser of Unit.*\n)((?:(?!#|\([a-z0-9]+\)|[a-z0-9]+\)).*\n)+)',
        "to": r'\g<1>\n\g<2>\g<3>',        
        "sales_managers" : [SALES_MANAGER_WHEELOCK],
        "remark": "For OASIS KAI TAK (4665-1099), KOKO HILLS (6985-3399)",
    }, 
    { 
        "from": r'(.*on the Price\)\n)((?:(?!此付款計劃|\([A-Z][0-9]{0,1}\)).*\n){1,10})(此付款計劃.*\n)((?:(?!\([A-Z0-9]+\)).*\n)+)',
        "to": r'\g<1>\g<3>\g<4>\g<2>',        
        "sales_managers" : [SALES_MANAGER_SINO],
        "remark": "For One Soho (7645-5349), {1,8} to limit of rows between ",
    }, 
    { 
        "from": r'\n(買方可向.{1,10}指定之財務機構.*(?:一按|二按).*)',
        "to": r'\n(0) \g<1>',        
        "sales_managers" : [SALES_MANAGER_SINO],
        "remark": "For One Soho (7645-5349), {1,3} to limit of rows between ",
    }, 
    { 
        "from": r'(discount\s*the\s*Price\))\n',
        "to": r'discount from the Price)\n',        
        "sales_managers" : [SALES_MANAGER_CHEVALIER],
        "remark": "SABLIER_傲寓-5U (6885/9546) correct wording",
    },    
    { 
        "from": r'(\d+)\s*(.*Payment Plan\s*)(\1)',
        "to": r'\g<2>\g<3>',        
        "sales_managers" : [SALES_MANAGER_WING_TAI],
        "remark": "Oma Oma(6145-7045)",
        "sample":  "1 Stage Payment Plan 1" 
    },     
    { 
        "from": r'(表\d+\s\(續\)\nTable\s*\d+\s*\(continued\)\n)',
        "to": r'',        
        "sales_managers" : [SALES_MANAGER_WING_TAI],
        "remark": "Oma by the sea(6745-1133) ",
    }, 
    { 
        "from": r'\n(「提前償還特定按揭貸款」優惠)\n',
        "to": r'\n11. \g<1>\n',        
        "dev_ids" : [2465],
        "remark": "PARKER33_柏匯-7D ",
    }, 
    { 
        "from": r'\n(\([a-z0-9]+\))\s*(\(\s*\)\n)',
        "to": r'\n\g<1> ',        
        "remark": "Handle for L'AQUATIQUE_逸璟．龍灣-6Y(4145/8979)",
    },    
    { 
        "from": r'(\([a-z0-9]+\))\s*(\(\s*\)\n)',
        "to": r'\g<1>',        
        "remark": "Handle for L'AQUATIQUE_逸璟．龍灣-6Y(4145/8979)",
    },        
    { 
        "from": r'(\(5\))\n',
        "to": r'\g<1> ',        
        "remark": "Handle for L'AQUATIQUE_逸璟．龍灣-6Y(4145/8979)",
    },       
    { 
        "from": r'(\(5\))\n',
        "to": r'\g<1> ',        
        "remark": "Handle for L'AQUATIQUE_逸璟．龍灣-6Y(4145/8979)",
    },       
    { 
        "from": r'(先住後付付款計劃\s*)([A-Z]+)\)(.*\n)(Only applicable.*Occupy-Then-Pay)(\))',
        "to": r'\g<1>\g<2>\g<3>\g<4> Payment Plan \g<2>\g<5>',
        "sales_managers": [SALES_MANAGER_STAR_PROPERTIES],
    },        
    { 
        "from": r'[“”]',
        "to": r'"',
        "sales_managers": [SALES_MANAGER_STAR_PROPERTIES],
    },    
    { 
        "from": r'(Benefit)\s*(\(此優惠只適用.*付款計劃.*)',
        "to": r'\g<1>\n\g<2>',
        "sales_managers": [SALES_MANAGER_STAR_PROPERTIES, SALES_MANAGER_KOWLOON_DEV],
        "remarks": "Handle for After the rain 1O(8686/8937) price list",
    },            
    { 
        "from": r'\(([a-z])\) (買方\(或買方其中一位\)|為免生疑問|如有任何爭議，發展商之決定為最終並對買方有約束力|以下單位不適用於此優惠。|買方於付清樓價餘額之日前最少|「.{1,14}」現金回贈優惠受其他條款及細則約束)',
        "to": r'\g<1>. \g<2>',
        "sales_managers": [SALES_MANAGER_STAR_PROPERTIES],
        "remarks": "Handle for bullet format same with previous level e.g.雨後-4R 8686/11170",
    },                
    { 
        "from": r'(\(只適用於選擇第 4\(i\)段中支付條款 [A-Z] 之買方.*)(\n付清成交金額餘額日期)',
        "to": r'1) \g<1>\g<2>',
        "sales_managers": [SALES_MANAGER_WANG_ON],
        "remarks": "Handle for PhoneExt 9205/8988",
    },       
    { 
        "from": r'\n(註:\s*.*指符合以下條件之買方:)',
        "to": r'\n(99) \g<1>',
        "dev_ids": [9205],
        "remarks": " PhoneExt 3G 9205/10364 only for other WANG ON pty as bullet pattern not same ",
    },       
    { 
        "from": r'(凡於\d+年\d+月\d+日或之前簽署臨時合約.*\n)(.*\n)((?:.*\n){1,10})(A purchaser.* who sign.* the PASP.*(?:\n.*PASP.*|.*PASP.*)\n)',
        "to": r'\g<4>\g<1>\g<2>\g<3>',
        "sales_managers": [SALES_MANAGER_GREAT_EAGLE],
        "remarks": "Handle for ONTOLO 6E (6205/1211)",
    },    
    { 
        "from": r'(For the avoidance of doubt, after the Vendor has paid the Ad Valorem Stamp Duty)',
        "to": r'(z) \g<1>',
        "sales_managers": [SALES_MANAGER_GREAT_EAGLE],
        "remarks": "Handle for ONTOLO 6E (6205/1211)",
    },    
    { 
        "from": r'\n(選擇.{1,30}付款辦法之買方.*申請.*提前入住)',
        "to": r'\n(XX) \g<1>',
        "old_dev_ids": [7265, 7666, 8786],
        "not_dev_ids": [4025],
        "sales_managers": [SALES_MANAGER_HENDERSON],        
        "remarks": "STARFRONT ROYALE (7265) for early occupation ",
    },    
    { 
        "from": r'(Applicable to:\n)(?:(?:.*\n){1,2})(Tower[0-9A-Za-z,/\(\)\/ ]*)\n(.*)',
        "to": r'\g<1>\g<2> \g<3>',
        "sales_managers": [SALES_MANAGER_ROAD_KING],
        "remarks": "for Soundland 6H (7583/9000) unit str handling",
    },    
    { 
        "from": r'(Applicable to:\n)(?:(?:.*\n){1,4})(Tower[0-9A-Za-z,/\(\)\/ ]*\:)',
        "to": r'\g<1>\g<2>',
        "sales_managers": [SALES_MANAGER_ROAD_KING],
        "remarks": "for Soundland 6H (7583/9000) unit str handling",
    },    
    { 
        "from": r'(Purchaser|loan)\(s\)',
        "to": r'\g<1>s',
        "remark": "For ONE SOHO 3I(7465/4075) to make 1st/2nd mortgage not detecting (s) as plan",
    },
    { 
        "from": r'(最優惠利率|Prime Rate\s*)\(P\)',
        "to": r'\g<1>(Ｐ)',
        "remark": "For ONE SOHO 3I(7465/4075) not detecting (P) as plan",
    },
    { 
        "from": r'(Tower [A-Z0-9]+:.*Unit.*\/F.*)\n(.*/F\n)',
        "to": r'\g<1> \g<2>',
        "sales_managers": [SALES_MANAGER_WHEELOCK],
        "remark": "For Miai Quay 1 (8666/9523)",
    },
    { 
        "from": r'(Only applicable to.*\n)((?:(?:第[A-Z0-9]+座:\s*(?:[A-Z0-9]+樓[A-Z0-9]+單位[, 及]*)+)\n)+)((?:(?:Tower\s*[A-Z0-9]+:\s*(?:Unit\s*[A-Z0-9] of [A-Z0-9]+/F[, and]*)+)\n)+)',
        "to": r'\g<1>\g<3>\g<2>',
        "sales_managers": [SALES_MANAGER_WHEELOCK],
        "remark": "For Miai Quay 1 (8666/9523)",
    },
    {
        "from": r'(\([a-z]\)\s*「\s*尊屬單位.*\n)((?:(?!第.*座).*\n)+)(第.*座.*\n)(Tower [A-Z0-9]:\s*Unit.*\n)',
        "to": r'\g<1>\g<2>\g<4>\g<3>',
        "sales_managers": [SALES_MANAGER_WHEELOCK],
        "remark": "For Miai Quay 1 (8666/9523)",
    },
    { 
        "from": r'\n(使用本付款計劃的買方可享用.*安排，)(該安排詳情見第.{1,40}段.*)',
        "to": r'\n99. \g<1>\n\g<2>',
        "sales_managers": [SALES_MANAGER_EMPEROR],
        "remark": "For Miai Quay 1 (8666/9523)",
    },
    { 
        "from": r'\n(建築期付款計劃\w+\s*:\s*依照售價.{0,5}[0-9\.]\%)',
        "to": r'\n(a) \g<1>',
        "sales_managers": [SALES_MANAGER_STAR_PROPERTIES],
        "remark": "For After the rain (8686/96)",
    },
    { 
        "from": r'4\(i\)| 4\)\(i\)',
        "to": r'(4)(i)',
        "sales_managers": [SALES_MANAGER_EASYKNIT],
        "remark": "For Grandden Cresent 8885/6544",
    },  
    { 
        "from": r'\n(選擇以上第.*段的付款計劃之買方均可獲)',
        "to": r' \n1. \g<1>',
        "sales_managers": [SALES_MANAGER_EASYKNIT],
        "remark": "For Grandden Cresent 8885/9643",
    },  
    { 
        "from": r'([A-Z0-9]+ 單位\))\s*\((only applicable to)\s*(.*)\n(.*)\)\n',
        "to": r'\g<1>\n\g<2>:\n\g<3>\g<4>\n',
        "sales_managers": [SALES_MANAGER_KERRY],
        "remark": "For LA MARINA (7787/9002) for unit across two line",
    },    
    { 
        "from": r'([A-Z0-9]+ 單位\))\s*\((only applicable to)\s*(Tower.*)\)\n',
        "to": r'\g<1>\n\g<2>:\n\g<3>\n',
        "sales_managers": [SALES_MANAGER_KERRY],
        "remark": "For LA MARINA (7787/9002) for single line",
    },    
    { 
        "from": r'([A-Z0-9]+ 單位\))\s*\((only applicable to)\s*(Tower.*)\)\n',
        "to": r'\g<1>\n\g<2>:\n\g<3>\n',
        "sales_managers": [SALES_MANAGER_KERRY],
        "remark": "For LA MARINA (7787/9002) for single line",
    },    
    { 
        "from": r'\n(\d+) (印花稅優惠|財政預算案優惠)\n',
        "to": r'\n\g<1>. \g<2>\n',
        "sales_managers": [SALES_MANAGER_WONG_SUN_HING_GROUP],
        "remark": "For LA MARINA (7787/9002) for single line",
    }, 
    { 
        "from": r'(\(只適用.*\))\s*(.*)(\(Only applicable to.*\))\s*(\([0-9\.\%]+\s* discount.*)',
        "to": r'\g<2>\g<4>\n\g<3>\n\g<1>\n',
        "sales_managers": [SALES_MANAGER_WING_TAI],
        "remark": "Oma by the sea 5E, 6745/1113. Put Only applicable to next line",
    },
    {
        "from": r'Terms of Payment Plan ([A-Z]) or ([A-Z]) in paragraph.*not applicable.*',
        "to": r'Terms of Payment Plan (\g<1>) or (\g<2>) in paragraph',
        "sales_managers": [SALES_MANAGER_GREAT_EAGLE],
        "remark": "ONMANTIN_朗賢峯_PHASE IIB-1A (9826/8970)"
    },       
    {
        "from": r'Terms of Payment ([A-Z]) in paragraph',
        "to": r'Terms of Payment (\g<1>) in paragraph',
        "sales_managers": [SALES_MANAGER_CSI, SALES_MANAGER_WANG_ON, SALES_MANAGER_CONTINENTAL],
        "remark": "TOPSIDE RESIDENCES_高臨-1A (9905/9583)"
    },
    {
        "from": r'(HK\s?\$[0-9,]+(?:\.[0-9]{2})?)\n\((only applicable to Unit [A-Z] on \d+/F of Tower \d)\)',
        "to": r'\n(1) will be offered \g<1> deduction on the price  \g<2>\n',
        "dev_id": [4665],
        "remark": "OASIS KAI TAK-6ZC (4665/1097)"
    },
    {
        "from": 'Superior Edition Residential Property',
        "to": 'Superior Residential Property',
        "dev_id": [8085]
    },
    {
        "from": r'(HK\s?\$[0-9,]+(?:\.[0-9]{2})?) \((only applicable to Unit [A-Z] on \d+/F of Tower \d)\)',
        "to": r'\n(1) will be offered \g<1> deduction on the price \g<2>\n',
        "dev_id": [4665],
        "remark": "OASIS KAI TAK-6ZC (4665/1097)"
    },
    {
        "from": 'The Purchaser of Unit E on 26/F is entitled to have the furniture and chattels currently displayed at the flat',
        "to": ' '     
    },
    { 
        "from": r'(Benefit)\s*(\(Except.*\))(\n.*)(\(except.*\))', 
        "to": r'\g<1>\n\g<3>\n\g<4>', 
        "sales_managers": [SALES_MANAGER_CK], 
        "remark": "FUTURO_名日‧九肚山-5ZZG (7227/10635) and SHOULD Apply before after other CK replacement",
    },     
    { 
        "from": r'(優惠)\s*(\(第\s*\d+\s*座之.*\))', 
        "to": r'\g<1>\n\g<2>', 
        "sales_managers": [SALES_MANAGER_CK], 
        "remark": "FUTURO_名日‧九肚山-5ZZG (7227/10635) and SHOULD Apply before after other CK replacement",
    },  
    { 
        "from": r'\n\(一\)', "to": r'\n(1)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(二\)', "to": r'\n(2)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(三\)', "to": r'\n(3)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(四\)', "to": r'\n(4)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(五\)', "to": r'\n(5)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(六\)', "to": r'\n(6)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(七\)', "to": r'\n(7)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(八\)', "to": r'\n(8)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(九\)', "to": r'\n(9)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },       
    { 
        "from": r'\n\(十\)', "to": r'\n(10)', "sales_managers": [SALES_MANAGER_CK], "remark": "FOR EL FUTURO, 7S 7227/9302"
    },      
    { 
        "from": r'(paragraph \([a-z]\)\s*or)\s*\n(\([a-z]\))', 
        "to": r'\g<1> \g<2>', 
        "sales_managers": [SALES_MANAGER_CK], 
        "remark": "merge paragraph (a) or (b) into single line e.g. 9445/1506 1F",
    },   
    { 
        "from": r'\n(\d+)\s(成交金額\s*[0-9\.]+\% 部分成交金額於買方簽署|[0-9\.]+\%\s*of the Transaction Price being a part payment of the Transaction Price)', 
        "to": r'\g<1>. \g<2>', 
        "sales_managers": [SALES_MANAGER_CK], 
        "remark": "replace incorrect bullet amount 11 成交金額 without . e.g. 11. 成交金額",
    },   
    { 
        "from": r"(\([a-z]\))\s*([0-9 ].{0,3}[\u4e00-\u9fa5].{1,20}優惠(?:\s*[IVX]+|)(?:\s*\(.{0,5}適用.*\)|)\n)((?:(?:(?!\([a-z]\)s*).*\n|\([i]+\)\s*如買方){1,15}))(.{1,50}Benefit(?:\s*[IVX]+|)(?:\s*\(.{0,10}applicable to.*\)|){0,1}\n)",
        "from-old1": r"(\([a-z]\))\s*([0-9 ].{0,3}[\u4e00-\u9fa5].{1,20}優惠(?:\s*\(.{0,5}適用.*\)|)\n)((?:(?:(?!\([a-z]\)s*).*\n|\([i]+\)\s*如買方){1,15}))(.{1,50}Benefit(?:\s*\(.{0,10}applicable to.*\)|){0,1}\n)",
        "from-old": r'(\([a-z]\))\s*([0-9 ].{0,3}[\u4e00-\u9fa5].{1,20}優惠(?:\s*\(.{0,5}適用.*\)|)\n)((?:(?:(?!\([a-z]\)s*).*\n){1,15}))(.{1,50}Benefit(?:\s*\(.{0,10}applicable to.*\)|)\n)', 
        "to": r'\g<1> \g<2>\g<3>\g<1> \g<4>', 
        "dev_idsx": [9827, 8505, 9445, 7227, 9145, 7925],   
        "sales_managers": [SALES_MANAGER_CK],                 
        "remark": "add bullet for english paragraph e.g. Grand Jete PH1 8505/8214 5K, Grand Jete PH2 9145/8227 1C, The Coastline II 9385/10412, The Coastline I 9445/1506 1F, Bluecoast 3B 9827/9907 1E, EL Futuro 7227/9528 7T, LYOS 7925/8933 5C",
    },           
    { 
        "from": r'(\([a-z]\))\s*(《成交金額.{1,20}按揭》安排\s*(?:\(.*適用.*\)|)\n)((?:(?:(?!\([a-z]\)).*\n){1,20}))(The arrangement of.{1,20}mortgage.{1,30}Price@”\s*(?:\(.*applicable.*\)|)\n)', 
        "to": r'\g<1> \g<2>\g<3>\g<1> \g<4>', 
        "sales_managers": [SALES_MANAGER_CK], 
        "remark": "add bullet for english paragraph e.g. 9827/9908",
    },          
    { 
        "from": r'(Benefit(?:\s*[IVX]+|))\s*(\((?:Not|Only) applicable to.*Plan.{0,5}\))', 
        "to": r'\g<1>\n\g<2>', 
        "sales_managers": [SALES_MANAGER_CK], 
        "remark": "Next line for applicable statement g. 9385/8504, 8505/9871",
    },                   
    { 
        "from": r'(\(只適用.*\))\s*(.*)(\(Only applicable to.*\))\s*(\([0-9\.\%]+\s* discount.*)',
        "to": r'\g<2>\g<4>\n\g<3>\n\g<1>\n',
        "sales_managers": [SALES_MANAGER_WING_TAI],
        "remark": "Oma by the sea 5E, 6745/1113. Put Only applicable to next line",
    },
    { 
        "from": r'(\([a-z]\))\s*(「先住後付」優惠.*\n)(.*(?:.*\n){1,18})(“Occupation before completion” Benefit.*)',
        "to": r'\g<1>\g<2>\g<3>\g<1> \g<4>',
        "sales_managers": [SALES_MANAGER_METALLURGICAL_CORPORATION],
        "remark": "'LAQUATIQUE (4145/9991) copy bullet id from chinese to english pt ",
    },
    { 
        "from": r'(\([a-z]\))\s*((?:「住戶停車位優惠」|送贈傢俱優惠).*\n)(.*(?:.*\n){1,10})((?:“Offer of Residential Car Parking Space(s)” Benefit|Free Furniture Offer).*)',
        "to": r'\g<1>\g<2>\g<3>\g<1> \g<4>',
        "sales_managers": [SALES_MANAGER_METALLURGICAL_CORPORATION],
        "remark": "'LAQUATIQUE (4145/9991) copy bullet id from chinese to english pt ",
    },               
    { 
        "from": r'(discount|[0-9\.]+\%)\s*(from|of)\s*(the)\s*(Purchase)\s*(Price)',
        "to": r'\g<1> \g<2> \g<3> \g<5>',
        "sales_managers": [SALES_MANAGER_METALLURGICAL_CORPORATION],
        "remark": "'L'AQUATIQUE_逸璟．龍灣-5W (4145/537) - standard the wording ",
    },      
    { 
        "from": r'\n(售價獲得折扣的基礎)',
        "to": r'\n(ii) \g<1>',
        "sales_managers": [SALES_MANAGER_ASIA_STANDARD_INTL], 
        "remark": "For 9265 High Park 3B",
    },                
    { 
        "from": r'(\([a-z]\))( 買方.*\n)((?:.*\n){1,10})(A Purchaser who signs the preliminary agreement)',
        "to": r'\g<1>\g<2>\g<3>\g<1> \g<4>',
        "dev_ids": [7227], 
        "remark": "For EL FUTURO 7227/8106",
    },                
    { 
        "from": r'(\(\d+\))\.(\([ivx]+\))\.',
        "to": r'\g<1> \g<2>',
        "dev_idsxx": [7606],         
        "sales_managers": [SALES_MANAGER_SINO_OCEAN], 
        "remark": "For UPTIFY (7606/10372)",
    },
    { 
        "from": r'(Unit [A-Z0-9]+\s*of\s[0-9G]+\/F)\s*(Tower [A-Z0-9]+: Unit [A-Z0-9]+\s*of\s[0-9G]+\/F)',
        "to": r'\g<1>\n\g<2>',        
        "dev_ids": [8666],
        "sales_managers" : [SALES_MANAGER_WHEELOCK],
        "remark": "For MIAMI QUAY (8666-10459) problem",
    },  
    {        
        "from": r'\n(售價獲得折扣的基礎)',
        "to": r'\n99.\g<1>)',        
        "sales_managers" : [SALES_MANAGER_WING_CHEUNG],
        "remark": "For GREENRICH MANSION_菁盈雅軒-1O (1225/11274) ",
    },
    {        
        "from": r'\n([a-z])\.\)',
        "to": r'\n\g<1>.',        
        "sales_managers" : [SALES_MANAGER_WING_CHEUNG],
        "remark": "For GREENRICH MANSION_菁盈雅軒-1O (1225/11274) ",
    },    
    {   
        "from": r'\n(備註[：:])',
        "to": r'\n(ZZ) \g<1>',        
        "sales_managers" : [SALES_MANAGER_NEW_WORLD],
        "remark": "For THE PAVILIA FOREST III_柏蔚森 III_3-2 (10105/10811) ",    
    }, 
    {   
        "from": r'\n(\(Only applicable to the Purchasers who purchase)\s*(.*)(\))',
        "to": r'\n\g<1>\g<3>\n\g<2>',        
        "sales_managers" : [SALES_MANAGER_NEW_WORLD],
        "remark": "For THE PAVILIA FARM III_柏傲莊 III_3 (7705/6402) ",    
    }, 
    {
        "from": r'\n(\d+)( |\([ivx])(?!樓)',
        "to": r'\n\g<1>)\g<2>',        
        "sales_managers" : [SALES_MANAGER_EARLY_LIGHT_INTL],
        "remark": "For 1st level bullet with digit only e.g. 1,2,3,4 not 1), 2), 3), 4)",    
    },
    {
        "from": r'\n(.{1,30}優惠)\s*(“|\")',
        "to": r'\n\g<1>\n\g<2>',        
        "sales_managers" : [SALES_MANAGER_EARLY_LIGHT_INTL],
        "remark": "For 1st level bullet with digit only e.g. 1,2,3,4 not 1), 2), 3), 4)",      
    },
    {
        "from": r'(Applicable)\s*(to)\s*(Term)\s*(of)\s*(Payment)',
        "to": r'\g<1> \g<2> \g<3> \g<4> \g<5>',        
        "sales_managers" : [SALES_MANAGER_CHINACHEM],
        "remark": "MOUNT ANDERSON_安峯-1 (7345/12045) applicable line wrap into two line",
    },
    {
        "from": r'(支付條款\s*\([A-Z\(\)及 ]+\))\s*(.*)(\(Applicable.*\))',
        "to": r'\g<1>\n\g<2>\n\g<3>',        
        "sales_managers" : [SALES_MANAGER_CHINACHEM],
        "remark": "MOUNT ANDERSON_安峯-1 (7345/12045) wrap into different line",      
    },
    {
        "from": r'Term of Payment',
        "to": r'Terms of Payment',        
        "sales_managers" : [SALES_MANAGER_CHINACHEM],
        "remark": "MOUNT ANDERSON_安峯-1 (7345/12045) standardization",      
    },
    {
        "from": r'in paragraph (\d)\(([a-z])\)\(([a-z])\)',
        "to": r'in paragraph (\g<1>)(\g<2>)(\g<3>)',
        "sales_manager": [SALES_MANAGER_ASCEND_SPEED_LIMITED],
        "remark": "J LOFT_喜‧揚-1D (8485/3528) standardization",
    },
    {
        "from": r'(The “Stamp Duty Subsidy Benefit” will be provided under this payment plan. Please see paragraph .*? for details)',
        "to": r'(3)(\g<1>)',
        "sales_managers": [SALES_MANAGER_COUNTRY_GARDEN],
        "remark": "ALLEGRO_瓏碧-2J (7886/3609) standardization"
    },
    {
        "from": r'(The arrangements of “Super Relax 80% First Mortgage” will be provided under this payment plan. Please see paragraph .*? for the details of that arrangement)',
        "to": r'(4)(\g<1>)',
        "sales_managers": [SALES_MANAGER_COUNTRY_GARDEN],
        "remark": "ALLEGRO_瓏碧-2J (7886/3609) standardization"
    },
    {
        "from": r'One-Bedroom Furniture Voucher Benefit',
        "to": r'"One-Broom Furniture Voucher Benefit',
        "dev_id": [7886],
        "remark": "ALLEGRO_瓏碧-2J (7886/3609), change bedroom to broom for unit extraction"
    },
    {
        "from": r'One bedroom Furniture Subsidy Discount',
        "to": r'"One broom Furniture Subsidy Discount',
        "dev_id": [7886,8686],
        "remark": "ALLEGRO_瓏碧-2J (7886/3609), change bedroom to broom for unit extraction"
    },
    {
        "from": r'payment plan',
        "to": 'Payment Plan',        
        "sales_managers" : [SALES_MANAGER_FAR_EAST],
        "remark": "MARIN POINT_尚澄-5 (4065/11729)",      
    },
    {
        "from": r'\((\s*Price [Ll]ess)\s*([0-9\.]%)\)',
        "to": ' (\g<2> discount from the price)',        
        "sales_managers" : [SALES_MANAGER_FAR_EAST, SALES_MANAGER_LAI_SUN],
        "remark": "MARIN POINT_尚澄-5 (4065/11729)"      
    },
    {
        "from": r'(\d+) (貸款優惠|提前付清樓價現金)',
        "to": '\g<1>. \g<2>',        
        "sales_managers" : [SALES_MANAGER_FAR_EAST],
        "remark": "MARIN POINT_尚澄-5 (4065/11729)",      
    },
    {
        "from": r'(Only applicable.*in paragraph \(\d\)\([a-z]\)\([a-z]\)) \(.*Occupy-Then-Pay.*\)',
        "to": '\g<1>',
        "dev_id": [8686],
        "remark": "AFTER THE RAIN (ATR)_雨後-4O (8686/9496)"  
    },
    {
        "from": r'(member) (on the date of signing (?:of |)the (?:PASP|preliminary agreement for sale and purchase))',
        "to": r'\g<1>',
        "sales_managers": [SALES_MANAGER_WHEELOCK],
    },
    {
        "from": r'(member) (on or before the date\nof signing of the PASP)',
        "to": '\g<1>',
        "sales_managers": [SALES_MANAGER_WANG_ON],
        "remark": "PHOENEXT_薈鳴-5F (9205/8990)"   
    },
    {
        "from": r'(折扣優惠)\s*(A discount)',
        "to": '\g<1>\n\g<2>',        
        "sales_managers" : [SALES_MANAGER_ASCEND_SPEED_LIMITED],
        "remark": "J LOFT_喜‧揚-1D (8485/3528)",     
    },    
    {
        "from": r'(.*purchase )(Flat [A-Z]+ on [0-9G]+(?:st|nd|th) floor)(.*)',
        "to": '\g<1>\g<3>\n\g<2>',        
        "sales_managers" : [SALES_MANAGER_ASCEND_SPEED_LIMITED],
        "remark": "J LOFT_喜‧揚-1D (8485/3528)" ,     
    },    
    {
        "from": '“360 Days Easy Pay” Payment Plan – The Price',
        "to": '360 Days Easy Pay Payment Plan – The Price',
        "dev_id": [8505,9145]
    },
        {
        "from": 'Only applicable to “360 Days Easy Pay” Payment Plan',
        "to": 'Only applicable to "360 Days Easy Pay Payment Plan"',
        "dev_id": [8505,9145]
    },
    {
        "from": r'(Flat [A-Z] on [0-9G]+)(?:.*)',
        "to": '\g<1>/F',        
        "sales_managers" : [SALES_MANAGER_ASCEND_SPEED_LIMITED],
        "remark": "J LOFT_喜‧揚-1D (8485/3528), from Flat A on 10th floor to Flat A on 10/F",      
    },  
    {
        "from": r'\n(誰人負責支付買賣該發展項目中)',
        "to": '\n(5) \g<1>',        
        "sales_managers" : [SALES_MANAGER_TAI_HUNG_FAI],
        "remark": "Missing 1st level bullet",      
    },
    {
        "from": r'\n(賣方已委任地產代理在發展項目中)',
        "to": '\n(6) \g<1>',        
        "sales_managers" : [SALES_MANAGER_TAI_HUNG_FAI],
        "remark": "Missing 1st level bullet",      
    },
    {
        "from": r'\n(4)(\([ivx]+\))\.\s*(.*)\n',
        "to": r'\n\g<2> \g<3>\n',
        "remark": "For AMBER%20PLACE_恒珀-1A 9946/10547",        
    },  
    { 
        "from": r'\n(\(\d+\)\s*(?:within|after)\s*\d+ day)',
        "to": r' \g<1>',
        "remark": "For Sales Manager CK used",
    },
    {
        "from": "\n(\(只適用.*\))\s*(\(Only applicable.*\))\n",
        "to" : "\n\g<1>\n\g<2>\n",
    }, 
    {
        "from": "(單位\))\s*(\((?:Not|Only) Applicable)",
        "to" : "\g<1>\n\g<2>",
        "remark": "For THE MEDITERRANEAN_逸瓏園-1ZB (2925/11512)",
    }, 
    {
        "from": "(days|days after|days after The)\n(after the date|the date|date)",
        "to": "\g<1> \g<2>",
        "remark": "merge into same line for safety of regex detection",
    },
    { 
        "from": r'\n\s*:\s*(.*)',
        "to": r'\n\g<1>',
    },     
    { 
        "from": r'[ ]+',
        "to": r' ',
    },        
    { 
        "from": r'\s*[、]+\s*',
        "to": r',',
    },        
    {   'from': r',\s*,', 
        'to': ','
    },
    { 
        "from": r'[—–]',
        "to": r'-',
        "remark": "For dev_id 7306 requested by Ryan",
    },
    { 
        "from": r'[\/]{2,}F',
        "to": r'/F',
        "remark": "Fixing 8505/298 Grand Jete 1 1J //F",
    },    
    { 
        "from": r'(\d+)\s+\% (of the Transaction Price)',
        "to": r'\g<1>% \g<2>',
        "remark": "For dev_id 9905/8556, TOPSIDE RESIDENCES_高臨-1-50831240424001PO.pdf",
    },
    { 
        "from": r'\n(\([A-Z])\s+(\)) (\d+ 天)',
        "to": r'\n\g<1>\g<2> \g<3>',
        "remark": "Handle bullet with space in L．LIVING 23_利．晴灣-23, (7645/578)",
    },
    { 
        "from": r'\n(\([0-9])\s+(\))',
        "to": r'\n\g<1>\g<2>',        
        "remark": "Handle empty space inside bullet e.g. (2 ) 如買方簽署臨, in J LOFT_喜‧揚-1D- (8485/3528)",
    },
] 

"""
*** regex to replace text after converting unit str to table format.
    Please refer to coding in srpe_document_parser_pl.py
   
    def extract_part3_remark_to_text   
    ...
        page_str = self.replace_page_text(PATTERN_PAGE_TEXT_REPLACE, page_str, dev_id=pdf_rec['dev_id'], sales_manager=pdf_rec['sales_manager'])
        page_str = self.convert_unit_str_to_table(page_str, dev_id=pdf_rec["dev_id"], sales_manager=pdf_rec["sales_manager"])
        page_str = self.replace_page_text(PATTERN_PAGE_TEXT_REPLACE_AFTER_REPHRASE, page_str, dev_id=pdf_rec['dev_id'], sales_manager=pdf_rec['sales_manager'])
    
"""

PATTERN_PAGE_TEXT_REPLACE_AFTER_REPHRASE = [
    { 
        "from": r'[\n]+',
        "to": r'\n',
        "remark": "Remove next line if more than one",
    },    
    { 
        "from": r'((?:\([ivx]+\) An extra.*\n)+)(\{\"regex_code.*\n)(\d+/F.*are omitted.*\n|)', 
        "to": r'\g<2>\g<3>\g<1>', 
        "sales_managers": [SALES_MANAGER_CK], 
        "remark": "move unit json before discount e.g. Cosat line II 1M: 9385/9553",
    },              
    { 
        "from": r'((?:\([0-9]+\) (?:An extra|Ad Valorem).*\n)+)((?:(?!{\"regex_code).*\n){0,5})(\{\"regex_code.*\n)(\d+/F.*are omitted.*\n|)', 
        "to": r'\g<3>\g<4>\g<1>\g<2>', 
        "dev_ids": [9385, 9445], 
        "remark": "move unit json before discount e.g. Cosat line II 1M: 9385/9553",
    },              
]


# testing only
#     {
#         "from": r"(preliminary agreement for sale and purchase, and it cannot be changed after selected\):)\n(\(\d+\)\s*額外售價.*\n)((?:(?!Designated residential|\(3\)).*\n)+)(Designated residential.*|指定住宅物業.*)\n(\{\"regex_code\".*)", 
#         "to": r"\g<1>\n\g<4>\n\g<5>\n\g<2>\g<3>\n",
#         "dev_id": [7306],
#         "remarks": "MONTEGO BAY_蔚藍東岸-1B (7306/4073)",
#     },      

# remove Replace (4)(ii) bullet to (ii) after (4)(i) appear
# Remove 4 from level

"""
*** regex to replace text by parameters "from" and "to"
    e.g. 4)(iv) 誰人負責支付買賣發展項目中的指明住宅物業的有關律師費及印花稅 
    -> (iv) 誰人負責支付買賣發展項目中的指明住宅物業的有關律師費及印花稅
    It mainly handles bullet repeat in the first level at this moment as the system assume child bullet is shown without parent bullet in the text file.
    e.g.    4)(i) xxxxxxxxxxxxx
              (ii) yyyyyyyyyyyy
              
              but not

            4)(i)  xxxxxxxxxxxxx
            4)(ii) yyyyyyyyyyyy

"""

PATTERN_LINE_SUB = [
    {   
        "from": "^(?P<fst_level>\(4\))\s*\((?P<bullet>[ivx]+)\)", 
        "to": "(\g<bullet>)", 
        "sales_managers": [SALES_MANAGER_SINO, SALES_MANAGER_WANG_ON, SALES_MANAGER_ROAD_KING, SALES_MANAGER_EMPEROR, SALES_MANAGER_KERRY]
    },
    {   
        "from": "^(?P<fst_level>4)\((?P<bullet>[ivx]+)\)\.", 
        "to": "(\g<bullet>)", 
        "sales_managers": [SALES_MANAGER_WANG_ON, SALES_MANAGER_CHINA_EVERGRANDE]
    },     
    {   
        "from": "^4(\(i+\)) ", 
        "to": "4.\g<1> ", 
        "dev_ids": [6065, 6205],
        "remark": "For Ontolo (6205) and Upper Riverbank (6065)"
    },
    {
        "from": "^(4)\.{0,1}(\([ivx]+\))\s*(售價獲得折扣的{0,1}基礎|可就購買該{0,1}發展項目(?:期數){0,1}中|誰人負責支付買賣|買方須[爲為就]{0,2}買賣該{0,1}(?:發展){0,1}項目|可就購買該項目中)", 
        "to": "\g<2> \g<3>", "remark": "Replace (4)(ii) bullet to (ii) after (4)(i) appear e.g. FULL ART COURT_富雅閣-1 (1665/11285) ",  
        "sales_managers": [SALES_MANAGER_GREAT_EAGLE, SALES_MANAGER_NO_1_TEAM, SALES_MANAGER_TAI_HUNG_FAI]
    },                          
    {   
        "from": "^(4\))(\([ivx]+\))\s*(售價獲得折扣的{0,1}基礎|可就購買該{0,1}發展項目(?:期數){0,1}中|誰人負責支付買賣|買方須[為就]{0,1}買賣該{0,1}(?:發展){0,1}項目|可就購買該項目中|ⓖⓖ₡䌚⼿㉀|⎗⯙岤屟䘤⯽枭|婘婘Ṣ屈屔㓗|屟㕡枰䁢屟岋䘤)", 
        "to": "\g<2> \g<3>", 
        "sales_managers": [SALES_MANAGER_CHINA_EVERGRANDE]
    },                          
    {
        "from": "^(\(\s*4\))\s*(\([ivx]+\))\s*(售價獲得折扣的{0,1}基礎|可就購買該{0,1}發展項目(?:期數){0,1}中|誰人負責支付買賣|買方須[爲為就]{0,2}買賣該{0,1}(?:發展){0,1}項目|可就購買該項目中|買方須為就買賣的指明住宅物業|如買方希望更改付款計劃而須更新成交紀錄冊內的記錄)", 
        "to": "\g<2> \g<3>", 
        "sales_managers": [SALES_MANAGER_WING_TAI, SALES_MANAGER_CHINACHEM, SALES_MANAGER_POLY, SALES_MANAGER_KOWLOON_DEV, SALES_MANAGER_CHINA_EVERGRANDE, SALES_MANAGER_ASCEND_SPEED_LIMITED]
    },
    {   
        "from": "^(\(5\))\s*(\([ivx]+\))\s*(售價獲得折扣的{0,1}基礎|可就購買該{0,1}發展項目(?:期數){0,1}中|誰人負責支付買賣|買方須[爲為就]{0,2}買賣該{0,1}(?:發展){0,1}項目|可就購買該項目中)", 
        "to": "\g<2> \g<3>", 
        "sales_managers": [SALES_MANAGER_STAR_PROPERTIES]
    },
]