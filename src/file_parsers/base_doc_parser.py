import logging
import traceback
from providers import RtDbConnector
import utils.logging_setup as logging_setup

class BaseDocParser:
    
    def __init__(self, db_service: RtDbConnector, parser_config=None):
        self.db_service = db_service
        self.parser_config = parser_config
        logging_setup.setup_logging()
        
        self.logger = logging.getLogger(__name__)
        
        self.actual_class_name = type(self).__name__ 

    def __del__(self):
        self.destroy()
        
    def destroy(self):
        self.logger.info(f'[{self.actual_class_name}] Start destroying'.format(self.actual_class_name))

