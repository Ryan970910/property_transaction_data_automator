from utils.others import *
import json

def set_common_fields_mortgage_rebate(info_id, value_pair, sub_regs):
    return {
        'info_id': info_id,
        'info_text': value_pair['bullet_id'],
        'operation_pair_id': None,
        'info_value': None,
        'info_value_text': None,
        'info_sup_text': None,
        'regex_code': sub_regs['regex_code'],
        'srpe_dev_doc_remark_id': value_pair['srpe_dev_doc_remark_id'],
        'payment_term': value_pair['payment_term'],
        'parent_srpe_dev_doc_remark_id': value_pair['parent_srpe_dev_doc_remark_id'],
        'price_based': sub_regs['price_based'],
        'price_deduct_factor': sub_regs['price_deduct_factor']
    }
    
def set_common_fields_early_settlement(info_id, value_pair, sub_regs):
    return {
        'info_id': info_id,
        'info_text': value_pair['bullet_id'],
        'operation_pair_id': None,
        'info_value': None,
        'info_value_text': None,
        'regex_code': sub_regs['regex_code'],
        'info_sup_text': None,
        'srpe_dev_doc_remark_id': value_pair['srpe_dev_doc_remark_id'],
        'payment_term': value_pair['payment_term'],
        'parent_srpe_dev_doc_remark_id': value_pair['parent_srpe_dev_doc_remark_id'],
        'price_based': sub_regs['price_based']
    }

def set_common_fields_cash_rebate(info_id, value_pair, sub_regs, match):
    return {
        'info_id': info_id,
        'info_text': value_pair['bullet_id'],
        'info_value': float(match[0].replace(',','')),
        'info_value_text': None,
        'info_sup_text': None,
        'operation_pair_id': None,
        'regex_code': sub_regs['regex_code'],
        'value_based': sub_regs['value_based'],
        'price_based': sub_regs['price_based'],
        'srpe_dev_doc_remark_id': value_pair['srpe_dev_doc_remark_id'],
        'payment_term': value_pair['payment_term'],
        'parent_srpe_dev_doc_remark_id': value_pair['parent_srpe_dev_doc_remark_id']
    }

def set_common_fields_other_im_discount(info_id, value_pair, sub_regs, match):
    return {
        'info_id': info_id,
        'info_text': value_pair['bullet_id'],
        'info_value': float(match[-1].replace(',','')),
        'info_value_text': None,
        'operation_pair_id': None,
        'info_sup_text': None,
        'regex_code': sub_regs['regex_code'],
        'value_based': sub_regs['value_based'],
        'srpe_dev_doc_remark_id': value_pair['srpe_dev_doc_remark_id'],
        'payment_term': value_pair['payment_term'],
        'parent_srpe_dev_doc_remark_id': value_pair['parent_srpe_dev_doc_remark_id']
    }

def set_common_fields_tender_payment_info(info_id, value_pair, sub_regs):
   return {
        'info_id': info_id,
        'info_text': value_pair['bullet_id'],
        'info_value': None,
        'info_value_text': None,
        'operation_pair_id': None,
        'info_sup_text': None,
        'regex_code': sub_regs['regex_code'],
        'srpe_dev_doc_remark_id': value_pair['srpe_dev_doc_remark_id'],
        'payment_term': value_pair['payment_term'],
        'parent_srpe_dev_doc_remark_id': value_pair['parent_srpe_dev_doc_remark_id']
    } 

def set_common_fields_specific_condition_unit(value_pair, sub_regs):
    return {
        'info_id': sub_regs['info_id'],
        'info_text': value_pair['bullet_id'],
        'info_value': None,
        'operation_pair_id': None,
        'info_value_text': None,
        'info_sup_text': None,
        'regex_code': sub_regs['regex_code'],
        'srpe_dev_doc_remark_id': value_pair['srpe_dev_doc_remark_id'],
        'payment_term': value_pair['payment_term'],
        'parent_srpe_dev_doc_remark_id': value_pair['parent_srpe_dev_doc_remark_id']
    }