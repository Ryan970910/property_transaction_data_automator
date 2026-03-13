import logging
import logging.config
import os
import sys
from argparse import ArgumentParser
from utils import *
from providers import RtDbConnector
from providers.name_mapper import PtyNameMapper
from pdf_converter.pdf_to_xlsx_pl import PdfToExcelPL
from pdf_converter.pdf_to_xlsx_v2 import PdfToExcel
from file_parsers.reg_trans_parser_v2 import RegTransParser
from file_parsers.pl_parser import PriceListParser
from file_parsers.remarks_parser import RemarkParser
from file_parsers.pl_remarks_parser import PlRemarkParser
from file_parsers.pl_remarks_parser_v2 import PlRemarkParserV2
from file_parsers.export_parser import ExportParser
from file_parsers.srpe_document_parser import SrpeDocumentParser
from file_parsers.srpe_document_parser_pl import SrpeDocumentParserPl
from reports.srpe_report import SrpeReport
from providers.srpe_orm import DOC_TYPE_PRICE_LIST, DOC_TYPE_TRANSACTIONS, SrpeDevDocRemarkInfoUnit, SrpeDevDocRemarkInfoUnitNA

parser = ArgumentParser(description='PDF File Parameters')
parser.add_argument("--app_config_file", type=str, default="app_config.json", help="App Config File Name")
parser.add_argument("--pdf_root_path", type=str, default=r"\\shknapsvm03\corpi\COMMON\To Operation Team\1st hand property update\website\srpe.gov.hk", help='Pdf Root Path')
parser.add_argument("--batch_ids", type=str, default="", help='Batch Id list in comma separator')
parser.add_argument("--dev_ids", type=str, default="", help='Dev Id list in comma separator')
parser.add_argument("--doc_ids", type=str, default="", help='Dev Doc Id list in comma separator')
parser.add_argument("--pl_nos", type=str, default="", help='Price list in comma separator')
parser.add_argument("--reset_part", type=str, default="", help='reset part 2 or 3 e.g. 23 (reset both), 2 (part 2), 3 (part3) ')
parser.add_argument("--parser_enabled", type=str, default="Y", help='group for parser flag')

args = parser.parse_args()

