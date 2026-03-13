import logging
import logging.config
import os
import sys
from argparse import ArgumentParser
from utils import *
from providers import RtDbConnector
from pdf_converter.pdf_to_xlsx_pl import PdfToExcelPL
from pdf_converter.pdf_to_xlsx_v2 import PdfToExcel
from file_parsers.reg_trans_parser_v2 import RegTransParser
from file_parsers.pl_parser import PriceListParser
from file_parsers.remarks_parser import RemarkParser
from file_parsers.pl_remarks_parser import PlRemarkParser
from file_parsers.export_parser import ExportParser
from file_parsers.srpe_document_parser import SrpeDocumentParser
from file_parsers.srpe_document_parser_pl import SrpeDocumentParserPl
from reports.srpe_report import SrpeReport
from providers.srpe_orm import DOC_TYPE_PRICE_LIST, DOC_TYPE_TRANSACTIONS

parser = ArgumentParser(description='PDF File Parameters')
parser.add_argument("--app_config_file", type=str, default="app_config.json", help="App Config File Name")
parser.add_argument("--pdf_root_path", type=str, default="", help='Pdf Root Path')

args = parser.parse_args()

if __name__ == '__main__':
    startup_folder = os.path.abspath(__file__)
    app_config_file = args.app_config_file
    pdf_root_path = args.pdf_root_path

    config_path = os.path.join(os.getcwd(), 'src', 'config')
    db_config, log_config_file, log_config_file_pl, env = get_app_config(config_path, app_config_file)
    
    pty_part_3_start_page_config_file = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page.json')
    pty_part_3_start_page_config_file_pl = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page_pl.json')
      
    logging.config.fileConfig(log_config_file)
    logger = logging.getLogger(__name__)
    logger.info('Main starts')
    
    rt_db_connector = RtDbConnector(db_config['database']['datawh'], db_config['library'], True, True)

    parser_config = {'srpe_path': pdf_root_path}
    srpe_doc_parser_pl = SrpeDocumentParserPl(rt_db_connector, parser_config)
      
    # run document specific id for development
    doc_ids = [2315]     
    
    for doc_id in doc_ids:

        payterm_recs, info_recs, info_mr_loan_recs, info_unit_recs = rt_db_connector.get_n_create_remark_infos_for_price_list_aggregation(doc_id)
        pid, price_list_no = payterm_recs[0]['pid'], payterm_recs[0]['price_list_no']        
        # *** filter out  early settlement with max value for aggreation
        payment_plans, payment_plan_groups, payment_plan_group_units, payment_plan_group_infos = srpe_doc_parser_pl.prepare_price_list_payment_term(doc_id, pid, price_list_no, payterm_recs, info_recs, info_mr_loan_recs, info_unit_recs)
        rt_db_connector.create_dev_doc_payment_plan(doc_id, payment_plans, payment_plan_groups, payment_plan_group_units, payment_plan_group_infos)
    
    srpe_doc_parser = None            
    rt_db_connector = None
        