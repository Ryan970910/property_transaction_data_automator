import logging
import logging.config
import os
from file_parsers.reg_trans_parser_v2 import RegTransParser
from pdf_converter.pdf_to_xlsx_v2 import PdfToExcel
from file_parsers.pl_parser import PriceListParser
from pdf_converter.pdf_to_xlsx_pl import PdfToExcelPL
from file_parsers.remarks_parser import RemarkParser
from file_parsers.pl_remarks_parser import PlRemarkParser
from providers import RtDbConnector
from argparse import ArgumentParser
from file_parsers.export_parser import ExportParser
from file_parsers.srpe_document_parser_pl import SrpeDocumentParserPl
from reports.srpe_report import SrpeReport
from providers.srpe_orm import DOC_TYPE_PRICE_LIST, DOC_TYPE_TRANSACTIONS
from utils import *



parser = ArgumentParser(description='PDF File Parameters')
parser.add_argument("--app_config_file", type=str, default="app_config.json", help="App Config File Name")
parser.add_argument("--pdf_root_path", type=str, default="", help='Pdf Root Path')
parser.add_argument("--batch_id", type=str, default="", help='Batch ID')
parser.add_argument("--dev_ids", type=str, default="", help='Dev Id in comma separator')
parser.add_argument("--doc_ids", type=str, default="", help='Doc Id in comma separator')


args = parser.parse_args()

