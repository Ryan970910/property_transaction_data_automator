import sys
import logging
import logging.config
import os
import pandas as pd
import numpy as np
import json
from utils import get_app_config
from providers import RtDbConnector
from datetime import datetime
from sqlalchemy.sql import text
from sqlalchemy.orm import sessionmaker

if __name__ == '__main__':

    source_path = os.path.join( os.path.dirname(__file__) )
    config_path = os.path.join( source_path, 'config' )
    log_config_file = os.path.join( config_path, 'aggregate_pid_data_logging.conf')
    app_config_file = os.path.join( config_path, 'app_config.json')
    
    logging.config.fileConfig(log_config_file)

    logger = logging.getLogger(__name__)
    logger.info('Main starts')

    db_config, log_config_file, log_config_file_pl, env = get_app_config(config_path, app_config_file)

    logger.info('Get App Config')

    dev_db_service = RtDbConnector(db_config['database']['etl_user'], db_config['library'], True, True)
    prod_db_service = RtDbConnector(db_config['database']['datawh'], db_config['library'], True, True)
    pu_db_service = RtDbConnector(db_config['database']['pip_user_01'], db_config['library'], True, True)

    table_list = [ 
        {'table_name': 'srpe_prod_tender_count', 'key_field': None},
        {'table_name': 'property_list_pip', 'key_field': None},
        {'table_name': 'cpt_unit_pip_v', 'key_field': None}    
    ]

    for item in table_list:
        print(f"table: {item['table_name']} , field: {item['key_field']}")

        if item['table_name'] == 'property_list_pip':       
            
            # prepare aggregate pid data into reg_trans schema            
            Session = sessionmaker(bind=prod_db_service.engine)
            prod_session = Session()
            sql_text = 'delete from property_list_pip'
            logger.info(sql_text)        
            prod_session.execute(text(sql_text))    
            
            sql_text = 'insert into property_list_pip select * from dbo.property_list_pip order by pid'
            logger.info(sql_text)        
            prod_session.execute(text(sql_text))    
            prod_session.commit()
            
        elif item['table_name'] == 'srpe_prod_tender_count':       
            Session = sessionmaker(bind=pu_db_service.engine)
            pu_session = Session()
            sql_text = f"delete reg_tran.{item['table_name']}"
            logger.info(sql_text)        
            pu_session.execute(text(sql_text))    
            
            sql_text = 'insert into reg_tran.srpe_prod_tender_count select pid, tender_unit_count_after_feb24 from srpe_dev_doc_tender_count_after_feb24_v'
            logger.info(sql_text)        
            pu_session.execute(text(sql_text))    
            pu_session.commit()        
            
        # delete & insert session for "DEV" database
        Session = sessionmaker(bind=dev_db_service.engine)
        dev_session = Session()
        
        sql_text = f"delete from {item['table_name']}"
        logger.info(sql_text)    
        dev_session.execute(text(sql_text)) 
                
        sql_text = f"select * from {item['table_name']}"
        
        # split data by batch of 50000 records to process as existing records > 190k for cpt_unit_pip_v to handle by single batch
        loop = 0
        chunksize = 50000
        skip_loop_to = -1
        
        for df_prod in pd.read_sql(sql_text, prod_db_service.engine, chunksize=chunksize):
            loop += 1
            logger.info(f'begin batch {loop} for {sql_text}')          
            if item['key_field'] is not None:
                df_prod.drop(item['key_field'], axis=1, inplace=True)
            df_prod.to_sql(con=dev_session.connection(), name=item['table_name'], if_exists='append', index=False)
            logger.info(f'end batch {loop}')  
                    
        dev_session.commit()    
        
    dev_db_service = None
    prod_db_service = None
    pu_db_service = None