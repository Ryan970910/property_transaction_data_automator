import traceback
import logging
import re
import os
from sqlalchemy import Table, Column, Integer, Numeric, String, Identity, DateTime, CLOB, ForeignKey, inspect
from sqlalchemy.orm import relationship, backref, validates
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
from datetime import datetime
from utils import correct_cid_char_pattern
from .constant_sales_managers import *

#for configuration and class code

#create declarative_base instance
Base = declarative_base()

FLAG_YES = 'Y'
FLAG_NO = 'N'

FLAG_CONVERT = 'Y'
FLAG_NOT_CONVERT = 'N'

REC_STATUS_ACTIVE = 'A'
REC_STATUS_IN_PROGRESS = 'I'
REC_STATUS_COMPLETE = 'C'
REC_STATUS_ERROR = 'E'
REC_STATUS_DELETED = 'D'
REC_STATUS_MISSING = 'F'
REC_STATUS_SUSPENDED = 'S'

REC_NATURE_LAST_RECORD = 'L'

DATA_TYPE_STR = 'str'
DATA_TYPE_LIST = 'list'

REGEX_UNIT_BLOCK_FLOOR_FLAT = 'UNIT_BLOCK_FLOOR_FLAT'
REGEX_UNIT_BLOCK_FLAT = 'UNIT_BLOCK_FLAT'
REGEX_UNIT_FLOOR_FLAT = 'UNIT_FLOOR_FLAT'
REGEX_UNIT_ONLY = 'UNIT_ONLY'
REGEX_FLAT_TYPE = 'FLAT_TYPE'
REGEX_CDATE_EARLYSETTLE_PPLAN = 'CDATE_EARLYSETTLE_PPLAN'

REGEX_UNIT_BLOCK_FLOOR_FLAT_01 = REGEX_UNIT_BLOCK_FLOOR_FLAT + '_01'
REGEX_UNIT_FLOOR_FLAT_01 = REGEX_UNIT_FLOOR_FLAT + '_01'
REGEX_UNIT_BLOCK_FLAT_01 =  REGEX_UNIT_BLOCK_FLAT + '_01'
REGEX_CDATE_EARLYSETTLE_PPLAN_01 = REGEX_CDATE_EARLYSETTLE_PPLAN + '_01'
REGEX_CDATE_EARLYSETTLE_PPLAN_02 = REGEX_CDATE_EARLYSETTLE_PPLAN + '_02'
REGEX_UNIT_ONLY_01 = REGEX_UNIT_ONLY + '_01'

REGEX_VALUE_BASED_CASH = 'CASH'
REGEX_VALUE_BASED_PERCENT = 'PERCENT'

REGEX_VALUE_NOT_APPLICABLE = 'NA'


REGEX_UNIT_BLOCK_FLOOR_FLAT_01_CASH = REGEX_UNIT_BLOCK_FLOOR_FLAT + '_01_' + REGEX_VALUE_BASED_CASH
REGEX_UNIT_FLOOR_FLAT_01_CASH = REGEX_UNIT_FLOOR_FLAT + '_01_' + REGEX_VALUE_BASED_CASH
REGEX_UNIT_BLOCK_FLAT_01_CASH = REGEX_UNIT_BLOCK_FLAT + '_01_' + REGEX_VALUE_BASED_CASH
REGEX_CDATE_EARLYSETTLE_PPLAN_01_CASH = REGEX_CDATE_EARLYSETTLE_PPLAN + '_01_' + REGEX_VALUE_BASED_CASH
REGEX_UNIT_ONLY_01_CASH = REGEX_UNIT_ONLY + '_01_' + REGEX_VALUE_BASED_CASH

REGEX_UNIT_BLOCK_FLOOR_FLAT_01_CASH_NA = REGEX_UNIT_BLOCK_FLOOR_FLAT_01_CASH + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_UNIT_FLOOR_FLAT_01_CASH_NA = REGEX_UNIT_FLOOR_FLAT_01_CASH + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_UNIT_BLOCK_FLAT_01_CASH_NA = REGEX_UNIT_BLOCK_FLAT_01_CASH + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_CDATE_EARLYSETTLE_PPLAN_01_CASH_NA = REGEX_CDATE_EARLYSETTLE_PPLAN_01_CASH + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_UNIT_ONLY_01_CASH_NA = REGEX_UNIT_ONLY_01_CASH + '_' + REGEX_VALUE_NOT_APPLICABLE

REGEX_UNIT_BLOCK_FLOOR_FLAT_01_PERCENT = REGEX_UNIT_BLOCK_FLOOR_FLAT + '_01_' + REGEX_VALUE_BASED_PERCENT
REGEX_UNIT_FLOOR_FLAT_01_PERCENT = REGEX_UNIT_FLOOR_FLAT + '_01_' + REGEX_VALUE_BASED_PERCENT
REGEX_UNIT_BLOCK_FLAT_01_PERCENT =  REGEX_UNIT_BLOCK_FLAT + '_01_' + REGEX_VALUE_BASED_PERCENT
REGEX_CDATE_EARLYSETTLE_PPLAN_01_PERCENT = REGEX_CDATE_EARLYSETTLE_PPLAN + '_01_' + REGEX_VALUE_BASED_PERCENT
REGEX_UNIT_ONLY_01_PERCENT = REGEX_UNIT_ONLY + '_01_' + REGEX_VALUE_BASED_PERCENT