if __name__ == '__main__':
    startup_folder = os.path.abspath(__file__)
    app_config_file = args.app_config_file
    pdf_root_path = args.pdf_root_path

    batch_id = args.batch_id
    dev_ids = args.dev_ids 
    doc_ids = args.doc_ids
        
    config_path = os.path.join(os.getcwd(), 'src', 'config')
    db_config, log_config_file, log_config_file_pl, env = get_app_config(config_path, app_config_file)
    
    pty_part_3_start_page_config_file = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page.json')
    pty_part_3_start_page_config_file_pl = os.path.join(os.getcwd(), 'src', 'config', 'pty_part3_start_page_pl.json')
    
      
    logging.config.fileConfig(log_config_file)
    logger = logging.getLogger(__name__)
    logger.info('Main starts')
    
    # logging.config.fileConfig(log_config_file_pl)
    # logger = logging.getLogger(__name__)
    # logger.info('Main starts')

    rt_db_connector = RtDbConnector(db_config['database']['datawh'], db_config['library'])
    batch_id = ", ".join(str(id) for id in json.loads(batch_id))
    formatted_batch_id = f"({batch_id})"
    result = rt_db_connector.fetch_record_by_batch(rt_db_connector, formatted_batch_id, dev_ids, doc_ids)
    regex_groups = rt_db_connector.fetch_reg(rt_db_connector)
    remarks_fetched_result = rt_db_connector.fetch_remarks(formatted_batch_id, dev_ids)
    regex_remarks = rt_db_connector.fetch_reg_remark()
    
    remarks_fetched_result_pl = rt_db_connector.fetch_remarks_price_list(formatted_batch_id, dev_ids, doc_ids)
    regex_remarks_pl = rt_db_connector.fetch_reg_remark_price_list()
    
    parser_config = {'srpe_path': pdf_root_path}
    
    report_service = SrpeReport(rt_db_connector, None)
    export_parser = ExportParser(rt_db_connector, report_service)
    srpe_doc_parser_pl = SrpeDocumentParserPl(rt_db_connector, parser_config)
       
    logger.info(f'Total {len(result)} records to process')
    for idx, record in enumerate(result):
        logger.info(f"Start to process pdf to excel for {idx+1}) {record['FILE_PATH']}")
        if record['DOC_TYPE'] == 'price_list' and record['FILE_CONV_STATUS_PART1'] != 'C' and record['FILE_CONV_STATUS_PART2'] != 'C' and record['FLAG_PL_CONV_PART_2'] == 'Y':
            obj = PdfToExcelPL(rt_db_connector, record, pdf_root_path, pty_part_3_start_page_config_file_pl)
            obj.run_extraction()
                    
        # if record['DOC_TYPE'] == 'transactions' and record['FILE_CONV_STATUS_PART1'] != 'C' and record['FILE_CONV_STATUS_PART2'] != 'C' and record['FLAG_RT_CONV_PART_2'] == 'Y':
        #     obj = PdfToExcel(rt_db_connector, record, pdf_root_path, pty_part_3_start_page_config_file)
        #     obj.run_extraction()
        # logger.info(f"Complete to process pdf to excel for {idx+1}) {record['FILE_PATH']}")

        
    # result = rt_db_connector.fetch_record_by_batch(rt_db_connector, formatted_batch_id, dev_ids, doc_ids)
    
    # for idx, record in enumerate(result):
    #     if record['DOC_TYPE'] == 'price_list' and record['FILE_CONV_STATUS_PART1'] == 'C' and record['FILE_CONV_STATUS_PART2'] == 'C' and record['FLAG_PL_CONV_PART_2'] == 'Y':
    #         logger.info(f"Start to parse record in excel for {idx+1}) {record['FILE_PATH']}")
    #         obj = PriceListParser(rt_db_connector, record, pdf_root_path)
    #         obj.run_parser()

        # if record['DOC_TYPE'] == 'transactions' and record['FILE_CONV_STATUS_PART1'] == 'C' and record['FILE_CONV_STATUS_PART2'] == 'C' and record['FLAG_RT_CONV_PART_2'] == 'Y':
        #     obj = RegTransParser(rt_db_connector, record, regex_groups, pdf_root_path)
        #     obj.run_parser()
        # logger.info(f"Complete to parse record in excel for {idx+1}) {record['FILE_PATH']}")
            
    #     obj = RemarkParser(rt_db_connector, regex_remarks, remarks_fetched_result)
    #     obj.run_parser()
        
    #     rt_db_connector.generate_remark_bullet_info_agg(record['SRPE_DEV_DOC_ID'])
        
    #     logger.info(f"RT Template: Start to export transaction report from {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
    #     export_parser.export_reg_trans_template(record['SRPE_DEV_DOC_ID'], os.path.join(pdf_root_path, record['FILE_PATH']))
    #     logger.info(f"RT Template: Complete export transaction report from {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")

    #     export_parser.export_reg_trans_tender_template(record['SRPE_DEV_DOC_ID'], os.path.join(pdf_root_path, record['FILE_PATH']))
    #     logger.info(f"RT Template: Complete export tender template from {record['FILE_PATH']}")      
    
        # pdf_recs = rt_db_connector.get_dev_doc_by_dev_doc_id(record['SRPE_DEV_DOC_ID'])
        # for rec in pdf_recs:
        #     if record['FILE_CONV_STATUS_PART3'] != 'C':
        #         logger.info(f"PL Remark: Start PDF to Text/Word {record['FILE_PATH']}")
        #         conv_result = srpe_doc_parser_pl.extract_part_remark_pdf_page(rec)
        #         # implement later
        #         logger.info(f"RT Remark: Update conversion status to DB for {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
        #         srpe_doc_parser_pl.update_conv_status_to_db(rec, conv_result)
                    
        #     logger.info(f"PL Remark: Extract Paragraph from Word {srpe_doc_parser_pl.get_remark_word_file_location(rec)}")
        #     srpe_doc_parser_pl.convert_word_remark_to_db(rec)
        #     logger.info(f"PL Remark: Complete Remark 3 from pdf {record['FILE_PATH']}, srpe_dev_doc_id: {record['SRPE_DEV_DOC_ID']}")
    
    for idx, (key, value) in enumerate(remarks_fetched_result_pl.items()):
        logger.info(f"Start to parse remark(price_list) for {idx+1}) {value[0]['file_path']} with doc_id: {value[0]['srpe_dev_doc_id']}")
        obj = PlRemarkParser(rt_db_connector, regex_remarks_pl, value)
        obj.run_parser()

    # remarks_info_fetched_result = rt_db_connector.fetch_remark_info_price_list(formatted_batch_id, dev_ids, doc_ids)
    # remarks_table_fetched_result = rt_db_connector.fetch_remark_table_price_list(formatted_batch_id, dev_ids, doc_ids)
    # value_unit = rt_db_connector.fetch_unit_value_price_list(formatted_batch_id, dev_ids, doc_ids)
    
    # obj = PlRemarkInfoExpander(rt_db_connector, remarks_table_fetched_result, remarks_info_fetched_result, value_unit, doc_ids)
    # obj.run_expander()
    
    # payterm_recs, info_recs, info_mr_loan_recs, info_unit_recs = rt_db_connector.get_n_create_remark_infos_for_price_list_aggregation(doc_ids)   
    # pid, price_list_no = payterm_recs[0]['pid'], payterm_recs[0]['price_list_no']                 
    # payment_plans, payment_plan_groups, payment_plan_group_units, payment_plan_group_infos = srpe_doc_parser_pl.prepare_price_list_payment_term(doc_ids, pid, price_list_no, payterm_recs, info_recs, info_mr_loan_recs, info_unit_recs)
    # rt_db_connector.create_dev_doc_payment_plan(doc_ids, payment_plans, payment_plan_groups, payment_plan_group_units, payment_plan_group_infos)
        
        
            
  
        