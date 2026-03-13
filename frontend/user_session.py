import sys
sys.path.insert(1, 'src')

import os
import streamlit as st
import logging
from providers.rt_db_connector import RtDbConnector
from utils.load_config import get_app_config

def create_user_session():
    
    if ('pdf_path' not in st.session_state) or ('logger' not in st.session_state) or ('rt_db_connector' not in st.session_state):
        # dev path
        PDF_PATH = r'Path'
        RERUN_TASK_SCRIPT_PATH = r'Path'
        app_config_file = 'app_config.json'
        current_path = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join( current_path, '..', 'src', 'config') 

        db_config, log_config_file, log_config_file_pl, env = get_app_config(config_path, app_config_file)
        st.session_state.pdf_path = env['pdf_path'] if 'pdf_path' in env else PDF_PATH
        st.session_state.rerun_task_script_path = env['rerun_task_script_path'] if 'rerun_task_script_path' in env else RERUN_TASK_SCRIPT_PATH
        st.session_state.task_api_url = env['srpe_api_task_url']
        st.session_state.email_api_url = env['srpe_api_email_url']
        # st.session_state.srpe_default_cc_emails_lists = env['srpe_default_cc_emails_lists']
        # st.session_state.email_notification_list = env['email_notification_list']
        st.session_state.rerun_task = env['rerun_task']
        st.session_state.srpe_api_auth_header = env['srpe_api_auth_header']
        log_config_file = os.path.join(os.path.dirname(log_config_file), 'frontend_dev_logging.conf')
        
        if 'logger' not in st.session_state:
            logging.config.fileConfig(log_config_file)
            st.session_state.logger = logging.getLogger(__name__)
            st.session_state.logger.info('Main starts')

        if 'rt_db_connector' not in st.session_state:
            st.session_state.rt_db_connector = RtDbConnector(db_config['database']['datawh'], db_config['library'], True, True)