REGEX_UNIT_BLOCK_FLOOR_FLAT_01_PERCENT_NA = REGEX_UNIT_BLOCK_FLOOR_FLAT_01_PERCENT + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_UNIT_FLOOR_FLAT_01_PERCENT_NA = REGEX_UNIT_FLOOR_FLAT_01_PERCENT + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_UNIT_BLOCK_FLAT_01_PERCENT_NA = REGEX_UNIT_BLOCK_FLAT_01_PERCENT + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_CDATE_EARLYSETTLE_PPLAN_01_PERCENT_NA = REGEX_CDATE_EARLYSETTLE_PPLAN_01_PERCENT + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_UNIT_ONLY_01_PERCENT_NA = REGEX_UNIT_ONLY_01_PERCENT + '_' + REGEX_VALUE_NOT_APPLICABLE

REGEX_FLAT_TYPE_01 = REGEX_FLAT_TYPE + '_01'
REGEX_FLAT_TYPE_01_NA = REGEX_FLAT_TYPE_01 + '_' + REGEX_VALUE_NOT_APPLICABLE

REGEX_FLAT_TYPE_01_CASH =  REGEX_FLAT_TYPE + '_01_' + REGEX_VALUE_BASED_CASH
REGEX_FLAT_TYPE_01_PERCENT =  REGEX_FLAT_TYPE + '_01_' + REGEX_VALUE_BASED_PERCENT

REGEX_FLAT_TYPE_01_CASH_NA =  REGEX_FLAT_TYPE_01_CASH + '_' + REGEX_VALUE_NOT_APPLICABLE
REGEX_FLAT_TYPE_01_PERCENT_NA =  REGEX_FLAT_TYPE_01_PERCENT + '_' + REGEX_VALUE_NOT_APPLICABLE

JOB_TYPE_BY_PERIOD = 'by_period'
JOB_DESC_DOWNLOAD_SRPE_DOC = 'Download SRPE documents'

VIEW_SRPE_BATCH_DEV_DOC_DESC_V = 'srpe_batch_dev_doc_desc_v'
VIEW_SRPE_DEV_DESC_V = 'srpe_dev_desc_v'
VIEW_SRPE_DEV_DOC_DESC_V = 'srpe_dev_doc_desc_v'
VIEW_SRPE_DEV_DOC_REMARK_DESC_V = 'srpe_dev_doc_remark_desc_v'
VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V = 'srpe_dev_doc_remark_info_desc_v'
VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V = 'srpe_dev_doc_remark_para_desc_v'
VIEW_SRPE_DEV_PRICE_LIST_UNIT_DESC_V = 'srpe_dev_price_list_unit_desc_v'
VIEW_SRPE_DEV_REG_TRAN_UNIT_WITH_REMARK_INFO_V = 'srpe_dev_reg_tran_unit_with_remark_info_v'
VIEW_SRPE_DEV_DOC_RT_LATEST_V = 'srpe_dev_doc_rt_latest_v'
VIEW_SRPE_DEV_REG_TRAN_UNIT_INFO_DESC_V = 'srpe_dev_reg_tran_unit_info_desc_v'
VIEW_SRPE_DEV_REG_TRAN_UNIT_INFO_AGG_V = 'srpe_dev_reg_tran_unit_info_agg_v'
VIEW_SRPE_DEV_DOC_REMARK_INFO_WITH_DOC_ID_N_RELATED_V = 'srpe_dev_doc_remark_info_with_doc_id_n_related_v'
VIEW_SRPE_DEV_DOC_REMARK_PARA_1ST_LINE_DESC_V = 'srpe_dev_doc_remark_para_1st_line_desc_v'
VIEW_SRPE_DEV_DOC_REMARK_PARA_1ST_LINE_EN_DESC_V = 'srpe_dev_doc_remark_para_1st_line_en_desc_v'
VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V = 'srpe_dev_doc_remark_info_agg_desc_for_payterm_v'
VIEW_SRPE_DEV_DOC_REMARK_INFO_UNIT_DESC_V = 'srpe_dev_doc_remark_info_unit_desc_v'
VIEW_CPT_UNIT_PIP_DEV_DESC_V = 'cpt_unit_pip_dev_desc_v'
VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_DESC_V = 'srpe_dev_doc_payment_plan_desc_v'
VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_UNIT_DESC_V = 'srpe_dev_doc_payment_plan_group_unit_desc_v'
VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_INFO_DESC_V ='srpe_dev_doc_payment_plan_group_info_desc_v'
VIEW_SRPE_DEV_DOC_REMARK_INFO_UNIT_DESC_FOR_PAYTERM_V = 'srpe_dev_doc_remark_info_unit_desc_for_payterm_v'
VIEW_SRPE_DEV_DOC_REMARK_INFO_UNIT_AGG_DESC_V = 'srpe_dev_doc_remark_info_unit_agg_desc_v'
VIEW_SRPE_DEV_DOC_REMARK_INFO_UNIT_AGG_DESC_FOR_PAYTERM_V = 'srpe_dev_doc_remark_info_unit_agg_desc_for_payterm_v'
# testing view
# VIEW_SRPE_DEV_DOC_PRICE_LIST_PAYTERM_BASE_V = 'srpe_dev_doc_price_list_payterm_base_v_test'
VIEW_SRPE_DEV_DOC_PRICE_LIST_PAYTERM_BASE_V = 'srpe_dev_doc_price_list_payterm_base_v'
VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_UNIT_EX_DESC_V = 'srpe_dev_doc_payment_plan_group_unit_ex_desc_v'
VIEW_SRPE_DEV_DOC_ATTACHMENT_DESC_V = 'srpe_dev_doc_attachment_desc_v'

