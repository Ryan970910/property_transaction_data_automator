import re
from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *

"""
*** Repeat Unit table from current node to immediate child based on wording matching specific regex
    limitation: Apply on immediate children (i.e. 1st level only) from current node
    e.g. match "enjoy any one of the benefits" and repeat this table to immediate child
│       ├── 4)(iii)(a) A Purchaser who signs the preliminary agreement for sale and purchase to purchase any of the following designated residential properties (some of which are included in this price list and some of which are included in other price lists of the Development) shall
│       ├              be entitled to enjoy any one of the benefits set out below (the Purchaser must choose one of the benefits upon signing of the preliminary agreement for sale and purchase, and it cannot be changed after selected):
│       ├              +-------+-------+------+--------+
│       ├              | Tower | Floor | Flat | Except |
│       ├              |   1   |   @   |  A   |   @    |
│       ├              |   2   |   @   |  A   |   @    |
│       ├              |   2   |   @   |  C   |   @    |
│       ├              +-------+-------+------+--------+
│       ├              4/F, 13/F, 14/F and 24/F are omitted.
│       │   ├── 4)(iii)(a)(1) An extra 4.25% discount from the Price; OR
│       │   ├                 +-------+-------+------+--------+
│       │   ├                 | Tower | Floor | Flat | Except |
│       │   ├                 |   1   |   @   |  A   |   @    |
│       │   ├                 |   2   |   @   |  A   |   @    |
│       │   ├                 |   2   |   @   |  C   |   @    |
│       │   ├                 +-------+-------+------+--------+
    
"""
PATTERN_CASCADE_UNIT_TO_CHILD = [
    {   
        "regex": r"(Duty Benefit \(Only applicable to.*\)|Discount Benefit$|Subsidy Benefit$)", "flags": re.IGNORECASE,
        "code": "PATTERN_CASCADE_UNIT_TO_CHILD_01", "dev_ids" :[9385, 9445],
        "remark": "For Coast line 2 2m (9385/9553)",
    },            
    {   
        "regex": r"(enjoy any one of the benefits set out below)", "flags": re.IGNORECASE,
        "code": "PATTERN_CASCADE_UNIT_TO_CHILD_02", "sales_managers": [SALES_MANAGER_CK],  
        "remark": "For \EL FUTURO_名日‧九肚山-4ZZG (7227/10634)", 
    },
]

"""
*** to detect not applicable pattern to make record in srpe_dev_doc_remark_para_desc_v.data_type_regex_code with suffix _NA
    limitation: Apply on immediate children (i.e. 1st level only) from current node

    e.g. MANOR HILL_海茵莊園-7-58017241008008PO_remark_formatted.txt
    
│   │   │   ├── (4)(iii)(b)(i) 贈送免費傢俬組合優惠 Free Furniture Package Benefit
│   │   │   ├                  (此優惠不適用於購買以下指明住宅物業之買方 ，有關指明住宅物業可能包括於發展項目不同價單內。)
│   │   │   ├                  (This Benefit is NOT applicable to the Purchasers of the specified residential property(ies) listed below, the relevant specified residential property(ies) may be included in different Price List(s) of the Development. )
│   │   │   ├                  +------------+------------+-----------+
│   │   │   ├                  | 座數 Tower | 樓層 Floor | 單位 Flat |
│   │   │   ├                  |     1      |     31     |     A2    |
│   │   │   ├                  |     1      |     31     |     A6    |
│   │   │   ├                  |     1      |     31     |     B8    |
│   │   │   ├                  |     2      |   23,26    |     C1    |
│   │   │   ├                  |     2      |     26     |     C3    |
│   │   │   ├                  |     2      |     26     |     C5    |
│   │   │   ├                  |     2      |     26     |    C11    |
│   │   │   ├                  |     2      |     26     |    C12    |
│   │   │   ├                  +------------+------------+-----------+

            select * from SRPE_DEV_DOC_REMARK_PARA_DESC_V 
            where  data_type_regex_code LIKE '%_NA' and price_list_no='7' and dev_id=8085
            ----------------------------------------    
            data_type_regex_code: UNIT_BLOCK_FLOOR_FLAT_01_NA
            para_text: [['座數 Tower', '樓層 Floor', '單位 Flat'], ['1', '31', 'A2'], ['1', '31', 'A6'], ['1', '31', 'B8'], ['2', '23,26', 'C1'], ['2', '26', 'C3'], ['2', '26', 'C5'], ['2', '26', 'C11'], ['2', '26', 'C12']]
"""

