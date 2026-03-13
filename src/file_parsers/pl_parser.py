import traceback
import re
import traceback
from .base_parser import BaseParser
import sys
import glob
from utils import *
from openpyxl.utils import get_column_letter,column_index_from_string
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from providers import RtDbConnector
from providers.rt_orm import *
from providers.srpe_orm import *
import logging
import json
import time
from file_parsers.export_parser import ExportParser

class PriceListParser():
    
    LIST_PRICE_NA = [ r'不適用', r'Not Applicable', r'Consolidated with']
    
    def __init__(self, rt_db_connector:RtDbConnector, record, root_pdf_path_pl, export_parser: ExportParser=None): 
        self.rt_db_connector = rt_db_connector
        self.root_pdf_path_pl = root_pdf_path_pl
        self.record = record
        self.export_parser = export_parser
        self.logger = logging.getLogger(__name__)
        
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
        
        if len(excel_file) == 0:
            check_file = os.path.join(preview_folder, 'done', os.path.splitext(pdf_file_name)[0] + '.xlsx')
            if os.path.exists(check_file):
                excel_file = [f'{check_file}']
            else:
                self.logger.error(f'*** record not found {check_file}.Pls check')                
                    
        error_items['srpe_dev_doc_id'] = dev_doc_id
        error_items['file_name'] = pdf_file_name
            
        try:
            if len(excel_file) != 0:
                self.data_parser(excel_file[0], folder_paths['parsed'], folder_paths['done'], folder_paths['parser_error'], dev_doc_id, dev_id)  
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
          
    def data_parser(self, file, saving_path, done_path, parse_error_path, dev_doc_id, dev_id):   
        self.logger.info("Starting Parsing File")
        start_time = time.time()
        dev_phase_name_en = self.rt_db_connector.get_dev_phase_name_en(dev_id)
        dev_phase_name_en = standardize_word_en_for_compare(dev_phase_name_en)
        try:
            self.logger.info(f"Current running file: {file}")
            workbook = load_workbook(file)
            worksheet_price_list = workbook.worksheets[1]
                
            last_column_index = worksheet_price_list.max_column
            last_row_index = worksheet_price_list.max_row
            price_list_column_index = locate_column_pl(worksheet_price_list, "price")
            tower_column_index = locate_column_pl(worksheet_price_list, "tower")
            block_column_index = locate_column_pl(worksheet_price_list, "block name")
            predefined_column = ['block','floor', 'unit', 'price', 'saleable area', 'flag_price_na']
            predefined_column_index = [i for i in range(last_column_index+1, last_column_index+len(predefined_column)+1)]
            source_column_index = [locate_column_pl(worksheet_price_list, column, max_col=price_list_column_index) if column != 'flag_price_na' else None for column in predefined_column]
           
            ## add back the index of block to the "source_column_index" in case the "block_name" column changed to "tower_number"
            # if 2 not in source_column_index and tower_column_index is not None:
            #     source_column_index.append(2)
            #     source_column_index.remove(None)
            #     source_column_index = sorted(source_column_index, key=lambda x: (x is None, x), reverse=False)
                 
            ## add new columns
            for i, column_value in enumerate(predefined_column, start=1):   
                    column_index = last_column_index + i
                    if column_value == 'unit':
                        worksheet_price_list.cell(row = 3, column = column_index, value = 'flat')
                    elif column_value == 'price':
                        worksheet_price_list.cell(row = 3, column = column_index, value = 'list_price')
                    else:
                        worksheet_price_list.cell(row = 3, column = column_index, value = column_value)
            
            ## add appx columns
            last_column_index = worksheet_price_list.max_column
            appx_columns = ['block_appx','floor_appx','flat_appx']
            appx_columns_index = [i for i in range(last_column_index+1, last_column_index+len(appx_columns)+1)]
            
            
            for i, column_value in enumerate(appx_columns, start=1):   
                    column_index = last_column_index + i
                    worksheet_price_list.cell(row = 3, column = column_index, value = column_value)
                    
            ## copy value from source cell to destination cell       
            for source_index, destina_index in zip(source_column_index, predefined_column_index):
                for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col=source_index):                   
                    source_value = row[0].value
                    desitination_cell = worksheet_price_list.cell(row=row[0].row, column=destina_index)
                    desitination_cell.value = source_value
                    
            ## fill in the empty cell in block value
            ## concate the value with the value of tower if tower column present
            ## create block_appx column
            raw_value_index = worksheet_price_list.cell(row=4, column=2).value
            for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col=predefined_column_index[0]):
                parsed_value = parse_block(row[0].value)
            
                row_index = int(row[0].coordinate[1:])
                if tower_column_index is not None and tower_column_index != 2:
                    tower_value = worksheet_price_list.cell(row=row_index, column=tower_column_index).value
                    parsed_value = parsed_value + "" + tower_value

                worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[0]).value = parsed_value
                
                if parsed_value is None and raw_value_index is not None:
                    current_cell = worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[0])
                    previous_cell = worksheet_price_list.cell(row=row[0].row - 1, column=predefined_column_index[0])
                    current_cell.value = previous_cell.value
                    
            ## cleanse the floor column
            previous_row_value = None
            for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col=predefined_column_index[1]):
                parsed_value = str(parse_floor_pl(row[0].value))
                if previous_row_value is not None and parsed_value == 'None':
                    worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[1]).value = previous_row_value
                    previous_row_value = previous_row_value
                else:
                    worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[1]).value = parsed_value
                    previous_row_value = parsed_value
                        
            # cleanse the unit column and create "flat_appx" column
            for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col=predefined_column_index[2]):
                parsed_value = parse_unit_pl(row[0].value)
                worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[2]).value = parsed_value['flat']
                worksheet_price_list.cell(row=row[0].row, column=appx_columns_index[2]).value = parsed_value['flat_appx']
            
            # cleanse the price column, retrive the latest price if there is price change
            for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col=predefined_column_index[3]):
                flag_list_price_na = False
                for regex in self.LIST_PRICE_NA:
                    if row[0].value is not None and (re.search(regex, str(row[0].value))):
                        last_newline_index = row[0].value.rfind('\n')

                        if last_newline_index != -1:
                            match = re.match(r'^\d{1,3}(,\d{3})*$',row[0].value[last_newline_index + 1:])
                            if match:
                                row[0].value = row[0].value[last_newline_index + 1:]
                            else:
                                flag_list_price_na = True
                                worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[3]+2).value = FLAG_YES
                    else:
                        worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[3]+2).value = FLAG_NO

                parsed_value = float(parse_price_pl(row[0].value,dev_id)) if not flag_list_price_na else None
                worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[3]).value = parsed_value
            
            # cleanse the saleable_area column
            for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col=predefined_column_index[4]):
                parsed_value = parse_saleable_area_pl(row[0].value)
                worksheet_price_list.cell(row=row[0].row, column=predefined_column_index[4]).value = parsed_value

            ## adjust the format 
            for column in worksheet_price_list.columns:
                for cell in column:
                    if cell.value:
                        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                        cell.font = Font(name='New Times Roman', size=10)
            
            predefined_column_letter = [get_column_letter(index) for index in predefined_column_index]  
            appx_columns_letter = [get_column_letter(index) for index in appx_columns_index]
            
            for col in predefined_column_letter:
                worksheet_price_list.column_dimensions[col].width = 12
                
            for col in appx_columns_letter:
                worksheet_price_list.column_dimensions[col].width = 12
                
            
            ## copy the raw value as new columns
            last_column_index = worksheet_price_list.max_column
            upload_items_temp = {"block":None, "floor":None, "flat":None, "list_price":None, "saleable_area_ft":None, 
                                 "flag_price_na":None, "block_appx":None, "floor_appx":None, "flat_appx":None, "page_no": None, 
                                 "block_raw":None, "tower_raw":None, "floor_raw":None, "flat_raw":None, "saleable_area_raw":None,
                                 "list_price_raw":None, "srpe_dev_doc_id":None}  
            items_list = []  
            
            raw_columns_index, parse_columns = [], []
            if tower_column_index is None:
                raw_columns_index = [1,2,3,4,5,6]
                parse_columns = ['page_no', 'block_raw', 'floor_raw', 'flat_raw', 'saleable_area_raw', 'list_price_raw']
                upload_items_temp.pop('tower_raw')
                
            elif tower_column_index is not None and tower_column_index != 2:
                raw_columns_index = [1,2,3,4,5,6,7]
                parse_columns = ['page_no', 'block_raw', 'tower_raw', 'floor_raw', 'flat_raw', 'saleable_area_raw', 'list_price_raw']
           
            # elif block_column_index is None:
            #     raw_columns_index = [1,2,3,4,5]
            #     parse_columns = ['page_no', 'floor_raw', 'flat_raw', 'saleable_area_raw', 'list_price_raw']
                
            else:    
                # handle 7745/price_list/THE ARLES_星凱‧堤岸 for using tower as block         
                raw_columns_index = [1,2,3,4,5,6]
                parse_columns = ['page_no', 'block_raw', 'floor_raw', 'flat_raw', 'saleable_area_raw', 'list_price_raw']
                upload_items_temp.pop('tower_raw')
            
            parse_columns_index = [i for i in range(last_column_index+1, last_column_index+len(parse_columns)+1)] 
            parse_columns_letter = [get_column_letter(index) for index in parse_columns_index] 
             
            for i, column_value in enumerate(parse_columns, start=1):   
                column_index = last_column_index + i
                worksheet_price_list.cell(row = 3, column = column_index, value = column_value)
            
            for raw_index, destina_index in zip(raw_columns_index, parse_columns_index):
                for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col=raw_index):                   
                    source_value = row[0].value
                    desitination_cell = worksheet_price_list.cell(row=row[0].row, column=destina_index)
                    desitination_cell.value = source_value
            
            for col in parse_columns_letter:
                worksheet_price_list.column_dimensions[col].width = 20
                for cell in worksheet_price_list[col]:
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            
            ## update record to db            
            start_col = get_column_index_by_cell_value(worksheet_price_list,next(iter(upload_items_temp)), 4)
            for row in worksheet_price_list.iter_rows(min_row=4, max_row=last_row_index, min_col = start_col): 
                upload_items = upload_items_temp.copy()
                for item, index in zip(upload_items_temp,range(0,len(row))):
                    upload_items[item] = row[index].value
                upload_items['srpe_dev_doc_id'] = dev_doc_id  
                upload_items['dev_id'] = dev_id                            
                # remove block name like pty name e.g. ONE SOHO, AFTER THE RAIN and etc
                # len > 2 prevent B, C in dev_phase_name_en
                if upload_items['block'] is not None and len(upload_items['block']) > 2 and standardize_word_en_for_compare(upload_items['block']) in dev_phase_name_en:
                    upload_items['block'] = None

                items_list.append(upload_items)
              
            if self.rt_db_connector.delete_srpe_dev_price_list_unit(dev_doc_id):
                updated_price_lists = self.rt_db_connector.create_and_update_objects(items_list, SrpeDevPriceListUnit, ['srpe_dev_doc_id', 'block', 'flat', 'floor', 'page_no'], force_insert=True)       
            self.logger.info(f'Complete update to SrpeDevPriceListUnit: to insert count {len(items_list)}, after insert count {len(updated_price_lists)}')                        
            end_time = time.time()
            file_complet_time = end_time - start_time
            minutes, seconds = divmod(file_complet_time, 60)
            self.logger.info("{} completed in {:02d}:{:02d}".format(os.path.splitext(os.path.basename(file))[0],int(minutes), int(seconds)))
            workbook.close()
            
            save_edited_file = os.path.join(saving_path, os.path.splitext(os.path.basename(file))[0]+"_edited.xlsx")    
            # backup_file(save_edited_file)
            workbook.save(save_edited_file)   
             
            if self.export_parser is not None:
                pdf_file = os.path.join(self.root_pdf_path_pl, self.record['FILE_PATH'])
                self.export_parser.export_price_list(pdf_file, dev_doc_id)
                             
            # move successed file to done folder
            # try:
            #     os.remove(os.path.join(file, done_path))
            # except:
            #     pass
            # move_file_with_backup(file, done_path)
            
        except Exception as error:
            err_msg = error
            err_traceback = traceback.format_exc()
            self.logger.error(f'{err_msg}')
            self.logger.error(f'{err_traceback}')
            
            
            # comment for not moving parse_error_path in order to rerun the case with error
            # move_file_with_backup(file, parse_error_path)
        
        