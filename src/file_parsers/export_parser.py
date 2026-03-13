import os
import csv
import shutil
import sys
import logging
import traceback
import re
import copy
import polars as pl
from datetime import datetime
import utils.logging_setup as logging_setup

from .base_doc_parser import BaseDocParser
from providers.srpe_orm import *
from providers import RtDbConnector
from reports.srpe_report import SrpeReport
from utils import check_empty_str


CSV_PATH = "csv"

class ExportParser(BaseDocParser):
    
    def __init__(self, db_service: RtDbConnector, report_service: SrpeReport):
        super().__init__(db_service, None)
        logging_setup.setup_logging()
        self.report_service = report_service
        
    def write_csv_file(self, file_name, fieldnames, results, encoding='utf-8'):
        with open(file_name, 'w', encoding=encoding, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, quoting=csv.QUOTE_NONNUMERIC)
            writer.writeheader()            
            for row in results:
                writer.writerow(row)
            f.close()        
            
    def format_excel_long_text(self, value):
        
        # value = re.sub('，', '， ', value) if value is not None else None
        patterns = [
            {"from": "\n", "to": " "},
            {"from": "，", "to": "， "},
            {"from": "(?P<bullet>(•|．))\s*見備註", "to": "\n\g<bullet>見備註"},            
            {"from": "(?P<before_text>[A-Za-z1-9\)]) 見備註", "to": "\g<before_text>\n見備註"},            
            {"from": "\)\)", "to": "))\n"},            
            {"from": "付款辦法\s*", "to": "付款辦法\n"},
            {"from": "依照售價", "to": "\n依照售價"},
            {"from": "\s*合\s*約\s*", "to": "合約"},            
            {"from": "- ", "to": "\n- "},
            {"from": "-\s*「", "to": "\n-「"},                        
            {"from": "following Remark(s):", "to": "following Remark(s):\n"},                        
            {"from": "。\s*", "to": "。\n"},                                                
            {"from": "\)[ ]*\(", "to": ")("},   
            {"from": "(?P<before_text>^\()\((?P<bullet>\d+)\)", "to": "\g<before_text>\n(\g<bullet>)"},                           
            {"from": "\n\s*\n", "to": "\n"},                           
            {"from": "\n[ ]*", "to": "\n"},     
            {"from": "([•])", "to": "\n\g<1>"},                                                                         
            {"from": "\n{2,}", "to": "\n"},   
        ]
        
        for pattern in patterns:
            value = re.sub(pattern['from'], pattern['to'], value).strip('\n') if value is not None else None                                

        return value            
        
    def export_price_list(self, pdf_file_name, srpe_dev_doc_id):
        func_name = sys._getframe().f_code.co_name

        fieldnames = ['pid', 'block', 'flat', 'floor', 'flat_appx', 'list_price', 'block_raw', 'tower_raw', 'flat_raw', 'floor_raw', 'list_price_raw', 'saleable_area_raw', 'price_list_no', 'dev_doc_revision_date']
        sql = f"""
select {','.join(fieldnames)} from {VIEW_SRPE_DEV_PRICE_LIST_UNIT_DESC_V}
where srpe_dev_doc_id={srpe_dev_doc_id}
order by srpe_dev_price_list_unit_id
"""
        try:
            results = self.db_service.query_to_dict(sql)        
            
            # replace next line, space to space and multiple space to single space only
            for row in results:
                for key, value in row.items():
                    if isinstance(row[key], str):
                        value = re.sub(r'\s*\(\s*', ' (', value).strip()
                        value = re.sub(r'\s*\)', ')', value).strip()
                        row[key] = re.sub('\s+', ' ', value).strip()
            
            csv_base_name = f"{os.path.splitext(os.path.basename(pdf_file_name))[0]}.csv"
            csv_folder = os.path.join(os.path.dirname(pdf_file_name), CSV_PATH)
            if not os.path.exists(csv_folder):
                os.makedirs(csv_folder)
                
            csv_file = os.path.join(csv_folder, csv_base_name)
            self.logger.info(f"{func_name}: start to write price list unit to {csv_file}")        
            self.write_csv_file(csv_file, fieldnames, results)
            self.logger.info(f"{func_name}: complete to write price list unit to {csv_file}")
            
        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, pdf_file_name: {pdf_file_name}, srpe_dev_doc_id: {srpe_dev_doc_id}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            
    def export_price_list_payment_term(self, srpe_dev_doc_id=None, file_name=None, sub_path=CSV_PATH):
        func_name = sys._getframe().f_code.co_name
        
        sql = f"select * from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V}"
        if srpe_dev_doc_id is not None:
            sql += f'where srpe_dev_doc_id={srpe_dev_doc_id} '
        sql += f'order by srpe_dev_doc_id, price_list_no '
        
        result = self.db_service.query_to_dict(sql)                      
        df = pl.from_dict(result)
        df

    def export_reg_trans_tender_template(self, srpe_dev_doc_id=None, file_name=None, sub_path=CSV_PATH):
        func_name = sys._getframe().f_code.co_name

        pattern = None
        report_fieldnames = [
            'pid', 'pasp_date', 'pasp_not_proceeded', 'asp_date', 'cancel_date', 'page_no', 
            'block', 'flat', 'floor', 'transacted_price', 'price_list_no', 
            'payment_type', 'payday_within', 'payday_by', 'last_pay_percent', 'last_pay_amount',
            'payment_term_raw', 'payment_term_raw_en', 
            'srpe_dev_doc_id', 'dev_doc_rec_status', 'dev_id', 'dev_phase_name_en', 'sales_manager'
        ]

        sql = "select * from srpe_dev_reg_tran_unit_last_pay_after_feb24_v where dev_doc_rec_status='A' and price_list_no is null "
        if srpe_dev_doc_id is not None:
            sql += f'and srpe_dev_doc_id={srpe_dev_doc_id} '
        sql += 'order by pid, srpe_dev_reg_tran_unit_id'
        try:
            results_org = self.db_service.query_to_dict(sql)  
            # common formatting
            for row in results_org:
                date_fields = ['pasp_date', 'asp_date', 'cancel_date']
                for field in date_fields:
                    row[field] = datetime.strftime(row[field], '%d/%m/%Y') if row[field] is not None else None

                str_fields = ['payment_type']
                for field in str_fields:
                    row[field] = row[field].upper()

                for fieldname in ['payment_term_raw']:
                    if row[fieldname] is not None:
                        value = row[fieldname]
                        patterns = [
                            {'regex': r'[^A-Za-z0-9()!@#$%^&*\(\)\_\-\+\.\, ]', 'replace': ''},
                            {'regex': r'\(\)', 'replace': ' '},
                            {'regex': r'\s+', 'replace': ' '}
                        ]
                        for pattern in patterns:
                            value = re.sub(pattern['regex'], pattern['replace'], value)    
                            
                        row[f'{fieldname}_en'] = value 
                                                

            results = copy.deepcopy(results_org)
            for row in results:
                for fieldname in report_fieldnames:
                    if fieldname not in row:
                        row[fieldname] = None
                        
                for field_name in ['srpe_dev_reg_tran_unit_id', 'dev_doc_revision_date']:
                    if field_name in row:
                        del row[field_name]
                        
            if srpe_dev_doc_id is not None:
                csv_base_name = f"{os.path.splitext(os.path.basename(file_name))[0]}_tender_template.csv"
                csv_folder = os.path.join(os.path.dirname(file_name), sub_path)
                if not os.path.exists(csv_folder):
                    os.makedirs(csv_folder)
                    
                csv_file = os.path.join(csv_folder, csv_base_name)
            else:
                csv_file = f"{os.path.splitext(file_name)[0]}.csv"
                
            self.logger.info(f"{func_name}: start to write tender unit to {csv_file}")        

            self.write_csv_file(csv_file, report_fieldnames, results)
            self.logger.info(f"{func_name}: complete to write rt unit to {csv_file}") 

            # prepare csv for tender excel report
            results = copy.deepcopy(results_org)
            for record in results:           
                for field in ['payment_term_raw', 'payment_term_raw_en']:
                    record[field] = self.format_excel_long_text(record[field])

            xlsx_file = f"{os.path.splitext(csv_file)[0]}.xlsx"            
            self.report_service.generate_rt_tender_feb24_report('tender', xlsx_file, results)
            self.logger.info(f"{func_name}: complete to write rt unit to {xlsx_file}")            
            
        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, file_name: {file_name}, srpe_dev_doc_id: {srpe_dev_doc_id}, pattern: {pattern}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
        
            
    def export_reg_trans_template(self, srpe_dev_doc_id, file_name, sub_path=CSV_PATH):
        func_name = sys._getframe().f_code.co_name
  
        pattern = ''
        single_item_list = ['payment_plan', 'price_list_no', 'stamp_duty_percent', 'stamp_duty_cash', 
                            'maint_year', 'payment_discount_percent', 'cp_option',
                            'fst_mr_loan', 'snd_mr_loan']
        
        sum_item_list = ['other_im_discount_percent', 'other_im_discount_club_percent']
        
        field_cash_rebate, field_cash_rebate_exclude_list = 'cash_rebate', "'early_settlement'"
        unit_sum_item_list = [f'{field_cash_rebate}_percent', f'{field_cash_rebate}_cash']
        
        report_fieldnames = [
                    'pid','pasp_date','asp_date','pasp_not_proceeded','cancel_date','block','floor','flat',
                    'carpark_no', 'carpark_count','carpark_floor',
                    'motorcycle_carpark_count', 'carpark_price', 'old_transacted_price', 'transacted_price', 
                    'revision_date', 'related_party_raw',
                    'price_list_no', 'payment_plan', 'payment_discount_percent', 'fst_mr_loan', 'snd_mr_loan', 
                    'stamp_duty_cash', 'stamp_duty_percent', 'stamp_duty_details', 'free_furniture', 'furniture_price', 'developer_agent',
                    f'{field_cash_rebate}_cash', f'{field_cash_rebate}_percent', 'rebate_details', 'early_settlement', 'early_occupation',
                    'staff_offer', 'other_im_discount_club_percent', 'other_im_discount_cash', 'other_im_discount_percent',
                    'other_im_discount_details', 'cp_option', 'maint_year', 'buy_together', 'buy_together_price', 'bulk_purchase_rebate_percent',
                    'page_no',
                    'payment_term_raw', 'revision_date_n_detail_raw', 'payment_term_raw_en', 'revision_date_n_detail_raw_en', 'dev_phase_name_en', 'sales_manager', 'dev_id'
                ]        
        #  'srpe_dev_doc_id',  'srpe_dev_reg_tran_unit_id'
        info_id_list_single = "','".join(single_item_list)
        info_id_list_single = f"'{info_id_list_single}'"

        info_id_list_sum = "','".join(sum_item_list)
        info_id_list_sum = f"'{info_id_list_sum}'"

        info_id_list_unit_sum = "','".join(unit_sum_item_list)
        info_id_list_unit_sum = f"'{info_id_list_unit_sum}'"

        info_id_list_single_select = ",".join([f"\"'{item}'\" as {item}" for item in single_item_list])
        info_id_list_single_select_2 = ",".join([f"si.{item}" for item in single_item_list])

        info_id_list_sum_select = ",".join([f"\"'{item}'\" as {item}" for item in sum_item_list])
        info_id_list_sum_select_2 = ",".join([f"sum.{item}" for item in sum_item_list])
        if len(info_id_list_sum_select_2.strip()) > 0:
            info_id_list_sum_select_2 = f", {info_id_list_sum_select_2}"
            
        info_id_list_unit_sum_select = ",".join([f"\"'{item}'\" as {item}" for item in unit_sum_item_list])
        info_id_list_unit_sum_select_2 = ",".join([f"unit_sum.{item}" for item in unit_sum_item_list])
        if len(info_id_list_unit_sum_select_2.strip()) > 0:
            info_id_list_unit_sum_select_2 = f", {info_id_list_unit_sum_select_2}"


        sql = f"""
select base.*, 
    es_rebate.early_settlement,
    imd.other_im_discount_details, rebate.rebate_details, stamp.stamp_duty_details,
    {info_id_list_single_select_2} {info_id_list_sum_select_2} {info_id_list_unit_sum_select_2}
from            
(
    select *
    from srpe_dev_reg_tran_base_export_v
    where srpe_dev_doc_id={srpe_dev_doc_id}
) base left outer join        
(
    select srpe_dev_doc_id, srpe_dev_reg_tran_unit_id, {info_id_list_single_select}
    from  
        ( select
            srpe_dev_doc_id, srpe_dev_reg_tran_unit_id, final_info_id, final_agg_info 
        from {VIEW_SRPE_DEV_REG_TRAN_UNIT_WITH_REMARK_INFO_V}
        where final_info_id in ({info_id_list_single})
        and srpe_dev_doc_id={srpe_dev_doc_id}
        ) d  
    pivot
        (
            max(final_agg_info)
            for final_info_id in ({info_id_list_single}) 
        ) piv
) si on base.srpe_dev_reg_tran_unit_id=si.srpe_dev_reg_tran_unit_id
left outer join (
    select srpe_dev_doc_id, srpe_dev_reg_tran_unit_id, {info_id_list_sum_select}    
    from  
        ( select
            srpe_dev_doc_id, srpe_dev_reg_tran_unit_id, final_info_id, final_info_value
        from {VIEW_SRPE_DEV_REG_TRAN_UNIT_WITH_REMARK_INFO_V}
        where final_info_id in ({info_id_list_sum})
        and srpe_dev_doc_id={srpe_dev_doc_id}
        ) d  
    pivot
        (
            sum(final_info_value)
            for final_info_id in ({info_id_list_sum}) 
        ) piv    
) sum on base.srpe_dev_reg_tran_unit_id=sum.srpe_dev_reg_tran_unit_id
left outer join (
    select srpe_dev_reg_tran_unit_id,
        listagg( format_discount_detail(info_id_ex, info_text, info_value, lower(value_based), remark_info_id_ex, remark_info_text, title, para_text_short, remark_info_value, lower(remark_value_based)), ', ') 
        within group (order by nvl(info_value, 99), nvl(remark_info_value, 99) )
        as other_im_discount_details
    from srpe_dev_reg_tran_unit_with_remark_info_v
    where srpe_dev_doc_id={srpe_dev_doc_id}    
    and ((info_id = 'other_im_discount' and nvl(info_sup_text,'<null>') <> 'club') or (remark_info_id = 'other_im_discount' and nvl(remark_info_sup_text,'<null>') <> 'club'))
    group by srpe_dev_reg_tran_unit_id  
) imd on base.srpe_dev_reg_tran_unit_id=imd.srpe_dev_reg_tran_unit_id
left outer join (
    select srpe_dev_doc_id, srpe_dev_reg_tran_unit_id, {info_id_list_unit_sum_select}    
    from  
        ( select
            srpe_dev_doc_id, srpe_dev_reg_tran_unit_id, final_info_id, final_info_value
        from {VIEW_SRPE_DEV_REG_TRAN_UNIT_WITH_REMARK_INFO_V}
        where ((info_id in ('{field_cash_rebate}') and nvl(info_sup_text, '<null>') not in ({field_cash_rebate_exclude_list})) or (remark_info_id in ('{field_cash_rebate}') and nvl(remark_info_sup_text, '<null>') not in ({field_cash_rebate_exclude_list})))
        and srpe_dev_doc_id={srpe_dev_doc_id}
        ) d  
    pivot
        (
            sum(final_info_value)
            for final_info_id in ({info_id_list_unit_sum}) 
        ) piv    
) unit_sum on base.srpe_dev_reg_tran_unit_id=unit_sum.srpe_dev_reg_tran_unit_id
left outer join (
    select srpe_dev_reg_tran_unit_id,
        listagg( format_discount_detail(info_id_ex, info_text, info_value, lower(value_based), remark_info_id_ex, remark_info_text, title, para_text_short, remark_info_value, lower(remark_value_based) ), ', ')
        as rebate_details
    from {VIEW_SRPE_DEV_REG_TRAN_UNIT_WITH_REMARK_INFO_V}
    where (info_id in ('cash_rebate') or remark_info_id in ('cash_rebate'))
    and srpe_dev_doc_id={srpe_dev_doc_id}
    group by srpe_dev_reg_tran_unit_id  
) rebate on base.srpe_dev_reg_tran_unit_id=rebate.srpe_dev_reg_tran_unit_id
left outer join (
    select srpe_dev_reg_tran_unit_id,
        case when count(*) > 0 then 'Y' else '' end 
        as early_settlement
    from {VIEW_SRPE_DEV_REG_TRAN_UNIT_WITH_REMARK_INFO_V}
    where (info_id ='cash_rebate' and info_sup_text='early_settlement') or (remark_info_id ='cash_rebate' and remark_info_sup_text='early_settlement')
    and srpe_dev_doc_id={srpe_dev_doc_id}
    group by srpe_dev_reg_tran_unit_id  
) es_rebate on base.srpe_dev_reg_tran_unit_id=es_rebate.srpe_dev_reg_tran_unit_id
left outer join (
    select srpe_dev_reg_tran_unit_id,
        listagg( format_discount_detail(info_id_ex, info_text, info_value, lower(value_based), remark_info_id_ex, remark_info_text, title, para_text_short, remark_info_value, lower(remark_value_based) ), ', ')
        within group (order by nvl(info_value, 99), nvl(remark_info_value, 99) )
        as stamp_duty_details
    from {VIEW_SRPE_DEV_REG_TRAN_UNIT_WITH_REMARK_INFO_V}
    where (info_id in ('stamp_duty') or remark_info_id in ('stamp_duty'))
    and srpe_dev_doc_id={srpe_dev_doc_id}
    group by srpe_dev_reg_tran_unit_id  
) stamp on base.srpe_dev_reg_tran_unit_id=stamp.srpe_dev_reg_tran_unit_id
order by base.srpe_dev_reg_tran_unit_id 
        """
        try:
            results_org = self.db_service.query_to_dict(sql)        
            
            
            # replace next line, space to space and multiple space to single space only
            for row in results_org:
                date_fields = ['pasp_date', 'asp_date', 'cancel_date', 'revision_date']
                for field in date_fields:
                    row[field] = datetime.strftime(row[field], '%d/%m/%Y') if row[field] is not None else None

                for fieldname in report_fieldnames:
                    if fieldname not in row:
                        row[fieldname] = None

                for fieldname in ['payment_term_raw', 'revision_date_n_detail_raw']:
                    if row[fieldname] is not None:
                        value = row[fieldname]
                        patterns = [
                            {'regex': r'[^A-Za-z0-9()!@#$%^&*\(\)\_\-\+\.\, ]', 'replace': ''},
                            {'regex': r'\(\)', 'replace': ' '},
                            {'regex': r'\s+', 'replace': ' '}
                        ]
                        for pattern in patterns:
                            value = re.sub(pattern['regex'], pattern['replace'], value)    
                            
                        row[f'{fieldname}_en'] = value                         
                        
                if row['old_transacted_price'] is not None and row['transacted_price'] is not None and\
                    row['old_transacted_price'] == row['transacted_price']:
                    row['old_transacted_price'] = None

            for record in results_org:
                for field in ['other_im_discount_details']:
                    if not check_empty_str(record[field]):
                        items = record[field].split(',')
                        unknown_items = []
                        known_items = []
                        for item in items:
                            if '<Unknown>' in item:
                                unknown_items.append(item.strip())                                                
                            else:
                                known_items.append(item.strip())
                                
                        known_items = sorted(known_items)                                                
                        known_items_str = ",".join(known_items)                            
                        for item in unknown_items:                            
                            temp_str = item.split(':')[0].strip()
                            match = re.search(temp_str, known_items_str, flags=re.IGNORECASE)
                            if match is None:
                                known_items.append(item)
                                
                        record[field] =  ",".join(known_items)       
                        

            results = copy.deepcopy(results_org)

            for row in results:                        
                for field_name in ['srpe_dev_doc_id', 'srpe_dev_reg_tran_unit_id']:
                    if field_name in row:
                        del row[field_name]
            
            csv_base_name = f"{os.path.splitext(os.path.basename(file_name))[0]}_rt_template.csv"
            csv_folder = os.path.join(os.path.dirname(file_name), sub_path)
            if not os.path.exists(csv_folder):
                os.makedirs(csv_folder)
                
            csv_file = os.path.join(csv_folder, csv_base_name)
            self.logger.info(f"{func_name}: start to write rt unit to {csv_file}")        

            self.write_csv_file(csv_file, report_fieldnames, results)
            self.logger.info(f"{func_name}: complete to write rt unit to {csv_file}")            
            
            results = copy.deepcopy(results_org)
            for record in results:
                for field in ['other_im_discount_details', 'rebate_details', 'stamp_duty_details']:
                    record[field] = re.sub(',\s*', '\n', record[field]) if record[field] is not None else None
                
                for field in ['payment_term_raw', 'revision_date_n_detail_raw', 'payment_term_raw_en', 'revision_date_n_detail_raw_en']:
                    record[field] = self.format_excel_long_text(record[field])
                    
            xlsx_file = f"{os.path.splitext(csv_file)[0]}.xlsx"            
            self.report_service.generate_rt_report('rot', xlsx_file, results)
            self.logger.info(f"{func_name}: complete to write rt unit to {xlsx_file}")            
            
        except Exception as err:
            self.logger.error(f"{func_name}: Error: {err}, file_name: {file_name}, srpe_dev_doc_id: {srpe_dev_doc_id}, pattern: {pattern}")
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
        