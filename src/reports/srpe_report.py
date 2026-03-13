import os
import sys
import re
import logging
import traceback

from .base_matching_report import BaseMatchingReport
from utils import get_system_stats
from openpyxl import Workbook
from openpyxl.utils import get_column_letter, column_index_from_string
from openpyxl.styles import NamedStyle, Font, Border, Side, Alignment, PatternFill, numbers

class SrpeReport(BaseMatchingReport):
    def generate_rt_tender_feb24_report(self, title:str, report_file_name:str, records: list[dict]):
        # create workbook
        self.wb = Workbook()
    
        ws = self.wb.worksheets[0]
        # max 31 char for excel title
        ws.title = title[:31]
        
        field_to_xs_col = {
            "payment_term_raw": {"type": "col",
                "items": [{"col": 1, "field": "payment_term_raw", "display": "payment_term_raw", "width": 40,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},                           
            "pid": {"type": "col",
                "items": [{"col": 2, "field": "pid", "display": "PID", "width": 10}]},
            "pasp_date": {"type": "col",
                "items": [{"col": 3, "field": "pasp_date", "display": "臨時買賣合約的日期\n(日/月/年)\nDate of PASP\n(DD/MM/YYYY)", "width": 12}]},
            "asp_date": {"type": "col",
                "items": [{"col": 4, "field": "asp_date", "display": "買賣合約的日期\n(日/月/年) Date of ASP\n(DD/MM/YYYY)", "width": 12}]},
            "pasp_not_proceeded": {"type": "col",
                "items": [{"col": 5, "field": "pasp_not_proceeded", "display": "簽訂臨時買賣合約後交易再未有進展\nThe PASP has not proceeded further\n(Y or empty)", "width": 12}]},
            "cancel_date": {"type": "col",
                "items": [{"col": 6, "field": "cancel_date", "display": "終止買賣合約的日期 (日/月/年)\nDate of termination of ASP\n(DD/MM/YYYY)", "width": 12}]},
            "block": {"type": "col",
                "items": [{"col": 7, "field": "block", "display": "大廈名稱\nBlock Name", "width": 6}]},
            "floor": {"type": "col",
                "items": [{"col": 8, "field": "floor", "display": "樓層\nFloor ", "width": 6}]},
            "flat": {"type": "col",
                "items": [{"col": 9, "field": "flat", "display": "單位\nUnit", "width": 6}]},
            "transacted_price": {"type": "col",
                "items": [{"col": 10, "field": "transacted_price", "display": "成交金額\nTransaction Price / revised price", "width": 12}]},        
            "payment_type": {"type": "col",
                "items": [{"col": 11, "field": "payment_type", "display": "Payment\nType", "width": 10}]},
            "payday_within": {"type": "col",
                "items": [{"col": 12, "field": "payday_within", "display": "Pay Day\nWithin", "width": 8}]},
            "payday_by": {"type": "col",
                "items": [{"col": 13, "field": "payday_by", "display": "Pay Date\nBy", "width": 12}]},
            "last_pay_percent": {"type": "col",
                "items": [{"col": 14, "field": "last_pay_percent", "display": "Last\nPayment\nPercent", "width": 10}]},
            "last_pay_amount": {"type": "col",
                "items": [{"col": 15, "field": "last_pay_amount", "display": "Last\nPayment\nAmount", "width": 12}]},
            "page_no": {"type": "col",
                "items": [{"col": 16, "field": "page_no", "display": "Page No", "width": 8}]},
            "payment_term_raw_en": {"type": "col",
                "items": [{"col": 17, "field": "payment_term_raw_en", "display": "payment_term_raw", "width": 40,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},                                       
            "dev_phase_name_en": {"type": "col",
                "items": [{"col": 18, "field": "dev_phase_name_en", "display": "dev_phase_name_en", "width": 12}]},
            "sales_manager": {"type": "col",
                "items": [{"col": 19, "field": "sales_manager", "display": "sales_manager", "width": 12}]},
            "dev_id": {"type": "col",
                "items": [{"col": 20, "field": "dev_id", "display": "dev_id", "width": 12}]},
            "srpe_dev_doc_id": {"type": "col",
                "items": [{"col": 21, "field": "srpe_dev_doc_id", "display": "srpe_dev_doc_id", "width": 12}]},
            "srpe_dev_reg_tran_unit_id": {"type": "col",
                "items": [{"col": 22, "field": "srpe_dev_reg_tran_unit_id", "display": "srpe_dev_reg_tran_unit_id", "width": 12}]},
            "dev_doc_revision_date": {"type": "col",
                "items": [{"col": 23, "field": "dev_doc_revision_date", "display": "dev_doc_revision_date", "width": 18}]},            
        }
        
        # style
        bd = Side(style='thin', color="000000")
        header_1 = NamedStyle(name="header_1")
        header_1.font = Font(name='Calibri', bold=True, size=11)
        header_1.alignment = Alignment(horizontal="center", vertical="top", wrap_text=True)
        header_1.border = Border(left=bd, right=bd, top=bd, bottom =bd)
        header_1.fill = PatternFill("solid", fgColor="D9D9D9")

        detail_1 = NamedStyle(name="detail_1")
        detail_1.font = Font(name='Calibri', bold=False, size=11)
        detail_1.alignment = Alignment(horizontal="left", vertical="top")
        detail_1.border = Border(left=bd, right=bd, top=bd, bottom =bd)
        
        start_row, start_col, detail_start_row=1, 1, 1       
        try:
            max_height_fields = ['payment_term_raw']
            last_col = self.fill_report_dict_data( ws, records, field_to_xs_col, header_1, detail_1, 
                            start_row, start_col, detail_start_row, multi_col_factor=False, max_height=200, max_height_fields=max_height_fields, max_height_field_size=450)
            self.logger.info('Fill Report Data')
            self.logger.info('Set Freeze Panel')
            # ws.row_dimensions[start_row].height = 0            
            ws.freeze_panes = 'B{}'.format(start_row+detail_start_row)

        except Exception as err:
            self.logger.error(f'Error: {err}')
            self.logger.error(f'Trace: {traceback.format_exc()}')            

        finally:        
            cpu_percent, mem_percent = get_system_stats()                        
            self.logger.info(f'Saving {report_file_name} rt tender report after feb24. CPU:{cpu_percent}%, Mem:{mem_percent}%')                                          
            self.wb.save(report_file_name)   
            self.wb.close()
            
        cpu_percent, mem_percent = get_system_stats()                        
        self.logger.info(f'{report_file_name} is generated. CPU:{cpu_percent}%, Mem:{mem_percent}%')                      
                    
    def generate_rt_report(self, title:str, report_file_name:str, records: list[dict]):
        # create workbook
        self.wb = Workbook()
        
        ws = self.wb.worksheets[0]
        # max 31 char for excel title
        ws.title = title[:31]
        
        remark3_file_name = re.sub(r'(.*)(.*csv)(.*)_rt_template.xlsx', '\g<1>remark\g<3>_remark_formatted.txt', report_file_name)
        
        field_to_xs_col = {
            "payment_term_raw": {"type": "col",
                "items": [{"col": 1, "field": "payment_term_raw", "display": "Payment Term Raw\n*** Click here to access Remark 3 ***", "width": 40,
                           "hyperlink": remark3_file_name,
                           "alignment": {"horizontal":"center", "vertical":"top", "wrap_text": True}
                           }
                    ]},                           
            "revision_date_n_detail_raw": {"type": "col",
                "items": [{"col": 2, "field": "revision_date_n_detail_raw", "display": "revision_date_n_detail_raw", "width": 40,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},                                       
            "pid": {"type": "col",
                "items": [{"col": 3, "field": "pid", "display": "PID", "width": 10}]},
            "pasp_date": {"type": "col",
                "items": [{"col": 4, "field": "pasp_date", "display": "臨時買賣合約的日期\n(日/月/年)\nDate of PASP\n(DD/MM/YYYY)", "width": 12}]},
            "asp_date": {"type": "col",
                "items": [{"col": 5, "field": "asp_date", "display": "買賣合約的日期\n(日/月/年) Date of ASP\n(DD/MM/YYYY)", "width": 12}]},
            "pasp_not_proceeded": {"type": "col",
                "items": [{"col": 6, "field": "pasp_not_proceeded", "display": "簽訂臨時買賣合約後交易再未有進展\nThe PASP has not proceeded further\n(Y or empty)", "width": 12}]},
            "cancel_date": {"type": "col",
                "items": [{"col": 7, "field": "cancel_date", "display": "終止買賣合約的日期 (日/月/年)\nDate of termination of ASP\n(DD/MM/YYYY)", "width": 12}]},
            "block": {"type": "col",
                "items": [{"col": 8, "field": "block", "display": "大廈名稱\nBlock Name", "width": 6}]},
            "floor": {"type": "col",
                "items": [{"col": 9, "field": "floor", "display": "樓層\nFloor ", "width": 6}]},
            "flat": {"type": "col",
                "items": [{"col": 10, "field": "flat", "display": "單位\nUnit", "width": 6}]},
            "carpark_no": {"type": "col",
                "items": [{"col": 11, "field": "carpark_no", "display": "Carpark No", "width": 10}]},
            "carpark_count": {"type": "col",
                "items": [{"col": 12, "field": "carpark_count", "display": "Carpark Cnt", "width": 10}]},
            "carpark_floor": {"type": "col",
                "items": [{"col": 13, "field": "carpark_floor", "display": "Carpark Floor", "width": 10}]},
            "motorcycle_carpark_count": {"type": "col",
                "items": [{"col": 14, "field": "motorcycle_carpark_count", "display": "Motorcycle Carpark Cnt", "width": 10}]},
            "carpark_price": {"type": "col",
                "items": [{"col": 15, "field": "carpark_price", "display": "Carpark Price", "width": 10}]},
            "old_transacted_price": {"type": "col",
            "items": [{"col": 16, "field": "old_transacted_price", "display": "OLD_TRANSACTED_PRICE", "width": 12}]},
            "transacted_price": {"type": "col",
                "items": [{"col": 17, "field": "transacted_price", "display": "成交金額\nTransaction Price / revised price", "width": 12}]},
            "revision_date": {"type": "col",
                "items": [{"col": 18, "field": "revision_date", "display": "售價修改的日期\nDate of any revision of price (DD/MM/YYYY)", "width": 12}]},
            "related_party_raw": {"type": "col",
                "items": [{"col": 19, "field": "related_party_raw", "display": "買方是賣方的有關連人士\nThe purchaser is a related party to the vendor", "width": 10}]},
            "price_list_no": {"type": "col",
                "items": [{"col": 20, "field": "price_list_no", "display": "Price List No.", "width": 8}]},
            "payment_plan": {"type": "col",
                "items": [{"col": 21, "field": "payment_plan", "display": "Payment Term", "width": 9}]},
            "payment_discount_percent": {"type": "col",
                "items": [{"col": 22, "field": "payment_discount_percent", "display": "Payment Discount", "width": 9}]},
            "fst_mr_loan": {"type": "col",
                "items": [{"col": 23, "field": "fst_mr_loan", "display": "1st mortgage\n(Y or empty)", "width": 8}]},
            "snd_mr_loan": {"type": "col",
                "items": [{"col": 24, "field": "snd_mr_loan", "display": "2nd mortgage\n(Y or empty)", "width": 8}]},
            "stamp_duty_cash": {"type": "col",
                "items": [{"col": 25, "field": "stamp_duty_cash", "display": "Stamp Duty Offer", "width": 12}]},
            "stamp_duty_percent": {"type": "col",
                "items": [{"col": 26, "field": "stamp_duty_percent", "display": "Stamp Duty Offer Percent", "width": 8}]},
            "stamp_duty_details": {"type": "col",
                "items": [{"col": 27, "field": "stamp_duty_details", "display": "Stamp Duty Offer Details", "width":  40,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},
            "free_furniture": {"type": "col",
                "items": [{"col": 28, "field": "free_furniture", "display": "Free Furniture\n(Y or empty)", "width": 12}]},
            "furniture_price": {"type": "col",
                "items": [{"col": 29, "field": "furniture_price", "display": "Furniture Price", "width": 8}]},
            "developer_agent": {"type": "col",
                "items": [{"col": 30, "field": "developer_agent", "display": "DEVELOPER_AGENT", "width": 8}]},
            "cash_rebate_cash": {"type": "col",
                "items": [{"col": 31, "field": "cash_rebate_cash", "display": "現金回贈\nCash Rebate Amount", "width": 12}]},
            "cash_rebate_percent": {"type": "col",
                "items": [{"col": 32, "field": "cash_rebate_percent", "display": "現金回贈\nCash Rebate Percent", "width": 8}]},
            "rebate_details": {"type": "col",
                "items": [{"col": 33, "field": "rebate_details", "display": "Rebate Details", "width": 12, "width": 40,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},
            "early_settlement": {"type": "col",
                "items": [{"col": 34, "field": "early_settlement", "display": "Early Settlement\n(Y or empty)", "width": 8}]},
            "early_occupation": {"type": "col",
                "items": [{"col": 35, "field": "early_occupation", "display": "Early Occupation\n(Y or empty)", "width": 8}]},
            "staff_offer": {"type": "col",
                "items": [{"col": 36, "field": "staff_offer", "display": "STAFF_OFFER", "width": 12}]},
            "other_im_discount_club_percent": {"type": "col",
                "items": [{"col": 37, "field": "other_im_discount_club_percent", "display": "Club Offer Percent", "width": 8}]},
            "other_im_discount_cash": {"type": "col",
                "items": [{"col": 38, "field": "other_im_discount_cash", "display": "Special Offer", "width": 12}]},
            "other_im_discount_percent": {"type": "col",
                "items": [{"col": 39, "field": "other_im_discount_percent", "display": "Special Discount Percent", "width": 8}]},
            "other_im_discount_details": {"type": "col",
                "items": [{"col": 40, "field": "other_im_discount_details", "display": "Other Offer Details", "width": 40,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},
            "cp_option": {"type": "col",
                "items": [{"col": 41, "field": "cp_option", "display": "Carpark Option", "width": 8}]},
            "maint_year": {"type": "col",
                "items": [{"col": 42, "field": "maint_year", "display": "Free Maintenance\n(Yrs)", "width": 8}]},
            "buy_together": {"type": "col",
                "items": [{"col": 43, "field": "buy_together", "display": "Buy Together", "width": 12}]},
            "buy_together_price": {"type": "col",
                "items": [{"col": 44, "field": "buy_together_price", "display": "Buy Together Price", "width": 12}]},
            "bulk_purchase_rebate_percent": {"type": "col",
                "items": [{"col": 45, "field": "bulk_purchase_rebate_percent", "display": "Bulk Purchase Rebate Percent", "width": 12}]},
            "page_no": {"type": "col",
                "items": [{"col": 46, "field": "page_no", "display": "page_no", "width": 12}]},
            "payment_term_raw_en": {"type": "col",
                "items": [{"col": 47, "field": "payment_term_raw_en", "display": "payment_term_raw_en", "width": 40,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},                           
            "revision_date_n_detail_raw_en": {"type": "col",
                "items": [{"col": 48, "field": "revision_date_n_detail_raw_en", "display": "revision_date_n_detail_raw_en", "width": 30,
                           "alignment": {"horizontal":"left", "vertical":"top", "wrap_text": True}
                           }
                    ]},                           
            "dev_phase_name_en": {"type": "col",
                "items": [{"col": 49, "field": "dev_phase_name_en", "display": "dev_phase_name_en", "width": 12}]},
            "sales_manager": {"type": "col",
                "items": [{"col": 50, "field": "sales_manager", "display": "sales_manager", "width": 12}]},
            "dev_id": {"type": "col",
                "items": [{"col": 51, "field": "dev_id", "display": "dev_id", "width": 12}]},
            "srpe_dev_doc_id": {"type": "col",
                "items": [{"col": 52, "field": "srpe_dev_doc_id", "display": "srpe_dev_doc_id", "width": 12}]},
            "srpe_dev_reg_tran_unit_id": {"type": "col",
                "items": [{"col": 53, "field": "srpe_dev_reg_tran_unit_id", "display": "srpe_dev_reg_tran_unit_id", "width": 12}]},
        }
        
        # style
        bd = Side(style='thin', color="000000")
        header_1 = NamedStyle(name="header_1")
        header_1.font = Font(name='Calibri', bold=True, size=11)
        header_1.alignment = Alignment(horizontal="center", vertical="top", wrap_text=True)
        header_1.border = Border(left=bd, right=bd, top=bd, bottom =bd)
        header_1.fill = PatternFill("solid", fgColor="D9D9D9")

        detail_1 = NamedStyle(name="detail_1")
        detail_1.font = Font(name='Calibri', bold=False, size=11)
        detail_1.alignment = Alignment(horizontal="left", vertical="top")
        detail_1.border = Border(left=bd, right=bd, top=bd, bottom =bd)
        
        start_row, start_col, detail_start_row=1, 1, 1       
        try:
            max_height_fields = ['payment_term_raw', 'revision_date_n_detail_raw', 'payment_term_raw_en', 'revision_date_n_detail_raw_en']
            last_col = self.fill_report_dict_data( ws, records, field_to_xs_col, header_1, detail_1, 
                            start_row, start_col, detail_start_row, multi_col_factor=False, max_height=200, max_height_fields=max_height_fields, max_height_field_size=450)
            self.logger.info('Fill Report Data')
            self.logger.info('Set Freeze Panel')
            # ws.row_dimensions[start_row].height = 0            
            ws.freeze_panes = 'C{}'.format(start_row+detail_start_row)
            
        except Exception as err:
            self.logger.error(f'Error: {err}')
            self.logger.error(f'Trace: {traceback.format_exc()}')            

        finally:        
            cpu_percent, mem_percent = get_system_stats()                        
            self.logger.info(f'Saving {report_file_name} rt report. CPU:{cpu_percent}%, Mem:{mem_percent}%')                                          
            self.wb.save(report_file_name)   
            self.wb.close()
            
        cpu_percent, mem_percent = get_system_stats()                        
        self.logger.info(f'{report_file_name} is generated. CPU:{cpu_percent}%, Mem:{mem_percent}%')              