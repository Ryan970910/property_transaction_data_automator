import re
import calendar
from datetime import datetime
from .string_lib import check_empty_str

def standardise_date_format(value):
    # %m/%d/%Y handle The Vertex(6505) and this format should always remain the last one for exception case as month will start at first pos
    date_formats = ['%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d','%m/%d/%Y', '%d %B %Y']
    
    # handle for Eliza Park(9225) for no pasp format
    if (value is None) or check_empty_str(value.replace('--', '').strip()) :
        return None
        
    for format_string in date_formats:
        try:
            date_string = datetime.strptime(value, format_string).date()
            date_string_modified = date_string.strftime("%d/%m/%Y")
            return date_string_modified          
        except:
            continue

def short_to_long_month(date_str):
    month_map = {
        "Jan": "January",
        "Feb": "February",
        "Mar": "March",
        "Apr": "April",
        "May": "May",
        "Jun": "June",
        "Jul": "July",
        "Aug": "August",
        "Sep": "September",
        "Oct": "October",
        "Nov": "November",
        "Dec": "December"
    }
    parts = date_str.split()
    day = int(parts[0])
    month_short = parts[1]
    year = parts[2]

    month_long = month_map[month_short]

    return f"{day} {month_long} {year}"

def convert_full_date_format_to_datetime(value, date_format=None):
    parsed_datetime = None
    
    if check_empty_str(value):
        return parsed_datetime

    patterns = [
        {'from': r'(\d+)\s*(st|nd|th)', 'to': '\g<1>'},
        {'from': r',', 'to': ''},
        {'from': r'\s+', 'to': ' '},
    ]
    
    for pattern in patterns:
        value = re.sub(pattern['from'], pattern['to'], value)

    if date_format is not None:
        date_formats = [date_format]  
        # remove empty space if date_format contain '-' separator
        if '-' in date_format:   
            value = re.sub(r'[\s]+', '', value)
    else:        
        date_formats = ['%d %B %Y', '%B %d %Y','%d %B,%Y', '%B %d,%Y']
        
    for date_format in date_formats:
        try:
            if '%B' in date_format:
                for index, short_month in enumerate(calendar.month_abbr[1:13]):
                    # space after month str to recognize "Jan " instead of "January " to replace
                    value = re.sub(rf'{short_month} ', f'{calendar.month_name[index+1]} ', value)
            parsed_datetime = datetime.strptime(value, date_format)
            return parsed_datetime
        except:
            continue

    return parsed_datetime


