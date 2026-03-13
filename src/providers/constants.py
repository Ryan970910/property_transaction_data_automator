GENERAL_CONNECT_STR = '{dialect}+{driver}://{userid}:{passwd}@{host}:{port}/{dbname}'
MSSQL_CONNECT_STR = '{dialect}+{driver}://{userid}:{passwd}@{host}:{port}/{dbname}'
ORACLE_CONNECT_STR = '{dialect}+{driver}://{userid}:{passwd}@{host}:{port}/{dbname}'
ORACLE_SERVICE_STR = '{dialect}+{driver}://{userid}:{passwd}@{host}:{port}?service_name={service_name}'
SQLITE_CONNECT_STR = '{driver}:///{db_file}'

SQL_DRIVER_CX_ORACLE = 'cx_oracle'
SQL_DRIVER_MSSQL = 'pymssql'
SQL_DRIVER_MYSQL = 'pymysql'

SQL_DRIVER_SQLITE = 'sqlite'

MONITOR_STATUS_START = 'start'
MONITOR_STATUS_RUNNING = 'running'
MONITOR_STATUS_END = 'end'

MONITOR_STATUS_CSV_COL_TOTAL = 3
MONITOR_STATUS_COL_STATUS = 2

MONITOR_STATUS_FILE_EXIT_SUFFIX = 'exit'

OPERATION_TYPE_OR = 'or'

CASH_PAYMENT = 'c'
STAGE_PAYMENT = 's'

PL_CASH_REBATE_KW = [
                     'rebate',
                     'cash subsidy',
                     r'lunar new year.*?HK\$([0-9,]+(?:\.[0-9]{2})?)\s?',
                     'management fee allowance',
                     r'\$([0-9,]+(?:\.[0-9]{2})?) .*? voucher',
                     'ad valorem stamp duty',
                     'stamp duty rebate',
                     'stamp duty cash rebate',
                     'stamp duty cash subsidy',
                     'stamp duty payment discount',
                     r'purchased\s?: HK\$([0-9,]+(?:\.[0-9]{2})?)',
                     'Coupon value of',
                     r'(?:coupons|coupon\(s\)) at the total value of',
                     'redeemable/face value of']

PL_CASH_REBATE_EXCLUDE_KW = [ 
                             r'\"The Special Set-off Rebate\"',
                             r'.*?The Purchaser shall pay a licence fee equivalent to.*?',
                             'subject to a cap of an amount equal',
                             r'If the Purchaser chooses the Furniture Cash Subsidy Discount.*, the Purchaser will be offered.*discount on the price',
                             'a licence fee',
                             'ATR Fans',
                             'following specified residential parking spaces by paying an additional purchase price'
                            ]

PL_STAMP_DUTY_KW = ['ad valorem stamp duty',
                     'stamp duty rebate',
                     'stamp duty cash rebate',
                     'stamp duty cash subsidy',
                     'stamp duty payment discount',
                     r'stamp duty (?:subsidy|discount|benefit)',
                     r'\"\s*stamp duty\s*\" benefit',
                     'subsidy of stamp duty benefit',
                     r'\"subsidy of stamp duty\" (?:benefit|discount)']

PL_STAMP_DUTY_EXCLUDE_KW = ['after the subsidy of stamp duty benefit',
                            'subject to a cap of an amount equal to'] 



PL_STAMP_DUTY_YC_KW = ['ad valorem',
                       'equivalent to',
                       'extra stamp duty cash rebate']

PL_STAMP_DUTY_YC_EXCLUDE_KW = [r'discount (?:on|from) the price']

PL_EARLY_SETTLEMENT_KW = ['early settlement',
                          'early completion',
                          'completion benefit',
                          'date of settlement of the balance']

PL_MORTGAGE_REBATE_KW = ['mortgage loan cash rebate',
                         'mortgage cash rebate',
                         'mortgage subsidy rebate',
                         '"not utilized mortgage loan" cash rebate',
                         'early repayment of the specified mortgage loan']

PL_MORTGAGE_REBATE_TYPE_KW = ['drawdown', 
                              'settlement', 
                              'completion']

PL_MORTGAGE_REBATE_NO_OF_DAYS = ['month', 
                                 'day']

PL_EARLY_OCCUPY_KW = ['occupation before completion',
                      'early move-in offer',
                      'occupy-then-pay',
                      'purpose of early occupancy',
                      'early occupation benefit',
                      'grant a licence to the purchaser to move-in',
                      'Lease Benefit']

PL_EARLY_OCCUPY_EXCLUDE_KW = [r'Only applicable.*?Occupy-Then-Pay Payment Plan.*?']

PL_OTHER_IM_DISCOUNT_EXCLUDE_KW = ['樓價餘款於買方簽署臨時買賣合約後',
                                   '臨時訂金於買方簽署臨時買賣合約時繳付',
                                   'shall have already paid',
                                   'purchase two or more residential',
                                   'Eligible Person',
                                   'will be given a fixed sum equivalent to.*of the purchase price as stated in Formal Agreement',
                                   'Qualified Person']

PL_OTH_DISC_OFFER_KW = [r'early bird discount.*?the fixed amount of',
                        r'will be offered HK\$([0-9,]+(?:\.[0-9]{2})?) deduction on the Price',
                        r'after applying all applicable discount\(s\) shall be increased by',
                        r'If the Purchaser chooses.*, the Purchaser will be offered']