if __name__ == '__main__':
    startup_folder = os.path.abspath(__file__)
    app_config_file = args.app_config_file
    pdf_root_path = args.pdf_root_path

    pl_nos = args.pl_nos
    batch_ids = args.batch_ids
    dev_ids = args.dev_ids 
    doc_ids = args.doc_ids
    reset_part = args.reset_part if args.reset_part is not None else ''
    parser_enabled = args.parser_enabled
    
    if check_empty_str(batch_ids):
        batch_ids = '-1'
    batch_ids = f'({batch_ids})' 
    config_path = os.path.join(os.getcwd(), 'src', 'config')
    db_config, log_config_file, log_config_file_pl, env = get_app_config(config_path, app_config_file)
    
    pty_part_3_start_page_config_file = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page.json')
    pty_part_3_start_page_config_file_pl = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page_pl.json')
      
    logging.config.fileConfig(log_config_file)
    logger = logging.getLogger(__name__)
    logger.info('Main starts')
    
    rt_db_connector = RtDbConnector(db_config['database']['datawh'], db_config['library'], True, True)

    # override doc_ids if pl_nos and dev_ids are given    
    if not check_empty_str(pl_nos) and not check_empty_str(dev_ids):
        doc_ids = rt_db_connector.get_doc_ids_by_dev_ids_and_pl_nos(dev_ids, pl_nos)
    
    # name_mapping_result = PtyNameMapper(rt_db_connector).run_mapper()
    
    result = rt_db_connector.fetch_record_by_batch(rt_db_connector, batch_ids, dev_ids, doc_ids)
    regex_groups = rt_db_connector.fetch_reg(rt_db_connector)
    
    remarks_fetched_result = rt_db_connector.fetch_remarks(batch_ids, dev_ids)
    regex_remarks = rt_db_connector.fetch_reg_remark()

    regex_remarks_pl = rt_db_connector.fetch_reg_remark_price_list()
    report_service = SrpeReport(rt_db_connector, None)
    export_parser = ExportParser(rt_db_connector, report_service)

    parser_config = {'srpe_path': pdf_root_path}
    srpe_doc_parser = SrpeDocumentParser(rt_db_connector, parser_config)
    srpe_doc_parser_pl = SrpeDocumentParserPl(rt_db_connector, parser_config)

    logger.info(f'Total {len(result)} records to process for parameter {args}')
    
    for idx, record in enumerate(result):
        try:
            logger.info(f"[Process] Start to handle {idx+1}) {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
            if record['DOC_TYPE'] == DOC_TYPE_PRICE_LIST and (record['FLAG_PL_CONV_PART_2'] == 'Y'):
                if (record['FILE_CONV_STATUS_PART1'] != 'C' and record['FILE_CONV_STATUS_PART2'] != 'C') or ('2' in reset_part):
                    logger.info(f"Price List: Start Pdf to Excel for file {record['FILE_PATH']}")
                    obj = PdfToExcelPL(rt_db_connector, record, pdf_root_path, pty_part_3_start_page_config_file_pl)
                    obj.run_extraction()
                    obj = None
                    logger.info(f'Price List: Complete Pdf to Excel')
                    
                # check whether complete or not later to peform Parser later
                logger.info(f"Price List: Start Parser for file {record['FILE_PATH']}")
                obj = PriceListParser(rt_db_connector, record, pdf_root_path, export_parser)
                obj.run_parser()  
                obj = None          
                logger.info(f'Price List: Complete PriceListParser')
                
                                        
            # elif record['DOC_TYPE'] == DOC_TYPE_TRANSACTIONS and record['FLAG_RT_CONV_PART_2'] == 'Y' and record['PARSER_RT_ENABLED'] == parser_enabled:
            #     if (record['FILE_CONV_STATUS_PART1'] != 'C' and record['FILE_CONV_STATUS_PART2'] != 'C') or ('2' in reset_part):
            #         logger.info(f"RT: Start Pdf to Excel for file {record['FILE_PATH']}")
            #         obj = PdfToExcel(rt_db_connector, record, pdf_root_path, pty_part_3_start_page_config_file)
            #         obj.run_extraction()
            #         obj = None
            #         logger.info(f"RT: Complete Pdf to Excel for file {record['FILE_PATH']}")

            #     # check whether complete or not later to peform Parser later
            #     logger.info(f"RT: Start Parser for file {record['FILE_PATH']}")
            #     obj = RegTransParser(rt_db_connector, record, regex_groups, pdf_root_path)
            #     obj.run_parser()
            #     logger.info(f"RT: Complete Parser for file {record['FILE_PATH']}")
            # logger.info(f"RT: Extract Remark 3 from pdf {record['FILE_PATH']}")
            
            # # the system allow not to convert Part 2 but allow to convert Part 3
            # if record['DOC_TYPE'] == DOC_TYPE_TRANSACTIONS and record['FLAG_RT_CONV_PART_3'] == 'Y' and record['PARSER_RT_ENABLED'] == parser_enabled:
            #     pdf_recs = rt_db_connector.get_dev_doc_by_batch_id(record['SRPE_BATCH_ID'], record['DOC_TYPE'], record['DEV_ID'])
            #     for rec in pdf_recs:
            #         if (record['FILE_CONV_STATUS_PART3'] != 'C') or ('3' in reset_part):
            #             logger.info(f"RT Remark: Start PDF to Word {record['FILE_PATH']}")
            #             conv_result = srpe_doc_parser.extract_part_remark_pdf_page(rec)
            #             logger.info(f"RT Remark: Update conversion status to DB for {record['FILE_PATH']}")
            #             srpe_doc_parser.update_conv_status_to_db(rec, conv_result)
                            
            #         logger.info(f"RT Remark: Extract Paragraph from Word {srpe_doc_parser.get_rt_remark_word_file_location(rec)}")
            #         srpe_doc_parser.convert_word_remark_to_db(rec)
            #         logger.info(f"RT Remark: Complete Remark 3 from pdf {record['FILE_PATH']}")
                
            #     # get the remark per dev_id under the batch                                
            #     batch_id_str, dev_id_str = f"({record['SRPE_BATCH_ID']})", f"({record['DEV_ID']})"
            #     remarks_fetched_result = rt_db_connector.fetch_remarks(batch_id_str, dev_id_str)
            #     obj = RemarkParser(rt_db_connector, regex_remarks, remarks_fetched_result)
            #     obj.run_parser()
            #     obj = None
                
            #     logger.info(f"RT Remark: Complete Parse Remark from pdf {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
                
            #     rt_db_connector.generate_remark_bullet_info_agg(record['SRPE_DEV_DOC_ID'])

            #     logger.info(f"RT Template: Start to export transaction report from {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
            #     export_parser.export_reg_trans_template(record['SRPE_DEV_DOC_ID'], os.path.join(pdf_root_path, record['FILE_PATH']))
            #     logger.info(f"RT Template: Complete export transaction report from {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")

            #     export_parser.export_reg_trans_tender_template(record['SRPE_DEV_DOC_ID'], os.path.join(pdf_root_path, record['FILE_PATH']))
            #     logger.info(f"RT Template: Complete export tender template from {record['FILE_PATH']}")                
                
            #     rt_db_connector.mark_reg_tran_active(record['SRPE_DEV_DOC_ID'], record['DEV_ID'])
            #     logger.info(f"RT Activate: Mark {record['FILE_PATH']} to mark active")

            #     rt_db_connector.housekeep_rt_data(record['DEV_ID'])
            #     logger.info(f"RT Housekeep: Clear n days data before this {record['FILE_PATH']}")

            #     logger.info(f"[Process] Complete to handle {idx+1}) {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")

            # elif record['DOC_TYPE'] == DOC_TYPE_PRICE_LIST and record['FLAG_PL_CONV_PART_3'] == 'Y' and record['PARSER_PL_ENABLED'] == parser_enabled:
            #     pdf_recs = rt_db_connector.get_dev_doc_by_dev_doc_id(record['SRPE_DEV_DOC_ID'])
            #     for rec in pdf_recs:
            #         if (record['FILE_CONV_STATUS_PART3'] != 'C') or ('3' in reset_part):
            #             logger.info(f"PL Remark: Start PDF to Text/Word {record['FILE_PATH']}")
            #             conv_result = srpe_doc_parser_pl.extract_part_remark_pdf_page(rec)
            #             # implement later
            #             logger.info(f"RT Remark: Update conversion status to DB for {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
            #             srpe_doc_parser_pl.update_conv_status_to_db(rec, conv_result)
                            
            #         logger.info(f"PL Remark: Extract Paragraph from Word {srpe_doc_parser_pl.get_remark_word_file_location(rec)}")
            #         srpe_doc_parser_pl.convert_word_remark_to_db(rec)
            #         logger.info(f"PL Remark: Complete Remark 3 from pdf {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
                    
            #         remarks_fetched_result_pl = rt_db_connector.fetch_remarks_price_list(f"({record['SRPE_BATCH_ID']})", None, str(record['SRPE_DEV_DOC_ID']))    
                    
            #         # comment temporarily for error                    
            #         # price list parser                    
            #         for idx, (key, value) in enumerate(remarks_fetched_result_pl.items()):
            #             logger.info(f"Start to parse remark(price_list) for {idx+1}) {value[0]['file_path']} with doc_id: {value[0]['srpe_dev_doc_id']}")
            #             # obj = PlRemarkParser(rt_db_connector, regex_remarks_pl, value)
            #             obj = PlRemarkParserV2(rt_db_connector, regex_remarks_pl, value)
            #             obj.run_parser()                    
            #             obj = None
                        
            #         logger.info(f"PL Remark: Complete Parse Remark from pdf {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")

            #         logger.info(f'Price List: Start PlRemarkInfoExpander')
            #         batch_id, doc_id = str(record['SRPE_BATCH_ID']), str(record['SRPE_DEV_DOC_ID'])
            #         # remarks_info_fetched_result = rt_db_connector.fetch_remark_info_price_list(batch_id, None, doc_id)
            #         # remarks_table_fetched_result = rt_db_connector.fetch_remark_table_price_list(batch_id, None, doc_id)
            #         remarks_info_fetched_result = rt_db_connector.fetch_remark_info_price_list_v2(batch_id, None, doc_id)
            #         remarks_table_fetched_result = rt_db_connector.fetch_remark_table_price_list_v2(batch_id, None, doc_id)
            #         value_unit = rt_db_connector.fetch_unit_value_price_list(batch_id, None, doc_id)

            #         # obj = PlRemarkInfoExpander(rt_db_connector, remarks_table_fetched_result, remarks_info_fetched_result, value_unit, doc_id)
            #         obj = PlRemarkInfoExpanderV2(rt_db_connector, remarks_table_fetched_result, remarks_info_fetched_result, value, value_unit, doc_id, batch_id, regex_remarks_pl)
            #         result_to_upload = obj.run_expander()                
            #         obj = None
            #         logger.info(f'Price List: Complete PlRemarkInfoExpander')   

            #         logger.info(f'Price List: Start to aggregate payment plan combination')      
            #         payterm_recs, info_recs, info_mr_loan_recs, info_unit_recs = rt_db_connector.get_n_create_remark_infos_for_price_list_aggregation(doc_id)
            #         # use the following code if program do not have "rec"
            #         # pid, price_list_no = payterm_recs[0]['pid'], payterm_recs[0]['price_list_no']                    
            #         pid, price_list_no = rec['pid'], rec['price_list_no']                    
            #         if len(payterm_recs) > 0:
            #             payment_plans, payment_plan_groups, payment_plan_group_units, payment_plan_group_infos = srpe_doc_parser_pl.prepare_price_list_payment_term(doc_id, pid, price_list_no, payterm_recs, info_recs, info_mr_loan_recs, info_unit_recs)
            #             rt_db_connector.create_dev_doc_payment_plan(doc_id, payment_plans, payment_plan_groups, payment_plan_group_units, payment_plan_group_infos)
            #         else:
            #             logger.error(f'Price List: No payment term record is generated')      
            #         logger.info(f'Price List: Complete to aggregate payment plan combination')      
                                                             
                logger.info(f"[Process] Complete to handle {idx+1}) {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")                                
        except Exception as err:
            logger.error(f"[Process] Cannot complete to handle {idx+1}) {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
            logger.error(f"[Process] Error: {err} for {idx+1}) {record['FILE_PATH']}")
            logger.error(f'[Process] Traceback: {traceback.format_exc()}')

    rt_exist = any(item['DOC_TYPE'] == DOC_TYPE_TRANSACTIONS for item in result)
    if rt_exist:
        report_path = os.path.join(pdf_root_path, 'report_path', 'daily')
        if not os.path.exists(report_path):
            os.makedirs(report_path)
        tender_report_file = os.path.join(report_path,f"tender_payment_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx")        
        export_parser.export_reg_trans_tender_template(file_name=tender_report_file)
    
    export_parser = None
    srpe_doc_parser = None            
    rt_db_connector = None
        