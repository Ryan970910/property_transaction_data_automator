import pdfplumber
import time
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter, range_boundaries
import os
import sys
from utils import *
import logging
import utils.logging_setup as logging_setup

import unicodedata
from providers.rt_orm import *
from providers.srpe_orm import *
from providers import RtDbConnector

class PdfToExcelPL():
    def __init__(self, rt_db_connector:RtDbConnector, record, pl_root_path, pty_part_3_start_page_config_file_pl):
        self.pl_root_path = pl_root_path
        self.record = record
        self.rt_db_connector = rt_db_connector
        self.logger = logging.getLogger(__name__)
        logging_setup.setup_logging()
        self.last_page_number = None
        self.table_summary = []
        self.prop_info_table = None
        self.num_files = 0
        self.updated_items_temp = {"file_conv_status_part1":None, "file_conv_status_part2":None,'rec_status':REC_STATUS_ACTIVE,
                                   "srpe_dev_doc_id":None, "file_name": None, "doc_part_2_last_page":None}

        # keep last page from part 3 remark
        self.pty_part_3_start_page_config_file_pl = pty_part_3_start_page_config_file_pl
        self.pty_part_3_start_page = {}
        
        if os.path.exists(pty_part_3_start_page_config_file_pl):
            with open(pty_part_3_start_page_config_file_pl, 'r', encoding='UTF-8') as f:
                self.pty_part_3_start_page = json.load(f)

        
        
    def destroy(self):
        super().destroy()  

    def run_extraction(self):
        func_name = sys._getframe().f_code.co_name
    
        start_time = time.time()
        # num_files = 0
    
        folder_name = 'preview'
        dev_doc_id = self.record['SRPE_DEV_DOC_ID']
        dev_id = self.record['DEV_ID']
        pdf_file = os.path.normpath(os.path.join(self.pl_root_path, str(self.record['FILE_PATH'])))
        parent_folder = os.path.dirname(pdf_file)
        preview_folder = os.path.join(parent_folder, folder_name)
        if not os.path.exists(preview_folder):
            os.makedirs(preview_folder)
            
        try:
            self.extract_contents_from_pdf(pdf_file, preview_folder, dev_doc_id,dev_id)
            self.num_files += 1
                    
        except Exception as error:
            err_msg = error
            err_traceback = traceback.format_exc()     
            
            self.logger.error(f'{func_name}: Error: {err_msg}')
            self.logger.error(f'{func_name}: Traceback: {err_traceback}') 
                    
        end_time = time.time()
        program_complet_time = end_time - start_time
        minutes, seconds = divmod(program_complet_time, 60)
        self.logger.info("Extraction program completed in {:02d}:{:02d}".format(int(minutes), int(seconds)))
        self.logger.info(f"{self.num_files} files have been converted")
            
    def search_keyword_for_last_page(self, page):
        ## find the header of Remarks page to determine the last page number that contains the target table
        
        pattern_part_two = r"Description of|Part(s)?\s*2\s*[!-/:-@[-`{-~]\s*Information on Area and Price" 
        pattern_part_three = r"Part(s)?\s*3\s*[!-/:-@[-`{-~]\s*(Remark(s)?)|Other Information|Other Informati他on|\(1\)\s*準買家應.{0,5}閱期數"
        extracted_text = page.extract_text()
        normalized_extracted_text = unicodedata.normalize('NFKC', extracted_text)
        match_1 = re.search(pattern_part_two,normalized_extracted_text, re.DOTALL | re.IGNORECASE)
        match_2 = re.search(pattern_part_three,normalized_extracted_text, re.DOTALL | re.IGNORECASE) 
        
        if match_1 is None and match_2:
            self.last_page_number = page.page_number - 1
            self.logger.info(f"The last target table is at Page {self.last_page_number}")
            return True, self.last_page_number
        elif match_1 and match_2: ## Handle the case that Part 2 and Part 3 on the same page
            self.last_page_number = page.page_number
            self.logger.info(f"The last target table is at Page {self.last_page_number}")
            return True, self.last_page_number            
        else:
            pass # keep searching
        
        return False, None
                
    def get_last_page_from_pdf(self, file):
        with pdfplumber.open(file) as pdf:
            ## find the header of Remarks page to determine the last page number that contains the target table
            pattern_pty_file_name = r".*-(.*-\d{5}).*\.pdf"

            start_page_no_last_page, pty_name = None, None
            match = re.match(pattern_pty_file_name, os.path.basename(file), re.IGNORECASE)
            if match:
                pty_name=match.group(1)
                if pty_name in self.pty_part_3_start_page:
                    start_page_no_last_page = self.pty_part_3_start_page[pty_name]

            pdf_total_page = len(pdf.pages)
            self.logger.info(f'Total no of page in pdf is {pdf_total_page}')
            
            found, last_page_no = None, None
            
            if start_page_no_last_page is not None:
                # -2 for buffer for start page
                self.logger.info(f'Search from previous captured page no {start_page_no_last_page}')                
                for page_no in range(max(0, start_page_no_last_page - 2), pdf_total_page): 
                    page = pdf.pages[page_no]
                    found, last_page_no = self.search_keyword_for_last_page(page)
                    if found and pty_name is not None:                        
                        self.pty_part_3_start_page[pty_name] = last_page_no
                        break

            if not found:                                       
                if pdf_total_page <= 100:
                    self.logger.info('Search from last page')
                    for page_no in reversed(range(len(pdf.pages))): 
                        page = pdf.pages[page_no]
                        found, last_page_no = self.search_keyword_for_last_page(page)
                        if found:                        
                            self.pty_part_3_start_page[pty_name] = last_page_no
                            break
                else:
                    start_page_no = min(100, pdf_total_page // 5)
                        
                    found = False
                    self.logger.info(f'Search from page {start_page_no}')
                    for page_no in range(start_page_no, pdf_total_page): 
                        page = pdf.pages[page_no]
                        found, last_page_no = self.search_keyword_for_last_page(page)
                        if found:                        
                            self.pty_part_3_start_page[pty_name] = last_page_no
                            break

                    # if not found, start from page 1
                    if not found: 
                        self.logger.info(f'Search from beginning')
                        for page_no in range(pdf_total_page): 
                            page = pdf.pages[page_no]
                            found, last_page_no = self.search_keyword_for_last_page(page)
                            if found:                        
                                self.pty_part_3_start_page[pty_name] = last_page_no
                                break
                
    def check_duplicated_chars(self, page):
        field_floor = r'[\n]{0,}Floor'
        field_unit = r'[\n]{0,}Unit'
        extracted_table_ori = page.extract_table()
        cleaned_page = page.dedupe_chars(tolerance=1)
        extracted_table_cleaned = cleaned_page.extract_table()
        unit_ori, floor_ori, floor_cleaned, unit_cleaned = '', '', '', ''
        
        for row_ori, index in zip(extracted_table_ori, range(0,len(extracted_table_ori)+1)):
            concated_row = ' '.join(item for item in row_ori if item is not None)
            match_field_floor = re.search(field_floor, concated_row)
            match_field_unit = re.search(field_unit, concated_row)
            
            if match_field_floor and match_field_unit:
                counter = 1
                while True:
                    next_ele_ori = extracted_table_ori[index+counter]
                    next_ele_cleaned = extracted_table_cleaned[index+counter]
                    if all(value is not None for value in next_ele_ori[1:6]):
                        floor_ori = next_ele_ori[1]
                        unit_ori = next_ele_ori[2]
                        floor_cleaned = next_ele_cleaned[1]
                        unit_cleaned = next_ele_cleaned[2]
                        break
                    else:
                        counter += 1
                        continue   
                break        
        
        if len(floor_ori) / 2 == len(floor_cleaned) or len(unit_ori) / 2 == len(unit_cleaned):
            return True
        else:
            return False
            
    def extract_contents_from_pdf(self, file, saving_path, dev_doc_id, dev_id):   
        self.logger.info("Start Extracting Tables and Remarks From PDF")
        start_time = time.time()
        updated_items = self.updated_items_temp.copy()
        items_list = []
        
        ## check the file exits or not
        try:
            if not os.path.exists(file):
                raise FileNotFoundError
        except FileNotFoundError as error:
            updated_items['rec_status'] = 'F'
        
        self.logger.info(f"Current Running File: {file}")
        self.get_last_page_from_pdf(file)
        with pdfplumber.open(file) as pdf:
            tables = []
            # terms = []         
            self.table_summary = []
            self.prop_info_table = []
            file_name = os.path.basename(file)

            start_page_p2 = None
            flag = True
            for page in pdf.pages[:self.last_page_number+1]:  
                if flag:
                        try:
                            pattern = r'Description\s*of\s*Residential\s*Property|Information on Area and Price|Description\s*of\s*' 
                            extracted_text = page.extract_text()
                            normalized_extracted_text = unicodedata.normalize('NFKC', extracted_text)
                            match = re.search(pattern,normalized_extracted_text, re.DOTALL | re.IGNORECASE)
                            if match is None:
                                self.prop_info_table.append(page.extract_tables())
                            elif match and dev_id == 10665:
                                self.prop_info_table.append(page.extract_tables()[0:3])
                                start_page_p2 = page.page_number
                                flag=False
                            else:
                                flag = False
                                start_page_p2 = page.page_number
                            
                            updated_items['file_conv_status_part1'] = FILE_CONV_STATUS_COMPLETE
                               
                        except Exception as error:
                            err_msg = error
                            err_traceback = traceback.format_exc()
                        
                            self.logger.error(f'Error: {err_msg}')
                            self.logger.error(f'Traceback: {err_traceback}')
                            
                            updated_items['file_conv_status_part1'] = FILE_CONV_STATUS_ERROR
                            
                else:
                    try:
                        page = pdf.pages[page.page_number-2]
                        current_page_num = page.page_number
 
                        extracted_tables = None
                        filtered_tables = None
                        # missing_bottom_pos = max([line['bottom'] for line in page.lines]) if page.lines else max(r['bottom'] for r in page.rects)
                        # missing_top_pos = min([line['top'] for line in page.lines]) if page.lines else min(r['top'] for r in page.rects)
                        # table_settings={
                        #     "explicit_horizontal_lines": [missing_bottom_pos, missing_top_pos, page.layout.width],
                        #     "snap_tolerance": 7.2
                        # }
           
                        if self.check_duplicated_chars(pdf.pages[start_page_p2 - 1]):
                            page = page.dedupe_chars(tolerance=1)
                        else:
                            page = page
                            
                        extracted_tables = page.extract_table()               
                        page = page.filter(keep_visible_lines)
                        # filtered_tables = page.extract_table(table_settings={
                        #                     "explicit_horizontal_lines": [missing_bottom_pos, missing_top_pos, page.layout.width]
                        #                     })
                        filtered_tables = page.extract_table()
                                                    
                        table_obj = filtered_tables if filtered_tables is not None else extracted_tables  
                        
                        # if dev_id in [9225,5685,9925]:
                        #     for index,row in enumerate(table_obj):
                        #         field_floor = row[0] if len(row) > 1 else None
                        #         field_of_desp = row[0] if len(row) > 1 else None
                        #         field_floor_exist = (re.search(r'[\n]{0,}Floor$', field_floor, re.IGNORECASE)) if field_floor is not None else False
                        #         field_of_desp_exist = (re.search(r'Description of|Descripton of|大廈名稱|\nBlockName|樓層|Floor|物業的描述|\nDescription\s*of\s*Residential|\n{0,1}Part\s*2', field_of_desp, re.IGNORECASE)) if field_of_desp is not None else False
                        #         if isinstance(row, list) and len(row) == 15:
                        #             if field_floor_exist:
                        #                 row.insert(0, '大廈名稱\nBlockName')
                        #             elif field_of_desp_exist:
                        #                 row.insert(1, None)
                        #             else:
                        #                 row.insert(0, None)
                        
                        # if dev_id in [765, 1365, 2585]:
                        #     for index,row in enumerate(table_obj):
                        #         field_house = row[0] if len(row) > 1 else None
                        #         field_of_desp = row[0] if len(row) > 1 else None
                        #         field_house_exist = (re.search(r'House number', field_house, re.IGNORECASE)) if field_house is not None else False
                        #         field_of_desp_exist = (re.search(r'Description of|Descripton of|大廈名稱|\nBlockName|樓層|Floor|物業的描述|\nDescription\s*of\s*Residential|\n{0,1}Part\s*2', field_of_desp, re.IGNORECASE)) if field_of_desp is not None else False
                        #         if isinstance(row, list) and len(row) == 14:
                        #             if field_house_exist:
                        #                 row.insert(0, '大廈名稱\nBlockName')
                        #                 row.insert(1, '樓層\nFloor')
                        #             elif field_of_desp_exist:
                        #                 row.insert(1, None)
                        #                 row.insert(2, None)
                        #             else:
                        #                 row.insert(0, None)
                        #                 row.insert(1, None)
                        
                        table_obj = add_back_block_column(table_obj)
                        
                        if dev_id in [8485]:
                            for index, row in enumerate(table_obj):
                                for sub_index, ele in enumerate(row):
                                    if ele is not None and '售價\n(元)' in ele and 'Price\n($)' not in ele:
                                        row[sub_index] = '售價\n(元)\nPrice\n($)'
                                
                            if table_obj[0][0] is not None and 'Description of Residential Property' in table_obj[0][0]:
                                table_obj[2] = [f"{x or 'None'}\n{y or 'None'}" for x, y in zip(table_obj[2], table_obj[3])]
                                table_obj[2][0:6] = [None] * 6
                                del table_obj[3]
                        
                        if dev_id in [625,4065]:                               
                            if table_obj[0][0] is not None and 'Description of Residential Property' in table_obj[0][0]:
                                table_obj[1] = [f"{x or 'None'}\n{y or 'None'}" for x, y in zip(table_obj[1], table_obj[2])]
                                del table_obj[2]
                                                         
                        if table_obj is not None:
                            parsed_tables = []
                            
                            for row, index in zip(table_obj,range(0,len(table_obj)+1)):
                                if all(value is None for value in row[0:5]) and all(value_2 is None for value_2 in table_obj[index - 1][6:16]):
                                    table_obj[index - 1][6:16] = row[6:16]
                                    table_obj.remove(row)
                                elif all(value is None for value in row[3:15]) and all(value_2 is None for value_2 in table_obj[index - 1][0:5]):
                                    table_obj[index - 1][0:3] = row[0:3]
                                    table_obj.remove(row)
                                elif all(value is None for value in row[0:4]) and row[4] is not None:
                                    table_obj[index - 1][4] = '\n'.join([table_obj[index - 1][4],row[4]])
                                    table_obj.remove(row)
                                elif row[0] is not None and "Part2" in row[0]:
                                    table_obj.remove(row)
                                elif all(value is None for value in row[0:6]) and 'Price List' in row[14]:
                                    table_obj.remove(row)
                                    
                            for row, index in zip(table_obj,range(0,len(table_obj)+1)):
                                if not (isinstance(row, list) and all(elem is None or elem.strip() == "" for elem in row)):
                                        
                                    if page.page_number > start_page_p2:
                                        # ignore header field to append on next page starting from page 3
                                        field_of_desp = row[0] if len(row) > 0 else None
                                        field_floor = row[1] if len(row) > 1 else None
                                        # match Description of Residential
                                        field_of_desp_exist = (re.search(r'Description of|Descripton of|大廈名稱|\nBlockName|樓層|Floor|物業的描述|\nDescription\s*of\s*Residential|\n{0,1}Part\s*2|House number', field_of_desp, re.IGNORECASE)) if field_of_desp is not None else False
                                        field_floor_exist =  (re.search(r'[\n]{0,}Floor$|[\n]{0,}Tower$', field_floor, re.IGNORECASE)) if field_floor is not None else False
                                        if not (field_of_desp_exist or field_floor_exist):
                                            parsed_tables.append(row)
                                    elif index >= 2:
                                        # In page 2, header >=3, start to exclude header which is not price list data e.g. L'AQUATIQUE_逸璟．龍灣-6S-71070231228004PR.pdf
                                        field_of_desp = row[0] if len(row) > 0 else None
                                        field_of_desp_exist = (re.search(r'Description of|Descripton of|大廈名稱|\nBlockName|樓層|Floor|物業的描述|\nDescription\s*of\s*Residential|\n{0,1}Part\s*2|House number', field_of_desp, re.IGNORECASE)) if field_of_desp is not None else False
                                        if not field_of_desp_exist:                                        
                                            parsed_tables.append(row)
                                    else:
                                        parsed_tables.append(row)
                                                                                    
                                                                        
                            table_size = len(parsed_tables)
                            info = [current_page_num,table_size]
                            
                            parsed_tables = [[current_page_num] + inner_list for inner_list in parsed_tables]
                            if page.page_number == start_page_p2:
                                parsed_tables.insert(0,current_page_num)
                            tables.append(parsed_tables)
                            self.table_summary.append(info) 

                        else:
                            self.logger.error(f'[{os.path.basename(file)}] Page {current_page_num} contain empty record. Please check')   

                        
                    except Exception as error:
                        err_msg = error
                        err_traceback = traceback.format_exc()
                    
                        self.logger.error(f'Error: {err_msg}')
                        self.logger.error(f'Traceback: {err_traceback}')   
                        
                        updated_items['file_conv_status_part2'] = FILE_CONV_STATUS_ERROR
        
        if len(tables) == 0:       
            raise Exception("Converted Result of Part 2 is empty")
                        
        updated_items['file_conv_status_part2'] = FILE_CONV_STATUS_COMPLETE if updated_items['file_conv_status_part2'] != FILE_CONV_STATUS_ERROR else updated_items['file_conv_status_part2'] 
        updated_items['doc_part_2_last_page'] = self.last_page_number        
        updated_items['srpe_dev_doc_id'] = dev_doc_id
        updated_items['file_name'] = file_name 
        items_list.append(updated_items)                
        update_convert_status = self.rt_db_connector.create_and_update_objects(items_list, SrpeDevDoc, ['srpe_dev_doc_id',
                                                                                                        'file_name'])

        # save last Part 3 start page to file        
        self.logger.info('Save Pty Part 3 Start Page No to json')
        with open(self.pty_part_3_start_page_config_file_pl, "w", encoding='UTF-8') as pty_part_3_start_page_file_pl:
            json.dump(self.pty_part_3_start_page, pty_part_3_start_page_file_pl)
            
        self.logger.info("Start Exporting Tables and Remarks To Excel")
        self.export_contents_to_excel(tables, file, saving_path)
        end_time = time.time()
        file_complet_time = end_time - start_time
        minutes, seconds = divmod(file_complet_time, 60)
        self.logger.info("{} completed in {:02d}:{:02d}".format(os.path.splitext(os.path.basename(file))[0],int(minutes), int(seconds)))
        
    def export_contents_to_excel(self, tables, excel_file, saving_path):
        workbook = Workbook()
        # Sheet Creation -- Prop Info
        sheet1 = workbook.active
        sheet1.title = "Prop Info"
        
        for tab in range(len(self.prop_info_table)):
            for ele in self.prop_info_table[tab]:
                for inner_tab in ele:
                    sheet1.append(inner_tab)
        
        self.logger.info(f'Prop Info is {self.prop_info_table[0]}') # for debug purpose

        adjust_column_width_by_column_letter(sheet1, {}, 22)
        #Sheet Creation -- Transaction Details       
        sheet2 = workbook.create_sheet(title="Information on Area and Price")
        for table in tables:
            if table is not None:
                for row in table:
                    if type(row) == int:
                        row = [str(row)]
                    if is_nested_list(row):
                        for i in row:
                            sheet2.append(i)
                    else:
                        sheet2.append(row)

        # set default freeze panes not revolved the following logics
        sheet2.freeze_panes = 'H4'
        # set custom width
        column_widths = {"B": 20, "E": 30, "F": 20, "G": 30, "H": 30}
        adjust_column_width_by_column_letter(sheet2, column_widths, 12)
        
        # adjust freezed header DATE OF PASP row height to fit 4:3 monitor display
        row_no_desc = 2
        for row in sheet2.iter_rows(min_row=1, max_row=4, min_col=2, max_col=3):        
            for cell in row:          
                if (cell.value is not None) and re.search(r'(Description of Residential)', cell.value, re.IGNORECASE):                        
                    # set fixed height for handling exceptional taller height rendered by excel
                    sheet2.row_dimensions[cell.row].height = 100
                    row_no_desc = cell.row
                    
        sheet2.freeze_panes = f'H{row_no_desc+2}'
                       
        # remove redudant page number value in first column
        # pattern = r'Floor'
        # for row in sheet2.iter_rows(min_row=2, max_row=5,min_col=1,max_col=5):
        #     for cell in row:
        #         if cell.value is not None and re.search(pattern, str(cell.value)):
        #             range_to_clear = f'A1:A{cell.row}'                    
        #         else:
        #             range_to_clear = 'A1:A3'
                    
        #         min_col,min_row, max_col, max_row = range_boundaries(range_to_clear)
        #         clear_cell_values(sheet2, min_row, min_col, max_row, max_col)
                        
        for worksheet in workbook.worksheets:
            for column in worksheet.columns:
                column_letter = get_column_letter(column[0].column)
                for cell in column:
                    if cell.value:
                        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                        cell.font = Font(name='New Times Roman', size=10)
   
        workbook.save(saving_path+"/"+os.path.splitext(os.path.basename(excel_file))[0]+".xlsx")
