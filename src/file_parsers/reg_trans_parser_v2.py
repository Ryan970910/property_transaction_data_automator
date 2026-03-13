import traceback
import re
from .base_parser import BaseParser
import sys
import glob
from utils import *
from openpyxl.utils import get_column_letter
from openpyxl import load_workbook
from openpyxl.styles import Alignment
from providers import RtDbConnector
from providers.rt_orm import *
from providers.srpe_orm import *
import json
import logging
import time
import utils.logging_setup as logging_setup




class RegTransParser():
    def __init__(self, rt_db_connector:RtDbConnector, record, regex_groups, root_pdf_path_pl): 
        self.rt_db_connector = rt_db_connector
        self.root_pdf_path_pl = root_pdf_path_pl
        self.record = record     
        self.regex_groups = regex_groups
        self.updated_items_info_temp = {"dev_doc_id":None,"dev_id":None, "pasp_date":None,'pasp_not_proceeded':None,
                                   "asp_date":None, "cancel_date": None, "block":None,
                                   "flat":None, "floor":None, "transacted_price":None, "page_no":None,
                                   "date_of_pasp_raw":None, "date_of_asp_raw":None, "date_of_termination_raw":None,
                                   "block_raw":None, "flat_raw":None, "floor_raw":None, "car_park_raw":None, 
                                   "transacted_price_raw":None, "revision_date_n_detail_raw":None, "payment_term_raw":None,
                                   "related_party_raw":None, "revision_date":None}       
        self.updated_items_cp_temp = []
        self.logger = logging.getLogger(__name__)
        logging_setup.setup_logging()
        
        
        
    def destroy(self):
        super().destroy()  
        
    def run_parser(self):
        func_name = sys._getframe().f_code.co_name
        
        start_time = time.time()

        error_file_list = []
        
        folder_names = {
            'parsed': 'parsed',
            'done': 'done',
            'parser_error': 'parser_error'
        }
        folder_paths = {}
        dev_doc_id = self.record['SRPE_DEV_DOC_ID']
        dev_id = self.record['DEV_ID']
        sales_manager = self.record['SALES_MANAGER']
        error_msg = self.record['FILE_CONV_ERR_MSG']
        pdf_file = os.path.normpath(os.path.join(self.root_pdf_path_pl, str(self.record['FILE_PATH'])))
        pdf_file_name = os.path.basename(pdf_file) 
        parent_folder = os.path.dirname(pdf_file)
        preview_folder = os.path.join(parent_folder, 'preview')
        for folder_name in folder_names.values():
            folder_path = os.path.join(preview_folder, folder_name)
            folder_paths[folder_name] = folder_path
            if not os.path.exists(folder_path):
                os.makedirs(folder_path)
                
        excel_file = glob.glob(preview_folder +  '/' + os.path.splitext(pdf_file_name)[0] + '.xlsx')
        error_items = {"srpe_dev_doc_id":None, "file_name":None, "file_conv_err_msg":None}
        
        
        error_items['srpe_dev_doc_id'] = dev_doc_id
        error_items['file_name'] = pdf_file_name
            
        try:
            if len(excel_file) != 0 and dev_doc_id != 1921:
                self.data_parser(excel_file[0], 
                                 folder_paths['parsed'], 
                                 folder_paths['done'], 
                                 folder_paths['parser_error'],
                                 dev_doc_id, dev_id, sales_manager)
                ## remove the error msg after resolved
                if error_msg is not None:
                    error_items['file_conv_err_msg'] = None 
                    error_file_list.append(error_items) 

        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()
    
            self.logger.error(f'{func_name}: Error: {err_msg}')
            self.logger.error(f'{func_name}: Traceback: {err_traceback}')
            
            error_items['file_conv_err_msg'] = err_traceback
            error_file_list.append(error_items)

        if len(error_file_list) > 0:
            error_msg_update = self.rt_db_connector.create_and_update_objects(error_file_list, SrpeDevDoc, ['srpe_dev_doc_id', 
                                                                                                            'file_name'])
        end_time = time.time()
        program_complet_time = end_time - start_time
        minutes, seconds = divmod(program_complet_time, 60)
        self.logger.info("Parser program completed in {:02d}:{:02d}".format(int(minutes), int(seconds)))
                       
    def data_parser(self, file, saving_path, done_path, parser_error_folder_path, dev_doc_id, dev_id, sales_manager):
        func_name = sys._getframe().f_code.co_name
        
        self.logger.info("Starting Import Data and Append New Columns")
        start_time = time.time()
        dev_phase_name_en = self.rt_db_connector.get_dev_phase_name_en(dev_id)        
        # define row here to prevent error
        row = -1

        try:
            self.logger.info(f"Current running file: {file}")
            workbook = load_workbook(file)
                   
            worksheet_transaction = workbook.worksheets[1]
            
            ## remove first row if only one value like Sino's xlsx, sometimes the header of the file will be treated as table
            first_row_length = sum(1 for cell in worksheet_transaction[1] if cell.value is not None)
            first_row_value = [cell.value for cell in worksheet_transaction[1] if cell.value is not None]
            if first_row_length < 8 and not[str(value) for value in first_row_value if 'Floor' not in str(value)]:
                worksheet_transaction.delete_rows(1)
                self.logger.warning(f"Unexpected value: {first_row_value} found and it has been remove from the worksheet")
                
            predefined_column_list = ['PASP_DATE', 'ASP_DATE', 'CANCEL_DATE', 'BLOCK','FLOOR','UNIT', 
                                      'CAR_PARK', 'TRANSACTION_PRICE','PASP_NOT_PROCEEDED_FURTHER']
            last_column_index = worksheet_transaction.max_column
            
            predefined_column_index = [i for i in range(last_column_index+1, last_column_index+10)]
            second_column_index = worksheet_transaction.cell(row=2, column=2).column
            source_column_index = [i for i in range(second_column_index,10)]
            
            # add new columns
            for i, column_value in enumerate(predefined_column_list, start=1):   
                    column_index = last_column_index + i
                    worksheet_transaction.cell(row = 2, column = column_index, value = column_value)
                           
            last_column_index = worksheet_transaction.max_column
            pattern = r'Terms\s*of\s*Payment'

            for row in worksheet_transaction.iter_rows(min_row=1, max_row=3):
                for cell in row:
                    if re.search(pattern, str(cell.value).strip(), re.IGNORECASE):
                        column_index_pp = cell.column
                        break
                    
            column_names_list = ['TERMS_OF_PAYMENT','PAYMENT_PLAN', 'PRICE_LIST_NO', 'SUP_AGREE_DATE', 'MAINTENANCE_YEAR', 'PAYMENT_DISCOUNT','OTHER_IMMEDIATE_DISCOUNT', 'OLD_TRANSACTED_PRICE']
            
            num_columns = len(column_names_list)
            start_col_letter = get_column_letter(last_column_index + 1)
            end_col_letter = get_column_letter(last_column_index + num_columns)
            range_str = '{}2:{}2'.format(start_col_letter, end_col_letter)
            for cell, value in zip(worksheet_transaction[range_str][0], column_names_list):
                cell.value = value
            last_row = worksheet_transaction.max_row
        
            row_with_ditto = []      
            row_with_blank = []
            payment_term_list = []
            payment_term = None
            start_row = None
            #generate a new column list to append and add value for payment plan  and price list    
            for row in range(1, last_row + 1): 
                cell_a_value = worksheet_transaction.cell(row = row, column = 2).value
                cell_b_value = worksheet_transaction.cell(row = row, column = 3).value
                 
                ### remove page no. from car park field
                current_page_no = worksheet_transaction.cell(row = row, column = 1).value
                current_car_park_value = worksheet_transaction.cell(row = row, column = 8).value
                if str(current_page_no) == current_car_park_value:
                    worksheet_transaction.cell(row = row, column = 8).value = None
                    
                ### remove useless info from PASP
                if cell_a_value is not None:
                    pattern = r'(\d{1,2}(?:\/|-|//)\d{1,2}(?:\/|-|//)\d{4})'
                    match = re.findall(pattern, cell_a_value, re.IGNORECASE)
                    if match:
                        cell_a_value = match[0]
                        worksheet_transaction.cell(row = row, column = 2, value = match[0])
                    else:
                        cell_a_value = cell_a_value
                
                try:
                    cell_a_date = standardise_date_format(cell_a_value)
                    cell_b_date = standardise_date_format(cell_b_value)                
                    
                    if (cell_a_date is not None) or (cell_b_date is not None):
                        if start_row is None:
                            start_row = row
                        for source_col, dest_col in zip(source_column_index, predefined_column_index):
                            source_value = worksheet_transaction.cell(row=row, column=source_col).value
                            worksheet_transaction.cell(row=row, column=dest_col).value = source_value
   
                        if cell_b_value is not None and re.findall(r'(?:The*|cancelled)', cell_b_value):
                            worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'PASP_NOT_PROCEEDED_FURTHER'), value = 'Y')
                            worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'ASP_DATE'), value = '')
                                           
                        # Remove dollar sign and comma from Transaction price
                        value_str = str(worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'TRANSACTION_PRICE')).value)
                        old_price = None
                        if '\n' in value_str:
                            if not value_str.splitlines()[-1].startswith('$'):
                                value_str = value_str.splitlines()[0]
                                value_str_splitted = value_str.splitlines()
                                if len(value_str_splitted) > 0: 
                                    old_price = value_str_splitted[0]                                                                    
                            else:
                                old_price = value_str.splitlines()[0]
                                value_str = value_str.splitlines()[-1]
                        value_str = value_str.replace('$','')
                        value_str = value_str.replace(',','')
                        if old_price is not None:
                            old_price = old_price.replace('$','').replace(',','')
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'TRANSACTION_PRICE'), value = float(value_str))
                        
                        # Retrieve the English version of the block name
                        value = worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'BLOCK')).value
                        if dev_id == 4585: ##for this property, there is no block field but house number instead, and this field of house number is on the same column as the block
                            flat_value = parse_flat(value)
                            worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'UNIT'), value = flat_value)
                            worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'BLOCK'), value = '')
                        else:
                            value = parse_block(value)
                            worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'BLOCK'), value = value)
                            
                        # Clean Flat Field
                        value = worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'UNIT')).value
                        value = parse_flat(value)
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'UNIT'), value = value)
                        
                        # Remove leading zero from floor except SHKP
                        if sales_manager != 'SHKP':
                            value = worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'FLOOR')).value
                            value = parse_floor(value)
                            worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'FLOOR'), value = value)

                        # Parse car park
                        value = worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'CAR_PARK')).value
                        value = carparkparser(value, dev_id)
                        if value is not None:
                            value = json.dumps(value)
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'CAR_PARK'), value = value)
                        
                        # Clean PASP date and ASP date
                        value = worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'PASP_DATE')).value
                        if value is not None:
                            value = value.replace('//','/')
                            if re.search(r'[A-Za-z]\d{1}/[A-Za-z]',value):
                                value = re.sub(r"[a-zA-Z]", "", value)
                                
                        if value is not None and '\n' in value:
                            if standardise_date_format(value) is not None:
                                value = value.splitlines()[-1]
                            else:
                                value = value.splitlines()[-2]
                        
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'PASP_DATE'), value = value)
                        
                        value = worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'ASP_DATE')).value
                        if value is not None and '\n' in value:
                            value = value.splitlines()[-1]

                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'ASP_DATE'), value = value)
                        
                        # Standardize the date format
                        date_cols = ['PASP_DATE', 'ASP_DATE', 'CANCEL_DATE']
                        date_cols_index = []
                        for col in date_cols:
                            date_cols_index.append(locate_column(worksheet_transaction, col))

                        for index in date_cols_index:
                            standardize_date = standardise_date_format(worksheet_transaction.cell(row = row, column = index).value)
                            worksheet_transaction.cell(row = row, column = index, value = standardize_date)
                            
                    # If the value of "Date of PASP" is empty, fill in with the value of "Date of ASP"   
                    if (cell_a_value is None or 'N / A' in cell_a_value or 'N/A' in cell_a_value or '--' in cell_a_value) and cell_b_value is not None:
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'PASP_DATE'), value = cell_b_date)
                
                except Exception as error:
                    self.logger.error(f'Error: {error}')
                    self.logger.error(f'Traceback: {traceback.format_exc()}')                
               
                if start_row is not None and row >= start_row:
                    ## Handle cell with 'Ditto'  and Clean the 'Terms of Payment' Column 
                    cell_value = worksheet_transaction.cell(row = row, column = column_index_pp).value
                    revised_price_cell_value = worksheet_transaction.cell(row = row, column = column_index_pp - 1).value
                    if sales_manager == PTY_DEVELOPER_RK:
                        if cell_value is not None:
                            lines = cell_value.split("\n")
                            combined_lines = []
                            previous_line = ''
                            i = 0
                            while i < len(lines):
                                line = lines[i]
                                if previous_line.endswith(',') or previous_line.endswith('k'):
                                    combined_lines[-1] += ' ' + line
                                elif i < len(lines) - 1 and lines[i+1].startswith(","):
                                    merged_line = line + ", " + lines[i+1][1:]
                                    combined_lines.append(merged_line)
                                    i += 1
                                else:
                                    combined_lines.append(line)
                                previous_line = line
                                i += 1

                            cell_value = '\n'.join(combined_lines)
                        else:
                            cell_value = cell_value
                        
                        if (sales_manager == 'HENDERSON' or dev_id == 7745 or dev_id == 7185) and 'Benefit' in cell_value and dev_id != 9165:
                            cell_value = transform_cell_value(cell_value)
                            
                        payment_term = parse_regexs_groups(self.regex_groups, revised_price_cell_value, str(cell_value), dev_id)
                        payment_term = remove_duplicate_match(payment_term)
                        
                    else:  
                        if (sales_manager == 'HENDERSON' or dev_id == 7745 or dev_id == 7185) and 'Benefit' in cell_value and dev_id != 9165:
                            cell_value = transform_cell_value(cell_value)

                        try:       
                            # log the value and row index in case of error
                            payment_term = parse_regexs_groups(self.regex_groups, revised_price_cell_value, str(cell_value), dev_id)
                            payment_term = remove_duplicate_match(payment_term)      
                        except Exception as error:
                            self.logger.error(f'Error: {error}, row = {row}, payment_term={payment_term}')
                            self.logger.error(f'Traceback: {traceback.format_exc()}')                
                    
                    if payment_term is not None:
                        payment_term_list.append(payment_term)
                        
                    result_terms = [info_dict['info_text'] for info_dict in payment_term if info_dict['info_id'] == 'part3_term']
                    result_payment_plan = next((info_dict['info_text'] for info_dict in payment_term if info_dict['info_id'] == 'payment_plan' and info_dict['info_text'] != 'adjusted'), None)
                    
                    ## Special handle for Sino's properties
                    if result_payment_plan is not None and sales_manager == 'SINO':
                        target_index = next((index for index, dictionary in enumerate(payment_term) if result_terms[0] in dictionary.values()), -1)
                        term_plan = payment_term[target_index]['info_text'] + "({})".format(result_payment_plan)
                        if term_plan != payment_term[target_index]['info_text']:
                            payment_term[target_index]['info_text'] = term_plan
                            result_terms[0] = term_plan
                    
                    result_price_list = next((info_dict['info_text'] for info_dict in payment_term if info_dict['info_id'] == 'price_list_no'), None)
                    result_revised_date = next((info_dict['info_text'] for info_dict in payment_term if info_dict['info_id'] == 'revised_date'), None)
                    result_new_price = next((info_dict['info_value'] for info_dict in payment_term if info_dict['info_id'] == 'revised_date'),None)                                                 
                    result_maintenance_year = next((info_dict['info_value'] for info_dict in payment_term if info_dict['info_id'] == 'maint_year'), None)
                    result_payment_discount = next((info_dict['info_value'] for info_dict in payment_term if info_dict['info_id'] == 'payment_discount'), None)
                    result_immediate_discount = [(info_dict['info_text'], info_dict['info_value']) for info_dict in payment_term if info_dict['info_id'] == 'other_im_discount']
                    
                    if result_terms is not None and len(result_terms) != 0:
                        for element in result_terms:
                            ## Valid the value of terms:
                            if any(char.isdigit() for char in element):
                                continue
                                
                            else:
                                raise ValueError(f"{element} in row {row} is not in standard format")
                            
                    if result_terms is not None and len(result_terms) != 0:
                        result_terms = json.dumps(result_terms)
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'TERMS_OF_PAYMENT'), value = result_terms)
                        
                    if result_payment_plan is not None and len(result_payment_plan) != 0:
                        worksheet_transaction.cell(row = row,column = locate_column(worksheet_transaction, 'PAYMENT_PLAN'), value = result_payment_plan)
                                            
                    if result_price_list is not None and len(result_price_list) != 0:
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'PRICE_LIST_NO'), value = result_price_list)
                    
                    ## update transacted price and insert value for old transacted price
                    current_parsed_transacted_price = worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'TRANSACTION_PRICE')).value   
                    if result_revised_date is not None and len(result_revised_date) != 0:
                        result_revised_date = standardise_date_format(result_revised_date)
                        worksheet_transaction.cell(row = row,column = locate_column(worksheet_transaction, 'SUP_AGREE_DATE'), value = result_revised_date)
                        ## check there is price revision in the revision_detail feild
                        if result_new_price is not None:
                            if result_new_price == current_parsed_transacted_price:
                                if old_price is not None:
                                    worksheet_transaction.cell(row = row,column = locate_column(worksheet_transaction, 'OLD_TRANSACTED_PRICE'), value = float(old_price))
                            elif current_parsed_transacted_price is not None: 
                                worksheet_transaction.cell(row = row,column = locate_column(worksheet_transaction, 'OLD_TRANSACTED_PRICE'), value = float(current_parsed_transacted_price))
                                
                            worksheet_transaction.cell(row = row,column = locate_column(worksheet_transaction, 'TRANSACTION_PRICE'), value = float(result_new_price))
                    elif current_parsed_transacted_price is not None: 
                        worksheet_transaction.cell(row = row,column = locate_column(worksheet_transaction, 'OLD_TRANSACTED_PRICE'), value = float(current_parsed_transacted_price))
                    
                    
                    if result_maintenance_year is not None:
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'MAINTENANCE_YEAR'), value = result_maintenance_year)
                        
                    if result_payment_discount is not None:
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'PAYMENT_DISCOUNT'), value = result_payment_discount)   
                    
                    if result_immediate_discount is not None and len(result_immediate_discount) != 0:
                        result_immediate_discount = json.dumps(result_immediate_discount)
                        worksheet_transaction.cell(row = row, column = locate_column(worksheet_transaction, 'OTHER_IMMEDIATE_DISCOUNT'), value = result_immediate_discount)      
                           
            # ## add new columns   
            # num_columns = len(column_names_list)
            # start_col_letter = get_column_letter(last_column_index + 1)
            # end_col_letter = get_column_letter(last_column_index + num_columns)
            # range_str = '{}2:{}2'.format(start_col_letter, end_col_letter)
            # for cell, value in zip(worksheet_transaction[range_str][0], column_names_list):
            #     cell.value = value
            
            last_column_index = worksheet_transaction.max_column
            
            ## remove value from the row has "Ditto"  
            start_column = 13
            end_column = last_column_index

            for row in row_with_ditto:
                for column in range(start_column, end_column + 1):
                    cell = worksheet_transaction.cell(row=row, column=column, value = None)
                    
            ## remove value from the row has blank value
            for row in row_with_blank:
                for column in range(start_column, end_column + 1):
                    cell = worksheet_transaction.cell(row=row, column=column, value = None)  
            
            ## upload records to database
            updated_items_info_list = []
            updated_items_cp_list = []
            date_type_values = ['pasp_date', 'asp_date', 'cancel_date', 'revision_date']
            for row in worksheet_transaction.iter_rows(min_row=start_row, max_row=last_row): 
                updated_items_info = self.updated_items_info_temp.copy()
                updated_items_info = {
                    'srpe_dev_doc_id': dev_doc_id,
                    'dev_id': dev_id,                                 
                    'page_no': row[0].value,
                    'date_of_pasp_raw': row[1].value,
                    'date_of_asp_raw': row[2].value,
                    'date_of_termination_raw': row[3].value,
                    'block_raw': row[4].value,
                    'floor_raw': row[5].value,
                    'flat_raw': row[6].value,
                    'car_park_raw': row[7].value,
                    'transacted_price_raw': row[8].value,
                    'revision_date_n_detail_raw': row[9].value,
                    'payment_term_raw': row[10].value,
                    'related_party_raw': row[11].value,
                    'pasp_date': row[12].value,
                    'asp_date': row[13].value,
                    'cancel_date': row[14].value,
                    'block': row[15].value,
                    'floor': row[16].value,
                    'flat': row[17].value,
                    'transacted_price': row[19].value,
                    'old_transacted_price': row[28].value if not check_empty_value(row[19].value) and not check_empty_value(row[28].value) and (row[19].value != row[28].value) else None,
                    'pasp_not_proceeded': row[20].value,
                    'revision_date': row[24].value
                    }
                
                # remove block name like pty name e.g. ONE SOHO, AFTER THE RAIN and etc
                # len > 2 prevent B, C in dev_phase_name_en
                if updated_items_info['block'] is not None and len(updated_items_info['block']) > 2 and updated_items_info['block'] in dev_phase_name_en:
                    updated_items_info['block'] = None
                                    
                for value in date_type_values:
                    if updated_items_info[value] is not None and updated_items_info[value] != '' and updated_items_info[value] != '\n':
                        if '//' in updated_items_info[value]:
                            updated_items_info[value] = updated_items_info[value].replace('//', '/')
                        if '\n' in updated_items_info[value]:
                            updated_items_info[value] = updated_items_info[value].replace('\n', '')
                        if updated_items_info[value].strip() in ('--'):
                            updated_items_info[value] = None

                        # TODO need to check and sync conversion to datetime logics
                        # some updated_items_info[value] in datetime format (pasp_date, asp_date) but some in string format (cancel_date) for dev_id 7787
                        if not check_empty_str(updated_items_info[value]):
                            updated_items_info[value] = standardise_date_format(updated_items_info[value]) 

                        date_formats = ['%d/%m/%Y', '%m/%d/%Y']                
                        convert_date_format = False        
                        
                        for format in date_formats:                            
                            try:
                                updated_items_info[value] = datetime.strptime(updated_items_info[value], format) if updated_items_info[value] is not None else None
                                convert_date_format = True
                                break
                            except Exception as err:             
                                err_msg = f'{func_name}: Datetime conversion not match: {err}, Retry next format'       
                                traceback_msg = f'{func_name}: Traceback: {traceback.format_exc()}'             
                                self.logger.info(err_msg)
                                self.logger.info(traceback_msg)
                                
                        if not convert_date_format:                                
                            raise Exception(traceback_msg)
                        
                updated_items_info_list.append(updated_items_info)
            
            target_col = locate_column(worksheet_transaction, 'CAR_PARK')

            for row in worksheet_transaction.iter_rows(min_row=start_row, max_row=last_row, min_col=target_col,
                                                       max_col=target_col):
                
                updated_items_cp = self.updated_items_cp_temp.copy()
                
                if row[0].value is not None:
                    value = json.loads(row[0].value)
                else:
                    value = row[0].value
                      
                ## assign an empty list instead of assign None value 
                if value is None:
                    item = {}
                    updated_items_cp.append(item)
                    
                else:
                    for i in value:
                        item = {
                            'floor': i['floor'],
                            'flat': i['unit']
                        }
                        updated_items_cp.append(item)
                updated_items_cp_list.append(updated_items_cp)
            
            try:
                self.logger.info(f'length of info: {len(updated_items_info_list)}')
                self.logger.info(f'length of cp_list: {len(updated_items_cp_list)}')
                upload_unit_info = self.rt_db_connector.upload_record(updated_items_info_list, updated_items_cp_list, payment_term_list, SrpeDevRegTranUnit, SrpeDevRegTranUnitCarPark, SrpeDevRegTranUnitInfo) 
                
            except Exception as error:
                err_msg = error
                err_traceback = traceback.format_exc()
                self.logger.error(f'{err_msg}')
                self.logger.error(f'{err_traceback}')
                
    
            ## auto fit
            column_to_wrap = next((column for column in worksheet_transaction.iter_cols() if "TERMS_OF_PAYMENT" in [cell.value for cell in column]), None)
            columns_to_autofit = list(range(13,last_column_index+1))
            for index in columns_to_autofit: 
                column_letter = get_column_letter(index)
                cell_value = worksheet_transaction[f'{column_letter}2'].value
                if cell_value is not None:
                    worksheet_transaction.column_dimensions[column_letter].width = 22
                    worksheet_transaction.column_dimensions['V'].width = 32
                    worksheet_transaction.column_dimensions[column_to_wrap[0].column_letter].width = 32
                for cell in worksheet_transaction[column_letter]:
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                    if index == column_to_wrap[0].column and cell.row != 1:
                        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)


            ## add filter for second row
            last_column_letter = get_column_letter(worksheet_transaction.max_column)
            end_row = worksheet_transaction.max_row  # Last row
            sheet_filter = f'A2:{last_column_letter}{end_row}'   
            self.logger.info(f'Set filter on {sheet_filter}')
            worksheet_transaction.auto_filter.ref = sheet_filter
                  
            self.logger.info("Exporting the result to a new file")        
            
            save_edited_file = os.path.join(saving_path, os.path.splitext(os.path.basename(file))[0]+"_edited.xlsx")
            # backup_file(save_edited_file)
            workbook.save(save_edited_file)
                
            end_time = time.time()
            file_complet_time = end_time - start_time
            minutes, seconds = divmod(file_complet_time, 60)
            self.logger.info("{} completed in {:02d}:{:02d}".format(os.path.splitext(os.path.basename(file))[0],int(minutes), int(seconds)))
            workbook.close()
        
            # move successed file to done folder
            # move_file_with_backup(file, done_path)
                
        except Exception as error:
            err_msg = error
            err_traceback = traceback.format_exc()
            self.logger.error(f'{err_msg} at row {row}')
            self.logger.error(f'{err_traceback}')
            # move_file_with_backup(file, parser_error_folder_path)
        
        finally:
            workbook.close()


        
                
                
