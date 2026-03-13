import os
import sys
import logging
import psutil
import traceback
from openpyxl import Workbook
from openpyxl.utils import get_column_letter, column_index_from_string
from openpyxl.styles import NamedStyle, Font, Border, Side, Alignment, PatternFill, numbers
from .excel_utils import *
from utils import get_system_stats
from providers import RtDbConnector

class BaseMatchingReport:

    _REPORT_SINGLE_COL = 'col'
    _REPORT_COLS_AS_GROUP = 'group'
    
    def __init__(self, db_service: RtDbConnector, report_config):
        self.report_config = report_config
        self.export_path = None
        if report_config is not None: 
            if 'export_path' in report_config:
                self.export_path = report_config['export_path']
                
            if not os.path.exists(self.export_path):
                self.export_path = os.path.join(report_config['root_path'], self.export_path)
                
            if not os.path.exists(self.report_config['template']['path']):
                self.report_config['template']['path'] = os.path.join(report_config['root_path'], self.report_config['template']['path'])
                
        self.db_service = db_service            
        self.logger = logging.getLogger(__name__)
        self.actual_class_name = type(self).__name__        
        
        #define workbook reference
        self.wb = None

    def __del__(self):
        self.destroy()
        
    def destroy(self):
        self.logger.info('[{}] Start destroying'.format(self.actual_class_name))

    def fill_report_df_data(self, ws, df, xs_cols, header_style=None, detail_style=None, start_row=3, start_col=1, detail_start_row=2, multi_col_factor=False, format_fun=None):
        func_name = sys._getframe().f_code.co_name
        columns_max_width = {}
        
        last_col = 0
        for key, value in xs_cols.items():
            # create group field header value
            if value['type'] == self._REPORT_COLS_AS_GROUP:
                if len(value['items']) > 0:
                    ws.cell(row=start_row, column=start_col-1 + value['items'][0]['col']).value = value['display']
                    if 'format' in value:
                        ws.cell(row=start_row, column=start_col-1 + value['items'][0]['col']).number_format = value['format']
                    
                    ws.merge_cells(start_row=start_row, 
                                start_column=start_col-1 + value['items'][0]['col'], 
                                end_row=start_row, 
                                end_column=start_col-1 + value['items'][0]['col'] + len(value['items']) -1)
                    last_col = start_col-1 + value['items'][0]['col'] + len(value['items']) - 1
                    for col_idx in range(start_col-1 + value['items'][0]['col'], start_col-1 + value['items'][0]['col'] + len(value['items'])):
                        ws.cell(row=start_row, column=col_idx).style = header_style                      
                # not sure the story behind and comment first                    
                # else:
                #     ws.column_dimensions[get_column_letter(last_col+1)].hidden = True                                            
                # ws.cell(row=start_row + 1, column=start_col + value['items'][0]['col'] + len(value['items']) -1).style = header_style
            else:
                ws.merge_cells(start_row=start_row, 
                                start_column=value['items'][0]['col'], 
                                end_row=start_row+1, 
                                end_column=value['items'][0]['col'])
                ws.cell(row=start_row+1, column=start_col-1 + value['items'][0]['col']).style = header_style

                
            no_of_cols = len(value['items'])                
            col_factor = 3 if no_of_cols == 1 else (1.5 if no_of_cols == 2 else 1)
            # create group field header details            
            for item_value in value['items']:
                
                if 'max_width' in item_value:
                    columns_max_width[ get_column_letter(start_col-1 + item_value['col']) ] = item_value['max_width']
                
                if value['type'] == self._REPORT_SINGLE_COL:
                    ws.cell(row=start_row, column=start_col-1 + item_value['col']).value = item_value['display']
                    ws.cell(row=start_row, column=start_col-1 + item_value['col']).style = header_style
                    if 'format' in value:
                        ws.cell(row=start_row, column=start_col-1 + item_value['col']).number_format = value['format']
                else:                   
                    try: 
                        ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).value = item_value['display']
                    except Exception as err:                        
                        self.logger.error(f"{func_name}:Error: row={start_row+1}column={start_col-1 + item_value['col']}, display={item_value['display']} ")
                        self.logger.error(f'{func_name}:Problem value: {err}')
                        self.logger.error(f'{func_name}:Traceback: {traceback.format_exc()}')

                    ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).style = header_style
                    if 'format' in value:
                        ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).number_format = value['format']
                
                if 'width' in item_value:
                    if multi_col_factor:
                        ws.column_dimensions[get_column_letter(start_col-1 + item_value['col'])].width = item_value['width'] * (col_factor if item_value['width'] <= 10 else 1)
                    else:
                        ws.column_dimensions[get_column_letter(start_col-1 + item_value['col'])].width = item_value['width'] 
                    # ws.column_dimensions[get_column_letter(start_col-1 + item_value['col'])].width = item_value['width'] 
                
                if 'header_alignment' in item_value:
                    ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).alignment = Alignment(horizontal=item_value['header_alignment']['horizontal'], vertical=item_value['header_alignment']['vertical'], wrap_text=item_value['alignment'].get("wrap_text", False))
                
        for row_id in range(len(df.index)):
            
            if (row_id % 2000) == 0:
                cpu_percent, mem_percent = get_system_stats()
                
                self.logger.info(f'{func_name} processing {row_id} th records. CPU:{cpu_percent}%, Mem:{mem_percent}%')
            for key, value in xs_cols.items():
                for item_value in value['items']:
                    ws_row_no = start_row + detail_start_row+row_id
                    ws_col_no = start_col-1 + item_value['col']
                    
                    # ws.cell(row=ws_row_no, column=ws_col_no).value = str(df[ item_value['field'] ].loc[row_id]) if item_value['format'] == numbers.FORMAT_TEXT else df[ item_value['field'] ].loc[row_id]
                    # ws.cell(row=ws_row_no, column=ws_col_no).value = df[ item_value['field'] ].loc[row_id]
                    cell_text = df.at[row_id, item_value['field']]
                    # comment for no security issue internally 
                    # if type(cell_text) == str and cell_text[:1] in ['-','=','+']:
                    #     # cell_text = f"error char: {cell_text}"
                    #     cell_text = f"'{cell_text}"
                    ws.cell(row=ws_row_no, column=ws_col_no).value = cell_text
                    if 'format' in item_value:
                        ws.cell(row=ws_row_no, column=ws_col_no).number_format  = item_value['format']
                    
                    ws.cell(row=ws_row_no, column=ws_col_no).style = detail_style
                    if 'alignment' in item_value:
                        ws.cell(row=start_row+detail_start_row+row_id, column=start_col-1 + item_value['col']).alignment = Alignment(horizontal=item_value['alignment']['horizontal'], vertical=item_value['alignment']['vertical'], wrap_text=item_value['alignment'].get("wrap_text", False))
                            
                    if format_fun is not None:
                        format_fun(ws, df, row_id, ws_row_no, ws_col_no, item_value['field'])
        cpu_percent, mem_percent = get_system_stats()                                    
        self.logger.info(f'Finish all record for excel. CPU:{cpu_percent}%, Mem:{mem_percent}%')                   
        # set best fit of column
        # self.logger.info(f'{func_name}: BestFit starting row {start_row+detail_start_row-1}')
        # set_column_best_fit(ws, start_row+detail_start_row-1, 1.1, 1, columns_max_width)
        # freeze to original name column
        filter_ref = '{}{}:{}{}'.format(get_column_letter(start_col), 
                                            start_row+detail_start_row-1, 
                                            get_column_letter(last_col),                                                
                                            start_row+detail_start_row+len(df.index))
        ws.auto_filter.ref = filter_ref        
        
        return last_col

    def fill_report_dict_data(self, ws, records: list[dict], xs_cols, header_style=None, detail_style=None, start_row=3, start_col=1, detail_start_row=2, multi_col_factor=False, format_fun=None, max_height=None, max_height_fields=None, max_height_field_size=None):
        func_name = sys._getframe().f_code.co_name
        columns_max_width = {}
        
        last_col = 0
        for key, value in xs_cols.items():
            last_col = start_col-1 + value['items'][0]['col'] + len(value['items']) - 1

            # create group field header value
            if value['type'] == self._REPORT_COLS_AS_GROUP:
                if len(value['items']) > 0:
                    ws.cell(row=start_row, column=start_col-1 + value['items'][0]['col']).value = value['display']
                    if 'format' in value:
                        ws.cell(row=start_row, column=start_col-1 + value['items'][0]['col']).number_format = value['format']
                    
                    ws.merge_cells(start_row=start_row, 
                                start_column=start_col-1 + value['items'][0]['col'], 
                                end_row=start_row, 
                                end_column=start_col-1 + value['items'][0]['col'] + len(value['items']) -1)
                    for col_idx in range(start_col-1 + value['items'][0]['col'], start_col-1 + value['items'][0]['col'] + len(value['items'])):
                        ws.cell(row=start_row, column=col_idx).style = header_style                      
                # not sure the story behind and comment first                    
                # else:
                #     ws.column_dimensions[get_column_letter(last_col+1)].hidden = True                                            
                # ws.cell(row=start_row + 1, column=start_col + value['items'][0]['col'] + len(value['items']) -1).style = header_style
            # temp. comment for single row                
            # else:
            #     ws.merge_cells(start_row=start_row, 
            #                     start_column=value['items'][0]['col'], 
            #                     end_row=start_row+1, 
            #                     end_column=value['items'][0]['col'])
            #     ws.cell(row=start_row+1, column=start_col-1 + value['items'][0]['col']).style = header_style
                
            no_of_cols = len(value['items'])                
            col_factor = 3 if no_of_cols == 1 else (1.5 if no_of_cols == 2 else 1)
            # create group field header details            
            for item_value in value['items']:
                
                if 'max_width' in item_value:
                    columns_max_width[ get_column_letter(start_col-1 + item_value['col']) ] = item_value['max_width']
                
                if 'hyperlink' in item_value:
                    ws.cell(row=1, column=1).hyperlink = item_value['hyperlink']
                    ws.cell(row=1, column=1).style = 'Followed Hyperlink'            
                    
                if value['type'] == self._REPORT_SINGLE_COL:
                    ws.cell(row=start_row, column=start_col-1 + item_value['col']).value = item_value['display']
                    ws.cell(row=start_row, column=start_col-1 + item_value['col']).style = header_style
                    if 'hyperlink' in item_value:
                        ws.cell(row=start_row, column=start_col-1 + item_value['col']).font = Font(underline='single', color='3366FF')
                    if 'format' in value:                        
                        ws.cell(row=start_row, column=start_col-1 + item_value['col']).number_format = value['format']
                else:                   
                    try: 
                        ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).value = item_value['display']
                    except Exception as err:                        
                        self.logger.error(f"{func_name}:Error: row={start_row+1}column={start_col-1 + item_value['col']}, display={item_value['display']} ")
                        self.logger.error(f'{func_name}:Problem value: {err}')
                        self.logger.error(f'{func_name}:Traceback: {traceback.format_exc()}')

                    ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).style = header_style
                    if 'format' in value:
                        ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).number_format = value['format']
                
                if 'width' in item_value:
                    if multi_col_factor:
                        ws.column_dimensions[get_column_letter(start_col-1 + item_value['col'])].width = item_value['width'] * (col_factor if item_value['width'] <= 10 else 1)
                    else:
                        ws.column_dimensions[get_column_letter(start_col-1 + item_value['col'])].width = item_value['width'] 
                    # ws.column_dimensions[get_column_letter(start_col-1 + item_value['col'])].width = item_value['width'] 
                
                if 'header_alignment' in item_value:
                    ws.cell(row=start_row+1, column=start_col-1 + item_value['col']).alignment = Alignment(horizontal=item_value['header_alignment']['horizontal'], vertical=item_value['header_alignment']['vertical'], wrap_text=item_value['alignment'].get("wrap_text", False))
                
        for row_id, rec in enumerate(records):
            
            if (row_id % 2000) == 0:
                cpu_percent, mem_percent = get_system_stats()
                
                self.logger.info(f'{func_name} processing {row_id} th records. CPU:{cpu_percent}%, Mem:{mem_percent}%')
            for key, value in xs_cols.items():
                for item_value in value['items']:
                    ws_row_no = start_row + detail_start_row+row_id
                    ws_col_no = start_col-1 + item_value['col']
                    
                    # ws.cell(row=ws_row_no, column=ws_col_no).value = str(df[ item_value['field'] ].loc[row_id]) if item_value['format'] == numbers.FORMAT_TEXT else df[ item_value['field'] ].loc[row_id]
                    # ws.cell(row=ws_row_no, column=ws_col_no).value = df[ item_value['field'] ].loc[row_id]
                    cell_text = rec[item_value['field']]
                    # if type(cell_text) == str and cell_text[:1] in ['-','=','+']:
                    #     # cell_text = f"error char: {cell_text}"
                    #     cell_text = f"'{cell_text}"
                    if 'format' in item_value:
                        ws.cell(row=ws_row_no, column=ws_col_no).number_format  = item_value['format']
                    
                    ws.cell(row=ws_row_no, column=ws_col_no).style = detail_style
                    if 'alignment' in item_value:
                        ws.cell(row=start_row+detail_start_row+row_id, column=start_col-1 + item_value['col']).alignment = Alignment(horizontal=item_value['alignment']['horizontal'], vertical=item_value['alignment']['vertical'], wrap_text=item_value['alignment'].get("wrap_text", False))
                            
                    if format_fun is not None:
                        format_fun(ws, records, row_id, ws_row_no, ws_col_no, item_value['field'])

                    ws.cell(row=ws_row_no, column=ws_col_no).value = cell_text
                    
            for field in max_height_fields:                
                if rec[field] is not None and len(rec[field]) > max_height_field_size:
                    ws.row_dimensions[ws_row_no].height = max_height
                    break
                        
        cpu_percent, mem_percent = get_system_stats()                                    
        self.logger.info(f'Finish all record for excel. CPU:{cpu_percent}%, Mem:{mem_percent}%')                   
        # set best fit of column
        # self.logger.info(f'{func_name}: BestFit starting row {start_row+detail_start_row-1}')
        # set_column_best_fit(ws, start_row+detail_start_row-1, 1.1, 1, columns_max_width)
        # freeze to original name column
        filter_ref = '{}{}:{}{}'.format(get_column_letter(start_col), 
                                            start_row+detail_start_row-1, 
                                            get_column_letter(last_col),                                                
                                            start_row+detail_start_row+len(records))
        ws.auto_filter.ref = filter_ref        
        
        return last_col
