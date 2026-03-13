import traceback
import json
import sys
import os
from utils import parse_value_for_compare, check_empty_str, convert_full_date_format_to_datetime, split_unit_info_by_tower,add_back_tower_name,rephrase_sentence,rephrase_sentence_2,rephrase_sentence_3
from .database_connector import DatabaseConnector
from .rt_orm import *
from .srpe_orm import *
from sqlalchemy import delete, text, select, update, sql
from sqlalchemy.orm import sessionmaker
import itertools
import utils.logging_setup as logging_setup

import logging
import pycld2 as cld2

# define user name_mapper for identification for action taken before
USER_NAME_MAPPER = 'name_mapper'

class RtDbConnector(DatabaseConnector):
    def __init__(self, connect_config, library_config, remove_inputsizes=False, add_library_in_env_path=True):
        super().__init__(connect_config, library_config, remove_inputsizes, add_library_in_env_path)
        logging_setup.setup_logging()
        self.logger = logging.getLogger(__name__)
        
        
    def insert_reg_trans_pty_info(self, pty_rt_name, pty_rt_address, pty_rt_phase):
        update_by = os.getlogin()
        
        reg_trans_pty_info_id=0
        reg_trans_pty_info = RegTransPtyInfo(
                                pty_rt_name=pty_rt_name.upper() if pty_rt_name is not None else None,
                                pty_rt_address=pty_rt_address.upper() if pty_rt_address is not None else None,
                                pty_rt_phase=pty_rt_phase.upper() if pty_rt_phase is not None else None,
                                update_by=update_by
                            )
        session = self.Session()
        try:
            session.add(reg_trans_pty_info)
            session.commit()
            reg_trans_pty_info_id = reg_trans_pty_info.reg_trans_pty_info_id
        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()
            self.logger.error(f'Error: {err_msg}')
            self.logger.error(f'Traceback: {err_traceback}')
            session.rollback()
        finally:
            session.close() 
            # return identity id created
            return reg_trans_pty_info_id                   
            
    def check_pid_developer(self, pty_rt_name, pty_rt_address, pty_rt_phase):
        session = self.Session()
        
        result = {'pid': None, 'developer': None}
        try:
            result['pid'] =  session.query(func.get_pid(pty_rt_name, pty_rt_address, pty_rt_phase)).scalar()
            result['developer'] =  session.query(func.get_developer(pty_rt_name, pty_rt_address, pty_rt_phase)).scalar()        
        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()
            self.logger.error(f'Error: {err_msg}')
            self.logger.error(f'Traceback: {err_traceback}')
            session.rollback()
        finally:
            session.close()                       
        return result
    
    def create_and_update_objects(self, items, orm_class, primary_keys=None, force_insert=False):
        func_name = sys._getframe().f_code.co_name
        

        Session = sessionmaker(bind=self.engine)
        session = Session()
        update_items, affected_items, existing_item = [], [], False
        mapper = inspect(orm_class)
        primary_keys_inspected = [key.name for key in mapper.primary_key]
        
        # get primary key if primary_key is not given
        if primary_keys is None:
            primary_keys = primary_keys_inspected
            
        try:
            for item in items:
                # existing_item = session.query(orm_class).filter_by(**{primary_key: item[primary_key]}).first()
                filter_dict = {key: item[key] for key in primary_keys}
                if (not force_insert):
                    existing_item = session.query(orm_class).filter_by(**filter_dict).first()
                
                if (not force_insert) and (existing_item):
                    diff = False
                    for key, value in item.items():
                        before_value = getattr(existing_item, key) if getattr(existing_item, key) is not None else ''
                        before_value = parse_value_for_compare(before_value)
                        
                        after_value = value if value is not None else ''                        
                        after_value = parse_value_for_compare(after_value)
                        
                        if before_value != after_value:
                            diff = True
                            setattr(existing_item, key, value)
                    if diff:
                        setattr(existing_item, 'update_by', os.getlogin())
                        affected_items.append( {'item': existing_item, 'record_mode':'update'} )                        
                else:
                    new_item = orm_class(**item)
                    setattr(new_item, 'update_by', os.getlogin())
                    session.add(new_item)
                    affected_items.append( {'item': new_item, 'record_mode': 'insert'} )                        

            session.commit()
            
            update_items = []
            for a_item in affected_items:
                update_item = {}
                for key in primary_keys_inspected:
                    update_item[key] = getattr(a_item['item'], key)
                update_item['record_mode'] = a_item['record_mode']
                
                update_items.append(update_item)                                     
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
        finally:
            session.close()
            
        return update_items        
    
    def fetch_record_by_batch(self, db_connector, batch_id, dev_ids=None, doc_ids=None):
        
        filter_dev_ids, filter_doc_ids = '', ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f" and dd.DEV_ID in ({dev_ids}) " # and dd.revision_date > '01-JAN-2023'
        
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and dd.SRPE_DEV_DOC_ID in ({doc_ids}) '
            
        # if passed batch id = -1, regardless of batch_id
        if batch_id == '(-1)':
            sql_batch_doc = f"""
                SELECT max(b.SRPE_BATCH_ID) as SRPE_BATCH_ID, bdd.SRPE_DEV_DOC_ID
                FROM {TABLE_SRPE_BATCH} b
                INNER JOIN {TABLE_SRPE_BATCH_DEV_DOC} bdd ON b.srpe_batch_id = bdd.srpe_batch_id
                group by SRPE_DEV_DOC_ID        
            """            
        else:
            sql_batch_doc = f"""
                SELECT b.SRPE_BATCH_ID, bdd.SRPE_DEV_DOC_ID
                FROM {TABLE_SRPE_BATCH} b
                INNER JOIN {TABLE_SRPE_BATCH_DEV_DOC} bdd ON b.srpe_batch_id = bdd.srpe_batch_id
                WHERE b.srpe_batch_id IN {batch_id}
            """            
            
                                
        cursor = db_connector.connection.cursor()
        query = f"""
        SELECT dd.DEV_ID || '/' || DOC_TYPE || '/' || FILE_NAME AS FILE_PATH, nested_table.SRPE_DEV_DOC_ID, nested_table.SRPE_BATCH_ID, FILE_CONV_ERR_MSG, DOC_TYPE,
               FILE_CONV_STATUS_PART1, FILE_CONV_STATUS_PART2, FILE_CONV_STATUS_PART3, 
               FLAG_PL_CONV_PART_2, FLAG_PL_CONV_PART_3, 
               FLAG_RT_CONV_PART_2, FLAG_RT_CONV_PART_3,
               REMARK_PARSER_RT,
               PARSER_RT_ENABLED,
               PARAMS_PARSER_RT,
               REMARK_PARSER_PL,
               PARSER_PL_ENABLED,
               PARAMS_PARSER_PL,
               dd.DEV_ID, SALES_MANAGER, dd.DOC_PART_2_LAST_PAGE
        FROM {TABLE_SRPE_DEV_DOC} dd
        INNER JOIN ( {sql_batch_doc} ) nested_table ON dd.SRPE_DEV_DOC_ID = nested_table.SRPE_DEV_DOC_ID
        INNER JOIN (
                SELECT *
                FROM {TABLE_SRPE_DEV} d
                LEFT OUTER JOIN {TABLE_PROPERTY_LIST_PIP} lp ON lp.pid = d.pid
            ) nested_table2 ON dd.dev_id = nested_table2.dev_id
        WHERE FILE_NAME IS NOT NULL {filter_dev_ids} {filter_doc_ids}
        ORDER BY dd.DEV_ID, dd.SRPE_DEV_DOC_ID 
        """ 
        self.logger.info(f'query for involved doc: {query}')
        cursor.execute(query)
        column_names = [col[0] for col in cursor.description] 
        
        result = cursor.fetchall()
        result_dict = [dict(zip(column_names, row)) for row in result]
        return result_dict
    
    def fetch_reg(self, db_connector):
        cursor = db_connector.connection.cursor()
        query = f"""
        SELECT SRPE_DEV_REGEX_ID, DOC_TYPE, de.INFO_ID, DEV_ID, SALES_MANAGER, REGEX_CODE, REGEX, DATA_TYPE, SECTION_TYPE, PRICE_BASED, VALUE_BASED, PRICE_DEDUCT_FACTOR
        FROM {TABLE_SRPE_DEV_REGEX} de
        JOIN {TABLE_SRPE_DEV_INFO} di on de.INFO_ID = di.INFO_ID
        WHERE de.SECTION_TYPE = '{SECTION_TYPE_UNIT}' AND de.DOC_TYPE = '{DOC_TYPE_TRANSACTIONS}'
        ORDER BY de.INFO_ID, de.REGEX_CODE
        """
        
        cursor.execute(query)
        column_names = [col[0] for col in cursor.description]
        
        result = cursor.fetchall()
        result_dict = [dict(zip(column_names, row)) for row in result]  
        grouped_dictionaries = {}
    
        for key, gp in itertools.groupby(result_dict, key=lambda x:x['INFO_ID']):
            grouped_dictionaries[key] = list(gp)
   
        for key, value in grouped_dictionaries.items():
            group_dev = []
            group_sm = []
            group_cm = []
            regex_groups = {'group_dev':None,
                            'group_sm':None,
                            'group_cm':None}
    
            for item in value:
                if item['DEV_ID'] is not None and item['SALES_MANAGER'] is None:
                    group_dev.append(item)
                    regex_groups['group_dev'] = group_dev
                elif item['DEV_ID'] is None and item['SALES_MANAGER'] is not None:
                    group_sm.append(item)
                    regex_groups['group_sm'] = group_sm
                elif item['DEV_ID'] is None and item['SALES_MANAGER'] is None:
                    group_cm.append(item)
                    regex_groups['group_cm'] = group_cm
            
                grouped_dictionaries[key] = regex_groups
         
        return grouped_dictionaries
    
    def upload_record(self, info_items, cp_items, payment_term_list, info_orm_class, cp_orm_class, terms_orm_class):
        func_name = sys._getframe().f_code.co_name
        Session = sessionmaker(bind=self.engine)
        session = Session()
        try:
            # assume info_items should contain at least one item . if not, amend function to add srpe_dev_doc_id instead
            if len(info_items) > 0: 
                delete_old_record_unit = delete(info_orm_class).where(info_orm_class.srpe_dev_doc_id == info_items[0]['srpe_dev_doc_id'])
                delete_old_record_unit_info = delete(terms_orm_class).where(terms_orm_class.srpe_dev_reg_tran_unit_id.in_(session.query(info_orm_class.srpe_dev_reg_tran_unit_id).join(terms_orm_class, info_orm_class.srpe_dev_reg_tran_unit_id == terms_orm_class.srpe_dev_reg_tran_unit_id).filter(info_orm_class.srpe_dev_doc_id == info_items[0]['srpe_dev_doc_id'])))
                session.execute(delete_old_record_unit_info)
                session.execute(delete_old_record_unit)
                
            self.logger.info("Start Uploading Record to DB")
            for index in range(len(info_items)):       
                unit_data = info_items[index]
                unit_info = info_orm_class(**unit_data)
                cp_info = [cp_orm_class(**cp) for cp in cp_items[index] if cp]
                terms_info = [terms_orm_class(**term) for term in payment_term_list[index]]
                unit_info.car_park_items = cp_info
                unit_info.unit_info_items = terms_info
                session.add(unit_info)
            session.commit()
            self.logger.info("Finish Uploading")
        
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
            
        finally:
            session.close() 
            
            
    def get_dev_doc_by_batch_id(self, batch_id, doc_type, dev_ids=None):
        rs_dict = None
        
        filter_dev_ids = ''
        if dev_ids is not None:
            filter_dev_ids = f'and t3.dev_id in ({dev_ids})'
        sql = f"""
select t4.name as pty_name, t4.sales_manager, t3.pid, t2.dev_id, t2.doc_type, t1.srpe_dev_doc_id, t2.file_name, t2.doc_part_2_last_page, 
    t3.remark_parser_rt, t3.parser_rt_enabled, t3.params_parser_pl,
    t3.remark_parser_pl, t3.parser_pl_enabled, t3.params_parser_rt,
    t3.dev_name_en, t3.phase_name_en, t3.dev_name_tc, t3.phase_name_tc,
    t2.revision_date
from {TABLE_SRPE_BATCH_DEV_DOC} t1 
inner join {TABLE_SRPE_DEV_DOC} t2 on t1.SRPE_DEV_DOC_ID=t2.SRPE_DEV_DOC_ID
inner join {TABLE_SRPE_DEV} t3 on t2.DEV_ID = t3.DEV_ID
left outer join {TABLE_PROPERTY_LIST_PIP} t4 on t3.pid = t4.pid  
where t1.srpe_batch_id = {batch_id} and t2.doc_type='{doc_type}' {filter_dev_ids}
order by t4.sales_manager, t3.dev_id

"""
        
        res_dict = self.query_to_dict(sql)
        return res_dict
    
    def update_dev_doc_remark(self, item, doc_id):
        func_name = sys._getframe().f_code.co_name        
        # delete data before insert
        try:
            Session = sessionmaker(bind=self.engine)
            session = Session()
            # stmt = delete(SrpeDevDocRemark).where(SrpeDevDocRemark.srpe_dev_doc_id.in_([doc_id]))
            items_to_delete = session.query(SrpeDevDocRemark).filter(SrpeDevDocRemark.srpe_dev_doc_id.in_([doc_id])).all()
            for del_item in items_to_delete:
                session.delete(del_item)                
            session.commit()
            self.update_dev_doc_remark_and_para(item, doc_id)                  
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
        finally:
            session.close()
            session = None   
            
              
        
    def update_dev_doc_remark_and_para(self, item, doc_id, parent_id=None, parent_date_type=None, parent_date_from=None, parent_date_to=None, parent_payment_term=None):
        func_name = sys._getframe().f_code.co_name
        
        try:
            Session = sessionmaker(bind=self.engine)
            session = Session()
            
            # cascade date from or to if either one parent field is not empty
            cascade_date_from_to = not (check_empty_str(parent_date_type) and parent_date_from is None and parent_date_to is None)
            
            # implement related item here            
            remark_related_items = [SrpeDevDocRemarkRelated(**item) for item in item['remark_related_items']]

            # mark last record nature in order to concatenate this para_text with remark.sup_para_text
            if len(item['para_items']) > 0:
                item['para_items'][-1]['rec_nature'] = REC_NATURE_LAST_RECORD                        
            para_items = [SrpeDevDocRemarkPara(**item_desc) for item_desc in item['para_items']]

                        # 'date_from': convert_full_date_format_to_datetime(item['date_from']) if 'date_from' in item else None, 
                        # 'date_to': convert_full_date_format_to_datetime(item['date_to']) if 'date_to' in item else None, 
                        
            item_to_create = {'bullet_id': item['bullet_id'], 'bullet_text': item['bullet_text'], 
                        'bullet_level': item['bullet_level'] if 'bullet_level' in item else None,
                        'regex_code': item['regex_code'], 'bullet_order': item['bullet_order'] if 'bullet_order' in item else None,
                        'date_type': item['date_type'] if 'date_type' in item and item['date_type'] is not None else (parent_date_type if cascade_date_from_to else None),
                        'date_from': item['date_from'] if 'date_from' in item and item['date_from'] is not None else (parent_date_from if cascade_date_from_to else None), 
                        'date_to': item['date_to'] if 'date_to' in item and item['date_to'] is not None else (parent_date_to if cascade_date_from_to else None), 
                        'date_regex_code': item['date_regex_code'] if 'date_regex_code' in item else None,
                        'lang': item['lang'], 
                        'score': item['score'],
                        'payment_term': item['payment_term'] if 'payment_term' in item else (parent_payment_term if parent_payment_term is not None else None), 
                        'child_count': item['child_count'],
                        'sup_para_text': item['sup_para_text'] if 'sup_para_text' in item else None,
                        'para_join_text': item['para_join_text'] if 'para_join_text' in item else None,
                        'srpe_dev_doc_id': doc_id, 'parent_srpe_dev_doc_remark_id': parent_id,
                        'update_by': os.getlogin()
                        }
            new_item = SrpeDevDocRemark(**item_to_create)        
            new_item.para_items = para_items
            new_item.remark_related_items = remark_related_items
            session.add(new_item)      
            session.commit()
                        
            srpe_dev_doc_remark_id = getattr(new_item, 'srpe_dev_doc_remark_id')
            date_type = getattr(new_item, 'date_type')
            date_from = getattr(new_item, 'date_from')
            date_to = getattr(new_item, 'date_to')
            payment_term = getattr(new_item, 'payment_term')
            
            if 'children' in item:
                for child in item['children']:
                    self.update_dev_doc_remark_and_para(child, doc_id, srpe_dev_doc_remark_id, date_type, date_from, date_to, payment_term) 

        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
        finally:
            session.close()
            session = None
            
    def fetch_remarks(self, batch_id, dev_ids):   
        
        filter_dev_ids = ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f' and dd.dev_id in ({dev_ids})' 
            
        query = f"""
                SELECT dd.DEV_ID || '/' || dd.DOC_TYPE || '/' || dd.FILE_NAME AS FILE_PATH, nested_table.SRPE_DEV_DOC_ID, dd.DEV_ID, 
                       rd.BULLET_ID, rd.REGEX_CODE, rd.PARA_TEXT, rd.SRPE_DEV_DOC_REMARK_ID, rd.TABLE_LIST
                FROM {TABLE_SRPE_DEV_DOC} dd
                INNER JOIN (
                    SELECT *
                    FROM {TABLE_SRPE_BATCH} b
                    INNER JOIN {TABLE_SRPE_BATCH_DEV_DOC} bdd ON b.srpe_batch_id = bdd.srpe_batch_id
                    WHERE b.srpe_batch_id IN {batch_id} 
                ) nested_table ON dd.SRPE_DEV_DOC_ID = nested_table.SRPE_DEV_DOC_ID
                INNER JOIN SRPE_DEV_DOC_REMARK_PARA_DESC_V rd ON dd.SRPE_DEV_DOC_ID = rd.SRPE_DEV_DOC_ID
                WHERE BULLET_ID IS NOT NULL AND PARA_TEXT IS NOT NULL AND dd.DOC_TYPE = '{DOC_TYPE_TRANSACTIONS}' {filter_dev_ids}
                ORDER BY SRPE_DEV_DOC_REMARK_PARA_ID
        """
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
        
        res_dict = []            
        for obj in rs_dict:
            res_dict.append(dict(obj))
        
        target_bullet_id = None
        for item in res_dict:
            if 'stamp duty subsidy benefit' in item['para_text'].lower():
                target_bullet_id = item['bullet_id']
                target_texts = [d['para_text'] for d in res_dict if d['bullet_id'].startswith(target_bullet_id)]
                if target_texts:
                    # parent_index = next((index for index, dictionary in enumerate(res_dict) if dictionary['bullet_id'].startswith(target_bullet_id)), None)
                    target_indexs = [index for index, dictionary in enumerate(res_dict) if dictionary['bullet_id'].startswith(target_bullet_id)]
                    if len(target_indexs) != 0:
                        res_dict[target_indexs[0]]['para_text'] = ", ".join(target_texts)
                    res_dict = list(filter(lambda x: res_dict.index(x) not in target_indexs[1:], res_dict))
                    
        merged_dict = {}
        for item in res_dict:
            bullet_id = item['srpe_dev_doc_remark_id']
            if bullet_id not in merged_dict:
                merged_dict[bullet_id] = item
                merged_dict[bullet_id]['para_text'] = [item['para_text']]
                merged_dict[bullet_id]['table_list'] = [item['table_list']]
            else:
                merged_dict[bullet_id]['para_text'].append(item['para_text'])
                merged_dict[bullet_id]['table_list'].append(item['table_list'])

        if (len(res_dict) > 0) and res_dict[0]['dev_id'] != 7306:
            for item in merged_dict.values():
                item['para_text'] = ' '.join(item['para_text'])
                item['table_list'] = [x for x in item['table_list'] if x is not None]
                item['table_list'] = ','.join(item['table_list'])

            merged_list = list(merged_dict.values())
            target_texts = '「新春」優惠 "Lunar New Year" Benefit'
            target_bullet_id = [d['bullet_id'] for d in merged_list if d['para_text'].startswith(target_texts)]
            
            if len(target_bullet_id) != 0:
                for index, item in enumerate(merged_list):
                    if item['bullet_id'].startswith(target_bullet_id[-1]):
                        item['para_text'] = ','.join([target_texts, item['para_text']])
        
            
            
        else:
            for item in merged_dict.values():
                item['para_text'] = '\n'.join(item['para_text'])
                item['table_list'] = [x for x in item['table_list'] if x is not None]
                item['table_list'] = ','.join(item['table_list'])
            merged_list = list(merged_dict.values())
            
        return merged_list
    
    def fetch_reg_remark(self):
        query = f"""
            SELECT DOC_TYPE, SECTION_TYPE, INFO_ID, DEV_ID, SALES_MANAGER, REGEX_CODE, REGEX, PRICE_BASED, PRICE_DEDUCT_FACTOR, VALUE_BASED
            FROM {TABLE_SRPE_DEV_REGEX}
            WHERE SECTION_TYPE = '{SECTION_TYPE_REMARK}' AND DOC_TYPE = '{DOC_TYPE_TRANSACTIONS}'
            ORDER BY REGEX_CODE
            """
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
    
        res_dict = []            
        for obj in rs_dict:
            res_dict.append(dict(obj))
               
        return res_dict

    def upload_remark_info(self, remark_info_items, remark_info_orm_class, remark_orm_class, remark_table_orm_class, srpe_dev_doc_ids):
        func_name = sys._getframe().f_code.co_name
        Session = sessionmaker(bind=self.engine)
        session = Session()
        try:    
            # self.logger.info("Delete previous records first")
            for srpe_dev_doc_id in srpe_dev_doc_ids:
                subquery = select(remark_orm_class.srpe_dev_doc_remark_id).where(remark_orm_class.srpe_dev_doc_id == srpe_dev_doc_id)
                delete_old_record_remark = delete(remark_info_orm_class).where(remark_info_orm_class.srpe_dev_doc_remark_id.in_(subquery))
                delete_old_record_remark_info_unit = delete(remark_table_orm_class).where(remark_table_orm_class.srpe_dev_doc_remark_id.in_(subquery))
                session.execute(delete_old_record_remark)  
                session.execute(delete_old_record_remark_info_unit)  
                
            # self.logger.info("Start Uploading Record to DB")
            for index in range(len(remark_info_items)):              
                remark_data = remark_info_items[index]
                remark_info = remark_info_orm_class(**remark_data)
                session.add(remark_info)
            session.commit()
            srpe_dev_doc_remark_info_id = remark_info.srpe_dev_doc_remark_info_id
            # self.logger.info("Finish Uploading")
            
            return srpe_dev_doc_remark_info_id
        
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
            
        finally:
            session.close() 
    
    def mark_reg_tran_active(self, spre_dev_doc_id, dev_id):
        func_name = sys._getframe().f_code.co_name
        with self.engine.connect() as connection:
            stmt = sql.text(f'select srpe_dev_doc_id from {VIEW_SRPE_DEV_DOC_RT_LATEST_V} where dev_id={dev_id}')
            latest_srpe_dev_doc_id = connection.execute(stmt).scalar() 
            logger.info(f'latest dev_doc_id [{latest_srpe_dev_doc_id}] for dev_id [{dev_id}] vs existing dev_doc_id [{spre_dev_doc_id}]')
            
        # if current record is latest record, mark latest record as A and history record as D for previous active record for same dev_id            
        sql_text = f"select file_conv_status_part1, file_conv_status_part2, file_conv_status_part3 from {TABLE_SRPE_DEV_DOC} where srpe_dev_doc_id={spre_dev_doc_id}"
        rs = self.query_to_dict(sql_text)
        convert_complete = (rs[0]['file_conv_status_part1'] == FILE_CONV_STATUS_COMPLETE and 
            rs[0]['file_conv_status_part2'] == FILE_CONV_STATUS_COMPLETE and rs[0]['file_conv_status_part3'] == FILE_CONV_STATUS_COMPLETE)

        if not convert_complete:
            self.logger.error(f"File Conversion in Part1/2/3={rs[0]['file_conv_status_part1']}/{rs[0]['file_conv_status_part2']}/{rs[0]['file_conv_status_part3']}. Not mark active for spre_dev_doc_id={spre_dev_doc_id}")
        
        if (convert_complete) and (latest_srpe_dev_doc_id == spre_dev_doc_id):             
            Session = sessionmaker(bind=self.engine)
            session = Session()
            try:
                # mark historical record status deleted
                stmt = (
                    update(SrpeDevDoc)
                    .where(
                        SrpeDevDoc.dev_id==dev_id,
                        SrpeDevDoc.doc_type == DOC_TYPE_TRANSACTIONS,
                        SrpeDevDoc.srpe_dev_doc_id != spre_dev_doc_id,
                        SrpeDevDoc.rec_status != REC_STATUS_DELETED,
                    )
                    .values(rec_status = REC_STATUS_DELETED)
                )
                session.execute(stmt)            
                self.logger.info(f'mark historical record deleted for dev_id={dev_id} deleted')
                # mark existing record status active
                stmt = (
                    update(SrpeDevDoc)
                    .where(
                        SrpeDevDoc.srpe_dev_doc_id == spre_dev_doc_id
                    )
                    .values(rec_status = REC_STATUS_ACTIVE)
                )
                session.execute(stmt)
                self.logger.info(f'mark existing record active for spre_dev_doc_id={spre_dev_doc_id}, dev_id={dev_id}')
                session.commit()
                 
            except Exception as err:
                self.logger.error(f'{func_name}: Error: {err}')
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                session.rollback()
                
            finally:
                session.close() 
        else:
            logger.info(f'Not update rec_status of existing dev_doc_id [{spre_dev_doc_id}] because it is NOT latest record or completed record')

    def query_to_dict(self, sql_stmt):
        stmt = sql.text(sql_stmt)
        self.logger.info(f'start query: {sql_stmt}')
        with self.engine.connect() as connection:
            rs = connection.execute(stmt)
            rs_dict = rs.mappings().all()

        self.logger.info(f'complete query')            
        res_dict = []            
        for obj in rs_dict:
            res_dict.append(dict(obj))
        return res_dict  
                
    def get_dev_phase_name_en(self, dev_id):
        func_name = sys._getframe().f_code.co_name
        result = None
        with self.engine.connect() as connection:
            stmt = sql.text(f"select dev_phase_name_en from {VIEW_SRPE_DEV_DESC_V} where dev_id = {dev_id}")
            result = connection.execute(stmt).scalar() 
            
        return result

    def delete_srpe_dev_price_list_unit(self, srpe_dev_doc_id):
        func_name = sys._getframe().f_code.co_name

        Session = sessionmaker(bind=self.engine)
        session = Session()
        
        try:
            delete_srpe_dev_price_list_unit_item = delete(SrpeDevPriceListUnit).where(SrpeDevPriceListUnit.srpe_dev_doc_id == srpe_dev_doc_id)
            session.execute(delete_srpe_dev_price_list_unit_item)
            session.commit()
            self.logger.info(f"Finish delete existing SrpeDevPriceListUnit for srpe_dev_doc_id={srpe_dev_doc_id}")
        
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
            session.close()   
            return False
        finally:
            session.close()   
            
        return True                      
    
    def housekeep_rt_data(self, dev_id):
        func_name = sys._getframe().f_code.co_name
        
        no_of_copies = self.connect_config['housekeep']['keep_rt_max_recs']
        sql_text = f"""
select t2.* from (
    select rownum as row_id, t1.*
    from (  
        select *  from SRPE_DEV_DOC_DESC_V  
        where dev_id={dev_id} and doc_type='{DOC_TYPE_TRANSACTIONS}' and rec_status not in ('A', 'H')
        order by srpe_dev_doc_id desc
    ) t1
) t2
where t2.row_id > {no_of_copies}            
        """
        
        recs_to_delete = self.query_to_dict(sql_text)
                
        for rec in recs_to_delete:
            try:
                Session = sessionmaker(bind=self.engine)
                session = Session()
                items_to_delete = session.query(SrpeDevRegTranUnit).filter(SrpeDevRegTranUnit.srpe_dev_doc_id.in_([rec['srpe_dev_doc_id']])).all()
                for del_item in items_to_delete:
                    session.delete(del_item)                

                items_to_delete = session.query(SrpeDevDocRemark).filter(SrpeDevDocRemark.srpe_dev_doc_id.in_([rec['srpe_dev_doc_id']])).all()
                for del_item in items_to_delete:
                    session.delete(del_item)                

                session.commit()

            except Exception as err:
                self.logger.error(f'{func_name}: Error: {err}')
                self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
                session.rollback()
            finally:
                session.close()
                session = None               
    
    def generate_remark_bullet_info_agg(self, srpe_dev_doc_id=None):
        # """
        # 1) Aggreate the data and escalate data in upper bullet level \n
        # 2) Filter out info captured between invalid value range (e.g. cash rebate !> 50%)
        # """
        
        func_name = sys._getframe().f_code.co_name
        
        try:
            Session = sessionmaker(bind=self.engine)
            session = Session()
        
            sql_text_doc_id = ''
            if srpe_dev_doc_id is not None:
                sql_text_doc_id = f'and srpe_dev_doc_id={srpe_dev_doc_id}'
                
            # update remark title FOR Discount offer Rebate Benefit
            sql_text = f"""
merge into {TABLE_SRPE_DEV_DOC_REMARK} target
using (
select SRPE_DEV_DOC_REMARK_ID, para_text_short  from 
{VIEW_SRPE_DEV_DOC_REMARK_PARA_1ST_LINE_DESC_V }
where doc_type='{DOC_TYPE_TRANSACTIONS}'
and para_text not like '%ayment%'
and REGEXP_like(para_text, '(iscount|ffer|enefit|ember|ebate|ffer|oucher)') {sql_text_doc_id}
)
src
on (src.SRPE_DEV_DOC_REMARK_ID=target.SRPE_DEV_DOC_REMARK_ID)
when matched then 
    update set title=extract_benefit_keywords(src.para_text_short), update_at = current_timestamp   
            """

            session.execute(sql.text(sql_text)) 
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
            session.commit()
            
            sql_text = f"""
merge into {TABLE_SRPE_DEV_DOC_REMARK} target
using (
select SRPE_DEV_DOC_REMARK_ID, para_text_short from 
{VIEW_SRPE_DEV_DOC_REMARK_PARA_1ST_LINE_EN_DESC_V }
where doc_type='{DOC_TYPE_TRANSACTIONS}' and title is null
and para_text not like '%ayment%'
and REGEXP_like(para_text, '(iscount|ffer|enefit|ember|ebate|ffer|oucher)') {sql_text_doc_id}
)
src
on (src.SRPE_DEV_DOC_REMARK_ID=target.SRPE_DEV_DOC_REMARK_ID)
when matched then 
    update set title=extract_benefit_keywords(src.para_text_short), update_at = current_timestamp   
            """

            session.execute(sql.text(sql_text)) 
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
            session.commit()            

            # mark unique record for cash rebate before aggregate the data to upper level
            # first record row_num 1 and use row_num > 1 to other record which is not the greatest value
            
            sql_text = f"""
    merge into {TABLE_SRPE_DEV_DOC_REMARK_INFO} target
    using(
        select t1.srpe_dev_doc_remark_info_id, t1.dev_id, t1.dev_phase_name_en, t1.srpe_dev_doc_id, t1.info_text, t1.info_id,
            row_number() over (partition by t1.srpe_dev_doc_id, t1.info_text, t1.info_id order by t1.srpe_dev_doc_id, t1.info_text, t1.info_id, t1.info_value desc) as row_num,
            t1.info_value
        from {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} t1
        inner join
        (
        select dev_id, dev_phase_name_en, srpe_dev_doc_id, info_text, info_id, count(*) as rec_cnt from SRPE_DEV_DOC_REMARK_INFO_DESC_V
        where info_id='cash_rebate'
        and rec_status='{REC_STATUS_ACTIVE}' {sql_text_doc_id}
        group by dev_id, dev_phase_name_en, srpe_dev_doc_id, info_text, info_id
        having count(*) > 1
        ) t2 on t1.srpe_dev_doc_id=t2.srpe_dev_doc_id and t1.info_text=t2.info_text and t1.info_id=t2.info_id
    ) src on (src.srpe_dev_doc_remark_info_id=target.srpe_dev_doc_remark_info_id and src.row_num > 1)
    when matched then 
        update set rec_status='{REC_STATUS_SUSPENDED}'
            """        
            session.execute(sql.text(sql_text))
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
            session.commit()            
            self.logger.info(f'{func_name}: commit')              
                
            sql_text = f"delete from {TABLE_SRPE_DEV_DOC_REMARK_BULLET_INFO_AGG} "
            if srpe_dev_doc_id is not None:
                sql_text += f'where srpe_dev_doc_id={srpe_dev_doc_id}'

            session.execute(sql.text(sql_text))
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
            
            if srpe_dev_doc_id is not None:
                sql_text_doc_id = f'and t1.srpe_dev_doc_id={srpe_dev_doc_id}'
            
            # mark record suspended for invalid cash rebate percent
            sql_text = f"""update {TABLE_SRPE_DEV_DOC_REMARK_INFO} t1 
    set rec_status='{REC_STATUS_SUSPENDED}' 
    where srpe_dev_doc_remark_info_id in (
        select srpe_dev_doc_remark_info_id from {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} t1 
        where info_id='cash_rebate' and value_based='percent' and info_value > 50 and rec_status='A' {sql_text_doc_id}
    )
                        """
            session.execute(sql.text(sql_text)) 
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
                                  
            sql_text_header = f"""insert into {TABLE_SRPE_DEV_DOC_REMARK_BULLET_INFO_AGG} (
    srpe_dev_doc_id, info_text, info_id, info_sup_text, 
    info_value, info_value_text,
    value_based, price_based, price_deduct_factor,
    date_from, date_to,    
    bullet_id, 
    srpe_dev_doc_remark_id,
    srpe_dev_doc_remark_info_id,
    regex_code,
    update_by ) """    
            sql_text = sql_text_header + f"""
select t1.srpe_dev_doc_id, t1.bullet_id as info_text, t1.info_id, t1.info_sup_text,
    t1.info_value, t1.info_value_text, 
    t1.value_based, t1.price_based, t1.price_deduct_factor,
    t2.date_from, t2.date_to,
    min( t1.info_text) as bullet_id,
    min( t1.srpe_dev_doc_remark_id) as srpe_dev_doc_remark_id,
    min( t1.srpe_dev_doc_remark_info_id) as srpe_dev_doc_remark_info_id,
    min( t1.regex_code) as regex_code,
    '{os.getlogin()}' as update_by
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_WITH_DOC_ID_N_RELATED_V} t1
inner join {TABLE_SRPE_DEV_DOC_REMARK} t2 on t1.srpe_dev_doc_remark_id=t2.srpe_dev_doc_remark_id
where t1.rec_status='{REC_STATUS_ACTIVE}' {sql_text_doc_id}
and t1.info_id not in ('stamp_duty', 'other_im_discount', 'payment_discount')
"""
               
            sql_text += """group by  t1.srpe_dev_doc_id, t1.dev_id, t1.bullet_id, t1.info_id, t1.info_sup_text,
    t1.info_id_ex, t1.info_value, t1.info_value_text, 
    t1.value_based, t1.price_based, t1.price_deduct_factor, 
    t2.date_from, t2.date_to
            """
            session.execute(sql.text(sql_text))
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
            
            sql_text = sql_text_header + f"""
select t1.srpe_dev_doc_id, t1.bullet_id as info_text, t1.info_id, t1.info_sup_text,
    t1.info_value, t1.info_value_text, 
    t1.value_based, t1.price_based, t1.price_deduct_factor,
    t2.date_from, t2.date_to,
    t1.info_text as bullet_id,
    t1.srpe_dev_doc_remark_id,
    t1.srpe_dev_doc_remark_info_id,
    t1.regex_code,
    '{os.getlogin()}' as update_by
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_WITH_DOC_ID_N_RELATED_V} t1
inner join {TABLE_SRPE_DEV_DOC_REMARK} t2 on t1.srpe_dev_doc_remark_id=t2.srpe_dev_doc_remark_id
where t1.rec_status='{REC_STATUS_ACTIVE}' {sql_text_doc_id}
and t1.info_id in ('stamp_duty', 'other_im_discount', 'payment_discount')
"""

            session.execute(sql.text(sql_text))            
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
            
            session.commit()
            self.logger.info(f'{func_name}: commit')              
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}, sql = {sql_text}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
        finally:
            session.close()
            session = None           
            

    def generate_remark_agg_info_for_price_list(self, srpe_dev_doc_id=None):
        # """
        # 1) Aggreate the data and escalate data in upper bullet level \n
        # 2) Filter out info captured between invalid value range (e.g. cash rebate !> 50%)
        # """
        
        func_name = sys._getframe().f_code.co_name
        
        try:
            Session = sessionmaker(bind=self.engine)
            session = Session()
        
            sql_texts = []
            sql_text_doc_id = ''
            if srpe_dev_doc_id is not None:
                sql_text_doc_id = f'and srpe_dev_doc_id={srpe_dev_doc_id}'
                
            # reset cash_rebate_club temporarily                
            sql_text = f"""
    merge into {TABLE_SRPE_DEV_DOC_REMARK_INFO} target
    using (select srpe_dev_doc_remark_info_id from {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} where info_id = 'cash_rebate' and info_sup_text='club' {sql_text_doc_id} 
        ) src 
        on (src.srpe_dev_doc_remark_info_id=target.srpe_dev_doc_remark_info_id)
    when matched then 
        update set info_sup_text=null, update_at=CURRENT_TIMESTAMP
            """            
            session.execute(sql.text(sql_text)) 
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
            session.commit()            
                        
            # mark unique record for cash rebate before aggregate the data to upper level
            # first record row_num 1 and use row_num > 1 to other record which is not the greatest value
            # use srpe_dev_doc_remark_id instead of info_text for group as group by info_text not unique for paragraph 
            # not include cash_rebate_unit for marking suspend for CETUS‧SQUARE MILE/利奧坊．凱岸/6Q

            sql_text = f"""
    merge into {TABLE_SRPE_DEV_DOC_REMARK_INFO} target
    using(
        select t1.srpe_dev_doc_remark_info_id, t1.dev_id, t1.dev_phase_name_en, t1.srpe_dev_doc_id, t1.srpe_dev_doc_remark_id, t1.info_id, t1.info_sup_text,
            row_number() over (partition by t1.srpe_dev_doc_id, t1.srpe_dev_doc_remark_id, t1.info_id, t1.info_sup_text order by t1.srpe_dev_doc_id, t1.srpe_dev_doc_remark_id, t1.info_id, t1.info_sup_text, t1.info_value desc) as row_num,
            t1.info_value
        from {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} t1
        inner join
        (
        select dev_id, dev_phase_name_en, srpe_dev_doc_id, srpe_dev_doc_remark_id, info_id, count(*) as rec_cnt from SRPE_DEV_DOC_REMARK_INFO_DESC_V
        where info_id in ('cash_rebate')
        and rec_status='{REC_STATUS_ACTIVE}' {sql_text_doc_id}
        group by dev_id, dev_phase_name_en, srpe_dev_doc_id, srpe_dev_doc_remark_id, info_id
        having count(*) > 1
        ) t2 on t1.srpe_dev_doc_id=t2.srpe_dev_doc_id and t1.srpe_dev_doc_remark_id=t2.srpe_dev_doc_remark_id and t1.info_id=t2.info_id
    ) src on (src.srpe_dev_doc_remark_info_id=target.srpe_dev_doc_remark_info_id and src.row_num > 1)
    when matched then 
        update set rec_status='{REC_STATUS_SUSPENDED}'
            """
            
            sql_texts.append(sql_text)    

            # filter out cash rebate in percent which is abnormal after first filtering
            sql_text = f"""
    merge into {TABLE_SRPE_DEV_DOC_REMARK_INFO} target
    using(
        select dev_id, dev_phase_name_en, srpe_dev_doc_id, srpe_dev_doc_remark_info_id, info_text, info_id, info_value from SRPE_DEV_DOC_REMARK_INFO_DESC_V
        where info_id in ('cash_rebate','cash_rebate_unit') and value_based='percent' and info_value > 70 and doc_type='{DOC_TYPE_PRICE_LIST}'
        and rec_status='{REC_STATUS_ACTIVE}' {sql_text_doc_id}                
    ) src on (src.srpe_dev_doc_remark_info_id=target.srpe_dev_doc_remark_info_id)
    when matched then 
        update set rec_status='{REC_STATUS_SUSPENDED}'
            """
            
            sql_texts.append(sql_text)    
                                    
            sql_text_doc_id = ''
            if srpe_dev_doc_id is not None:
                sql_text_doc_id = f'where srpe_dev_doc_id={srpe_dev_doc_id}'
                     
            # delete existing mapping r
            sql_text = f"delete from {TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT_MAP} {sql_text_doc_id}"          
            sql_texts.append(sql_text)    
                        
            # create mapping between specific_condition for their unit to info id generated
            # use unit_count_org for filtering as original unit count
            # for case without empty condition, use 0 (e.g. nvl(cond_id,0)) to join
            sql_text = f"""
insert into {TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT_MAP}(srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_info_id_w_unit, srpe_dev_doc_id, update_by)
select t2.srpe_dev_doc_remark_info_id, t1.srpe_dev_doc_remark_info_id, t2.srpe_dev_doc_id, '{os.getlogin()}' from 
(
select srpe_dev_doc_remark_info_id , srpe_dev_doc_remark_id, cond_id, unit_count from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V} 
where info_id in ('specific_condition','specific_condition_na') and unit_count_org > 0 and rec_status='{REC_STATUS_ACTIVE}'
) t1
inner join 
(
select * from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V} 
where info_id not in ('specific_condition','specific_condition_na','cash_rebate_unit') and unit_count_org = 0 and rec_status='{REC_STATUS_ACTIVE}'
) t2 on t1.srpe_dev_doc_remark_id=t2.srpe_dev_doc_remark_id and nvl(t1.cond_id,0)=nvl(t2.cond_id,0)
{sql_text_doc_id}
order by t1.srpe_dev_doc_remark_id, t1.srpe_dev_doc_remark_info_id
            """
            
            sql_texts.append(sql_text)      
  
            sql_text_doc_id = ''
            if srpe_dev_doc_id is not None:
                sql_text_doc_id = f'and srpe_dev_doc_id={srpe_dev_doc_id}'
                                        
            # create dummy mapping for info it with unit mapping already           
            sql_text = f"""
insert into {TABLE_SRPE_DEV_DOC_REMARK_INFO_UNIT_MAP}(srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_info_id_w_unit, srpe_dev_doc_id, update_by)
select srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_info_id, srpe_dev_doc_id, '{os.getlogin()}' from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V} 
where info_id not in ('specific_condition','specific_condition_na') and unit_count_org > 0 and rec_status='{REC_STATUS_ACTIVE}'
{sql_text_doc_id}
            """
            sql_texts.append(sql_text)    

            for sql_text in sql_texts:                  
                session.execute(sql.text(sql_text))
                self.logger.info(f'{func_name}: sql done\n{sql_text}')

            session.commit()            
            self.logger.info(f'{func_name}: commit')              

        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}, sql = {sql_text}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
        finally:
            session.close()
            session = None          
            
    def get_previous_rt_page2_last_page(self, dev_id):
        sql_text = f"""
select doc_part_2_last_page from {TABLE_SRPE_DEV_DOC} 
where dev_id = {dev_id} and doc_type='{DOC_TYPE_TRANSACTIONS}' and doc_part_2_last_page is not null 
order by 1 desc fetch first 1 rows only        
"""        

        result = None
        with self.engine.connect() as connection:
            result = connection.execute(sql.text(sql_text)).scalar() 
            
        return result
    
    def fetch_remarks_price_list(self, batch_id, dev_ids,doc_ids):   
        
        filter_dev_ids = ''
        filter_doc_ids = ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f' and dd.dev_id in ({dev_ids})' 
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and dd.srpe_dev_doc_id in ({doc_ids})'
            
        query = f"""
                SELECT dd.DEV_ID || '/' || dd.DOC_TYPE || '/' || dd.FILE_NAME AS FILE_PATH, nested_table.SRPE_DEV_DOC_ID, dd.DEV_ID, rd.SALES_MANAGER, dd.SRPE_DEV_DOC_ID,
                       rd.BULLET_ID, rd.BULLET_TEXT, dd.REVISION_DATE, rd.REGEX_CODE, rd.DATA_TYPE_REGEX_CODE, rd.PARA_TEXT, rd.SRPE_DEV_DOC_REMARK_ID, 
                       rd.TABLE_LIST, rd.DATA_TYPE, rd.PAYMENT_TERM, rd.SRPE_DEV_DOC_REMARK_PARA_ID, rd.PARENT_SRPE_DEV_DOC_REMARK_ID, rd.PARA_TEXT, rd.PARA_JOIN_TEXT,
                       rd.LINE_NO
                FROM {TABLE_SRPE_DEV_DOC} dd
                INNER JOIN (
                    SELECT *
                    FROM {TABLE_SRPE_BATCH} b
                    INNER JOIN {TABLE_SRPE_BATCH_DEV_DOC} bdd ON b.srpe_batch_id = bdd.srpe_batch_id
                    WHERE b.srpe_batch_id IN {batch_id} 
                ) nested_table ON dd.SRPE_DEV_DOC_ID = nested_table.SRPE_DEV_DOC_ID
                INNER JOIN (
                    SELECT t1.BULLET_ID, t1.BULLET_TEXT, t1.REGEX_CODE, t1.DATA_TYPE_REGEX_CODE, t1.SALES_MANAGER, t1.SRPE_DEV_DOC_REMARK_PARA_ID, t1.PARENT_SRPE_DEV_DOC_REMARK_ID,
                           t1.SRPE_DEV_DOC_REMARK_ID, t1.TABLE_LIST, t1.DATA_TYPE, t1.PAYMENT_TERM, t1.SRPE_DEV_DOC_ID, t1.PARA_TEXT_SUP AS PARA_TEXT, 
                           t2.PARA_JOIN_TEXT, t1.LINE_NO
                    FROM {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V} t1
                    INNER JOIN {VIEW_SRPE_DEV_DOC_REMARK_DESC_V} t2 ON t1.SRPE_DEV_DOC_REMARK_ID = t2.SRPE_DEV_DOC_REMARK_ID
                    ORDER BY t1.LINE_NO
                ) rd ON dd.SRPE_DEV_DOC_ID = rd.SRPE_DEV_DOC_ID
                
                WHERE rd.BULLET_ID IS NOT NULL AND rd.PARA_TEXT IS NOT NULL AND rd.REGEX_CODE IS NOT NULL AND dd.DOC_TYPE = '{DOC_TYPE_PRICE_LIST}' {filter_dev_ids} {filter_doc_ids}
                ORDER BY dd.REVISION_DATE desc, rd.SRPE_DEV_DOC_REMARK_PARA_ID
        """
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
        
        res_dict = []            
        for obj in rs_dict:
            res_dict.append(dict(obj))
        
        target_bullet_id = None
        for index, item in enumerate(res_dict):
            if item['para_join_text']:
                delete_index = [idx for idx, d in enumerate(res_dict) if d['parent_srpe_dev_doc_remark_id'] == item['srpe_dev_doc_remark_id']]
                delete_index.sort(reverse=True)
                for idx in delete_index:
                    del res_dict[idx] 
                    
        for index, item in enumerate(res_dict):
            if 'stamp duty subsidy' in item['para_text'].lower():
                target_bullet_id = item['bullet_id']
                target_texts = [d['para_text'] for d in res_dict if d['bullet_id'].startswith(target_bullet_id)]
                if target_texts:
                    target_indexs = [index for index, dictionary in enumerate(res_dict) if dictionary['bullet_id'].startswith(target_bullet_id)]
                    if len(target_indexs) != 0:
                        res_dict[target_indexs[0]]['para_text'] = ", ".join(target_texts)
                    res_dict = list(filter(lambda x: res_dict.index(x) not in target_indexs[1:], res_dict))
            
            if item['dev_id'] == 7585:
                towers = [t.split('(')[1].split(')')[0] for t in re.findall(r'^Tower \d+\(\d+[A-B]?\)', item['para_text'])]
                if len(towers) != 0:
                    updated_value = split_unit_info_by_tower(item['para_text'])
                    item.update({'para_text': updated_value})
            
            if item['dev_id'] == 8666:
                tower_name, *unit_descriptions = item['para_text'].split(': ')
                is_tower = re.search(r'Tower \d+', tower_name)
                if is_tower:
                    updated_value = add_back_tower_name(item['para_text'])
                    item.update({'para_text': updated_value})
                    
            if item['dev_id'] == 4025:
                item['para_text'] =  rephrase_sentence(item['para_text']) if rephrase_sentence(item['para_text']) else item['para_text']
                
            if item['dev_id'] == 7985:
                item['para_text'] = rephrase_sentence_2(item['para_text']) if rephrase_sentence_2(item['para_text']) else item['para_text']
            
            if item['dev_id'] in [5385,8165, 8345]:
                item['para_text'] = rephrase_sentence_3(item['para_text']) if rephrase_sentence_3(item['para_text']) else item['para_text']
                item['para_text'] = item['para_text'].replace('Unit Unit', 'Unit')
            
            if item['sales_manager'] in  ['HENDERSON', 'EASYKNIT', 'CHEUNG KONG', 'CHINA OVERSEAS', 'COUNTRY GARDEN',
                                          'WHEELOCK']:
                only_app_patterns = [r'^Purchaser who selects the payment plan specified',
                                     r'^The Purchaser who chooses payment method',
                                     r'.*?the Purchaser (?:adopts|chooses).*?',
                                     r'.*?For the Purchaser(s) who purchase.*?',
                                     r'.*?For each [a-z]{3,5}-bedroom residential property purchased.*?',
                                     r'^For each residential.*?',
                                     r'.*?Any purchaser who purchases any specified residential property in this price list with a salable area of.*?',
                                     r'.*?Purchaser of a [0-9]-Bedroom residential.*?',
                                     r'.*?For each specified residential property.*?',
                                     r'.*?If the Purchaser signs the PASP to purchase any \d-bedroom.*?']
                for pattern in only_app_patterns:
                    match = re.search(pattern, item['para_text'], re.IGNORECASE)
                    if match:
                        item['para_text'] = 'Only applicable to ' + item['para_text']
                        break
            

            
            if item['sales_manager'] in ['CHINACHEM', 'COUNTRY GARDEN']:
                item['para_text'] = item['para_text'].replace('Applicable to', 'Only applicable to')
                                
            if item['dev_id'] in [7227,9385,7306,9445] and re.search(r'^An extra [0-9\.]{1,}% discount from the Price;', item['para_text']):
                item.update({'operation_pair_id':index})
                current_level_id = re.findall('\((.*)\)', item['bullet_text'])[0]
                parent_level_id = re.findall(f"(.*)\({current_level_id}\)",item['bullet_id'])[0]
                pair_id = parent_level_id + '(' + str(int(current_level_id) + 1) + ')'
                for d in res_dict:
                    if d['bullet_id'] == pair_id:
                        d.update({'operation_pair_id':index})
            
            if item['dev_id'] in [9145] and re.search(r'^Rental Subsidy Cash Rebate', item['para_text']):
                item.update({'operation_pair_id':index})
                current_level_id = re.findall('\((.*)\)', item['bullet_text'])[0]
                parent_level_id = re.findall(f"(.*)\({current_level_id}\)",item['bullet_id'])[0]
                pair_id = parent_level_id + '(' + str(int(current_level_id) + 1) + ')'
                for d in res_dict:
                    if d['bullet_id'] == pair_id:
                        d.update({'operation_pair_id':index})
            
            # if item['dev_id'] in [9205] and re.search(r'does not choose.*?is entitled', item['para_text']):
            #     item.update({'operation_pair_id':index})
            #     if item['para_text'] and not item['para_join_text']:
            #         pair_bullet_id = re.findall(r'set out in paragraph (.*?)\.',item['para_text'])[0]
            #     else:
            #         pair_bullet_id = re.findall(r'set out in paragraph (.*?)\.',item['para_join_text'])[0]
                    
            #     pair_bullet_id = pair_bullet_id.replace('(','\(').replace(')','\)')
            #     pair_bullet_id_child_list = []
            #     for d in res_dict:
            #         if d['bullet_id'] == item['bullet_id']:
            #             d.update({'operation_pair_id':index})
            #         pair_bullet_id_child = re.findall(f"{pair_bullet_id}.*", d['bullet_id'])
            #         if len(pair_bullet_id_child) != 0:
            #             pair_bullet_id_child_list.append(pair_bullet_id_child[0])
            #             pair_bullet_id_child_list = list(set(pair_bullet_id_child_list))

            #         if d['bullet_id'] in pair_bullet_id_child_list:
            #             d.update({'operation_pair_id':index})
            
            # if item['dev_id'] in [8565] and re.search(r'does not choose.*?is entitled', item['para_join_text'] if item['para_join_text'] else item['para_text']):
            #     item.update({'operation_pair_id':index})
            #     if item['para_text'] and not item['para_join_text']:
            #         pair_bullet_id = re.findall(r'set out in paragraph (.*?\.)',item['para_text'])[0]
            #     else:
            #         pair_bullet_id = re.findall(r'set out in paragraph (.*?\.)',item['para_join_text'])[0]
                    
            #     for d in res_dict:
            #         if d['bullet_id'] == pair_bullet_id:
            #             d.update({'operation_pair_id':index})
                
        merged_dict = {}
        for index, item in enumerate(res_dict):
            bullet_id = item['srpe_dev_doc_remark_id']
            if not item['regex_code'].startswith('PARA_BPP'):
                data_type_regex_code = None
                if bullet_id not in merged_dict:
                    merged_dict[bullet_id] = item
                    if item['data_type_regex_code'] is not None:
                        data_type_regex_code = item['data_type_regex_code']
                    merged_dict[bullet_id]['para_text'] = [item['para_text']]
                    merged_dict[bullet_id]['data_type_regex_code'] = data_type_regex_code
                    
                else:
                    if item['data_type_regex_code'] is not None:
                        data_type_regex_code = item['data_type_regex_code']
                    merged_dict[bullet_id]['para_text'].append(item['para_text'])
                    if merged_dict[bullet_id]['data_type_regex_code'] is None:
                        merged_dict[bullet_id]['data_type_regex_code'] = data_type_regex_code

            else:
                res = cld2.detect(item['para_text'])
                for x in res[2]:
                    if (x[1] != 'un' or item['line_no'] < 4) and x[1] != 'zh-Hant' and '*' not in item['para_text'] and ('Payment Plan' in item['para_text'] 
                                                                                                or 'Payment Method' in item['para_text'] 
                                                                                                or 'Terms of Payment' in item['para_text'] 
                                                                                                or 'Mortgage Method' in item['para_text'] 
                                                                                                or 'Mortgage Plan' in item['para_text']
                                                                                                or 'Regular Payment' in item['para_text']
                                                                                                or 'Payment' in item['para_text']
                                                                                                or 'Incentive Plan' in item['para_text']
                                                                                                ):
                        keywords = ['the benefit is only applicable', 'this discount is only applicable', 'consent to assign']
                        if not any(keyword in str(item['para_text'].lower()) for keyword in keywords):
                            if item['data_type_regex_code'] is not None:
                                data_type_regex_code = item['data_type_regex_code']
                            merged_dict[bullet_id] = item
                            merged_dict[bullet_id]['para_text'] = [item['para_text']]
                            merged_dict[bullet_id]['data_type_regex_code'] = data_type_regex_code
                        break
                            
                    if (x[1] != 'un' or item['line_no'] < 4) and x[1] != 'zh-Hant' and ('applicable' in str(item['para_text']).lower() or 'available' in str(item['para_text']).lower()) and 'payment plan' not in str(item['para_text']).lower():
                        if bullet_id in merged_dict:
                            if item['data_type_regex_code'] is not None:
                                data_type_regex_code = item['data_type_regex_code']
                            merged_dict[bullet_id]['para_text'].append(item['para_text'])
                            merged_dict[bullet_id]['data_type_regex_code'] = data_type_regex_code
                        else:
                            merged_dict[bullet_id] = item
                            merged_dict[bullet_id]['para_text'] = [item['para_text']]
                        
                        break
                            
                    if (x[1] != 'un' or item['line_no'] < 4) and x[1] != 'zh-Hant' and 'this payment plan is only applicable' in str(item['para_text']).lower():
                        if bullet_id in merged_dict:
                            if item['data_type_regex_code'] is not None:
                                data_type_regex_code = item['data_type_regex_code']
                            merged_dict[bullet_id]['para_text'].append(item['para_text'])
                            merged_dict[bullet_id]['data_type_regex_code'] = data_type_regex_code
                        break
                    
                if item['data_type'] == 'list':
                    if bullet_id in merged_dict:
                        if item['data_type_regex_code'] is not None:
                            data_type_regex_code = item['data_type_regex_code']
                        merged_dict[bullet_id]['para_text'].append(item['para_text'])
                        merged_dict[bullet_id]['data_type_regex_code'] = data_type_regex_code
                                
        for item in merged_dict.values():
            item['para_text'] = ' '.join(item['para_text'])
                            
        merged_list = list(merged_dict.values())
        
        target_texts_merged = '「新春」優惠 "Lunar New Year" Benefit'
        target_bullet_id_merged = [d['bullet_id'] for d in merged_list if d['para_text'].startswith(target_texts_merged)]
        
        if len(target_bullet_id_merged) != 0:
            for index, item in enumerate(merged_list):
                if item['bullet_id'].startswith(target_bullet_id_merged[-1]):
                    item['para_text'] = ','.join([target_texts_merged, item['para_text']])
        
        target_texts_merged = '「冬季現金回贈」優惠 "Winter Cash Rebate" Benefit'
        target_bullet_id_merged = [d['bullet_id'] for d in merged_list if d['para_text'].startswith(target_texts_merged)]
        
        if len(target_bullet_id_merged) != 0:
            for index, item in enumerate(merged_list):
                if item['bullet_id'].startswith(target_bullet_id_merged[-1]):
                    item['para_text'] = ','.join([target_texts_merged, item['para_text']])
                    
                    
        # target_texts_drop = '「特別對消回贈」優惠'
        # target_bullet_id_drop = [d['srpe_dev_doc_remark_id'] for d in merged_list if d['para_text'].startswith(target_texts_drop)]
        # if len(target_bullet_id_drop) != 0:
        #     merged_list = [d for d in merged_list if d['srpe_dev_doc_remark_id'] not in target_bullet_id_drop]
            
        # target_texts_drop = 'Tenant-to-Owner'
        # target_bullet_id_drop = [d['srpe_dev_doc_remark_id'] for d in merged_list if d['para_text'].startswith(target_texts_drop)]
        # if len(target_bullet_id_drop) != 0:
        #     merged_list = [d for d in merged_list if d['srpe_dev_doc_remark_id'] not in target_bullet_id_drop]
        # Define the target texts
        target_texts_drop = ['「特別對消回贈」優惠', 'Tenant-to-Owner']

        # Iterate over each target text
        for target_text in target_texts_drop:
            target_bullet_id_drop = [d['srpe_dev_doc_remark_id'] for d in merged_list if d['para_text'].startswith(target_text)]
            if target_bullet_id_drop:
                merged_list = [d for d in merged_list if d['srpe_dev_doc_remark_id'] not in target_bullet_id_drop]
        

        
        for index, d in enumerate(merged_list):
            if d['dev_id'] in [7925,9445,9385,8505] and 'early settlement' in d['para_text'].lower() and len(re.findall(r'\(([0-9])\)',d['para_text'])) != 0:
                specific_condition = re.findall(r'(only applicable.*?\))', d['para_text'], re.IGNORECASE)
                percent_group = re.findall(r'\(([0-9])\)(.*? price)', d['para_text'], re.IGNORECASE)
                days_group = re.findall(r'\(([0-9])\) ((?:within|after).*? days#)', d['para_text'], re.IGNORECASE)
                result = "; ".join([f"{t1[1]}, {t2[1]}" for t1, t2 in zip(percent_group, days_group)])
                if len(specific_condition) != 0:
                    d['para_text'] = specific_condition[0] + 'early settlement' + result
                else:
                    d['para_text'] = 'early settlement' + result
            
            if d['dev_id'] in [8565] and re.search(r'does not choose.*?is entitled', d['para_join_text'] if d['para_join_text'] else d['para_text']):
                d.update({'operation_pair_id':index})
                if d['para_text'] and not d['para_join_text']:
                    pair_bullet_id = re.findall(r'set out in paragraph (.*?\.)',d['para_text'])[0]
                else:
                    pair_bullet_id = re.findall(r'set out in paragraph (.*?\.)',d['para_join_text'])[0]
                    
                for d in res_dict:
                    if d['bullet_id'] == pair_bullet_id:
                        d.update({'operation_pair_id':index})

            if d['dev_id'] in [9205] and re.search(r'does not choose.*?is entitled', d['para_text']):
                d.update({'operation_pair_id':index})
                if item['para_text'] and not item['para_join_text']:
                    pair_bullet_id = re.findall(r'set out in paragraph (.*?)\.',d['para_text'])[0]
                else:
                    pair_bullet_id = re.findall(r'set out in paragraph (.*?)\.',d['para_join_text'])[0]
                    
                pair_bullet_id = pair_bullet_id.replace('(','\(').replace(')','\)')
                pair_bullet_id_child_list = []
                for d in res_dict:
                    if d['bullet_id'] == item['bullet_id']:
                        d.update({'operation_pair_id':index})
                    pair_bullet_id_child = re.findall(f"{pair_bullet_id}.*", d['bullet_id'])
                    if len(pair_bullet_id_child) != 0:
                        pair_bullet_id_child_list.append(pair_bullet_id_child[0])
                        pair_bullet_id_child_list = list(set(pair_bullet_id_child_list))

                    if d['bullet_id'] in pair_bullet_id_child_list:
                        d.update({'operation_pair_id':index})
            

        updated_merged_list = {}
        
        for key, gp in itertools.groupby(merged_list, key=lambda x:x['srpe_dev_doc_id']):
                updated_merged_list[key] = list(gp)
                        
        return updated_merged_list
    
    def fetch_reg_remark_price_list(self):
        query = f"""
            SELECT DOC_TYPE, SECTION_TYPE, INFO_ID, DEV_ID, SALES_MANAGER, REGEX_CODE, REGEX, PRICE_BASED, PRICE_DEDUCT_FACTOR, VALUE_BASED
            FROM {TABLE_SRPE_DEV_REGEX}
            WHERE SECTION_TYPE = '{SECTION_TYPE_REMARK}' AND DOC_TYPE = '{DOC_TYPE_PRICE_LIST}'
            ORDER BY INFO_ID, REGEX_CODE
            """
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
    
        res_dict = []            
        for obj in rs_dict:
            res_dict.append(dict(obj))
               
        return res_dict

    def fetch_remark_info_price_list(self, batch_id, dev_ids,doc_ids):
        filter_dev_ids = ''
        filter_doc_ids = ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f' and t1.dev_id in ({dev_ids})' 
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and t2.srpe_dev_doc_id in ({doc_ids})'
            
        query = f"""
            SELECT t1.DEV_ID || '/' || t1.DOC_TYPE || '/' || t1.FILE_NAME AS FILE_PATH, t2.srpe_batch_id, t1.srpe_dev_doc_remark_id, t1.srpe_dev_doc_remark_info_id, t1.srpe_dev_doc_id, t1.info_id, t1.info_text, t1.info_sup_text, t1.info_value, t1.info_value_text, t1.regex_code, t1.pid, t1.dev_id, t1.cond_id
            FROM {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} t1
            JOIN {VIEW_SRPE_BATCH_DEV_DOC_DESC_V} t2 ON t1.srpe_dev_doc_id = t2.srpe_dev_doc_id
            WHERE t1.DOC_TYPE = '{DOC_TYPE_PRICE_LIST}' AND (INFO_ID IN ('specific_condition', 'other_im_discount_un', 'cash_rebate_unit', 'payment_discount', 'specific_condition_na', 'oth_disc_offer', 'oth_disc_offer_unit', 'payment_discount_unit', 'payment_plan_unit','stamp_duty_unit', 'stamp_duty', 'oth_disc_offer_bef_discount_unit', 'settlement_period_start_unit', 'settlement_period_end_unit') OR regex_code IN ('RM_ID_01','RM_ID_17','RM_ID_37','RM_CR_46', 'RM_CR_47', 'RM_ID_31'))  AND t2.srpe_batch_id IN {batch_id} {filter_dev_ids} {filter_doc_ids}
            """
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
            
        res_dict = []
        for obj in rs_dict:
            res_dict.append(dict(obj))
            
        grouped_data = itertools.groupby(res_dict, key=lambda x: x['info_text'])
        updated_data = []
        for key, group in grouped_data:
            group_list = list(group)
            if len(group_list) > 1:
                for i in range(len(group_list) - 1, -1, -1):
                    remove_sc = False
                    for j in range(len(group_list) - 1, -1, -1):
                        if i != j and group_list[i]['cond_id'] != None and group_list[j]['cond_id'] != None and group_list[i]['cond_id'] == group_list[j]['cond_id'] and group_list[i]['info_id'] in ['other_im_discount_un', 'oth_disc_offer_bef_discount_unit']:
                            group_list[i]['info_value_text'] = group_list[j]['info_value_text']
                            remove_sc = True
                if remove_sc:
                    group_list = [d for d in group_list if d.get('info_id') != 'specific_condition']
                updated_data.extend(group_list)
                
            else:
                updated_data.extend(group_list)
        
        if len(updated_data) != 0:
            res_dict = updated_data
                 
        updated_merged_list = {}
        
        for key, gp in itertools.groupby(res_dict, key=lambda x:x['srpe_dev_doc_id']):
                updated_merged_list[key] = list(gp)
                        
        return updated_merged_list
    
    def fetch_remark_info_price_list_v2(self, batch_id, dev_ids,doc_ids):
        filter_dev_ids = ''
        filter_doc_ids = ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f' and t1.dev_id in ({dev_ids})' 
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and t2.srpe_dev_doc_id in ({doc_ids})'
            
        query = f"""
            SELECT t1.DEV_ID || '/' || t1.DOC_TYPE || '/' || t1.FILE_NAME AS FILE_PATH, t2.srpe_batch_id, t1.srpe_dev_doc_remark_id, t1.srpe_dev_doc_remark_info_id, t1.srpe_dev_doc_id, t1.info_id, t1.info_text, t1.info_sup_text, t1.info_value, t1.value_based, t1.price_based, t1.price_deduct_factor,t1.info_value_text, t1.regex_code, t1.pid, t1.dev_id, t1.cond_id
            FROM {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} t1
            JOIN {VIEW_SRPE_BATCH_DEV_DOC_DESC_V} t2 ON t1.srpe_dev_doc_id = t2.srpe_dev_doc_id
            WHERE t1.DOC_TYPE = '{DOC_TYPE_PRICE_LIST}' AND t2.srpe_batch_id IN {batch_id} {filter_dev_ids} {filter_doc_ids}
            """
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
            
        res_dict = []
        for obj in rs_dict:
            res_dict.append(dict(obj))
                                               
        return res_dict
    
    

    def fetch_remark_table_price_list(self, batch_id, dev_ids, doc_ids):
        filter_dev_ids = ''
        filter_doc_ids = ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f' and t1.dev_id in ({dev_ids})' 
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and t2.srpe_dev_doc_id in ({doc_ids})'
        
        query = f"""
           SELECT t1.DEV_ID || '/' || t1.DOC_TYPE || '/' || t1.FILE_NAME AS FILE_PATH, t3.pid, t1.srpe_dev_doc_remark_id, t3.srpe_dev_doc_remark_info_id, t1.srpe_dev_doc_id, t1.bullet_id, t1.para_text, t1.data_type, t1.data_type_regex_code, t2.srpe_batch_id, t3.info_id, t3.info_value, t3.info_value_text
           FROM {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V} t1
           JOIN {VIEW_SRPE_BATCH_DEV_DOC_DESC_V} t2 ON t1.srpe_dev_doc_id = t2.srpe_dev_doc_id
           JOIN {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} t3 ON t1.srpe_dev_doc_remark_id = t3.srpe_dev_doc_remark_id
           WHERE data_type IN ('list','json') AND (not info_value_text like '%symbol%'or info_value_text is NULL) AND t2.srpe_batch_id IN {batch_id} {filter_doc_ids} {filter_dev_ids}
        """
        
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
            
        res_dict = []
        for obj in rs_dict:
            res_dict.append(dict(obj))
        
        dict_to_removed = []
        for index, ele in enumerate(res_dict):
            if ele['data_type'] == 'json' and json.loads(ele['para_text'])['ref'] is not None:
                ref_type = ' '.join(json.loads(ele['para_text'])['ref'].split()[:2]).lower()
                info_value_text_type = ele['info_value_text']
                if ref_type != info_value_text_type:
                    dict_to_removed.append(ele)
        
        if len(dict_to_removed) != 0:
            res_dict = [d for d in res_dict if d not in dict_to_removed]
                
            
        updated_merged_list = {}
        
        for key, gp in itertools.groupby(res_dict, key=lambda x:x['srpe_dev_doc_id']):
                updated_merged_list[key] = list(gp)
                
        return updated_merged_list
    
    def fetch_remark_table_price_list_v2(self, batch_id, dev_ids, doc_ids):
        filter_dev_ids = ''
        filter_doc_ids = ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f' and t1.dev_id in ({dev_ids})' 
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and t2.srpe_dev_doc_id in ({doc_ids})'
        
        query = f"""
           SELECT t1.DEV_ID || '/' || t1.DOC_TYPE || '/' || t1.FILE_NAME AS FILE_PATH, t1.pid, t1.srpe_dev_doc_remark_id, t3.srpe_dev_doc_remark_info_id, t1.srpe_dev_doc_id, t1.bullet_id, t1.para_text, t1.data_type, t1.data_type_regex_code, t1.regex_code, t1.payment_term, t1.parent_srpe_dev_doc_remark_id, t2.srpe_batch_id, t3.info_id, t3.info_value, t3.info_value_text
           FROM {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V} t1
           JOIN {VIEW_SRPE_BATCH_DEV_DOC_DESC_V} t2 ON t1.srpe_dev_doc_id = t2.srpe_dev_doc_id
           LEFT JOIN {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V} t3 ON t1.srpe_dev_doc_remark_id = t3.srpe_dev_doc_remark_id
           WHERE data_type IN ('list','json') AND t2.srpe_batch_id IN {batch_id} {filter_doc_ids} {filter_dev_ids}
        """
        
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
            
        res_dict = []
        for obj in rs_dict:
            res_dict.append(dict(obj))
        
        dict_to_removed = []
        for index, ele in enumerate(res_dict):
            if ele['data_type'] == 'json' and json.loads(ele['para_text'])['ref'] is not None:
                ref_type = ' '.join(json.loads(ele['para_text'])['ref'].split()[:2]).lower()
                info_value_text_type = ele['info_value_text']
                if ref_type != info_value_text_type:
                    dict_to_removed.append(ele)
        
        if len(dict_to_removed) != 0:
            res_dict = [d for d in res_dict if d not in dict_to_removed]
                
        return res_dict

    def fetch_remark_table_related_text_price_list(self, remark_ids):
        query = f"""
            SELECT srpe_dev_doc_remark_id, para_text
            FROM {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V}
            WHERE srpe_dev_doc_remark_id IN ({remark_ids}) and data_type != 'list'
            """
        
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
            
        res_dict = []
        for obj in rs_dict:
            res_dict.append(dict(obj))
            

        result_dict = [{
            "srpe_dev_doc_remark_id": remark_ids,
            "para_text": ''.join(d["para_text"] for d in res_dict)
        }]
    
        return result_dict
    
    def fetch_remark_id_by_value(self, value, doc_ids):
        query = f"""
            SELECT srpe_dev_doc_remark_id
            FROM {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V}
            WHERE para_text LIKE '%{value}%' AND doc_type = 'price_list' AND srpe_dev_doc_id IN {doc_ids}
        """
        
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
            
        res_list = ', '.join(str(list(d.values())[0]) for d in rs_dict)
        
        return res_list
    
    def fetch_remark_table_by_remark_id_price_list(self, remark_ids, doc_ids):
        filter_remark_ids = ''
        filter_doc_ids = ''
        if not check_empty_str(remark_ids):
            filter_remark_ids = f' and srpe_dev_doc_remark_id in ({remark_ids})' 
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and srpe_dev_doc_id in ({doc_ids})'
            
        query = f"""
            SELECT *
            FROM {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V}
            WHERE data_type = 'list' {filter_remark_ids} {filter_doc_ids}
        """
        
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
            
        res_dict = []
        for obj in rs_dict:
            res_dict.append(dict(obj))
            
        updated_merged_list = []
        
        for key, gp in itertools.groupby(res_dict, key=lambda x:x['srpe_dev_doc_remark_id']):
                updated_merged_list.append(list(gp))
                    
        return updated_merged_list
        
    
    def upload_remark_table_expander_info(self, table_items, remark_table_orm_class, srpe_dev_doc_remark_ids):
        func_name = sys._getframe().f_code.co_name
        Session = sessionmaker(bind=self.engine)
        session = Session()
        try:
            self.logger.info("Delete previous records first")
            for srpe_dev_doc_remark_id in srpe_dev_doc_remark_ids:
                delete_old_record_remark_table = delete(remark_table_orm_class).where(remark_table_orm_class.srpe_dev_doc_remark_id == srpe_dev_doc_remark_id)
                session.execute(delete_old_record_remark_table)
                
            self.logger.info("Start Uploading Record to DB")
            for item in table_items:
                new_item = remark_table_orm_class(**item)
                session.add(new_item)
                
            session.commit()
            self.logger.info("Finish Uploading")
        
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
            
        finally:
            session.close()
                
    def fetch_unit_value_price_list(self, batch_id, dev_ids, doc_ids):
        filter_dev_ids = ''
        filter_doc_ids = ''
        if not check_empty_str(dev_ids):
            filter_dev_ids = f' and t1.dev_id in ({dev_ids})' 
        if not check_empty_str(doc_ids):
            filter_doc_ids = f' and t2.srpe_dev_doc_id in ({doc_ids})'
            
        query = f"""
            SELECT t2.srpe_dev_doc_id, t1.block, t1.flat, t1.floor, block_appx, flat_appx, floor_appx, t1.list_price, nvl(t1.saleable_area_ft, t3.saleable_area) as saleable_area_ft
            FROM {TABLE_SRPE_DEV_PRICE_LIST_UNIT} t1
            JOIN {VIEW_SRPE_BATCH_DEV_DOC_DESC_V} t2 ON t1.srpe_dev_doc_id = t2.srpe_dev_doc_id
            JOIN {VIEW_CPT_UNIT_PIP_DEV_DESC_V} t3 ON t1.dev_id = t3.dev_id and t1.flat = t3.flat and t1.floor = t3.floor and ((t1.block is null and t3 .block is null) OR t1.block = t3.block)
            WHERE t1.flag_price_na = '{FLAG_NO}' and t2.srpe_batch_id IN {batch_id} {filter_doc_ids} {filter_dev_ids}"""
        
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
    
        res_dict = []            
        for obj in rs_dict:
            res_dict.append(dict(obj))
                                       
        return res_dict
    
    def fetch_unit_type_list(self, pid, bedroom):
        filter_bedroom = ''
        if not check_empty_str(str(bedroom)):
            filter_bedroom = f' and bedroom in ({bedroom})' 

        query = f"""
            SELECT *
            FROM cpt_unit_pip_dev_desc_v
            WHERE pid = {pid} {filter_bedroom}
        """
        
        with self.engine.connect() as connection:
            rs = connection.execute(text(query))
            rs_dict = rs.mappings().all()
    
        res_dict = []            
        for obj in rs_dict:
            res_dict.append(dict(obj))
                        
        return res_dict
                            
    def get_dev_doc_by_dev_doc_id(self, srpe_dev_doc_ids=None):
        rs_dict = None
        
        filter_srpe_dev_doc_ids = ''
        if srpe_dev_doc_ids is not None:
            filter_srpe_dev_doc_ids = f'where srpe_dev_doc_id in ({srpe_dev_doc_ids})'
            
        sql = f"""
select t1.pty_name, t1.sales_manager, t1.pid, t1.dev_id, t1.doc_type, t1.srpe_dev_doc_id, t1.file_name, t1.doc_part_2_last_page,
    t2.remark_parser_rt, t2.parser_rt_enabled, t2.params_parser_pl,
    t2.remark_parser_pl, t2.parser_pl_enabled, t2.params_parser_rt,
    t1.price_list_no,
    t2.dev_name_en, t2.phase_name_en, t2.dev_name_tc, t2.phase_name_tc, t2.pid, t1.revision_date
from {VIEW_SRPE_DEV_DOC_DESC_V} t1 inner join {TABLE_SRPE_DEV} t2 on t1.dev_id=t2.dev_id
{filter_srpe_dev_doc_ids}
order by t1.srpe_dev_doc_id

"""
        
        res_dict = self.query_to_dict(sql)
        return res_dict
    
    def get_remark_info_for_payterm(self, srpe_dev_doc_id):
        sql = f"""
select srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_id, srpe_dev_doc_id, date_from, date_to, unit_count, info_id_ex, info_id, info_text, info_sup_text, info_value, info_value_text, value_based, price_based, price_deduct_factor, payment_term, srpe_dev_doc_remark_info_ops_id
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V} 
where srpe_dev_doc_id={srpe_dev_doc_id} and ((info_id not in ('specific_condition_na','specific_condition') and (unit_count > 0)) or 
        ( info_id in ('cash_rebate', 'other_im_discount', 'oth_disc_offer', 'oth_disc_offer_bef_discount', 'stamp_duty', 'mortgage_rebate','settlement_period_start','settlement_period_end','occupation_start_date','mortgage_no_of_days','mortgage_ref_date') and (info_sup_text like '%plan' or srpe_dev_doc_remark_info_ops_id is not null)) or
        ( info_id in ('other_im_discount_un') and info_sup_text like '%plan' and unit_count > 0)        
    )
and rec_status = '{REC_STATUS_ACTIVE}'    
order by srpe_dev_doc_remark_id, srpe_dev_doc_remark_info_id 
"""
        res_dict = self.query_to_dict(sql)
        return res_dict
    
    def get_remark_info_for_mortgage_loan(self, srpe_dev_doc_id):