TABLE_PROPERTY_LIST_PIP = 'property_list_pip'

TABLE_SRPE_BATCH = 'srpe_batch'
TABLE_SRPE_DEV = 'srpe_dev'
TABLE_SRPE_DEV_DOC = 'srpe_dev_doc'
TABLE_SRPE_DEV_DOC_ATTACHMENT = 'srpe_dev_doc_attachment'
TABLE_SRPE_DEV_PRICE_LIST_UNIT = 'srpe_dev_price_list_unit'
TABLE_SRPE_BATCH_DEV_DOC = 'srpe_batch_dev_doc'
TABLE_SRPE_DEV = 'srpe_dev'
TABLE_SRPE_DEV_REGEX = 'srpe_dev_regex'
# setting for testing purpose
# TABLE_SRPE_DEV_REGEX = 'srpe_dev_regex_to_release'
TABLE_SRPE_DEV_REG_TRAN_UNIT = 'srpe_dev_reg_tran_unit'
TABLE_SRPE_DEV_REG_TRAN_UNIT_CAR_PARK = 'srpe_dev_reg_tran_unit_car_park'
TABLE_SRPE_DEV_REG_TRAN_UNIT_INFO = 'srpe_dev_reg_tran_unit_info'
TABLE_SRPE_DEV_INFO = 'srpe_dev_info'
TABLE_SRPE_DEV_DOC_REMARK = 'srpe_dev_doc_remark'
TABLE_SRPE_DEV_DOC_REMARK_PARA = 'srpe_dev_doc_remark_para'
TABLE_SRPE_DEV_DOC_REMARK_INFO = 'srpe_dev_doc_remark_info'
TABLE_SRPE_DEV_DOC_REMARK_RELATED = 'srpe_dev_doc_remark_related'
TABLE_SRPE_DEV_DOC_REMARK_BULLET_INFO_AGG = 'srpe_dev_doc_remark_bullet_info_agg'
TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT = 'srpe_dev_doc_remark_info_unit'
TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT_NA = 'srpe_dev_doc_remark_info_unit_na'
TABLE_SRPE_DEV_DOC_PAYMENT_PLAN = 'srpe_dev_doc_payment_plan'
TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP = 'srpe_dev_doc_payment_plan_group'
TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_UNIT = 'srpe_dev_doc_payment_plan_group_unit'
TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_INFO = 'srpe_dev_doc_payment_plan_group_info'
TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT_MAP = 'srpe_dev_doc_remark_info_unit_map'

TABLE_SRPE_DEV_DOC_REMARK_INFO_OPS = 'srpe_dev_doc_remark_info_ops'

TABLE_VERIFY_PL_ISSUE='verify_pl_issue'
TABLE_VERIFY_PL_PAYMENT_PLAN='verify_pl_payment_plan'
TABLE_VERIFY_PL_REMARK_INFO='verify_pl_remark_info'
TABLE_VERIFY_PL_GROUP_UNIT='verify_pl_group_unit'

DOC_TYPE_SALES_BROCHURE = 'sales_brochure'
DOC_TYPE_TRANSACTIONS = 'transactions'
DOC_TYPE_PRICE_LIST = 'price_list'
DOC_TYPE_SALES_ARRANGEMENT = 'sales_arrangement'
DOC_TYPE_SALES_BROCHURE_EXAM_RECORD = 'sb_exam_rec'
DOC_TYPE_OTHERS = 'others'

SECTION_TYPE_UNIT = 'unit'
SECTION_TYPE_REMARK = 'remark'

FILE_CONV_STATUS_NOT_YET = 'N'
FILE_CONV_STATUS_ERROR = 'E'
FILE_CONV_STATUS_COMPLETE = 'C'

REMARK_DATE_TYPE_PASP = 'pasp'

REMARK_PARSER_WORD = 'word'
REMARK_PARSER_TEXT = 'text'

PARSER_ENABLED_NOT_CONVERT = 'N'
PARSER_ENABLED_CONVERT = 'Y'
PARSER_ENABLED_SUSPEND_FOR_LATER_CONVERSION = 'S'

# replace (cid:1233) pattern
PATTERN_CLEAR_CID_CHAR = [ 
    {'regex': r'\(cid:\d+\)', 'replace': ' '},
    {'regex': r'\s+', 'replace': ' '},
    {'regex': r'\(\s+', 'replace': '('},
    {'regex': r'\s+\)', 'replace': ')'},            
]

logger = logging.getLogger(__name__)

# check later for inhertance problem to make datetime raise error
class SrpeBase(Base):
    __abstract__ = True
    
    def validate_fields(self, key, value):
        try:
            max_len = getattr(self.__class__, key).prop.columns[0].type.length
            if isinstance(value, int):
                value = str(value)
                logger.info(f'convert field:{key}, value:{value} to string.')
            if value and len(value) > max_len:
                return value[:max_len]
        except Exception as error:
            logger.error(f'{error} at key {key}, value {value}')
            logger.error(f'{traceback.format_exc()}')
                        
        return value        

