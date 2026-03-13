
import re
### Clean property_name field
def clean_property_name(cell_value):
    try:
        if '\n' in cell_value and len(cell_value.splitlines()) == 2:
            property_name = cell_value.splitlines()[1]
        elif '\n' in cell_value and len(cell_value.splitlines()) == 4:
            property_name = cell_value.splitlines()[2] + ' ' + cell_value.splitlines()[3]
        else:
            property_name = cell_value
    except:
        property_name = None

    return property_name

### Clean address field
def clean_address(cell_value):
    try:
        pattern_= r'\([^()]*\)|\*\*.*|\(.*'
        match = re.sub(pattern_, "", cell_value)
        
        pattern_2= r"\n{2,}"
        match_2 = re.sub(pattern_2, "", match)

        if match_2 is not None:
            address = match_2
  
        else:
            address = match

        if '\n' in address:
            address = address.splitlines()[-1]
        else:
            address = address  
    except:
        address = None

    return address  

# clean_address("""崇信街18號 、仁宇圍8號 (地下及公眾停車場)*
# 18 Shung Shun Street, 8 Yan Yue Wai (G/F & Public Vehicle Park)*""")
### Clean phase_no field
def clean_phase_no(cell_value):
    try:
        if cell_value is None:
            phase_no = None

        elif all(char == '-' for char in cell_value):
            phase_no = None

        elif 'N/A' in cell_value:
            phase_no = None
            
        else:
            lines = cell_value.splitlines()
            if len(lines) == 3:
                phase_no = lines[-2] + " " + lines[-1]
            else:
                phase_no = cell_value.splitlines()[1]
                
            chinese_words = re.compile(r'[\u4e00-\u9fff]+')
            match = re.search(chinese_words, phase_no)
            if match is not None:
                phase_no = cell_value.splitlines()[0]
            phase_no = phase_no.replace("^", "")
    except:
        phase_no = None
        
    return phase_no


