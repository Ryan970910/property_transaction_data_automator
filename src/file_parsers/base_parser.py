import os
import shutil
import sys
import logging
import traceback
from datetime import datetime
import utils.logging_setup as logging_setup


class BaseParser:
    
    __FILE_ARCHIVED_PATH = 'archived'
    
    # def __init__(self, db_engine, app_config):
    #     self.app_config = app_config
    #     self.db_engine = db_engine
    #     self.logger = logging.getLogger(__name__)
    #     self.actual_class_name = type(self).__name__        
    def __init__(self, db_config, preview_path):
        self.preview_path = preview_path
        self.db_config = db_config
        logging_setup.setup_logging()
        self.logger = logging.getLogger(__name__)
        
        self.actual_class_name = type(self).__name__ 

    def __del__(self):
        self.destroy()
        
    def destroy(self):
        self.logger.info('[{}] Start destroying'.format(self.actual_class_name))