class SrpeBatch(Base):
    __tablename__ = TABLE_SRPE_BATCH
    
    srpe_batch_id = Column(Integer, Identity(start=1), primary_key=True)
    proc_id = Column(Integer)
    job_type = Column(String(50))    
    job_desc = Column(String(200))
    job_params = Column(String(500))
    key_fields = Column(String(500))
    record_count = Column(Integer)
    status = Column(String(1), default=REC_STATUS_ACTIVE)
    steps  = Column(String(100))
    error_msg = Column(CLOB)
    update_by = Column(String(50), default=os)
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
        
class SrpeDev(Base):
    __tablename__ = TABLE_SRPE_DEV
    
    dev_id = Column(Integer, primary_key=True)
    srpe_dev_id = Column(Integer, Identity(start=1)) 
    file_id = Column(Integer)
    proc_id = Column(Integer)
    pid = Column(Integer)
    dev_name_en = Column(String(100))
    dev_name_tc = Column(String(100))
    phase_no_en = Column(String(100))
    phase_no_tc = Column(String(100))
    phase_name_en = Column(String(100))
    phase_name_tc = Column(String(100))
    address_en = Column(String(200))
    address_tc = Column(String(200))
    sub_area_en = Column(String(100))
    sub_area_tc = Column(String(100))
    flag_pl_conv_part_2 = Column(String(1), default=FLAG_CONVERT)
    flag_pl_conv_part_3 = Column(String(1), default=FLAG_CONVERT)
    flag_rt_conv_part_2 = Column(String(1), default=FLAG_CONVERT)
    flag_rt_conv_part_3 = Column(String(1), default=FLAG_CONVERT)
    remark_parser_rt = Column(String(20), default=REMARK_PARSER_TEXT)    
    parser_rt_enabled = Column(String(1), default=PARSER_ENABLED_CONVERT)    
    remark_parser_pl = Column(String(20), default=REMARK_PARSER_TEXT)    
    parser_pl_enabled = Column(String(1), default=PARSER_ENABLED_CONVERT)    
    params_parser_pl = Column(String(1000))        
    params_parser_rt = Column(String(1000))        
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
   
def srpe_dev_doc_rec_status_default(context):
    if context.get_current_parameters()['doc_type'] == DOC_TYPE_TRANSACTIONS:
        return REC_STATUS_IN_PROGRESS
    
    return REC_STATUS_ACTIVE  
   
class SrpeDevDoc(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC
    
    srpe_dev_doc_id = Column(Integer, Identity(start=1), primary_key=True)
    dev_id =  Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV}.dev_id'))
    doc_type = Column(String(20))
    price_list_no = Column(String(20))
    file_name = Column(String(150))
    file_size = Column(String(20))
    file_size_actual = Column(Integer)
    revision_date = Column(DateTime(timezone=False))
    exam_date = Column(DateTime(timezone=False))    
    file_create_at = Column(DateTime(timezone=False))
    file_update_at = Column(DateTime(timezone=False))    
    file_creator = Column(String(150))
    file_producer = Column(String(150))
    file_title = Column(String(100))
    file_subject = Column(String(100))
    file_author = Column(String(100))
    file_meta_data = Column(CLOB)
    file_conv_status_part1 = Column(String(1), default=FILE_CONV_STATUS_NOT_YET)
    file_conv_status_part2 = Column(String(1), default=FILE_CONV_STATUS_NOT_YET)
    file_conv_status_part3 = Column(String(1), default=FILE_CONV_STATUS_NOT_YET)
    file_conv_status_others = Column(String(255))
    file_conv_err_msg = Column(CLOB)
    doc_part_2_last_page = Column(Integer)
    remark_parser = Column(String(20))
    params_parser = Column(String(1000))
    attachment_items = relationship('SrpeDevDocAttachment', cascade="all, delete-orphan")   
    rec_status = Column(String(1), default=srpe_dev_doc_rec_status_default)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())

    @validates('file_creator', 'file_producer', 'file_title', 'file_subject', 'file_author')
    def validate_string_fields(self, key, value):
        if value is None:
            return value
        
        try:
            max_len = getattr(self.__class__, key).prop.columns[0].type.length
            # if more than max_len, extract english char only before truncation
            if len(value) > max_len - 10:
                words = re.findall(r'[A-Za-z0-9\/\&\' ]+', value, re.IGNORECASE)                
                value = ' '.join(words).strip()
               
            if len(value) > max_len:
                return value[:max_len]

        except Exception as error:
            logger.error(f'{error}: {self.__tablename__} at key {key}, value {value}')
            logger.error(f'{traceback.format_exc()}')      
            
        return value   
    
class SrpeDevDocAttachment(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_ATTACHMENT

    srpe_dev_doc_attachment_id = Column(Integer, Identity(start=1), primary_key=True)    
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))
    doc_type = Column(String(20))    
    doc_name = Column(String(50))    
    file_name = Column(String(150))
    file_size = Column(String(20))
    file_size_actual = Column(Integer)
    file_create_at = Column(DateTime(timezone=False))
    file_update_at = Column(DateTime(timezone=False))    
    file_creator = Column(String(150))
    file_producer = Column(String(150))
    file_title = Column(String(100))
    file_subject = Column(String(100))
    file_author = Column(String(100))
    file_meta_data = Column(CLOB)    
    page_map = Column(CLOB)    
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
        
