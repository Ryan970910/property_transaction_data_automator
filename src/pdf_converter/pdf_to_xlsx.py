import pdfplumber
import time
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter, range_boundaries
import os
import sys
from utils import *
import glob
import logging
import utils.logging_setup as logging_setup

import unicodedata

class PdfToExcel():
    def __init__(self, pdf_path, pty_part_3_start_page_config_file):
        self.pdf_path = pdf_path
        logging_setup.setup_logging()
        self.logger = logging.getLogger(__name__)
        self.last_page_number = None
        self.table_summary = []
        self.prop_info_table = None
        
        # keep last page from part 3 remark
        self.pty_part_3_start_page_config_file = pty_part_3_start_page_config_file
        self.pty_part_3_start_page = {}
        
        if os.path.exists(pty_part_3_start_page_config_file):
            with open(pty_part_3_start_page_config_file, 'r', encoding='UTF-8') as f:
                self.pty_part_3_start_page = json.load(f)

        
        
    def destroy(self):
        super().destroy()  

    def run_extraction(self):
        func_name = sys._getframe().f_code.co_name
        
        # pdf_path = os.path.join(os.getcwd(),'src')
        # pdf_path_config = get_pdf_path_config(pdf_path)
        
        # for config in pdf_path_config['template']['agency']:
        #     try:
        #         job_params = None
        #         job_params = config
        #         job_params = {"root_path": pdf_path_config["root_path"], **job_params}
                
        #         self.extract_contents_from_pdf(job_params)
  
        #     except Exception as err:
        #         err_msg = err
        #         err_traceback = traceback.format_exc()
            
        #         self.logger.error(f'{func_name}: Error: {err_msg}')
        #         self.logger.error(f'{func_name}: Traceback: {err_traceback}')
        pdf_path = self.pdf_path
        folder_name = 'preview'
        preview_path = os.path.join(pdf_path, folder_name)
        if not os.path.exists(preview_path):
            os.makedirs(preview_path)
        files = glob.glob(pdf_path + '/*.pdf')
         # sort by create datetime in the list
        files.sort(key=os.path.getmtime)
        self.logger.info(f"{len(files)} pdf files found")
        start_time = time.time()
        for file in files:
            try:
                
                self.extract_contents_from_pdf(file, preview_path)
                
            except Exception as err:
                err_msg = err
                err_traceback = traceback.format_exc()
            
                self.logger.error(f'{func_name}: Error: {err_msg}')
                self.logger.error(f'{func_name}: Traceback: {err_traceback}')  
                  
        end_time = time.time()
        program_complet_time = end_time - start_time
        minutes, seconds = divmod(program_complet_time, 60)
        self.logger.info("Extraction program completed in {:02d}:{:02d}".format(int(minutes), int(seconds)))
        num_files = len([file for file in os.listdir(preview_path) if os.path.isfile(os.path.join(preview_path, file))])

        self.logger.info(f"{num_files} pdf files have been converted")
        
    def search_keyword_for_last_page(self, page):
        ## find the header of Remarks page to determine the last page number that contains the target table
        
        pattern_part_two = r"Part(s)?\s*3\s*[!-/:-@[-`{-~]\s*(Remark(s)?|Other Information)"
        pattern_part_three = r"Part(s)?\s*2\s*[!-/:-@[-`{-~]\s*Information on Transaction(s)?"
        extracted_text = page.extract_text()
        normalized_extracted_text = unicodedata.normalize('NFKC', extracted_text)
        match_1 = re.search(pattern_part_two,normalized_extracted_text, re.DOTALL | re.IGNORECASE)
        match_2 = re.search(pattern_part_three,normalized_extracted_text, re.DOTALL | re.IGNORECASE) 
        
        if match_1 and match_2 is None:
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
            pattern_part_two = r"Part(s)?\s*3\s*[!-/:-@[-`{-~]\s*Remark(s)?"
            pattern_part_three = r"Part(s)?\s*2\s*[!-/:-@[-`{-~]\s*Information on Transaction(s)?"
            pattern_pty_file_name = r"\d+_(.*_\d{5}).*\.pdf"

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
                
           
    def extract_contents_from_pdf(self, file, saving_path):   
        self.logger.info("Start Extracting Tables and Remarks From PDF")
        start_time = time.time()
        self.logger.info(f"Current Running File: {file}")
        self.get_last_page_from_pdf(file)
        with pdfplumber.open(file) as pdf:
            tables = []
            terms = []
            
            self.table_summary = []
            flag = True
            for page in pdf.pages[:self.last_page_number]:  
                try:
                    if flag:
                            self.prop_info_table = page.extract_tables()
                            flag = False
                    else:
                        current_page_num = page.page_number
                        extracted_tables = None
                        filtered_tables = None
                        missing_bottom_pos = max([line['bottom'] for line in page.lines]) if page.lines else max(r['bottom'] for r in page.rects)
                        missing_top_pos = min([line['top'] for line in page.lines]) if page.lines else min(r['top'] for r in page.rects)
                        extracted_tables = page.extract_table(table_settings={
                            "explicit_horizontal_lines": [missing_bottom_pos, missing_top_pos, page.layout.width]
                        })
                        
                        for table in extracted_tables:
                            if len(table) > 11:
                                page = page.filter(keep_visible_lines)
                                filtered_tables = page.extract_table(table_settings={
                                                "explicit_horizontal_lines": [missing_bottom_pos, missing_top_pos, page.layout.width]
                                                })
                                break 
                            
                        table_obj = filtered_tables if filtered_tables is not None else extracted_tables  
                                    
                        if table_obj is not None:
                            parsed_tables = []
                            for row in table_obj:
                                if not (isinstance(row, list) and all(elem is None or elem.strip() == "" for elem in row)):
                                    if page.page_number > 2:
                                        
                                        # ignore header field to append on next page starting from page 3
                                        field_date_of_pasp = row[0] if len(row) > 0 else None
                                        field_floor = row[4] if len(row) > 4 else None
                                        field_house_no = row[3] if len(row) > 3 else None
                                        # match Date of PASP or (A)
                                        field_date_of_pasp_exist = (re.search(r'(Date of PASP|\(A\))', field_date_of_pasp, re.IGNORECASE)) if field_date_of_pasp is not None else False
                                        field_floor_exist =  (re.search('\nFloor$', field_floor, re.IGNORECASE)) if field_floor is not None else False
                                        field_house_no_exist = (re.search('House Number', field_house_no, re.IGNORECASE)) if field_house_no is not None else False
                                        
                                        if not (field_date_of_pasp_exist or field_floor_exist or field_house_no_exist):
                                            parsed_tables.append(row)
                                    else:
                                        parsed_tables.append(row)
                                                                        
                            table_size = len(parsed_tables)
                            info = [current_page_num,table_size]
                            
                            parsed_tables = [[current_page_num] + inner_list for inner_list in parsed_tables]
                            if page.page_number == 2:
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
                
            for page in pdf.pages[self.last_page_number:]:
                try:
                    extracted_text = page.extract_text()
                    extracted_text = extracted_text.split('\n')
                    terms.append((extracted_text))
                except Exception as error:
                    err_msg = error
                    err_traceback = traceback.format_exc()
                
                    self.logger.error(f'Error: {err_msg}')
                    self.logger.error(f'Traceback: {err_traceback}')
        
        
        # save last Part 3 start page to file        
        self.logger.info('Save Pty Part 3 Start Page No to json')
        with open(self.pty_part_3_start_page_config_file, "w", encoding='UTF-8') as pty_part_3_start_page_file:
            json.dump(self.pty_part_3_start_page, pty_part_3_start_page_file)
            
        self.logger.info("Start Exporting Tables and Remarks To Excel")
        self.export_contents_to_excel(tables, terms, file, saving_path)
        end_time = time.time()
        file_complet_time = end_time - start_time
        minutes, seconds = divmod(file_complet_time, 60)
        self.logger.info("{} completed in {:02d}:{:02d}".format(os.path.splitext(os.path.basename(file))[0],int(minutes), int(seconds)))
        
    def export_contents_to_excel(self, tables, terms, excel_file, saving_path):
        workbook = Workbook()
        # Sheet Creation -- Prop Info
        sheet1 = workbook.active
        sheet1.title = "Prop Info"
        if len(self.prop_info_table) == 2 and len(self.prop_info_table[0]) == 2: ##海日灣
            for row in self.prop_info_table[0]:
                sheet1.append(row)
            self.logger.info(f'Prop Info is {self.prop_info_table[0]}') # for debug purpose
                
        elif len(self.prop_info_table) == 2: ## Henderson
            for row in self.prop_info_table[1]:
                sheet1.append((row))
            self.logger.info(f'Prop Info is {self.prop_info_table[1]}') # for debug purpose
                
        elif len(self.prop_info_table) == 1:
            for row in self.prop_info_table[0]:
                sheet1.append(row) 
            self.logger.info(f'Prop Info is {self.prop_info_table[0]}') # for debug purpose

        adjust_column_width_by_column_letter(sheet1, {}, 22)
                    
        #Sheet Creation -- Transaction Details       
        sheet2 = workbook.create_sheet(title="Transaction Details")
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
        column_widths = {"A": 6, "F": 10, "H": 10, "I": 16, "J": 30, "K": 50, "L": 30}
        adjust_column_width_by_column_letter(sheet2, column_widths, 12)
        
        # # remove redundant record
        for row in sheet2.iter_rows(min_row=2,max_row=2,min_col=2,max_col=2):
            for cell in row:
                if (cell.value is not None) and re.search(r'Information on Transactions', cell.value, re.IGNORECASE):
                    sheet2.delete_rows(cell.row)
                    break

        # adjust freezed header DATE OF PASP row height to fit 4:3 monitor display
        row_no_date_of_pasp = 2
        for row in sheet2.iter_rows(min_row=1, max_row=5, min_col=2, max_col=3):        
            for cell in row:          
                if (cell.value is not None) and re.search(r'Date of PASP', cell.value, re.IGNORECASE):                        
                    # set fixed height for handling exceptional taller height rendered by excel
                    sheet2.row_dimensions[cell.row].height = 100
                    row_no_date_of_pasp = cell.row
                    
        sheet2.freeze_panes = f'H{row_no_date_of_pasp+1}'
        
                     
        # remove redudant page number value in first column
        pattern = r'House\s?(Number|number)'
        for row in sheet2.iter_rows(min_row=2, max_row=5,min_col=1,max_col=5):
            for cell in row:
                if cell.value is not None and re.search(pattern, str(cell.value)):
                    range_to_clear = f'A1:A{cell.row}'                    
                else:
                    range_to_clear = 'A1:A3'
                    
                min_col,min_row, max_col, max_row = range_boundaries(range_to_clear)
                clear_cell_values(sheet2, min_row, min_col, max_row, max_col)
                    
        ## comment the following logic as large derivation appear in reg trans of some properties
        # term_of_payment_loc = locate_column_index(sheet2, "Terms of Payment")
        # adjust_column_width_by_index(sheet2, term_of_payment_loc)
        # adjust_alignment_based_on_regex(sheet2, r"Terms of Payment")

        #Sheet Creation -- Extraction Result Checker
        sheet3 = workbook.create_sheet(title="Extraction Result Checker")
        sheet3['A1'] = 'Page'
        sheet3['B1'] = 'Number of Row'
        for value in self.table_summary:
            sheet3.append(value)
                        
        for worksheet in workbook.worksheets:
            for column in worksheet.columns:
                column_letter = get_column_letter(column[0].column)
                for cell in column:
                    if cell.value:
                        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                        cell.font = Font(name='New Times Roman', size=10)
        
        # Sheet Creation -- Remarks
        sheet4 = workbook.create_sheet(title="Remarks")
        cell_index = 1
        for text in terms:
            for i, row in enumerate(text, start=1):
                row = str(row).encode('utf-8')
                sheet4.cell(row=cell_index, column=1, value=row)
                cell_index += 1    
                       
        workbook.save(saving_path+"/"+os.path.splitext(os.path.basename(excel_file))[0]+".xlsx")
