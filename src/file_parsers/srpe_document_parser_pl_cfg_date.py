from providers.constant_sales_managers import * 
from .srpe_document_parser_pl_cfg_common import *

"""
    *** detect date range (from/to date) from sentence in the paragraph ***
"""

# PASP signed on or after 23-01-2023  but on or before 17-02-2023)

REGEX_DATE_DMY_NAMED_MONTH_FORMAT = '\d+(?:st|nd|th){0,1}\s+\w+\s+\d+'
REGEX_DATE_MDY_NAMED_MONTH_FORMAT = '\w+\s+\d+(?:st|nd|th){0,1}[,]{0,1}\s+\d+'

PATTERN_DATE_RANGE = [
    {"regex":  rf"dated on\s*(?P<date_from>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})\s*to\s*(?P<date_to>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})[()]", "code": "PARA_DATE_RANGE_01", "date_type": "period", "date_format": "%d %B %Y"},
    {"regex":  rf"dated between\s*(?P<date_from>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})\s*and\s*(?P<date_to>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})[,()]", "code": "PARA_DATE_RANGE_02", "date_type": "period", "date_format": "%d %B %Y"},
    {"regex":  rf"dated from\s*(?P<date_from>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})\s*to\s*(?P<date_to>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})$", "code": "PARA_DATE_RANGE_03", "date_type": "period", "date_format": "%d %B %Y"}, 
    {"regex":  rf"between\s*(?P<date_from>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})\s*and\s*(?P<date_to>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})\s*\(both (?:dates|days) inclusive\)", "code": "PARA_DATE_RANGE_02", "date_type": "period", "date_format": "%d %B %Y"},
    
]

PATTERN_DATE_RANGE_INCL = [
    {"regex":  rf"on\s*or\s*after\s(?P<date_to>[0-9\-\s]*)but\s*on\s*or\s*before\s*(?P<date_from>[0-9\-\s]*)", "code": "PARA_DATE_RANGE_04", "date_type": "period", "date_format": "%d-%m-%Y"}, 
    {"regex":  rf"From (?P<date_from>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})\s*to\s*(?P<date_to>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})", "code": "PARA_DATE_RANGE_05", "date_type": "period", "date_format": "%d %B %Y"},      
]    

PATTERN_DATE_ON_AND_AFTER = [
    {"regex":  rf"dated on or after(?P<date_on_and_after>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})[()]", "code": "PARA_DATE_FROM_01", "date_type": "period", "date_format": "%d %B %Y"}, 
    {"regex":  rf"dated from(?P<date_on_and_after>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})onward", "code": "PARA_DATE_FROM_02", "date_type": "period", "date_format": "%d %B %Y"}, 
    {"regex":  rf"on\s*or\s*after\*(?P<date_on_and_after>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})\)", "code": "PARA_DATE_FROM_03", "date_type": "period", "date_format": "%d-%m-%Y"} ,  
    {"regex":  rf"starting from\s*(?P<date_on_and_after>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})(\.|\n)", "code": "PARA_DATE_FROM_04", "date_type": "period", "date_format": "%d %B %Y"}, 
]

PATTERN_DATE_BEFORE = [
    {"regex":  rf"dated before\s*(?P<date_before>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})[()]", "code": "PARA_DATE_TO_01", "date_type": "period", "date_format": "%d %B %Y"}, 
]

PATTERN_DATE_BEFORE_INCL = [
    {"regex":  rf"on\s*or\s*before\s(?P<date_on_and_before>[0-9\-\s]*)\)", "code": "PARA_DATE_TO_02", "date_type": "period", "date_format": "%d-%m-%Y"},
    {"regex":  rf"on\s*or\s*before\s*(?P<date_on_and_before>{REGEX_DATE_DMY_NAMED_MONTH_FORMAT})(?:\s+|$|[^0-9])", "code": "PARA_DATE_TO_03", "date_type": "period", "date_format": "%d %B %Y"},
    {"regex":  rf"on\s*or\s*before\s*(?P<date_on_and_before>{REGEX_DATE_MDY_NAMED_MONTH_FORMAT})(?:\s+|$|[^0-9])", "code": "PARA_DATE_TO_04", "date_type": "period", "date_format": "%B %d %Y"},
    {"regex":  rf"until\s*(?P<date_on_and_before>{REGEX_DATE_MDY_NAMED_MONTH_FORMAT})(?:\s+|$|[^0-9]|\.)", "code": "PARA_DATE_TO_05", "date_type": "period", "date_format": "%B %d %Y"},
]

