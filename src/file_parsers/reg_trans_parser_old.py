import traceback
import re
import traceback
from .base_parser import BaseParser
import sys
import glob
from utils import *
from openpyxl.utils import get_column_letter
from openpyxl import load_workbook
from openpyxl.styles import Alignment
from providers import RtDbConnector
from providers.rt_orm import *
import json
import shutil
import itertools
import time


class RegTransParser(BaseParser):
    def __init__(self, db_config, preview_path):
        super().__init__(db_config, preview_path)    
        self.rt_db_connector = RtDbConnector(self.db_config['database']['datawh'], self.db_config['library'])
        
    def destroy(self):
        super().destroy()  
        
    def run_parser(self):
        func_name = sys._getframe().f_code.co_name
        
        # folder_name_parsed = 'parsed'
        # folder_name_done = 'done'
        # folder_name_parser_error = 'parser_error'
        # folder_name_not_supported = 'not_supported'
        # folder_name_missing_pid_developer = "missing_pid_developer"
        
        # folder_paths['parsed'] = os.path.join(self.preview_path, folder_name_parsed)
        # done_path = os.path.join(self.preview_path, folder_name_done)
        # parser_error_folder_path = os.path.join(self.preview_path, folder_name_parser_error)
        # not_supported_folder_path = os.path.join(self.preview_path, folder_name_not_supported)
        # missing_pid_developer_folder_path = os.path.join(self.preview_path, folder_name_missing_pid_developer)
        
        # if not os.path.exists(folder_paths['parsed']):
        #     os.makedirs(folder_paths['parsed'])
        # if not os.path.exists(done_path):
        #     os.makedirs(done_path)
        # if not os.path.exists(parser_error_folder_path):
        #     os.makedirs(parser_error_folder_path)
        # if not os.path.exists(not_supported_folder_path):
        #     os.makedirs(not_supported_folder_path)
        # if not os.path.exists(missing_pid_developer_folder_path):
        #     os.makedirs(missing_pid_developer_folder_path)
        
        folder_names = {
            'parsed': 'parsed',
            'done': 'done',
            'parser_error': 'parser_error',
            'not_supported': 'not_supported',
            'missing_pid_developer': 'missing_pid_developer'
        }

        folder_paths = {}
        
        for folder_name in folder_names.values():
            folder_path = os.path.join(self.preview_path, folder_name)
            folder_paths[folder_name] = folder_path
            if not os.path.exists(folder_path):
                os.makedirs(folder_path)

        files = glob.glob(self.preview_path + '/*.xlsx')

        #sort by create datetime in the list
        files.sort(key=os.path.getmtime)
        self.logger.info(f"{len(files)} xlsx files found")
        start_time = time.time()
        for file in files:
            try:
                self.import_data_and_append_column(file, folder_paths['parsed'], folder_paths['done'], 
                                                   folder_paths['missing_pid_developer'], 
                                                   folder_paths['not_supported'], folder_paths['parser_error'])

            except Exception as err:
                err_msg = err
                err_traceback = traceback.format_exc()
            
                self.logger.error(f'{func_name}: Error: {err_msg}')
                self.logger.error(f'{func_name}: Traceback: {err_traceback}') 
                   
        end_time = time.time()
        program_complet_time = end_time - start_time
        minutes, seconds = divmod(program_complet_time, 60)
        self.logger.info("Parser program completed in {:02d}:{:02d}".format(int(minutes), int(seconds)))
                
        num_files = len(glob.glob(os.path.join(folder_paths['parsed'], "*.xlsx")))
        self.logger.info(f"{num_files} xlsx files have been converted") 
        

    def get_pid_and_developer(self, file, missing_pid_developer_folder_path, property_name_rt, address_rt, phase_no_rt):

        result = self.rt_db_connector.check_pid_developer(property_name_rt, address_rt, phase_no_rt)

        if all(result[element] is None for element in result):
            self.logger.error(f"[{property_name_rt},{address_rt},{phase_no_rt}] can't found in the database." \
                               "the program will auto insert they as new records. please rerun the program.")
            
            self.rt_db_connector.insert_reg_trans_pty_info(property_name_rt,address_rt,phase_no_rt)
            move_file_with_backup(file, missing_pid_developer_folder_path)
            return
            
        elif result['pid'] == -1 or result['developer'] == 'not defined':
            self.logger.warning(f"[{property_name_rt},{address_rt},{phase_no_rt}] found in the database." \
                               "but the pid or developer is missing, please fill them in.")
            move_file_with_backup(file, missing_pid_developer_folder_path)
            return
        
        else: 
            return result
                
    def import_data_and_append_column(self, file, saving_path, done_path, 
                                      missing_pid_developer_folder_path,not_supported_folder_path, 
                                      parser_error_folder_path):
        self.logger.info("Starting Import Data and Append New Columns")
        start_time = time.time()
        
        # define row here to prevent error
        row = -1

        try:
            self.logger.info(f"Current running file: {file}")
            workbook = load_workbook(file)
            worksheet_prop_info = workbook.worksheets[0]
            
            property_name = clean_property_name(worksheet_prop_info['B1'].value)
            address = clean_address(worksheet_prop_info['B2'].value)
            phase_no = clean_phase_no(worksheet_prop_info['D1'].value)
   
            result = self.get_pid_and_developer(file, missing_pid_developer_folder_path, property_name, address, phase_no)

            if not result:
                return
                
            worksheet_transaction = workbook.worksheets[1]
            
            ## remove second row if only one value like Sino's xlsx, sometimes the header of the file will be treated as table
            second_row_length = sum(1 for cell in worksheet_transaction[2] if cell.value is not None)
            second_row_value = [cell.value for cell in worksheet_transaction[2] if cell.value is not None]
            if second_row_length < 8:
                worksheet_transaction.delete_rows(2)
                self.logger.warning(f"Unexpected value: {second_row_value} found and it has been remove from the worksheet")
                
            predefined_column_list = ['PID', 'PASP_DATE', 'ASP_DATE', 'CANCEL_DATE', 'BLOCK','FLOOR','UNIT', 
                                      'CAR_PARK', 'TRANSACTION_PRICE','PASP_NOT_PROCEEDED_FURTHER']
            last_column_index = worksheet_transaction.max_column
            
            predefined_column_index = [13,14,15,16,17,18,19,20]
            source_column_index = [1,2,3,4,5,6,7,8]
            # add new columns
            for i, column_value in enumerate(predefined_column_list, start=1):   
                    column_index = last_column_index + i
                    worksheet_transaction.cell(row = 2, column = column_index, value = column_value)
                           
            last_column_index = worksheet_transaction.max_column
            pattern = r'Terms\s*of\s*Payment'

            for row in worksheet_transaction.iter_rows(min_row=2, max_row=3):
                for cell in row:
                    if re.search(pattern, str(cell.value).strip(), re.IGNORECASE):
                        column_index_pp = cell.column
                        break
                    
            column_names_list = []
            terms_list_json = []
            individual_terms = []
            column_names_list.append("PAYMENT_PLAN")
            column_names_list.append("PRICE_LIST_NO")
            column_names_list.append("SUP_AGREE_DATE")
            if result['developer'] == PTY_HENDERSON:
                column_names_list.append("MAINTENANCE_YEAR")
                column_names_list.append("PAYMENT_DISCOUNT")
            
            last_row = worksheet_transaction.max_row

            row_with_ditto = []         
                          
            #generate a new column list to append and add value for payment plan and price list    
            for row in range(1, last_row + 1): 
                cell_a_value = worksheet_transaction.cell(row = row, column = 1).value
                cell_b_value = worksheet_transaction.cell(row = row, column = 2).value
                # cell_c_value = worksheet_transaction.cell(row = row, column = 3).value

                try:
                    cell_a_date = standardise_date_format(cell_a_value)
                    if cell_a_date is not None:
                        chinese_pattern = re.compile(r'[\u4e00-\u9fff]+')
                        
                        for source_col, dest_col in zip(source_column_index, predefined_column_index):
                            source_value = worksheet_transaction.cell(row=row, column=source_col).value
                            worksheet_transaction.cell(row=row, column=dest_col).value = source_value
                            
                        if cell_b_value is not None and re.findall(r'The*', cell_b_value):
                            worksheet_transaction.cell(row = row, column = 21, value = 'Y')
                            worksheet_transaction.cell(row = row, column = 14, value = '')
                            
                        # Standardize the date format:
                        date_cols = [13, 14, 15]
                        for cols in date_cols:
                            standardize_date = standardise_date_format(worksheet_transaction.cell(row = row, column = cols).value)
                            worksheet_transaction.cell(row = row, column = cols, value = standardize_date)
                
                        # Remove dollar sign and comma from Transaction price
                        value_str = str(worksheet_transaction.cell(row = row, column = 20).value)
                        if '\n' in value_str:
                            value_str = value_str.splitlines()[-1]
                        value_str = value_str.replace('$','')
                        value_str = value_str.replace(',','')
                        worksheet_transaction.cell(row = row, column = 20, value = int(value_str))
                        
                        # Retrieve the English version of the block name
                        value = worksheet_transaction.cell(row = row, column = 16).value
                        if isinstance(value, float):
                            value = int(value)
                            
                        elif value is None: ## Handle the case that the field is empty
                            worksheet_transaction.cell(row = row, column = 16, value = value)
                            
                        else:
                            if '\n' in value:
                                value_1, value_2 = value.splitlines()
                                match = chinese_pattern.search(value_1)
                                if match:
                                    worksheet_transaction.cell(row = row, column = 16, value = value_2)
                                else:
                                    worksheet_transaction.cell(row = row, column = 16, value = value_1)

                        # Fill the value of PID
                        worksheet_transaction.cell(row = row,column = 12, value = result['pid'])
                
                except Exception:
                    raise
                
                try:
                    cell_b_date = standardise_date_format(cell_b_value)
                    if cell_b_date is not None:
                        chinese_pattern = re.compile(r'[\u4e00-\u9fff]+')
                    
                        for source_col, dest_col in zip(source_column_index, predefined_column_index):
                            source_value = worksheet_transaction.cell(row=row, column=source_col).value
                            worksheet_transaction.cell(row=row, column=dest_col).value = source_value
                            
                        if cell_b_value is not None and re.findall(r'The*', cell_b_value):
                            worksheet_transaction.cell(row = row, column = 21, value = 'Y')
                            worksheet_transaction.cell(row = row, column = 14, value = '')
                            
                        # Standardize the date format:
                        date_cols = [13, 14, 15]
                        for cols in date_cols:
                            standardize_date = standardise_date_format(worksheet_transaction.cell(row = row, column = cols).value)
                            worksheet_transaction.cell(row = row, column = cols, value = standardize_date)
                        
                        value_str = str(worksheet_transaction.cell(row = row, column = 20).value)
                        if '\n' in value_str:
                            value_str = value_str.splitlines()[-1]
                        value_str = value_str.replace('$','')
                        value_str = value_str.replace(',','')
                        worksheet_transaction.cell(row = row, column = 20, value = int(value_str))

                        # Retrieve the English version of the block name
                        value = worksheet_transaction.cell(row = row, column = 16).value
                        if isinstance(value, float):
                            value = int(value)
                        
                        elif value is None: ## Handle the case that the field is empty
                            worksheet_transaction.cell(row = row, column = 16, value = value)
                            
                        else:
                            if '\n' in value:
                                value_1, value_2 = value.splitlines()
                                match = chinese_pattern.search(value_1)
                                if match:
                                    worksheet_transaction.cell(row = row, column = 16, value = value_2)
                                else:
                                    worksheet_transaction.cell(row = row, column = 16, value = value_1)
                                    
                        # Fill the value of PID
                        worksheet_transaction.cell(row = row,column = 12, value = result['pid'])       
                                     
                    # If the value of "Date of PASP" is empty, fill in with the value of "Date of ASP"   
                    if cell_a_value == None and cell_b_value is not None:
                        worksheet_transaction.cell(row = row, column = 13, value = cell_b_date)
                        

                except Exception:
                    raise
                
                cell_value = worksheet_transaction.cell(row = row, column = column_index_pp).value

                parser_functions = {
                    PTY_CK: text_to_payterm_cheungkong,
                    PTY_HENDERSON: text_to_payterm_henderson,
                    PTY_SHKP: text_to_payterm_shkp,
                    PTY_SINO: text_to_payterm_sino,
                    PTY_WHEELOCK: text_to_payterm_wheelock,
                    PTY_RK: text_to_payterm_roadking,
                    PTY_KWAH: text_to_payterm_kwah,
                    PTY_CHINACHEM: text_to_payterm_chinachem,
                }
                parser_function = parser_functions.get(result['developer'])
                
                if parser_function is None:
                    self.logger.warning(f"File skipped: {result['developer']} is not the targeted developer.")
                    move_file_with_backup(file, not_supported_folder_path)
                    return
                
                ## Handle cell with 'Ditto'  and Clean the 'Terms of Payment' Column   
                if result['developer'] == PTY_SHKP:
                    next_cell_a_value = worksheet_transaction.cell(row = row+6, column = 1).value
                    next_cell_value_terms = worksheet_transaction.cell(row = row+6, column = column_index_pp).value
                else:
                    next_cell_a_value = worksheet_transaction.cell(row = row+5, column = 1).value
                    next_cell_value_terms = worksheet_transaction.cell(row = row+5, column = column_index_pp).value
                 
                pattern = r'Ditto'
                if re.search(pattern, str(next_cell_a_value).strip(), re.IGNORECASE):
                    combined_cell_value = cell_value + '\n' + next_cell_value_terms
                    result_terms = parser_function(str(combined_cell_value)).terms
                    result_payment_plan = parser_function(str(combined_cell_value)).payment_plan
                    result_price_list = parser_function(str(combined_cell_value)).price_list
                    result_revised_date = parser_function(str(combined_cell_value)).rev_date
                    row_with_ditto.append(row+6)
                    
                elif result['developer'] == PTY_RK:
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
                
                    result_terms = parser_function(str(cell_value)).terms
                    result_payment_plan = parser_function(str(cell_value)).payment_plan
                    result_price_list = parser_function(str(cell_value)).price_list
                    result_revised_date = parser_function(str(cell_value)).rev_date
                        

                else:    
                    result_terms = parser_function(str(cell_value)).terms
                    result_payment_plan = parser_function(str(cell_value)).payment_plan
                    result_price_list = parser_function(str(cell_value)).price_list
                    result_revised_date = parser_function(str(cell_value)).rev_date
                
                if result['developer'] == PTY_HENDERSON:
                    result_maintenance_year = parser_function(str(cell_value)).maintenance_year
                    result_payment_discount = parser_function(str(cell_value)).payment_discount
                
                if result_terms is not None and len(result_terms) != 0:
                    for element in result_terms:
                        ## Valid the value of terms:
                        if any(char.isdigit() for char in element):
                            if element not in terms_list_json:
                                terms_list_json.append(element)
                            
                        else:
                            raise ValueError(f"{element} in row {row} is not in standardise format")
                            
                if result_payment_plan is not None and len(result_payment_plan) != 0:
                    worksheet_transaction.cell(row = row,column = last_column_index+1, value = result_payment_plan)
                                        
                if result_price_list is not None and len(result_price_list) != 0:
                    worksheet_transaction.cell(row = row, column = last_column_index+2, value = result_price_list)
                    
                if result_revised_date is not None and len(result_revised_date) != 0:
                    result_revised_date = standardise_date_format(result_revised_date)
                    worksheet_transaction.cell(row = row,column = last_column_index+3, value = result_revised_date)
       
                if result['developer'] == PTY_HENDERSON:
                    if result_maintenance_year is not None and len(result_maintenance_year) != 0:
                        worksheet_transaction.cell(row = row, column = last_column_index+4, value = result_maintenance_year)
                        
                    if result_payment_discount is not None and len(result_payment_discount) != 0:
                        worksheet_transaction.cell(row = row, column = last_column_index+5, value = result_payment_discount)            
                            
                individual_terms.append(result_terms)
                
            ## add new columns   
            num_columns = len(column_names_list)
            start_col_letter = get_column_letter(last_column_index + 1)
            end_col_letter = get_column_letter(last_column_index + num_columns)
            range_str = '{}2:{}2'.format(start_col_letter, end_col_letter)
            for cell, value in zip(worksheet_transaction[range_str][0], column_names_list):
                cell.value = value
            
            # add the summary of terms as a column
            terms_list_json_dumped = json.dumps(terms_list_json)
            last_column_index = worksheet_transaction.max_column
            worksheet_transaction.cell(row = 1, column = last_column_index+1, value = terms_list_json_dumped)
            worksheet_transaction.cell(row = 2, column = last_column_index+1, value = "TERMS_OF_PAYMENT")
            
            ## add individual terms for each record
            individual_terms = individual_terms[2:]            
            last_column_index = worksheet_transaction.max_column
                    
            start_cell = get_column_letter(last_column_index) + '3'

            individual_terms_str = [str(val) for val in individual_terms]

            for idx, value in enumerate(individual_terms_str):
                cell = worksheet_transaction[start_cell]
                cell.offset(row=idx, column=0).value = value.replace("'",'"')
                cell.offset(row=idx, column=0).alignment = Alignment(wrap_text=True)
                
            column_values = [cell.value for cell in worksheet_transaction[get_column_letter(last_column_index)]]

            for i, value in enumerate(column_values):
                if value == '[]':
                    cell_reference = get_column_letter(last_column_index) + str(i+1)
                    worksheet_transaction[cell_reference] = None   
                      
            # # add terms as new columns
            last_column_index = worksheet_transaction.max_column
            num_columns = len(terms_list_json)
            terms_list_json = sorted(terms_list_json)
            start_col_letter = get_column_letter(last_column_index + 1)
            end_col_letter = get_column_letter(last_column_index + num_columns)
            range_str = '{}2:{}2'.format(start_col_letter, end_col_letter)
            for cell, value in zip(worksheet_transaction[range_str][0], terms_list_json):
                cell.value = value
            
            # breakdown the terms for each cell
            row_data = next(worksheet_transaction.iter_rows(min_row=2, max_row=2, values_only=True))
            row_dict = {column_index: cell_value for column_index, cell_value in enumerate(row_data, start=1)}
            cell_coordinates = []
            for (key, value), (row, element) in itertools.product(row_dict.items(), zip(range(3, last_row + 1), individual_terms)):
                if value in element:
                    cell_tup = row, key
                    cell_coordinates.append(cell_tup)
                                          
            for row, column in cell_coordinates:
                worksheet_transaction.cell(row = row, column = column, value = 'Y')
            
            last_column_index = worksheet_transaction.max_column
            
            ## remove value from the row has "Ditto"  
            start_column = 12
            end_column = last_column_index

            for row in row_with_ditto:
                for column in range(start_column, end_column + 1):
                    cell = worksheet_transaction.cell(row=row, column=column, value = "")
                    
            ## auto fit
            column_to_wrap = next((column for column in worksheet_transaction.iter_cols() if "TERMS_OF_PAYMENT" in [cell.value for cell in column]), None)
            columns_to_autofit = list(range(12,last_column_index+1))
            for index in columns_to_autofit: 
                column_letter = get_column_letter(index)
                cell_value = worksheet_transaction[f'{column_letter}2'].value
                if cell_value is not None:
                    worksheet_transaction.column_dimensions[column_letter].width = 22
                    worksheet_transaction.column_dimensions['U'].width = 32
                    worksheet_transaction.column_dimensions[column_to_wrap[0].column_letter].width = 32
                for cell in worksheet_transaction[column_letter]:
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                    if index == column_to_wrap[0].column and cell.row != 1:
                        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

            ## add filter for second row
            last_column_letter = get_column_letter(worksheet_transaction.max_column)
            worksheet_transaction.auto_filter.ref = f'A2:{last_column_letter}2'   
                  
            self.logger.info("Exporting the result to a new file")        
            
            save_edited_file = os.path.join(saving_path, os.path.splitext(os.path.basename(file))[0]+"_edited.xlsx")
            backup_file(save_edited_file)
            workbook.save(save_edited_file)
                
            end_time = time.time()
            file_complet_time = end_time - start_time
            minutes, seconds = divmod(file_complet_time, 60)
            self.logger.info("{} completed in {:02d}:{:02d}".format(os.path.splitext(os.path.basename(file))[0],int(minutes), int(seconds)))
            workbook.close()
            
            #move successed file to done folder
            # backup generated file if exist
            done_path_file = os.path.join(done_path, os.path.basename(file))
            move_file_with_backup(file, done_path)
                
        except Exception as error:
            err_msg = error
            err_traceback = traceback.format_exc()
            self.logger.error(f'{err_msg} at row {row}')
            self.logger.error(f'{err_traceback}')
            move_file_with_backup(file, parser_error_folder_path)
        
        finally:
            workbook.close()


        
                
                
