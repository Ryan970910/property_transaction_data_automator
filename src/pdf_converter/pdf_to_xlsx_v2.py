import pdfplumber
import time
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
from providers.rt_orm import *
from providers.srpe_orm import *
from providers import RtDbConnector

class PdfToExcel():
    def __init__(self, rt_db_connector:RtDbConnector, record, pdf_path, pty_part_3_start_page_config_file):
        self.last_error = None
        self.error_count = 0
        self.pdf_path = pdf_path
        self.record = record
        self.rt_db_connector = rt_db_connector
        logging_setup.setup_logging()
        self.logger = logging.getLogger(__name__)
        self.last_page_number = None
        self.table_summary = []
        self.prop_info_table = None
        # remove default record which 'rec_status':REC_STATUS_ACTIVE as final status will be changed to REC_STATUS_ACTIVE instead
        self.updated_items_temp = {"file_conv_status_part1":None, "file_conv_status_part2":None,
                                   "srpe_dev_doc_id":None, "file_name": None, "doc_part_2_last_page":None}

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
        
        folder_name = 'preview'
        dev_id = self.record['DEV_ID']
        dev_doc_id = self.record['SRPE_DEV_DOC_ID']
        part2_last_page = self.record['DOC_PART_2_LAST_PAGE']
        pdf_file = os.path.normpath(os.path.join(self.pdf_path, str(self.record['FILE_PATH'])))
        parent_folder = os.path.dirname(pdf_file)
        preview_folder = os.path.join(parent_folder, folder_name)
        if not os.path.exists(preview_folder):
            os.makedirs(preview_folder)
            
        try:
            self.extract_contents_from_pdf(pdf_file, preview_folder, dev_id, dev_doc_id, part2_last_page)
                    
        except Exception as error:
            err_msg = error
            err_traceback = traceback.format_exc()     
            
            self.logger.error(f'{func_name}: Error: {err_msg}')
            self.logger.error(f'{func_name}: Traceback: {err_traceback}') 
                    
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
                
    def get_last_page_from_pdf(self, file, dev_id):
        with pdfplumber.open(file) as pdf:
            ## find the header of Remarks page to determine the last page number that contains the target table
            pattern_part_two = r"Part(s)?\s*3\s*[!-/:-@[-`{-~]\s*Remark(s)?"
            pattern_part_three = r"Part(s)?\s*2\s*[!-/:-@[-`{-~]\s*Information on Transaction(s)?"
            pattern_pty_file_name = r"(.*-\d{5}).*\.pdf"

            start_page_no_last_page, pty_name = None, None
            match = re.match(pattern_pty_file_name, os.path.basename(file), re.IGNORECASE)
            if match:
                pty_name=match.group(1)
            #     if pty_name in self.pty_part_3_start_page:
            #         start_page_no_last_page = self.pty_part_3_start_page[pty_name]
            
            start_page_no_last_page = self.rt_db_connector.get_previous_rt_page2_last_page(dev_id)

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
                            
    def check_if_first_page(self, file):
        start_page = None
        with pdfplumber.open(file) as pdf:
            for page in pdf.pages[1:]:
                extracted_table = page.extract_table()
                if extracted_table is not None:
                    start_page = page.page_number
                    break
        
        return start_page
            
    def extract_contents_from_pdf(self, file, saving_path, dev_id, dev_doc_id, part2_last_page):   
        self.logger.info("Start Extracting Tables and Remarks From PDF")
        start_time = time.time()
        updated_items = self.updated_items_temp.copy()
        items_list = []
        last_error, last_error_count = None, 0
        ## check the file exits or not
        try:
            if not os.path.exists(file):
                raise FileNotFoundError
        except FileNotFoundError as error:
            updated_items['rec_status'] = 'F'
        
        self.logger.info(f"Current Running File: {file}")
        
        if part2_last_page is None:
            self.get_last_page_from_pdf(file, dev_id)
        else:
            self.last_page_number = part2_last_page
        
        with pdfplumber.open(file) as pdf:
            tables = []
            terms = []
            self.table_summary = []
            self.prop_info_table = []
            file_name = os.path.basename(file)
            
            flag = True
            skip_next_page = None
            skip_first_list = None
            starting_page = self.check_if_first_page(file)
            for page in pdf.pages[:self.last_page_number]:
                # next_page_extracted_tables = None
                if flag:
                    try:
                        self.prop_info_table = page.extract_tables()
                        flag = False
                        updated_items['file_conv_status_part1'] = FILE_CONV_STATUS_COMPLETE
                        
                    except Exception as error:
                        err_msg = error
                        err_traceback = traceback.format_exc()
                    
                        self.logger.error(f'Error: {err_msg}')
                        self.logger.error(f'Traceback: {err_traceback}')
                        
                        updated_items['file_conv_status_part1'] = FILE_CONV_STATUS_ERROR
                        
                elif not flag and not skip_next_page and page.page_number >= starting_page:
                    try:
                        current_page_num = page.page_number
                        next_page = pdf.pages[current_page_num] # start from 0, therefore put current_page_num
                        extracted_tables = None
                        filtered_tables = None
                        if dev_id == 8085 or dev_id == 9065:
                            buttom_boundary = page.height
                        else:
                            buttom_boundary = 580
                        top_boundary = 15
                        missing_bottom_pos = min(max([line['bottom'] for line in page.lines]) if page.lines else max(r['bottom'] for r in page.rects),  buttom_boundary)
                        missing_top_pos = max(min([line['top'] for line in page.lines]) if page.lines else min(r['top'] for r in page.rects), top_boundary)
                        page = page.filter(keep_visible_lines)
                        next_page = next_page.filter(keep_visible_lines)
                        if page.page_number > starting_page and next_page_extracted_tables is not None:
                            extracted_tables = next_page_extracted_tables
                        else:
                            extracted_tables = page.extract_table(table_settings={
                            "explicit_horizontal_lines": [missing_bottom_pos, missing_top_pos],
                            "snap_tolerance": 7.2
                        })
                
                        if next_page.page_number <= self.last_page_number:
                            np_missing_bottom_pos = min(max([line['bottom'] for line in next_page.lines]) if next_page.lines else max(r['bottom'] for r in next_page.rects),  buttom_boundary)
                            np_missing_top_pos = max(min([line['top'] for line in next_page.lines]) if next_page.lines else min(r['top'] for r in next_page.rects), top_boundary)
                            next_page_extracted_tables = next_page.extract_table(table_settings={
                                "explicit_horizontal_lines": [np_missing_bottom_pos, np_missing_top_pos],
                                "snap_tolerance": 7.2
                            })
                        else:
                            next_page_extracted_tables = None
                             
                        # for table in extracted_tables:
                        #     if len(table) > 11:
                        #         page = page.filter(keep_visible_lines)
                        #         filtered_tables = page.extract_table(table_settings={
                        #                         "explicit_horizontal_lines": [missing_bottom_pos, missing_top_pos, page.layout.width]
                        #                         })
                        #         break 
                        if dev_id == 4585:
                            pattern = r'Car-parking'
                            updated_table = []
                            for table in extracted_tables:
                                table.insert(4, '')
                                target_position = None
                                table_copy = table.copy()
                                for ele in table:
                                    if ele is not None:
                                        match = re.findall(pattern, ele,re.IGNORECASE)   
                                        if len(match) != 0:
                                            target_position = table.index(ele)
                                            break
                                if target_position != None:
                                    table_copy.insert(target_position+2, "車位(如有)\nCar-parking\nspace (if any)")
                                else:
                                    table_copy.insert(4, '')
                                updated_table.append(table_copy)
                            extracted_tables = updated_table
                        elif dev_id == 9225:
                            for row in extracted_tables:
                                if isinstance(row, list) and len(row) == 10:
                                    row.insert(3, '')
                            if next_page_extracted_tables is not None:
                                for row in next_page_extracted_tables:
                                    if isinstance(row, list) and len(row) == 10:
                                        row.insert(3, '')
                            
                        table_obj = filtered_tables if filtered_tables is not None else extracted_tables  
                        if table_obj is not None:
                            parsed_tables = remove_column_names(table_obj,current_page_num,starting_page)
                            if next_page_extracted_tables is not None:
                                next_page_extracted_tables = remove_column_names(next_page_extracted_tables,current_page_num,starting_page)
                                
                            updated_parsed_tables = []
                            if starting_page != self.last_page_number and current_page_num != self.last_page_number:  
                                for index, row in enumerate(parsed_tables):
                                    field_date_of_pasp = row[0] if len(row) > 0 else None
                                    field_floor = row[4] if len(row) > 4 else None
                                    if field_floor is not None:
                                        field_floor = field_floor.replace('.','')
                                    field_house_no = row[3] if len(row) > 3 else None
                                    field_date_of_pasp_exist = (re.search(r'(Date\s*of\s*PASP|\(A\))', field_date_of_pasp, re.IGNORECASE)) if field_date_of_pasp is not None else False
                                    field_floor_exist =  (re.search(r'(?:\nFloor$|House Number)', field_floor, re.IGNORECASE)) if field_floor is not None else False
                                    field_house_no_exist = (re.search('House Number', field_house_no, re.IGNORECASE)) if field_house_no is not None else False   
                                                                
                                    # merge next line cells
                                    if all(element == '' or element is None for element in row[:-3]) and skip_first_list:
                                        skip_first_list = False
                                        continue
                                    elif field_date_of_pasp_exist or field_floor_exist or field_house_no_exist:
                                        updated_parsed_tables.append(row)
                                        continue
                                    elif next_page_extracted_tables is not None:
                                        ## remove list with all empty strings
                                        next_page_extracted_tables = [sublist for sublist in next_page_extracted_tables if any(element != '' and element is not None for element in sublist)]

                                        if all(element == '' or element is None for element in next_page_extracted_tables[0][:-3]) \
                                            and (next_page_extracted_tables[0][-2] not in ('', None) or next_page_extracted_tables[0][-3] not in ('', None)) \
                                            and index == len(parsed_tables) - 1:
                                                row = [x + '\n' + y if x is not None and y is not None else (x or y) for x, y in zip(row, next_page_extracted_tables[0])]
                                                if len(next_page_extracted_tables) == 1:
                                                    skip_next_page = True
                                                    next_page_extracted_tables = None
                                                else:
                                                    skip_first_list = True
                                        updated_parsed_tables.append(row)
                            else:
                                if current_page_num == self.last_page_number:
                                    for index, row in enumerate(parsed_tables):
                                        if all(element == '' or element is None for element in row[:-3]):
                                            if index+1 == len(parsed_tables) and dev_id == 9366:
                                                combined_result = [x + y for x, y in zip(parsed_tables[-2], parsed_tables[-1])]
                                                parsed_tables.pop(-1)
                                                parsed_tables[-1] = combined_result
                                            
                                            else:    
                                                parsed_tables.pop(0) 
                                updated_parsed_tables = parsed_tables
    
                                                                                                      
                            table_size = len(updated_parsed_tables)
                            info = [current_page_num,table_size]
                            
                            updated_parsed_tables = [[current_page_num] + inner_list for inner_list in updated_parsed_tables]
                            if page.page_number == starting_page:
                                updated_parsed_tables.insert(0,current_page_num)

                            tables.append(updated_parsed_tables)
                            self.table_summary.append(info) 
                               
                        else:
                            raise ValueError(f'[{os.path.basename(file)}] Page {current_page_num} contain empty record. Please check')
                            # self.logger.error(f'[{os.path.basename(file)}] Page {current_page_num} contain empty record. Please check')   
                        
                        updated_items['file_conv_status_part2'] = FILE_CONV_STATUS_COMPLETE
                        updated_items['doc_part_2_last_page'] = self.last_page_number 
                           
                    except Exception as error:
                        err_msg = error
                        err_traceback = traceback.format_exc()

                        if last_error is not None and str(last_error) == str(err_msg):
                            last_error_count += 1
                        else:
                            last_error = err_msg 
                            last_error_count = 1   

                        self.logger.error(f'Error: {err_msg}')
                        self.logger.error(f'Traceback: {err_traceback}')
                        
                        updated_items['file_conv_status_part2'] = FILE_CONV_STATUS_ERROR
                        # same error repeat most exit conversion
                        if last_error_count == 10:
                            break
                
                elif skip_next_page:
                    skip_next_page = False
                    continue
             
        updated_items['srpe_dev_doc_id'] = dev_doc_id
        updated_items['file_name'] = file_name 
        items_list.append(updated_items)                
        update_convert_status = self.rt_db_connector.create_and_update_objects(items_list, SrpeDevDoc, ['srpe_dev_doc_id',
                                                                                                        'file_name'])
    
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
                for index, row in enumerate(table):
                    if index+1 < len(table):
                        next_row = table[index+1]
                    
                    if type(row) == int:
                        row = [str(row)]
                    
                    if all(elem is None for elem in next_row[1:9]) and next_row[9] is not None and all(elem is None for elem in next_row[10:12]):
                        row[9] = row[9] + '\n' + next_row[9]
                         
                    if len(row) > 1 and not(all(elem is None for elem in row[1:9]) and row[9] is not None and all(elem is None for elem in row[10:12])):
                        if is_nested_list(row):
                            for i in row:
                                sheet2.append(i)
                        else:
                            sheet2.append(row)

        # # set default freeze panes not revolved the following logics
        # sheet2.freeze_panes = 'H4'
        # # set custom width
        # column_widths = {"A": 6, "F": 10, "H": 10, "I": 16, "J": 30, "K": 50, "L": 30}
        # adjust_column_width_by_column_letter(sheet2, column_widths, 12)
        
        # # # remove redundant record
        # for row in sheet2.iter_rows(min_row=2,max_row=2,min_col=2,max_col=2):
        #     for cell in row:
        #         if (cell.value is not None) and re.search(r'Information on Transactions', cell.value, re.IGNORECASE):
        #             sheet2.delete_rows(cell.row)
        #             break

        # # adjust freezed header DATE OF PASP row height to fit 4:3 monitor display
        # row_no_date_of_pasp = 2
        # for row in sheet2.iter_rows(min_row=1, max_row=5, min_col=2, max_col=3):        
        #     for cell in row:          
        #         if (cell.value is not None) and re.search(r'Date of PASP', cell.value, re.IGNORECASE):                        
        #             # set fixed height for handling exceptional taller height rendered by excel
        #             sheet2.row_dimensions[cell.row].height = 100
        #             row_no_date_of_pasp = cell.row
                    
        # sheet2.freeze_panes = f'H{row_no_date_of_pasp+1}'
        
                     
        ## remove redudant page number value in first column
        # for row in sheet2.iter_rows(min_row=1,min_col=1,max_col=3):
        #     if not re.search(r'\d{1,2}[-/]\d{1,2}[-/]\d{4}', str(row[1].value)) and not re.search(r'\d{1,2}[-/]\d{1,2}[-/]\d{4}', str(row[2].value)):
        #         row[0].value = None
                    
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
                           
        workbook.save(saving_path+"/"+os.path.splitext(os.path.basename(excel_file))[0]+".xlsx")
