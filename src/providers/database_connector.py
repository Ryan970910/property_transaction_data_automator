import logging
import cx_Oracle
import keyring
import copy
import pyodbc
import re
import os
from deepdiff import DeepDiff
from sqlalchemy import create_engine, event
from sqlalchemy.engine.url import URL
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from . import constants as pc

class DatabaseConnector:
    def __init__(self, connect_config, library_config, remove_inputsizes=False, add_library_in_env_path=True):

        def _remove_inputsizes(inputsizes, cursor, statement, parameters, context):
        #    print(inputsizes)
            for param, dbapitype in list(inputsizes.items()):
                if dbapitype is self.engine.dialect.dbapi.CLOB:
                    del inputsizes[param]

        self.address, self.engine, self.Session, self.connection, self.cursor = None, None, None, None, None
        self.userid, self.passwrd = None, None
        self.dev_mode = False
        self.logger = logging.getLogger(__name__)
        self.connect_config = connect_config
        self.library_config = library_config
        self.actual_class_name = type(self).__name__
        self.declare_base = declarative_base()
        self.dev_mode = self.connect_config['dev_mode'] if 'dev_mode' in self.connect_config else False
        self.max_records = self.connect_config['max_records'] if 'max_records' in self.connect_config else 100000000

        # initial oracle driver before connection but error if oracle driver is initialized before
        # use try except catch error quick & dirt solution here as no flag for oracle initialized before

        if (self.connect_config['sql_driver'] == pc.SQL_DRIVER_CX_ORACLE):
            try:
                oracle_client_path = library_config['oracle_client_path'].strip()
                if oracle_client_path != "":
                    if add_library_in_env_path:
                        existing_env_path = os.environ.get('PATH', '')
                        # even if case sensitive still add         
                        if oracle_client_path not in existing_env_path:
                            os.environ['PATH'] = ";".join([oracle_client_path, existing_env_path])
                    else:                            
                        cx_Oracle.init_oracle_client(lib_dir=library_config['oracle_client_path'])                            
                # else:
                    # do not load any oracle client library
            except Exception as err:            
                self.logger.exception('Init Driver Error : {}\n'.format(err))

        try:
            self.userid, self.passwd = self.connect_config.get('userid'), self.connect_config.get('passwd')
            
            # remove credential if exist in window credential manager            
            if 'passkey' in self.connect_config:
                cred = keyring.get_credential(self.connect_config['passkey'], None)
                if cred is not None:
                    self.userid, self.passwd = cred.username, cred.password
            
            if (self.connect_config):
                if self.connect_config['sql_driver'] == pc.SQL_DRIVER_SQLITE:
                    self.address = pc.SQLITE_CONNECT_STR.format(
                        driver=self.connect_config['sql_driver'],  
                        db_file=self.connect_config['db_file']
                    )  
                # for odbc & sql native driver implementation                    
                elif self.connect_config['dialect'] == 'mssql' and self.connect_config['sql_driver'] == 'pyodbc':
                    conn_str = f"DRIVER={{{self.connect_config['odbc_driver']}}};SERVER={self.connect_config['host']};DATABASE={self.connect_config['dbname']};UID={userid};PWD={passwd}"
                    self.address = URL.create(
                        f"{self.connect_config['dialect']}+{self.connect_config['sql_driver']}",
                        query={
                            "odbc_connect": conn_str
                        } 
                    ) 
                
                elif self.connect_config['dialect'] == 'oracle' and self.connect_config['sql_driver'] == 'pyodbc':
                    self.address = pc.ORACLE_SERVICE_STR.format(
                        driver = self.connect_config['odbc_driver'],
                        host = self.connect_config['host'],
                        port = self.connect_config['port'],
                        service_name = self.connect_config['service_name'],
                        userid = self.userid,
                        passwd = self.passwd
                    )
                
                # another implementation to be test later                    
                elif self.connect_config['dialect'] == 'mssqlx' and self.connect_config['sql_driver'] == 'pyodbc':
                    self.address = URL.create(
                        f"{self.connect_config['dialect']}+{connect_config['sql_driver']}",
                        username=self.userid,
                        password=self.passwd,
                        host=self.connect_config['host'], 
                        port=self.connect_config['port'], 
                        database=self.connect_config['dbname'],
                        query={
                            "driver": f"{self.connect_config['odbc_driver']}"
                        } 
                    )
                
                elif self.connect_config['dbname']:                                                       
                    self.address = pc.GENERAL_CONNECT_STR.format( 
                        service_name=self.connect_config['service_name'],  
                        dialect=self.connect_config['dialect'],  
                        driver=self.connect_config['sql_driver'],  
                        userid=self.userid,  
                        passwd=self.passwd, 
                        host=self.connect_config['host'], 
                        port=self.connect_config['port'], 
                        dbname=self.connect_config['dbname']) 
                else:
                    
                    self.address = pc.ORACLE_SERVICE_STR.format( 
                        service_name=self.connect_config['service_name'],  
                        dialect=self.connect_config['dialect'],  
                        driver=self.connect_config['sql_driver'],  
                        userid=self.userid,  
                        passwd=self.passwd, 
                        host=self.connect_config['host'], 
                        port=self.connect_config['port'], 
                        dbname=self.connect_config['dbname']) 
                                                     
                # self.logger.debug('address={}'.format(self.address))
                
                if self.connect_config['sql_driver'] == 'pyodbc':
                    self.connection = pyodbc.connect(self.address)
                    self.cursor = self.connection.cursor()
                                    
                else:
                    self.engine = create_engine(self.address)
                    self.Session = sessionmaker(bind=self.engine, autoflush=True)
                    self.connection = self.engine.raw_connection()
                    self.cursor = self.connection.cursor()
                
                
                self.logger.info(f'[{self.actual_class_name}] connection open.')

                if remove_inputsizes:
                    event.listen(self.engine, 'do_setinputsizes', _remove_inputsizes)

        except Exception as err:
            self.logger.exception(f'[{self.actual_class_name}] Connect DB Error : {err}')


    def _convert_boolean_to_str_in_items(self, items):        
        for item in items:
            self._convert_boolean_to_str_in_dict(item)
                    
    def _convert_boolean_to_str_in_dict(self, value_dict):        
        for key in value_dict:
            if isinstance(value_dict[key], bool):
                value_dict[key] = 'Y' if value_dict[key] else 'N'


    def _convert_list_to_str_in_dict(self, items):
        for item in items:
            for key in item:
                if type(item[key]) == list:
                    items[key] = "|".join(x for x in item[key])
                    
    def _compare_dict_with_orm_objects(self, dict_list, objects, exclude_fields):
        object_dict_list = []
        if isinstance(objects, list):
            for object in objects:
                object_dict = copy.deepcopy(object.__dict__)
                for key in exclude_fields:
                    del object_dict[key]
                object_dict_list.append(object_dict)   
        else:
            object_dict_list = copy.deepcopy(objects.__dict__)
            for key in exclude_fields:
                del object_dict_list[key]                                                      

        diff = DeepDiff(object_dict_list, dict_list, ignore_order=True)                    
        return diff
        

    def __del__(self):
        self.destroy()

    def destroy(self):
        self.logger.info('[{}] Start destroying'.format(self.actual_class_name))
        self.disconnect_db()

    def disconnect_db(self):
        if self.cursor is not None:    
            self.cursor.close()

        # no need to housekeep self.Session object
        
        if self.connection is not None:
            self.connection.commit()
            self.connection.close()    
                    
        self.logger.info('[{}] Disconnect DB'.format(self.actual_class_name))