PL_TENDER_PAYMENT_INFO_KW = {
                            "type_1": ['shall be paid', 'balance', 'Preliminary Agreement', 'preliminary agreement', 'Acceptance', 'PASP', 'ASP', 'Preliminary 1Agreement'],
                            "type_2": ['shall be paid', 'balance', 'position validly', 'issues notice to complete', 'position to validly'],
                            "type_3": ['balance', 'on or before']
                            }

PL_SPECIFIC_CONDITION_KW = [r'only applicable (?:to|for)',
                            r'payment plan (?:specified stated |)in paragraph'] ## Probably add dev_id

PL_SPECIFIC_CONDITION_EXCLUDE_KW = [r'.*?According to sections.*?']

PL_SPECIFIC_CONDITION_NA_KW = [r'not applicable (?:to|for)']

PL_SPECIFIC_CONDITION_NA_UNIT_KW = [r'not applicable (?:to|for) a specified residential property',
                                    r'not applicable to the Purchaser of Unit',
                                    r'not applicable to a purchaser who purchases any of the \d-bedroom units',
                                    r'not applicable to the Purchaser of all the residential properties']

PL_SPECIFIC_CONDITION_UNIT_GP1_KW = ['floor', 
                                     r'\d+/F', 
                                     '-bedroom', 
                                     'marked with', 
                                     'saleable area of',
                                     'salable area of',
                                     'tower',
                                     'listed in table below']

PL_SPECIFIC_CONDITION_UNIT_GP2_KW = ['unit', 
                                     'flat', 
                                     '-bedroom', 
                                     'marked with', 
                                     'saleable area of',
                                     'tower',
                                     'listed in table below']

PL_SPECIFIC_CONDITION_UNIT_GP3_KW = [
                                     'flat',
                                     'floor',
                                     r'\d+/F', 
                                     'saleable area of',
                                     'tower',
                                     'listed in table below'
                                    ]

PL_SPECIFIC_CONDITION_UNIT_GP4_KW = [
                                     'flat',
                                     'floor',
                                     r'\d+/F', 
                                     'saleable area of',
                                     'tower',
                                     '-bedroom',
                                     'listed in table below']

PL_SPECIFIC_CONDITION_UNIT_GP5_KW = ['floor', 
                                     r'\d+/F', 
                                     '-bedroom', 
                                     'marked with', 
                                     'tower',
                                     'listed in table below']

PL_SPECIFIC_CONDITION_UNIT_GP6_KW = ['floor',
                                     r'\d+/F', 
                                     'marked with', 
                                     'tower',
                                     'listed in table below'
                                    ]

PL_SPECIFIC_CONDITION_UNIT_GP7_KW = ['floor', 
                                     r'\d+/F', 
                                     '-bedroom', 
                                     'marked with', 
                                     'saleable area of',
                                     'listed in table below']

PL_SPECIFIC_CONDITION_UNIT_GP8_KW = [ 
                                     '-bedroom', 
                                     'marked with', 
                                     'saleable area of',
                                     'tower',
                                     'listed in table below']

PL_SPECIFIC_CONDITION_UNIT_GP9_KW = [ 
                                     '-bedroom', 
                                     'marked with', 
                                     'saleable area of',
                                     'listed in table below'
                                     ]

PL_SPECIFIC_CONDITION_UNIT_GP10_KW = [
                                     '-bedroom', 
                                     'marked with',
                                     'listed in table below'
                                    ]

PL_SPECIFIC_CONDITION_UNIT_GP11_KW = [
                                     '-bedroom', 
                                     'marked with',
                                     'listed in table below'
                                    ]

PL_FIRST_MORTGAGE_KW = [
                   'The First Mortgage Loan and its application are subject to the following terms and conditions',
                   'loan amount shall not exceed 85% of',
                   'the maximum amount of the mort'
                   'shall be secured by a first ledgal mrotage',
                   'with a maximum loan amount equivalent to 85%',
                   r'.*?The maximum first mortgage loan amount shall be.*?',
                   r'The maximum amount of (?:\w+(?:\|\w+)*) First Mortgage Loan',
                   'first mortgage',
                   r'apply for a first mortgage loan.*from a (?:lender|finance) company',
                   r'(The Purchaser is advised to enquire with the first mortgagee bank/financial institution)',
                   r'total amount of first mortgage loan \(offered by the first mortgagee bank\)'
                 ]

PL_SECOND_MORTGAGE_KW = [
                        r'second mortgage loan(?:\"\) | )will be offered by finance (?:company|company\(ies\)) arranged by the Vendor',
                        'second mortgage for 30%',
                        'second mortgage',
                        'can apply the second mortgage loan from the vendor',
                        r'The maximum amount of (?:\w+(?:\|\w+)*) Second Mortgage Loan'
                        'shall be secured by a second legal mortgage'
                        ]

PL_FURNITURE_SUBSIDY_KW = [r'.*?does not choose the Furniture upon.*?',
                           r'One-Broom Furniture Voucher Benefit',
                           r'Furniture Subsidy Discount',
                           ]

# PL_FURNITURE_SUBSIDY_EXCLUDE_KW = [r'HK\$([0-9,]+(?:\.[0-9]{2})?) deduction on the Price'
#                            ]

PL_OTH_DISC_BEFORE_KW = ['shall first be deducted from the price, before all other discount benefits']

PL_UNIT_INFO_EXCLUDE_KW = r'Flat (?P<flat>[A-Z]) on the (?P<floor>\d+)(?:st|nd|rd|th) floor is not applicable'