class SrpeBatchDevDoc(Base):
    __tablename__ = TABLE_SRPE_BATCH_DEV_DOC

    srpe_batch_dev_doc_id = Column(Integer, Identity(start=1), primary_key=True)    
    srpe_batch_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_BATCH}.srpe_batch_id'))
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))
    record_mode = Column(String(10))
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    
class SrpeDevPriceListUnit(Base):
    __tablename__ = TABLE_SRPE_DEV_PRICE_LIST_UNIT
    
    srpe_dev_price_list_unit_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))
    dev_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV}.dev_id'))
    block = Column(String(30))    
    flat = Column(String(30))    
    floor = Column(String(50))    
    block_appx = Column(String(50))    
    flat_appx = Column(String(50))    
    floor_appx = Column(String(50)) 
    list_price = Column(Numeric(precision=19, scale=4))
    saleable_area_ft = Column(Numeric(precision=9, scale=2))        
    flag_price_na = Column(String(1), default = FLAG_NO)  
    all_in_discount_price = Column(Numeric(precision=19, scale=4))
    page_no = Column(Integer)
    block_raw = Column(String(255))    
    tower_raw = Column(String(255))    
    flat_raw = Column(String(255))    
    floor_raw = Column(String(255))    
    list_price_raw = Column(String(255))    
    saleable_area_raw = Column(String(255))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    
    @validates('block', 'flat', 'floor')
    def validate_string_fields(self, key, value):
        if value is None:
            return value
        
        try:
            max_len = getattr(self.__class__, key).prop.columns[0].type.length
                
            if isinstance(value, int):
                value = str(value)
                logger.info(f'Pls fix "{self.__tablename__}" convert field:{key}, value:{value} to string.')

            # if more than max_len, extract english char only before truncation
            if len(value) > max_len - 10:
                words = re.findall(r'[A-Za-z0-9\/\&\' ]+', value, re.IGNORECASE)                
                value = ' '.join(words).strip()
               
            if len(value) > max_len:
                return value[:max_len]

        except Exception as error:
            logger.error(f'{error}: {self.__tablename__} at key {key}, value {value}')
            logger.error(f'{traceback.format_exc()}')      
            
        return value            
                  
class SrpeDevInfo(Base):
    __tablename__ = TABLE_SRPE_DEV_INFO
    
    srpe_dev_info_id = Column(Integer, Identity(start=1), primary_key=True)
    info_id = Column(String(50))
    info_type = Column(String(50))
    info_name = Column(String(100))
    info_desc = Column(String(100))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())  
          
class SrpeDevRegex(Base):
    __tablename__ = TABLE_SRPE_DEV_REGEX
    
    srpe_dev_regex_id = Column(Integer, Identity(start=1), primary_key=True)
    doc_type = Column(String(20))
    section_type = Column(String(50)) 
    info_id = Column(String(50), ForeignKey(f'{TABLE_SRPE_DEV_INFO}.info_id'))
    dev_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV}.dev_id'))
    sales_manager = Column(String(50)) 
    regex_code = Column(String(50)) 
    regex = Column(String(500))  
    regex_input_sample = Column(String(500))     
    value_based = Column(String(20))
    price_based = Column(String(10))    
    price_deduct_factor = Column(String(20))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())

