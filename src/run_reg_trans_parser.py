import logging
import logging.config
import os
import sys
from file_parsers.reg_trans_parser import RegTransParser
from file_parsers.pl_parser import PriceListParser
from pdf_converter.pdf_to_xlsx import PdfToExcel
from pdf_converter.pdf_to_xlsx_pl import PdfToExcelPL
from argparse import ArgumentParser
from utils import *

ARG_PDF_TO_EXCEL = "pdftoexcel"
ARG_PDF_TO_EXCEL_PL = "pdftoexcelpl"
ARG_PARSER = "regtransparser"
ARG_PARSER_PL = "pricelistparser"
PARSER_TRY_COUNT_MAX = 3

parser = ArgumentParser(description='PDF File Parameters')
parser.add_argument("--app_config_file", type=str, default="app_config.json", help="App Config File Name")
parser.add_argument("--pdf_path", type=str, default="pdf_path", help="PDF File")
parser.add_argument("--parser_path", type=str, default="", help="Parsed File")
parser.add_argument("--pl_root_path", type=str, default="", help='Price List Root Path')
parser.add_argument("--program_name", choices=[ARG_PDF_TO_EXCEL, ARG_PARSER, ARG_PDF_TO_EXCEL_PL,ARG_PARSER_PL], help='Choose a class to run')
parser.add_argument("--batch_id_pl", type=str, default="", help='Price List Batch ID')


args = parser.parse_args()

if __name__ == '__main__':
    startup_folder = os.path.abspath(__file__)
    app_config_file = args.app_config_file
    pdf_path = args.pdf_path
    parser_path = args.parser_path
    pl_root_path = args.pl_root_path
    program_name = args.program_name
    batch_id_pl = args.batch_id_pl
    
    # fill default parser path if empty
    pdf_path = '' if pdf_path is None else pdf_path.strip()
    parser_path = '' if  parser_path is None else parser_path.strip()
    pl_root_path = '' if  pl_root_path is None else pl_root_path.strip()
    
    # if no program name passed, automatic generate preview file
    if program_name == '' or program_name is None:           
        if pdf_path != '' and parser_path == '':
            parser_path = os.path.join(pdf_path, "preview")         
        
    if (parser_path == '' or not os.path.exists(parser_path)) and (program_name == ARG_PARSER):
        for try_count in range(0,PARSER_TRY_COUNT_MAX+1):
            print('')
            temp_path = input('Please input file path of register of tran. excel: ')
            if os.path.exists(temp_path):
                parser_path = temp_path
                break   
            elif try_count == PARSER_TRY_COUNT_MAX:
                print('Try limits reach. System exit!')
                sys.exit(1)
            else:
                print('')
                print(f'[Error] Your inputted path {temp_path} do not exist. Please try again.')
                        
        
    config_path = os.path.join(os.getcwd(), 'src', 'config')
    db_config, log_config_file, log_config_file_pl = get_app_config(config_path, app_config_file)
    
    pty_part_3_start_page_config_file = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page.json')
    pty_part_3_start_page_config_file_pl = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page_pl.json')
    
      
    # logging.config.fileConfig(log_config_file)
    # logger = logging.getLogger(__name__)
    # logger.info('Main starts')
    
    logging.config.fileConfig(log_config_file_pl)
    logger = logging.getLogger(__name__)
    logger.info('Main starts')

                 
    if program_name == ARG_PDF_TO_EXCEL:
        obj = PdfToExcel(os.path.abspath(os.path.normpath(pdf_path)), pty_part_3_start_page_config_file)
        obj.run_extraction()
        
    elif program_name == ARG_PARSER: 
        obj = RegTransParser(db_config, os.path.abspath(os.path.normpath(parser_path)))
        obj.run_parser()
    
    elif program_name == ARG_PDF_TO_EXCEL_PL:
        obj = PdfToExcelPL(db_config, pl_root_path, batch_id_pl, pty_part_3_start_page_config_file_pl)
        obj.run_extraction()
    
    elif program_name == ARG_PARSER_PL:
        obj = PriceListParser(db_config, batch_id_pl, pl_root_path)
        obj.run_parser()
        
    else:     
        obj = PdfToExcel(os.path.abspath(os.path.normpath(pdf_path)), pty_part_3_start_page_config_file)
        obj.run_extraction()
        
        obj_2 = RegTransParser(db_config, os.path.abspath(os.path.normpath(parser_path)))
        obj_2.run_parser()
              
        obj_3 = PdfToExcelPL(db_config, pl_root_path, batch_id_pl, pty_part_3_start_page_config_file_pl)
        obj_3.run_extraction()
        
        obj_4 = PriceListParser(db_config, batch_id_pl, pl_root_path)
        obj_4.run_parser()