PATTERN_NOT_APPLICABLE_TO_UNITS_TABLE = [
    {
        "regex": r"NOT applicable to\s*(?:\s*(?:the){0,1}\s*Purchase.{0,35}residential property.{0,30}below|below unit)", "flags": re.IGNORECASE,
        "code": "PARA_NA_TO_UNIT_01", 
    },
    {   
        "regex": r"units.{1,30}not eligible for.{1,50}offer", "flags": re.IGNORECASE,
        "code": "PARA_NA_TO_UNIT_02", 
    }    
]

"""
*** Convert Unit str to json str "{dev_phase_name}-{price_list_no}_remark.txt and then save record into srpe_dev_doc_remark_para_desc_v.para_text

    JSON path convert as follow
    e.g. EL FUTURO_名日‧九肚山-4ZZI-11344240903004PR_remark_formatted.txt
    [from]
    Designated residential properties
        Flat A, 3/F, 5/F, 7/F & 9/F-11/F of Tower 1
        Flat B, 1/F of Tower 1
        Flats A & C of Tower 2
    Specified residential properties
        Flat B of Tower 2
        4/F, 13/F, 14/F and 24/F are omitted.
        
    [to]        

    Designated residential properties
        {"regex_code": "UNIT_BLOCK_FLOOR_FLAT_01", "table_dict": [["Tower", "Floor", "Flat", "Except"], ["1", "3,5,7,9-11", "A", "@"], ["1", "1", "B", "@"], ["2", "@", "A", "@"], ["2", "@", "C", "@"]], "ref": "Designated residential properties"}
    Specified residential properties
        {"regex_code": "UNIT_BLOCK_FLOOR_FLAT_01", "table_dict": [["Tower", "Floor", "Flat", "Except"], ["2", "@", "B", "@"]], "ref": "Specified residential properties"}

"""
# pattern to change to string to list format for South land 6H(7585/9000)
PATTERN_UNIT_STR_TO_LIST = [
    {   
        'regex': r'Tower \d+\(.*\)[0-9,\(\) ]*\d+\/F.*Unit', 'code': 'PARA_UNIT_TO_LIST_01', 
        'next_action': 'A001', 'sales_managers' : [SALES_MANAGER_ROAD_KING]
    },
    {   
        'regex': r'(Tower\s*[A-Z0-9]+:)\s*((?:Unit\s*[A-Z0-9] of [A-Z0-9]+/F[, and]*)+)', 'code': 'PARA_UNIT_TO_LIST_02',
        'next_action': 'A002', 'sales_managers' : [SALES_MANAGER_WHEELOCK]
    },
    {   
        'regex': r'(Flat [A-Z0-9]), ((?:[A-Z0-9]+\/F\s*(?:,|or|;|\n)\s*)+)', 'code': 'PARA_UNIT_TO_LIST_03',
        'next_action': 'A003', 'sales_managers' : [SALES_MANAGER_CHEVALIER]
    },
    {   
        'regex': r'Tower \d+\((?P<block>[A-Z0-9]+)\)\s*(?P<floor>[0-9/Fand\&, -]+)\s*Unit\s*(?P<flat>[A-Z]+)', 'code': 'PARA_UNIT_TO_LIST_04',
        'next_action': 'A004', 'split_char': '|', 'sales_managers' : [SALES_MANAGER_KERRY]},    
    {
        'regex': r'(?:Mansion|Tower)\s*[A-Z0-9]+:(?:(?:(?:\s*Unit\s[A-Z]\son\s*\d+\/F)\s*(?:,|and){0,1})+)', 'code': 'PARA_UNIT_TO_LIST_05',
        'next_action': 'A005', 'sales_managers' : [SALES_MANAGER_WHEELOCK]
    },    
    {   
        'regex': r'Flat[s]*(?P<flat>(?:\s*[A-Z]\s*[,&]*)+)(?:\s*on\s*|)(?P<floor>((?:\s*\d+)\/F\s*(?:,|&|-|)\s*)*)\s*of\s*Tower\s*(?P<block>[A-Z0-9]+)', 
        'next_action': 'A006', 'code': 'PARA_UNIT_TO_LIST_06',
        'sales_managers' : [SALES_MANAGER_CK, SALES_MANAGER_KOWLOON_DEV],
        'sample1': 'Flat A on 9/F of Tower 2'
    },        
    {   
        'regex': r'Flat (?P<flat>[A-Z0-9]+), (?P<floor>(?:[A-Z0-9]+\/F(?:\-[A-Z0-9]+\/F|)\s*(?:,|or|;|\&|\n)\s*)+)Tower\s*(?P<block>[A-Z0-9]+)', 
        'next_action': 'A007', 'split_char': ';' , 'code': 'PARA_UNIT_TO_LIST_07',
        'sales_managers' : [SALES_MANAGER_CK],
        'samples': [
            'Flat A, 10/F-12/F,15/F-18/F, Tower 1',
        ],
    },        
    {
        'regex': r'Tower (?:[A-Z0-9]+)(?:\s+\d+[A-Z](?:,|\n|))+', 
        'next_action': 'A008', 'split_char': ',' , 'code': 'PARA_UNIT_TO_LIST_08',
        'sales_managers' : [SALES_MANAGER_MINMETALS_LAND]
    },        
    {   
        'regex': r'All\s*Flat[s]{0,1}\s*of\s*Tower\s*\d+', 
        'next_action': 'A006', 'split_char': ';' , 'code': 'PARA_UNIT_TO_LIST_09',
        'sales_managers' : [SALES_MANAGER_CK]
    },
    {
        'regex': r'Unit (?P<flat>[A-Z0-9]+) of (?P<floor>(?:[A-Z0-9]+\/F(?:\-[A-Z0-9]+\/F|)\s*(?:,|or|;|\&|\s*and\s*|)\s*)+)in\s*Tower\s*(?P<block>\d+)\s*HK(?P<amount>\$[0-9,]+)', 
        'next_action': 'A009', 'split_char': ',' , 'code': 'PARA_UNIT_TO_LIST_10', 
        'dev_ids': [8666],
        'remark': 'For Miami quay only', 
    },
    {
        'regex': r'Flat[s]*(?P<flat>(?:\s*[A-Z]\s*([,&]*|and))+)\s*(?:on|)\s*(?P<floor>[0-9\/FG-]+\/F){0,1}\s*in\s*Tower\s*(?P<block>[A-Z0-9 \(\)]+)', 
        'next_action': 'A006', 'code': 'PARA_UNIT_TO_LIST_11',
        'sales_managers' : [SALES_MANAGER_NEW_WORLD],
        "sample": 'Flats A and B in Tower 1 (1A), Flats C on 31/F-62/F in Tower 1 (1A), Flats A and B in Tower 1 (1B), Flats A, B, C and D in Tower 8 (8A) and Flats A and C in Tower 8 (8B)'
    },            
    {
        'regex': r'Flat[s]*\s*(?P<flat>(?:[A-Z]+))\s*(?:on|)\s*(?P<floor>[0-9\/FG-]+\/F){0,1}(?P<block>(?:\s*))', 
        'next_action': 'A006', 'code': 'PARA_UNIT_TO_LIST_12',
        'sales_managers' : [SALES_MANAGER_ASCEND_SPEED_LIMITED],
        "remark": "<block> only dummy for existing procedure",
        "sample": 'Flat A on 10/F, Flat B on 7/F'
    },                
]

"""
*** for the above sample, attribute "ref" with value copied from current line will be generated in to json str if previous table match such pattern
"""
PATTERN_JSON_TABLE_REF_CONDITION = r'(^(?:Designated|Specified).{0,20}residential propert(?:y|ies)$)'

"""
*** ignore PATTERN_UNIT_STR_TO_LIST pattern matched if PATTERN_UNIT_STR_TO_LIST_EXCLUDE is matched 
"""
PATTERN_UNIT_STR_TO_LIST_EXCLUDE = [
    {
        'regex': r'(?i)(are omitted|no designation of)',
        'code': 'PARA_UNIT_TO_STR_EXCLUDE',
        'remark': 'For THE COAST LINE I_親海駅I_PHASE 1-4N-45704240903004PR',
        'samples': [
            '4/F, 13/F, 14/F and 24/F are omitted. There is no designation of Flat F on 1/F of Tower 1.)'
        ]
    }    
]