class SrpeDevRegTranUnit(SrpeBase):
    __tablename__ = TABLE_SRPE_DEV_REG_TRAN_UNIT
    
    srpe_dev_reg_tran_unit_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))    
    dev_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV}.dev_id'))
    pasp_date = Column(DateTime(timezone=False))
    pasp_not_proceeded = Column(String(1))
    asp_date = Column(DateTime(timezone=False))
    cancel_date = Column(DateTime(timezone=False))
    revision_date = Column(DateTime(timezone=False))
    block = Column(String(30)) 
    flat = Column(String(30))
    floor = Column(String(50))
    old_transacted_price = Column(Numeric(precision=19, scale=4))    
    transacted_price = Column(Numeric(precision=19, scale=4))
    page_no = Column(Integer)
    date_of_asp_raw = Column(String(255))
    date_of_pasp_raw = Column(String(255))
    date_of_termination_raw = Column(String(1000))
    block_raw = Column(String(255)) 
    flat_raw = Column(String(50))
    floor_raw = Column(String(255))
    car_park_raw = Column(String(255))
    transacted_price_raw = Column(String(255)) 
    revision_date_n_detail_raw = Column(String(1000))
    payment_term_raw = Column(CLOB)
    related_party_raw = Column(CLOB)
    car_park_items = relationship('SrpeDevRegTranUnitCarPark', cascade="all, delete-orphan")   
    unit_info_items = relationship('SrpeDevRegTranUnitInfo', cascade="all, delete-orphan") 
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())  
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    
    @validates('block', 'flat', 'floor')
    def validate_string_fields(self, key, value):
        if value is None:
            return value
        
        try:
            max_len = getattr(self.__class__, key).prop.columns[0].type.length
            if isinstance(value, int):
                value = str(value)
                logger.info(f'Pls fix "{self.__tablename__}" convert field:{key}, value:{value} to string.')
                
            # if more than max_len, extract english char only before truncation
            if len(value) > max_len - 10:
                # if match with A-Za-z0-9\&/,(), split the string by \n and rejoin by space
                words = [s for s in value.split('\n') if re.match(r'^[A-Za-z0-9\\\&\/\,\(\) ]*$', s)]        
                value = ' '.join(words).strip()
                                
            # replace \r\n\t more than to single space after cleansing
            value = re.sub(r'[\n\r\t ]+', ' ', value)    

            if value and len(value) > max_len:
                return value[:max_len]
        except Exception as error:
            logger.error(f'{error}: {self.__tablename__} at key {key}, value {value}')
            logger.error(f'{traceback.format_exc()}')                            
            
        return value
    @validates('revision_date_n_detail_raw', 'payment_term_raw', 'related_party_raw')
    def validate_long_string_fields(self, key, value):    
        if value is None:
            return value
        try:
            max_len = getattr(self.__class__, key).prop.columns[0].type.length

            for pattern in PATTERN_CLEAR_CID_CHAR:
                value = re.sub(pattern['regex'], pattern['replace'], value)            

            # correct cid char
            # value = correct_cid_char_pattern(value)
            value = value.strip()
            if max_len is not None and len(value) > max_len:
                return value[:max_len]            
        except Exception as error:
            logger.error(f'{error}: {self.__tablename__} at key {key}, value {value}')
            logger.error(f'{traceback.format_exc()}')                            
            
        return value
                
    # def validate_field(self, key, value):
    #     return super().validate_fields(key, value)

    @validates('pasp_date', 'asp_date', 'cancel_date')
    def validate_datetime_fields(self, key, value):
        if value is None or (isinstance(value, str) and value.strip() == ''):
            return None
        elif not isinstance(value, datetime):
            logger.error(f'Not datetime for key {key}, value {value}')
    
        return value            
    
class SrpeDevRegTranUnitCarPark(Base):
    __tablename__ = TABLE_SRPE_DEV_REG_TRAN_UNIT_CAR_PARK
    
    srpe_dev_reg_tran_unit_car_park_id = Column(Integer, Identity(start=1), primary_key=True)
    flat = Column(String(50))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    srpe_dev_reg_tran_unit_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_REG_TRAN_UNIT}.srpe_dev_reg_tran_unit_id'))
    floor = Column(String(50))
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    
class SrpeDevRegTranUnitInfo(Base):
    __tablename__ = TABLE_SRPE_DEV_REG_TRAN_UNIT_INFO    
    
    srpe_dev_reg_tran_unit_info_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_reg_tran_unit_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_REG_TRAN_UNIT}.srpe_dev_reg_tran_unit_id'))
    info_id = Column(String(50))
    info_text = Column(String(100))
    info_sup_text = Column(String(100))
    info_value = Column(Numeric(precision=19, scale=4))
    regex_code = Column(String(50), ForeignKey(f'{TABLE_SRPE_DEV_REGEX}.regex_code'))
    value_based = Column(String(20))
    price_based = Column(String(10))    
    price_deduct_factor = Column(String(20))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())  
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    @validates('info_text')
    def validate_string_fields(self, key, value):
        if value is None:
            return value
        
        try:
            max_len = getattr(self.__class__, key).prop.columns[0].type.length
            if isinstance(value, str):                
                value = value.strip()
            # TODO need to check why tuple/build in function exist for dev_id 4025 e.g. ('4%', '30')               
            elif isinstance(value, tuple):
                value = (" ".join(value)).strip()
            else:
                value = str(value)
            # if more than max_len, extract english char only before truncation
            if len(value) > max_len - 10:
                words = re.findall(r'[A-Za-z0-9\/\&\' ]+', value, re.IGNORECASE)                
                value = ' '.join(words).strip()
               
            if len(value) > max_len:
                logger.info(f'field "{key}" of value "{value}" exceed field length "{max_len}"')
                return value[:max_len]

        except Exception as error:
            logger.error(f'{error}: {self.__tablename__} at key {key}, value {value}')
            logger.error(f'{traceback.format_exc()}')      
            
        return value
            
class SrpeDevDocRemarkPara(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_REMARK_PARA
    
    srpe_dev_doc_remark_para_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_remark_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK}.srpe_dev_doc_remark_id'))
    para_text = Column(CLOB)
    table_list = Column(CLOB)
    data_type = Column(String(10), default=DATA_TYPE_STR)  
    data_type_regex_code = Column(String(50))
    lang_code_1 = Column(String(20))
    lang_score_1 = Column(Numeric(precision=9, scale=4))       
    lang_code_2 = Column(String(20))
    lang_score_2 = Column(Numeric(precision=9, scale=4))       
    keywords = Column(String(500))
    line_no = Column(Integer)
    rec_nature = Column(String(20))      
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)      
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())  
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
            