#         sql = f"""
# select t1.srpe_dev_doc_remark_info_id, t1.srpe_dev_doc_remark_id, t1.srpe_dev_doc_id, t1.date_from, t1.date_to, t1.unit_count, t1.info_id_ex, t1.info_id, t1.info_text, t1.info_sup_text, 
# case when t1.info_value is not null then 'Y' else '' end as info_value, 
# t1.info_value_text, t1.value_based, t1.price_based, t1.price_deduct_factor, t1.payment_term, srpe_dev_doc_remark_info_ops_id
# from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V} t1
# inner join (
#     select srpe_dev_doc_id, info_id, min(bullet_level) as min_bullet_level from {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V}
#     where srpe_dev_doc_id in ({srpe_dev_doc_id})
#     and info_id in ('fst_mr_loan','snd_mr_loan')
#     group by srpe_dev_doc_id, info_id
# ) t2 on t1.srpe_dev_doc_id=t2.srpe_dev_doc_id and t1.info_id=t2.info_id and t1.bullet_level=t2.min_bullet_level  
# order by srpe_dev_doc_remark_id, srpe_dev_doc_remark_info_id 
# """
        sql = f"""
select t1.srpe_dev_doc_remark_info_id, t1.srpe_dev_doc_remark_id, t1.srpe_dev_doc_id, t1.date_from, t1.date_to, t1.unit_count, t1.info_id_ex, t1.info_id, t1.info_text, t1.info_sup_text, 
case when t1.info_value is not null then 'Y' else '' end as info_value, 
t1.info_value_text, t1.value_based, t1.price_based, t1.price_deduct_factor, t1.payment_term, srpe_dev_doc_remark_info_ops_id
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V} t1
inner join (
    select srpe_dev_doc_id, info_id, min(bullet_level) as min_bullet_level from {VIEW_SRPE_DEV_DOC_REMARK_INFO_DESC_V}
    where srpe_dev_doc_id in ({srpe_dev_doc_id})
    and info_id in ('fst_mr_loan','snd_mr_loan')
    group by srpe_dev_doc_id, info_id
) t2 on t1.srpe_dev_doc_id=t2.srpe_dev_doc_id and t1.info_id=t2.info_id
order by srpe_dev_doc_remark_id, srpe_dev_doc_remark_info_id 
"""
        res_dict = self.query_to_dict(sql)
        return res_dict    

    def get_remark_info_unit_for_payterm(self, srpe_dev_doc_id):
        # remove payment_plan_unit as payment_discount_unit may not appear for stage payment
        sql = f"""
select t1.block, t1.flat, t1.floor,
    listagg(distinct t1.srpe_dev_doc_remark_id, ',') within group (order by t1.srpe_dev_doc_remark_id) as remark_ids,
    listagg(distinct t1.srpe_dev_doc_remark_info_id_map, ',') within group (order by t1.srpe_dev_doc_remark_info_id_map) as info_ids
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_UNIT_AGG_DESC_V} t1
inner join {TABLE_SRPE_DEV_DOC_REMARK_INFO} t2 on t1.srpe_dev_doc_remark_info_id_map=t2.srpe_dev_doc_remark_info_id
where t1.srpe_dev_doc_id={srpe_dev_doc_id}
and t2.info_id not in ('payment_plan', 'snd_mr_loan','fst_mr_loan', 'specific_condition_na','specific_condition')
group by t1.block, t1.flat, t1.floor
order by remark_ids
"""
        res_dict = self.query_to_dict(sql)
        return res_dict
  
    def get_price_list_for_payment_base(self, srpe_dev_doc_id):
        sql = f"""
select * from {VIEW_SRPE_DEV_DOC_PRICE_LIST_PAYTERM_BASE_V}
where srpe_dev_doc_id={srpe_dev_doc_id}
order by payment_term
"""
        res_dict = self.query_to_dict(sql)
        return res_dict
  
    def create_dev_doc_payment_plan(self, srpe_dev_doc_id, payment_plans: dict, payment_plan_groups: dict, 
                                    payment_plan_group_units: dict, payment_plan_group_infos: dict):
        func_name = sys._getframe().f_code.co_name

        try:
            Session = sessionmaker(bind=self.engine)
            session = Session()
            delete_items = delete(SrpeDevDocPaymentPlan).where(SrpeDevDocPaymentPlan.srpe_dev_doc_id == srpe_dev_doc_id)            
            session.execute(delete_items)
            delete_items = delete(SrpeDevDocPaymentPlanGroup).where(SrpeDevDocPaymentPlanGroup.srpe_dev_doc_id == srpe_dev_doc_id)            
            session.execute(delete_items)
            delete_items = delete(SrpeDevDocPaymentPlanGroupUnit).where(SrpeDevDocPaymentPlanGroupUnit.srpe_dev_doc_id == srpe_dev_doc_id)            
            session.execute(delete_items)
            delete_items = delete(SrpeDevDocPaymentPlanGroupInfo).where(SrpeDevDocPaymentPlanGroupInfo.srpe_dev_doc_id == srpe_dev_doc_id)            
            session.execute(delete_items)

            for item in payment_plans:
                session.add(SrpeDevDocPaymentPlan(**item))
            for item in payment_plan_groups:
                session.add(SrpeDevDocPaymentPlanGroup(**item))
            for item in payment_plan_group_units:
                session.add(SrpeDevDocPaymentPlanGroupUnit(**item))
            for item in payment_plan_group_infos:
                session.add(SrpeDevDocPaymentPlanGroupInfo(**item))

            session.commit()
            
            # update int key in corresponding tables                
            for table_name in [TABLE_SRPE_DEV_DOC_PAYMENT_PLAN, TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_UNIT, TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_INFO]:
                sql_text = f"""
    merge into {table_name} target
    using {TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP} src on (target.unit_gp_id=src.unit_gp_id and target.srpe_dev_doc_id={srpe_dev_doc_id})
    when matched then
        update set target.srpe_dev_doc_payment_plan_group_id=src.srpe_dev_doc_payment_plan_group_id    
    """     
                session.execute(sql.text(sql_text)) 
                self.logger.info(f'{func_name}: sql done\n{sql_text}')

            sql_text = f"""                    
    merge into {TABLE_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_INFO} target
    using {TABLE_SRPE_DEV_DOC_REMARK_INFO} src on (target.srpe_dev_doc_remark_info_id=src.srpe_dev_doc_remark_info_id and target.srpe_dev_doc_id={srpe_dev_doc_id})
    when matched then
        update set target.srpe_dev_doc_remark_id=src.srpe_dev_doc_remark_id
"""     
            session.execute(sql.text(sql_text)) 
            self.logger.info(f'{func_name}: sql done\n{sql_text}')
                
            session.commit()
                
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
        finally:
            session.close()            


    def get_n_create_remark_infos_for_price_list_aggregation(self, doc_id):
        
        self.generate_remark_agg_info_for_price_list(doc_id)                 
        payterm_recs = self.get_price_list_for_payment_base(doc_id)
        info_recs = self.get_remark_info_for_payterm(doc_id)
        info_mr_loan_recs = self.get_remark_info_for_mortgage_loan(doc_id)
        info_unit_recs = self.get_remark_info_unit_for_payterm(doc_id)

        return payterm_recs, info_recs, info_mr_loan_recs, info_unit_recs
    
    def get_payment_plan_name_letter(self, doc_id):
        query = f"""
        select distinct(bullet_text)
        from {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V}
        where regex_code like '%PARA_BPP%' and srpe_dev_doc_id = {doc_id}
        """
        
        res_dict = self.query_to_dict(query)
        return res_dict
    
    def update_info_id_in_remark_for_table(self, remark_info_id, new_info_id):
        func_name = sys._getframe().f_code.co_name
        Session = sessionmaker(bind=self.engine)
        session = Session()
        
        try:
            stmt = (
                    update(SrpeDevDocRemarkInfo)
                    .where(
                        SrpeDevDocRemarkInfo.srpe_dev_doc_remark_info_id==remark_info_id
                    )
                    .values(info_id = new_info_id)
                    )
            session.execute(stmt)    
            session.commit()
                
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
            
        finally:
            session.close() 
    
    def upload_pair_benefit_info(self, upload_items, ops_orm_class, srpe_dev_doc_ids):
        func_name = sys._getframe().f_code.co_name
        Session = sessionmaker(bind=self.engine)
        session = Session()
        try:
            self.logger.info("Delete previous records first")
            for srpe_dev_doc_id in srpe_dev_doc_ids:
                delete_old_record_remark_table = delete(ops_orm_class).where(ops_orm_class.srpe_dev_doc_id == srpe_dev_doc_id)
                session.execute(delete_old_record_remark_table)
                
            self.logger.info("Start Uploading Record to DB")
            for item in upload_items:
                new_item = ops_orm_class(**item)
                session.add(new_item)
                
            session.commit()
            srpe_dev_doc_remark_info_ops_id = new_item.srpe_dev_doc_remark_info_ops_id
            self.logger.info("Finish Uploading")

            return srpe_dev_doc_remark_info_ops_id
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
            
        finally:
            session.close()
            
    def get_doc_ids_by_dev_ids_and_pl_nos(self, dev_ids, pl_nos):
        func_name = sys._getframe().f_code.co_name

        pl_nos_str = ",".join([ f"'{item}'" for item in pl_nos.split(',')]) if pl_nos is not None else ''        
        dev_ids = dev_ids if dev_ids is not None else -1
        sql_stmt = f"""
    select listagg(srpe_dev_doc_id , ',') as doc_ids from SRPE_DEV_DOC_DESC_V where dev_id in ({dev_ids}) and price_list_no in ({pl_nos_str})
        """
        rs = self.query_to_dict(sql_stmt)
        
        return rs[0]['doc_ids'] if len(rs) > 0 else None
        
    
    def get_record_that_missing_pid(self):
        sql_stmt = f"""
    select * from SRPE_DEV_DESC_V  where pid is null
        """
        rs = self.query_to_dict(sql_stmt)
        
        return rs
    
    def get_info_from_pip_list_table(self):
        sql_stmt = f"""
        select * from {TABLE_PROPERTY_LIST_PIP}
        """
        
        rs = self.query_to_dict(sql_stmt)
        
        return rs
    
    def update_pid_srpe_dev(self,srpe_dev_id,mapped_pid):
        func_name = sys._getframe().f_code.co_name
        Session = sessionmaker(bind=self.engine)
        session = Session()
        
        try:
            stmt = (
                    update(SrpeDev)
                    .where(
                        SrpeDev.srpe_dev_id==srpe_dev_id
                    )
                    .values(pid = mapped_pid, update_by = USER_NAME_MAPPER)
                    )
            session.execute(stmt)    
            session.commit()
                
        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
            
        finally:
            session.close() 
            
    def upload_unit_info_record(self, items):
        func_name = sys._getframe().f_code.co_name
        
        try:
            Session = sessionmaker(bind=self.engine)
            session = Session()
            
            for unit_info, parsed_result_info in zip(items['unit_info'], items['parsed_result_info']):    
                info_unit_items = [SrpeDevDocRemarkInfoUnit(**unit_info) for unit_info in unit_info]
                        
                new_item = SrpeDevDocRemarkInfo(**parsed_result_info)        
                new_item.info_unit_items = info_unit_items
                session.add(new_item)      
                session.commit()
                        

        except Exception as err:
            self.logger.error(f'{func_name}: Error: {err}')
            self.logger.error(f'{func_name}: Traceback: {traceback.format_exc()}')
            session.rollback()
        finally:
            session.close()
            session = None