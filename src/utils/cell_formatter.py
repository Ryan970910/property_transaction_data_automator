import re
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

def adjust_column_width_by_index(sheet, column_index):
        column_letter = get_column_letter(column_index)
        column_cells = sheet[column_letter]
        max_length = 0
        for cell in column_cells:
            if cell.value:
                cell.alignment = Alignment( wrap_text=True)
                max_length = max(max_length, len(str(cell.value)))
        adjusted_width = (max_length + 2) * 0.07
        sheet.column_dimensions[column_letter].width = adjusted_width
       
def adjust_column_width_by_column_letter(sheet, column_widths, default_width=15):
    for column in sheet.columns:        
        column_letter = get_column_letter(column[0].column)
        if column_letter in column_widths:
            sheet.column_dimensions[column_letter].width = column_widths[column_letter]
        else:
            sheet.column_dimensions[column_letter].width = default_width
               
# def locate_column_index(sheet, cell_value):
#     if cell_value == "Terms of Payment":
#         pattern = r'Terms\s*of\s*Payment'
#     else:
#         pattern = cell_value
#     for row in sheet.iter_rows():
#         for cell in row:
#             if cell.value and re.search(pattern, str(cell.value).strip(), re.IGNORECASE):
#                 return cell.column
                
def adjust_alignment_based_on_regex(sheet, regex_pattern):
    if regex_pattern == "Terms of Payment":
        regex_pattern = r'Terms\s+of\s+Payment'
    else:
        regex_pattern = regex_pattern
    for row in sheet.iter_rows():
        for cell in row:
            if cell.value and re.search(regex_pattern, str(cell.value).strip(), re.IGNORECASE):
                cell.alignment = Alignment(horizontal='center', vertical='center',wrap_text=True)
                if cell.row > 1:
                    cell_above = sheet.cell(row=cell.row-1, column=cell.column)
                    cell_above.alignment = Alignment(horizontal='center', vertical='center',wrap_text=True)
                    
def get_column_index_by_cell_value(sheet, target_value, max_row=None):
    column_index = None
    for row in sheet.iter_rows(max_row=max_row):
        for cell in row:
            if cell.value == target_value:
                column_index = cell.column
                break
        if column_index is not None:
            break

    return column_index