class SrpeDevDocRemark(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_REMARK
    
    srpe_dev_doc_remark_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))
    bullet_id = Column(String(100))
    bullet_text = Column(String(100))
    bullet_level = Column(Integer)    
    bullet_order = Column(Numeric(precision=13, scale=8))
    regex_code = Column(String(100))
    parent_srpe_dev_doc_remark_id = Column(Integer)    
    para_items = relationship('SrpeDevDocRemarkPara', cascade="all, delete-orphan") 
    remark_related_items = relationship('SrpeDevDocRemarkRelated', cascade="all, delete-orphan")     
    info_unit_items = relationship('SrpeDevDocRemarkInfoUnit', cascade="all, delete-orphan")         
    info_unit_na_items = relationship('SrpeDevDocRemarkInfoUnitNA', cascade="all, delete-orphan")         
    # bullet_info_agg_items = relationship('SrpeDevDocRemarkBulletInfoAgg', cascade="all, delete-orphan")     
    
    date_type = Column(String(20))
    date_from = Column(DateTime(timezone=False))
    date_to = Column(DateTime(timezone=False))
    date_regex_code = Column(String(50))
    child_count = Column(Integer)
    lang = Column(String(20))
    score = Column(Numeric(precision=9, scale=4)) 
    keywords = Column(String(500))
    title = Column(String(500))
    title_tc = Column(String(100))
    payment_term = Column(String(10))
    sup_para_text = Column(String(1000))
    para_join_text =  Column(CLOB)
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())        
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    

class SrpeDevDocRemarkInfo(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_REMARK_INFO

    srpe_dev_doc_remark_info_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_remark_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK}.srpe_dev_doc_remark_id'))
    info_id = Column(String(50))
    info_text = Column(String(100))
    info_sup_text = Column(String(100))    
    info_value = Column(Numeric(precision=19, scale=4))
    info_value_text = Column(String(500))
    value_based = Column(String(20))
    price_based = Column(String(10))
    price_deduct_factor = Column(String(20))
    regex_code = Column(String(50))
    cond_id = Column(Integer)
    srpe_dev_doc_remark_info_ops_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK_INFO_OPS}.srpe_dev_doc_remark_info_ops_id'))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())

    info_unit_items = relationship('SrpeDevDocRemarkInfoUnit', cascade="all, delete-orphan") 
    
    @validates('info_text')
    def validate_string_fields(self, key, value):
        if value is None:
            return value
        
        try:
            max_len = getattr(self.__class__, key).prop.columns[0].type.length

            value = value.strip()                
            # if more than max_len, extract english char only before truncation
            if len(value) > max_len - 10:
                words = re.findall(r'[A-Za-z0-9\/\&\' ]+', value, re.IGNORECASE)                
                value = ' '.join(words).strip()
               
            if len(value) > max_len:
                logger.info('field {key} of value {value} exceed field length {max_len}')
                return value[:max_len]

        except Exception as error:
            logger.error(f'{error}: {self.__tablename__} at key {key}, value {value}')
            logger.error(f'{traceback.format_exc()}')      
            
        return value  
    
class SrpeDevDocRemarkRelated(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_REMARK_RELATED

    srpe_dev_doc_remark_related_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_remark_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK}.srpe_dev_doc_remark_id'))
    bullet_level = Column(Integer)
    bullet_id = Column(String(100))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())    
    
class SrpeDevDocRemarkBulletInfoAgg(Base):
    __tablename__ =  TABLE_SRPE_DEV_DOC_REMARK_BULLET_INFO_AGG
    
    srpe_dev_doc_remark_bullet_info_agg_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))
    info_text = Column(String(100))
    info_id = Column(String(50))
    info_sup_text = Column(String(100))    
    info_value = Column(Numeric(precision=19, scale=4))
    info_value_text = Column(String(500))
    value_based = Column(String(20))
    price_based = Column(String(10))
    price_deduct_factor = Column(String(20))
    regex_code = Column(String(50))
    bullet_id = Column(Integer)
    srpe_dev_doc_remark_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK}.srpe_dev_doc_remark_id'))
    srpe_dev_doc_remark_info_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK_INFO}.srpe_dev_doc_remark_info_id'))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())     
    
class SrpeDevDocRemarkInfoUnit(Base):
    __tablename__ =  TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT
    
    srpe_dev_doc_remark_info_unit_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_remark_info_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK_INFO}.srpe_dev_doc_remark_info_id'))
    srpe_dev_doc_remark_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK}.srpe_dev_doc_remark_id'))
    block = Column(String(30))    
    flat = Column(String(30))    
    floor = Column(String(50))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())     

class SrpeDevDocRemarkInfoUnitNA(Base):
    __tablename__ =  TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT_NA
    
    srpe_dev_doc_remark_info_unit_na_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_remark_info_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK_INFO}.srpe_dev_doc_remark_info_id'))
    srpe_dev_doc_remark_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK}.srpe_dev_doc_remark_id'))
    block = Column(String(30))    
    flat = Column(String(30))    
    floor = Column(String(50))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())     

class SrpeDevDocPaymentPlan(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_PAYMENT_PLAN
    
    srpe_dev_doc_payment_plan_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))
    srpe_dev_doc_payment_plan_group_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP}.srpe_dev_doc_payment_plan_group_id'))
    pay_meth_id = Column(String(100))
    payment_term = Column(String(20))
    payment_name = Column(String(200))
    discount = Column(Numeric(precision=9, scale=4))
    type = Column(String(10))
    no_of_date = Column(Numeric(precision=5, scale=0))
    last_repay_per = Column(Numeric(precision=5, scale=2))
    unit_gp_id = Column(String(20))
    first_mortgage = Column(String(1))
    second_mortgage = Column(String(1))
    club_offer_percent = Column(Numeric(precision=9, scale=4))
    club_offer = Column(Numeric(precision=19, scale=4))    
    limited_time_club_offer_per = Column(Numeric(precision=9, scale=4))
    limited_club_per_period_end = Column(DateTime(timezone=False))
    limited_time_club_offer = Column(Numeric(precision=19, scale=4))
    limited_club_offer_period_end = Column(DateTime(timezone=False))    
    stamp_duty_offer_percent = Column(Numeric(precision=9, scale=4))
    stamp_duty_offer = Column(Numeric(precision=19, scale=4))
    stamp_duty_subsidy = Column(String(5))
    ssd_base2 = Column(String(10))
    stamp_duty_period_end = Column(DateTime(timezone=False))
    oth_discount = Column(Numeric(precision=9, scale=4))
    limited_time_discount = Column(Numeric(precision=9, scale=4))
    limited_disc_period_end = Column(DateTime(timezone=False))
    oth_disc_offer = Column(Numeric(precision=19, scale=4))
    oth_disc_offer_bef_discount = Column(String(10))
    oth_disc_offer_period_end = Column(DateTime(timezone=False))
    furniture_subsidy_disc_per = Column(Numeric(precision=9, scale=4))
    furniture_subsidy_disc = Column(Numeric(precision=19, scale=4))    
    cash_rebate_percent = Column(Numeric(precision=9, scale=4))
    limited_time_rebate_per = Column(Numeric(precision=9, scale=4))
    limited_rebate_per_period_end = Column(DateTime(timezone=False))
    cash_rebate = Column(Numeric(precision=19, scale=4))
    limited_time_rebate = Column(Numeric(precision=19, scale=4))
    limited_time_rebate_period_end = Column(DateTime(timezone=False))
    mortgage_rebate = Column(String(5))
    mortgage_rebate_percent = Column(Numeric(precision=9, scale=4))
    early_settlement_percent = Column(Numeric(precision=9, scale=4))
    early_occupation = Column(String(1))
    rebate_full_deduct = Column(String(1))
    furniture_subsidy = Column(String(1))
    stamp_duty_ad_valorem = Column(String(1))
    settlement_period_start = Column(Numeric(precision=9, scale=2))
    settlement_period_end  = Column(Numeric(precision=9, scale=2))
    settlement_base = Column(String(20))
    occupation_start_days = Column(Numeric(precision=9, scale=2))
    mortgage_no_of_days = Column(Numeric(precision=9, scale=2))
    mortgage_ref_date = Column(String(20))
    mortgage_base = Column(String(20))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())     

class SrpeDevDocPaymentPlanGroup(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP
    
    srpe_dev_doc_payment_plan_group_id = Column(Integer, Identity(start=1), primary_key=True)    
    srpe_dev_doc_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC}.srpe_dev_doc_id'))    
    unit_gp_id = Column(String(30))
    info_ids = Column(String(2000))
    remark_ids = Column(String(2000))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())     

    
class SrpeDevDocPaymentPlanGroupUnit(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_UNIT
    
    srpe_dev_doc_payment_plan_group_unit_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer)
    srpe_dev_doc_payment_plan_group_id = Column(Integer)
    unit_gp_id = Column(String(20))
    block = Column(String(30))
    flat = Column(String(30))
    floor = Column(String(50))    
    unit_full_key = Column(String(50))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())     

class SrpeDevDocPaymentPlanGroupInfo(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_INFO
    
    srpe_dev_doc_payment_plan_group_info_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_payment_plan_group_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP}.srpe_dev_doc_payment_plan_group_id'))
    unit_gp_id = Column(String(20))
    srpe_dev_doc_remark_info_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK_INFO}.srpe_dev_doc_remark_info_id'))
    srpe_dev_doc_remark_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK}.srpe_dev_doc_remark_id'))
    srpe_dev_doc_id = Column(Integer)    
    info_id_ex = Column(String(50))
    info_id = Column(String(50))
    info_text = Column(String(100))
    info_sup_text = Column(String(500))
    info_value = Column(Numeric(precision=19, scale=4))
    value_based = Column(String(20))
    price_based = Column(String(10))    
    price_deduct_factor = Column(String(20))    
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    
class SrpeDevDocRemarkInfoUnitMap(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT_MAP
    
    table_srpe_dev_doc_remark_info_unit_map_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer)    
    srpe_dev_doc_remark_info_id = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK_INFO}.srpe_dev_doc_remark_info_id'))
    srpe_dev_doc_remark_info_id_w_unit = Column(Integer, ForeignKey(f'{TABLE_SRPE_DEV_DOC_REMARK_INFO}.srpe_dev_doc_remark_info_id'))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())    
    
class SrpeDevDocRemarkInfoOps(Base):
    __tablename__ = TABLE_SRPE_DEV_DOC_REMARK_INFO_OPS
    
    srpe_dev_doc_remark_info_ops_id = Column(Integer, Identity(start=1), primary_key=True)
    srpe_dev_doc_id = Column(Integer)    
    operation_type = Column(String(50)) 
    operation_payload = Column(CLOB)
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_by = Column(String(50), default=os.getlogin(), onupdate=os.getlogin())    
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())        