import sys
sys.path.insert(0, '../../src')

import re
import streamlit as st
import pandas as pd
import numpy as np
import os
import platform
import streamlit.components.v1 as components
from st_pages import add_page_title
from datetime import datetime, timedelta
from st_aggrid import AgGrid, GridOptionsBuilder, ColumnsAutoSizeMode, GridUpdateMode, JsCode
from streamlit_extras.row import row
from streamlit_extras.grid import grid
from providers.srpe_orm import *
from utils import check_empty_str
from utils import get_credential
from utils.others import is_valid_email
from user_session import create_user_session
from sqlalchemy import delete, text, select, update, insert, sql
from sqlalchemy.orm import sessionmaker
import jinja2
from urllib.parse import quote_plus
from pathlib import Path

import requests

add_page_title(layout="wide")
create_user_session()

# override css style here
# 1) mark page margin narrow
# 2) override textarea font family & size
st.markdown("""
<style>
    .appview-container .main .block-container {
        padding: 2rem 2.5rem;
    }        
    .stTextArea [data-baseweb=base-input] textarea {
        font-family:  "Arial Narrow", "Arial", "Lucida Console", sans-serif;
        font-size: 0.9rem;
    }
    
    div[data-testid=stVerticalBlockBorderWrapper] {
        align-content: flex-end;
    }
</style>         
""", unsafe_allow_html=True)


# cache control to prevent same paramter to get from server frequently
TIME_DELTA = timedelta(seconds=30)
SELECT_BOX_TIME_DELTA = timedelta(seconds=30)

# initial variable
plan_group_id = -1

def log_msg(msg_type, msg):
    if msg_type == 'err':
        st.session_state.logger.error(msg)
    else:
        st.session_state.logger.info(msg)

# clear the input input for for filter when search condition changed
def clear_filter():
    plan_group_id = -1
    if 'txt_tab0_filter' in st.session_state:
        if not check_empty_str(st.session_state.txt_tab0_filter):
            st.session_state.txt_tab0_filter = ''
            log_msg('info','**** clear txt_tab0_filter ****')        

    if 'txt_tab1_unit_filter' in st.session_state:
        if not check_empty_str(st.session_state.txt_tab1_unit_filter):
            st.session_state.txt_tab1_unit_filter = ''        
            log_msg('info','**** clear txt_tab1_unit_filter ****')        
    if 'txt_tab1_info_filter' in st.session_state:
        if not check_empty_str(st.session_state.txt_tab1_info_filter):
            st.session_state.txt_tab1_info_filter = ''        
            log_msg('info','**** clear txt_tab1_info_filter ****')        
    if 'txt_tab2_filter' in st.session_state:
        if not check_empty_str(st.session_state.txt_tab2_filter):
            st.session_state.txt_tab2_filter = ''        
            log_msg('info','**** clear txt_tab2_filter ****')        
    if 'txt_tab3_filter' in st.session_state:
        if not check_empty_str(st.session_state.txt_tab3_filter):
            st.session_state.txt_tab3_filter = ''
            log_msg('info','**** clear txt_tab3_filter ****')        
                
def clear_input():
    # log_msg('info','**** clear input ****')        
    clear_filter()

    if 'sb_pl' in st.session_state:
        st.session_state.sb_pl = None
    if 'sb_dname' in st.session_state:
        st.session_state.sb_dname = None
        
    # clear AGGrid selection        
    clear_grid_selection = """<script>
    ((e) => {
        const iframe = window.parent.document.querySelectorAll('[title="st_aggrid.agGrid"]')[0] || null;
        if(!iframe) return;
            iframe.contentWindow.dispatchEvent( new Event('clear.rows'));
        })()
    </script>
    """
    components.html(clear_grid_selection)      

@st.experimental_dialog("Regenerate Doc")
def regen_task(doc_id, dev_name=None, price_list_no=None):
    st.write(f"Doc Id: **{doc_id}**")
    if dev_name is not None:
       st.write(f"Dev. Name: **{dev_name}**") 
    if price_list_no is not None:
       st.write(f"Price List No: **{price_list_no}**")  
    
    st.write(f"\n")
    
    options = ['2', '3']
    default_option = ['3']
    email_notification = False
    email_input = '' 
    selected_options = st.multiselect("Select the part for regenerating:", options, default = default_option)
    email_task_done = st.checkbox("Email when task done?")

    email_options_with_placeholder = [""] + st.session_state.rerun_task.get('email_notification_list')
    if email_task_done:
        email_input = st.selectbox("Enter your email here:", email_options_with_placeholder)


    st.markdown("<style>div[class='block-container'] div:first-child {margin-bottom: 200px;}</style>", unsafe_allow_html=True)
    
    col_btn1, col_btn2 = st.columns([1,3])
    
    if col_btn1.button("Confirm", disabled=len(selected_options) == 0):
        if email_input != '':
            email_invalid = is_valid_email(email_input.split(": ")[1])
            email_notification = True
            if email_invalid:
                st.error(f'Invalid email: {email_invalid}')
                st.stop()

        kwargs = {
            "price_list_no": price_list_no,
            "doc_id": doc_id,
            "dev_phase_name_en": dev_name
        }
        current_dir = os.path.abspath(__file__)
        root_dir = os.path.abspath(os.path.join(current_dir, '..', '..', '..'))
        template_path = os.path.join(root_dir,'src', 'templates')
        template_loader = jinja2.FileSystemLoader(searchpath=template_path)
        template_env = jinja2.Environment(loader=template_loader)
        template_env.filters['quote_plus'] = lambda x: quote_plus(str(x)) if x else ''
        
        success_template_file = "pl_email_success.html"
        success_template = template_env.get_template(success_template_file)
        success_html_content = success_template.render(**kwargs)
        success_html_content = success_html_content.replace('\n', '<br>').replace('@*', '{').replace('$@', '}')
        
        failure_template_file = "pl_email_failure.html"
        failure_template = template_env.get_template(failure_template_file)
        failure_html_content = failure_template.render(**kwargs)
        failure_html_content = failure_html_content.replace('\n', '<br>').replace('@*', '{').replace('$@', '}')
        
        
        # if email_notification:
        #     email_alert_success_payload = {
        #         "to_emails": email_input.split(": ")[1],
        #         "cc_emails": st.session_state.srpe_default_cc_emails_lists,
        #         "bcc_emails": [],
        #         "subject": "Selected Price List Regenerated Successfully",
        #         "content": success_html_content
        #     }
            
        #     email_alert_failure_payload = {
        #         "to_emails": email_input.split(": ")[1],
        #         "cc_emails": st.session_state.srpe_default_cc_emails_lists,
        #         "bcc_emails": [],
        #         "subject": "Selected Price List Fail To Regenerate",
        #         "content": failure_html_content
        #     }
        
        # else:
        #     email_alert_success_payload = None 
        #     email_alert_failure_payload = None
        if email_notification:
            email_alert_success_payload = st.session_state.rerun_task.get('email_alert_success')
            email_alert_success_payload['to_emails'] = [email_input.split(": ")[1]]
            email_alert_success_payload['content'] = success_html_content
            email_alert_success_payload['subject'] = email_alert_success_payload['subject'].format(
                                                        price_list_no=price_list_no,
                                                        dev_phase_name_en=dev_name
                                                    )
            
            email_alert_failure_payload = st.session_state.rerun_task.get('email_alert_failure')
            email_alert_failure_payload['to_emails'] = [email_input.split(": ")[1]]
            email_alert_failure_payload['content'] = failure_html_content
            email_alert_success_payload['subject'] = email_alert_success_payload['subject'].format(
                                                    price_list_no=price_list_no,
                                                    dev_phase_name_en=dev_name
                                                )
        
        else:
            email_alert_success_payload = None 
            email_alert_failure_payload = None 
            
        payload_to_send = {
            "user_id": os.getlogin(),
            "queue_id": -1,
            "script_path": f'{st.session_state.rerun_task.get("script_path")}',
            "script_args": [f'--pdf_root_path={st.session_state.pdf_path}', f'--doc_ids={doc_id}',f'--reset={selected_options}'],
            "email_alert_success": email_alert_success_payload,
            "email_alert_fail": email_alert_failure_payload
        }
        
        cred_task_api = get_credential(st.session_state.srpe_api_auth_header['X-API-KEY'], None)
        if cred_task_api is not None:
            cc_key_task = cred_task_api.password
            task_auth_header = {'X-API-KEY':cc_key_task}
            
            try:
                task_response = requests.post(st.session_state.task_api_url,json=payload_to_send,headers=task_auth_header)
                task_response.raise_for_status()
                st.rerun()
            except requests.exceptions.HTTPError as http_err:
                st.error(http_err)
                st.stop()
            except requests.exceptions.RequestException as req_err:
                st.error(req_err)
                st.stop()
        
    if col_btn2.button("Cancel"):     
        st.rerun()
    
    
    
@st.experimental_dialog("Save this case for further verification")
def save_case(doc_id, dev_name=None, price_list_no=None):
    st.write(f"Confirm to proceed?\n")
    st.write(f"Doc Id: **{doc_id}**")
    if dev_name is not None:
       st.write(f"Dev. Name: **{dev_name}**") 
    if price_list_no is not None:
       st.write(f"Price List No: **{price_list_no}**")
                               
    verify_status = st.text_input('Status [C-Correct, E-Error, V-Need to Verify, I=Need to Enhance, N-Not Supported]', key='txt_verify_status', value='')
    note = st.text_area("Note", key='txt_note', value='')
    st.write(f"\n") 
    
    col_btn1, col_btn2 = st.columns([1,3])
    if col_btn1.button("Confirm"):
        if check_empty_str(verify_status) or verify_status.upper() not in ('C','E','V','I','N'):
            st.error("Verify status should be C, E or I")
            st.stop()
        
        if verify_status.upper() in ('E','I') and check_empty_str(note):
            st.error("Note should not be empty if Verify status is E or I")
            st.stop()
            
        log_msg('info', 'Start to save case to db')        
        rtn, msg = save_case_to_db(doc_id, verify_status, note)
        if rtn == 0: 
            # onlyyjr  way to quit dialog popup      
            st.rerun()
        else:
            st.error(msg)

    if col_btn2.button("Cancel"):     
        st.rerun()

def save_case_to_db_checked():
    doc_ids_str="8976,8977,8978,8979,9988,9989,9990,9991,2367,2635,8471,9542,9543,9544,9545,9546,9547,9548,3145,3152,4027,1399,9199,9200,9201,370,1793,1805,1806,1807,3057,3058,3059,3060,4075,4388,5344,5346,5349,5350,8321,8322,10181,6383,8996,8997,8998,8999,9000,10370,10372,10374,3176,3188,5741,3609,10712,1821,1823,1825,1826,2697,2702,4143,4144,4149,8301,2292,2315,2325,7837,7840,5075,8309,8313,8315,8317,9197,3221,2730,2780,5769,5770,5771,8513,8515,8219,8223,9308,9912,8269,8985,9524,99,7108,7115,10274,2990,2991,3002,3003,3014,3015,3019,3020,3031,3037,3043,3044,3049,3050,3055,3056,6172,8338,5871,7887,7888,7889,8956,7124,8990,389,6090,6091,6092,6093,9519,9520,9521,9522,9306,9307,6757,6760,8970,8971,8972,8973,8975,9013,9583,9584,9585,10001,9905,9906,9999,10275"
    doc_ids = doc_ids_str.split(',')
    for doc_id in doc_ids:
        log_msg('info', f'begin to generate doc_id: {doc_id}')
        save_case_to_db(doc_id, verify_status='C', note='Batch Save after verified on 240807')    
        log_msg('info', f'end to generate doc_id: {doc_id}')
    
def save_case_to_db(doc_id, verify_status=None, note=None):
    func_name = sys._getframe().f_code.co_name
    rtn, msg = 0, None
    verify_time = datetime.now()
    sql_text = ''
    try:
        Session = sessionmaker(bind=st.session_state.rt_db_connector.engine)
        session = Session()

        sql_texts = []

        verify_time_str = f"""to_date('{verify_time.strftime("%Y-%m-%d %H:%M:%S")}', 'YYYY-MM-DD HH24:MI:SS')"""
        logon_user = os.getlogin()
        
        sql_text = f"""update {TABLE_VERIFY_PL_ISSUE} set verify_rec_status='D', verify_update_by='{logon_user}', verify_update_at=current_timestamp where srpe_dev_doc_id={doc_id} and verify_rec_status='A' 
        """        
        sql_texts.append(sql_text)
                        
        sql_text = f"""insert into {TABLE_VERIFY_PL_ISSUE} (verify_time, verify_rec_status, verify_update_by, verify_create_by, srpe_dev_doc_id, verify_status, note)
            values({verify_time_str}, 'A',  '{logon_user}', '{logon_user}', {doc_id}, '{verify_status.upper()}', '{note.replace("'", "''")}')
        """
        sql_texts.append(sql_text)
                        
        # **** verify_pl_payment_plan_desc
        sql_text = f"""update {TABLE_VERIFY_PL_PAYMENT_PLAN} set verify_rec_status='D', verify_update_at=current_timestamp where srpe_dev_doc_id={doc_id} and verify_rec_status='A' 
        """        
        sql_texts.append(sql_text)
                
        field_list = 'unit_gp_id,payment_term,payment_name,price_list_no,issue_date,discount,type,no_of_date,last_repay_per,first_mortgage,second_mortgage,club_offer_percent,club_offer,limited_time_club_offer_per,limited_club_per_period_end,limited_time_club_offer,limited_club_offer_period_end,stamp_duty_offer_percent,stamp_duty_offer,stamp_duty_subsidy,ssd_base2,stamp_duty_period_end,oth_discount,limited_time_discount,limited_disc_period_end,oth_disc_offer,oth_disc_offer_bef_discount,oth_disc_offer_period_end,furniture_subsidy_disc,furniture_subsidy_disc_per,cash_rebate_percent,limited_time_rebate_per,limited_rebate_per_period_end,cash_rebate,limited_time_rebate,limited_time_rebate_period_end,mortgage_rebate,mortgage_rebate_percent,early_settlement_percent,settlement_period_start,settlement_period_end,settlement_base,occupation_start_days,mortgage_no_of_days,mortgage_ref_date,mortgage_base,early_occupation,rebate_full_deduct,furniture_subsidy,stamp_duty_ad_valorem,pay_meth_id,dev_id,dev_phase_name_en,pid,pty_name,sales_manager,doc_type,file_name,srpe_dev_doc_payment_plan_id,srpe_dev_doc_id,srpe_dev_doc_payment_plan_group_id,rec_status,update_by,update_at,create_at'

        sql_text = f"""insert into {TABLE_VERIFY_PL_PAYMENT_PLAN}(verify_rec_status,verify_time, {field_list})
        select 'A', {verify_time_str}, {field_list} from {VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_DESC_V} 
        where srpe_dev_doc_id={doc_id}
        order by nvl(unit_gp_id, '000'), payment_term
        """
        sql_texts.append(sql_text)
                
        # **** verify_pl_remark_info
        sql_text = f"""update {TABLE_VERIFY_PL_REMARK_INFO} set verify_rec_status='D', verify_update_at=current_timestamp where srpe_dev_doc_id={doc_id} and verify_rec_status='A' """        
        sql_texts.append(sql_text)

        sql_text = f"""insert into {TABLE_VERIFY_PL_REMARK_INFO}(verify_rec_status, verify_time, srpe_dev_doc_remark_info_id,srpe_dev_doc_remark_id,srpe_dev_doc_id,date_from,date_to, unit_count_org, unit_count, info_id_ex,info_text,info_value,info_value_text,value_based,price_based,price_deduct_factor, payment_term, regex_code, info_id, info_sup_text, cond_id, rec_status,update_by,update_at, srpe_dev_doc_remark_info_ops_id )
        select 'A', {verify_time_str}, srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_id, srpe_dev_doc_id, date_from, date_to, unit_count_org, unit_count, info_id_ex, info_text, info_value, info_value_text, value_based, price_based, price_deduct_factor, payment_term, regex_code, info_id, info_sup_text, cond_id, rec_status, update_by, update_at, srpe_dev_doc_remark_info_ops_id
        from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V} 
        where srpe_dev_doc_id={doc_id} and rec_status='A'   
        order by info_text, srpe_dev_doc_remark_id, srpe_dev_doc_remark_info_id
        """
        sql_texts.append(sql_text)
        
        # **** verify_pl_group_unit  
        sql_text = f"""update {TABLE_VERIFY_PL_GROUP_UNIT} set verify_rec_status='D', verify_update_at=current_timestamp where srpe_dev_doc_id={doc_id} and verify_rec_status='A' """        
        sql_texts.append(sql_text)
        
        sql_text = f"""insert into {TABLE_VERIFY_PL_GROUP_UNIT}(verify_rec_status, verify_time, srpe_dev_doc_id, srpe_dev_doc_payment_plan_group_unit_id, srpe_dev_doc_payment_plan_group_id, unit_gp_id, block, flat, floor, unit_full_key, flat_appx, saleable_area_ft, bedroom, store_room, rec_status, update_by, update_at, create_at)
        select 'A', {verify_time_str}, srpe_dev_doc_id, srpe_dev_doc_payment_plan_group_unit_id, srpe_dev_doc_payment_plan_group_id, unit_gp_id, block, flat, floor, unit_full_key, flat_appx, saleable_area_ft, bedroom, store_room, rec_status, update_by, update_at, create_at
        from {VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_UNIT_EX_DESC_V}
        where srpe_dev_doc_id={doc_id} and rec_status='A'   
        order by srpe_dev_doc_payment_plan_group_id, block, flat, floor          
        """   
        sql_texts.append(sql_text)           
        
        for sql_text in sql_texts:
            # print(f'**** {sql_text}')
            session.execute(sql.text(sql_text)) 
            log_msg('info', f'{func_name}: sql done\n{sql_text}')           
            
        session.commit()
        log_msg('info', f'{func_name}: session committed')           
        
    except Exception as err:
        log_msg('info', f'{func_name}: Error: {err}')
        log_msg('info', f'{func_name}: Traceback: {traceback.format_exc()}')
        session.rollback()
        rtn, msg = -1, err
    finally:
        session.close()
        session = None  
    return rtn, msg

def show_search_form():
    if 'doc_id' in st.session_state:
        doc_id = st.session_state.doc_id
    else:
        doc_id = -1
        
    df_dname = get_df_dev_display_name()
                
    # clear input did not work under search_row and now bind to container which works
    search_row = row([1, 1, 1, 1], vertical_align="bottom")
        
    with search_row.container():
        doc_id_return = st.text_input("Search By Doc Id. (e.g. 2381)", on_change=clear_input)
        
    if (not check_empty_str(doc_id_return)) and re.search(r'^\d+$', doc_id_return) is None:
        search_error = row([1, 2], vertical_align="bottom")
        search_error.error('Invalid document id format')
    elif (not check_empty_str(doc_id_return)):
        doc_id = doc_id_return
        st.session_state.doc_id = doc_id

    dev_display_name_selected = search_row.selectbox("Search By Property Name", df_dname['dev_name_display_en'], index=None, key='sb_dname', on_change=clear_filter)
    st.session_state.logger.info(f'Name is {dev_display_name_selected}')

    dev_id = df_dname.loc[df_dname['dev_name_display_en'] == dev_display_name_selected, 'dev_id'].values[0] if dev_display_name_selected is not None else -1
    df_pl = get_df_price_list(dev_id)
    
    dev_price_list_no_selected = search_row.selectbox("Search By Price List", df_pl['price_list_no'], index=None, key='sb_pl', on_change=clear_filter)
    doc_id_return = df_pl.loc[df_pl['price_list_no'] == dev_price_list_no_selected, 'srpe_dev_doc_id'].values[0] if dev_price_list_no_selected is not None else -1
    
    if int(doc_id_return) > 0:
        doc_id = doc_id_return
    st.session_state.logger.info(f'srpe_dev_doc_id is {doc_id}')
            
    with search_row.container():
        col_btn_1, col_btn_2, col_btn_3 = st.columns([1,1, 1])
        if col_btn_1.button('Query'):
            df_res = get_payment_plan(doc_id)

        # if os.getlogin() in ('kennethlo') and platform.node() in ('PIV-5QQCYL3'):
        if os.getlogin() in ('kennethlo', 'ryanchen') and  platform.node().lower() not in ('shkpidmapsp01'):
            if col_btn_2.button("Save Case"):
                save_case(doc_id, dev_display_name_selected, dev_price_list_no_selected)
            # for batch save full set purpose after verfiication                
            # if col_btn_3.button("Save Cases Batch"):
            #     save_case_to_db_checked()

    res_dict = get_pl_info_from_doc_id(doc_id)
    col_1, col_2 = st.columns([0.15, 1])
    with col_1:
        st.write(f"Search Param: Doc Id.: {doc_id}")   
    
    with col_2:
        if len(res_dict) > 0:
            dev_display_name_en, price_list_no = res_dict[0]['dev_phase_name_en'], res_dict[0]['price_list_no']
        else:
            dev_display_name_en, price_list_no = dev_display_name_selected, dev_price_list_no_selected
            
        if st.button("Regenerate Doc",disabled= doc_id == -1):
            regen_task(doc_id, dev_display_name_en, price_list_no)
        
    res_dict = get_last_verify_status(doc_id)
    if len(res_dict) > 0:   
        st.write(f"Verify Status: **{res_dict[0]['verify_status']}** @{res_dict[0]['verify_create_at'].strftime('%Y-%m-%d %H:%M')}, Note: :blue[{res_dict[0]['note'] if res_dict[0]['note'] is not None else ''}] ")
        
    res_dict = get_os_unit(dev_id)        
    if len(res_dict) > 0:   
        st.write(f"Unit Status: **{res_dict[0]['dev_phase_name_en']}**/ {res_dict[0]['sales_manager']}, Sold: {res_dict[0]['sold_unit']}, Remaining: {res_dict[0]['remaining_unit']}")
    
    show_result_form(doc_id)
    
def get_data(sql):
    df_res = None
    if 'rt_db_connector' in st.session_state:
        st.session_state.logger.info(f'run sql = {sql}')
        df_res = pd.read_sql_query(sql, st.session_state.rt_db_connector.engine)
        df_res = df_res.replace({np.nan: None})
        st.session_state.logger.info(f'complete ')
    else:
        print(f'no rt_db_connector can run sql\n {sql}')        
    return df_res    
    

@st.cache_data(ttl=TIME_DELTA/10)
def get_pl_info_from_doc_id(doc_id):
    df_res = None
    if doc_id is None or doc_id == "":
        doc_id = -1
    sql = f"""SELECT * FROM {VIEW_SRPE_DEV_DOC_DESC_V} where srpe_dev_doc_id={doc_id}  """ 
    res_dict = st.session_state.rt_db_connector.query_to_dict(sql)

    return res_dict

    
@st.cache_data(ttl=TIME_DELTA/10)
def get_last_verify_status(doc_id):
    df_res = None
    if doc_id is None or doc_id == "":
        doc_id = -1
    sql = f"""SELECT * FROM VERIFY_PL_ISSUE_DESC_V where VERIFY_rec_status='A' and srpe_dev_doc_id={doc_id}  """ 
    res_dict = st.session_state.rt_db_connector.query_to_dict(sql)

    return res_dict

@st.cache_data(ttl=TIME_DELTA*10)
def get_os_unit(dev_id):
    df_res = None
    sql = f""" select * from PROPERTY_LIST_PIP_DESC_V where dev_id= {dev_id}""" 
    res_dict = st.session_state.rt_db_connector.query_to_dict(sql)

    return res_dict
    
@st.cache_data(ttl=TIME_DELTA)
def get_payment_plan(doc_id):
    df_res = None
    if doc_id is None or doc_id == "":
        doc_id = -1
    sql = f"""select unit_gp_id, payment_term, payment_name, price_list_no, issue_date, discount, type, 
    no_of_date, last_repay_per, first_mortgage, second_mortgage, club_offer_percent, club_offer, 
    limited_time_club_offer_per, limited_club_per_period_end, limited_time_club_offer, limited_club_offer_period_end,
    stamp_duty_offer_percent, stamp_duty_offer, stamp_duty_subsidy, ssd_base2, stamp_duty_period_end, oth_discount, 
    limited_time_discount, limited_disc_period_end, oth_disc_offer, oth_disc_offer_bef_discount, oth_disc_offer_period_end, 
    furniture_subsidy_disc, furniture_subsidy_disc_per,
    cash_rebate_percent, limited_time_rebate_per, limited_rebate_per_period_end, cash_rebate, limited_time_rebate, limited_time_rebate_period_end, 
    mortgage_no_of_days, mortgage_ref_date, mortgage_base, mortgage_rebate, mortgage_rebate_percent, 
    settlement_period_start, settlement_period_end, settlement_base, early_settlement_percent, occupation_start_days, early_occupation, rebate_full_deduct, furniture_subsidy, stamp_duty_ad_valorem, 
    pay_meth_id, dev_id, dev_phase_name_en, pid, 
    pty_name, sales_manager, doc_type, revision_date, file_name, srpe_dev_doc_payment_plan_id, srpe_dev_doc_id, srpe_dev_doc_payment_plan_group_id, rec_status, update_by, update_at, create_at
from {VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_DESC_V} 
where srpe_dev_doc_id={doc_id}
order by nvl(unit_gp_id, '0'), payment_term     
""" 
    df_res = get_data(sql)

    return df_res

@st.cache_data(ttl=TIME_DELTA)
def get_plan_group_unit(group_id):
    if (isinstance(group_id, float) and np.isnan(group_id)) or group_id is None or group_id == "":
        group_id = -1
    
    sql = f"""
    select t1.unit_full_key, t1.block, t1.flat, t1.floor, t1.flat_appx, t1.bedroom, t1.store_room, t1.saleable_area_ft, t1.update_at
    from {VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_UNIT_EX_DESC_V} t1  
    where srpe_dev_doc_payment_plan_group_id={group_id}   
    order by t1.block, t1.flat, t1.floor      
    """
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_plan_group_info(group_id):
    if (isinstance(group_id, float) and np.isnan(group_id)) or group_id is None or group_id == "":
        group_id = -1

    sql = f"""
select srpe_dev_doc_remark_info_ops_id as ops_id, info_text, para_text, info_id_ex, info_value, info_value_text, date_from, date_to, price_deduct_factor, value_based, regex_code, update_by, update_at from {VIEW_SRPE_DEV_DOC_PAYMENT_PLAN_GROUP_INFO_DESC_V}
where srpe_dev_doc_payment_plan_group_id={group_id}   
order by info_text, srpe_dev_doc_remark_id
    """    
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_df_remark_info_all(doc_id):
    
    if doc_id is None or doc_id == "":
        doc_id = -1
            
    sql = f"""
select date_from, date_to, unit_count, info_id_ex, info_text, info_value, info_value_text, value_based, price_based, price_deduct_factor, payment_term, regex_code, update_by, update_at, srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_id, srpe_dev_doc_id, srpe_dev_doc_remark_info_ops_id
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V }
where srpe_dev_doc_id={doc_id} and rec_status='{REC_STATUS_ACTIVE}'   
order by info_text, srpe_dev_doc_remark_id, srpe_dev_doc_remark_info_id
    """
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_df_remark_info_no_unit_info(doc_id):

    if (isinstance(doc_id, float) and np.isnan(doc_id)) or doc_id is None or doc_id == "":
        doc_id = -1
    
    sql = f"""
select srpe_dev_doc_remark_info_ops_id as ops_id, srpe_dev_doc_remark_id as r_id, date_from, date_to, info_id_ex, para_text, info_text, info_value, info_value_text, value_based, price_based, price_deduct_factor, payment_term, unit_count, update_by, update_at, regex_code
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_AGG_DESC_FOR_PAYTERM_V }
where srpe_dev_doc_id={doc_id} and unit_count = 0 and rec_status='{REC_STATUS_ACTIVE}'
and info_id not in ('payment_plan','payment_type','payday_within','last_pay_percent','other_im_discount_staff_percent','specific_condition')
order by info_text, srpe_dev_doc_remark_id, srpe_dev_doc_remark_info_id
    """
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_df_price_list_unit(doc_id):

    if (isinstance(doc_id, float) and np.isnan(doc_id)) or doc_id is None or doc_id == "":
        doc_id = -1
    
    sql = f"""
select t1.page_no, t1.unit_full_key, t1.block, t1.flat, t1.floor, t1.flat_appx, t1.list_price, nvl(t1.saleable_area_ft, t2.saleable_area) as saleable_area_ft, t2.bedroom, t2.store_room, t1.update_at from {VIEW_SRPE_DEV_PRICE_LIST_UNIT_DESC_V} t1 
left outer join {VIEW_CPT_UNIT_PIP_DEV_DESC_V} t2 on 
    t1.pid=t2.pid and 
    nvl(t1.block, '@@@')=nvl(t2.block, '@@@') and 
    nvl(t1.flat, '@@@')=nvl(t2.flat, '@@@') and 
    nvl(t1.floor, '@@@')=nvl(t2.floor, '@@@')
where t1.srpe_dev_doc_id={doc_id}
order by t1.srpe_dev_price_list_unit_id
    """
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_df_remark_para(doc_id):
    if (isinstance(doc_id, float) and np.isnan(doc_id)) or doc_id is None or doc_id == "":
        doc_id = -1
    
    sql = f"""
select srpe_dev_doc_remark_id,bullet_id,bullet_text,line_no,date_from,date_to,regex_code,para_text_sup,sup_para_text,table_list,data_type,data_type_regex_code,lang_code_1,lang_score_1,lang_code_2,lang_score_2,keywords,payment_term,title,title_tc,bullet_order,parent_srpe_dev_doc_remark_id from {VIEW_SRPE_DEV_DOC_REMARK_PARA_DESC_V}
where srpe_dev_doc_id={doc_id}
order by srpe_dev_doc_remark_id
    """
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_df_remark(doc_id):
    if (isinstance(doc_id, float) and np.isnan(doc_id)) or doc_id is None or doc_id == "":
        doc_id = -1
    
    sql = f"""
select srpe_dev_doc_remark_id,srpe_dev_doc_id,bullet_id,bullet_text,bullet_level,bullet_order,regex_code,date_from,date_to,date_regex_code,date_type,child_count,lang,score,keywords,payment_term,title,title_tc,sup_para_text,para_join_text,rec_status,update_by,update_at,parent_srpe_dev_doc_remark_id from {VIEW_SRPE_DEV_DOC_REMARK_DESC_V}
where srpe_dev_doc_id={doc_id}
order by srpe_dev_doc_remark_id
    """
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_df_remark_info_unit(doc_id):

    if (isinstance(doc_id, float) and np.isnan(doc_id)) or doc_id is None or doc_id == "":
        doc_id = -1
    
    sql = f"""
select unit_full_key, block, flat, floor, bullet_id, info_id_ex, info_value, info_value_text, price_deduct_factor, bedroom, store_room, brochure_saleable_area, update_at, srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_id from {VIEW_SRPE_DEV_DOC_REMARK_INFO_UNIT_DESC_FOR_PAYTERM_V}
where srpe_dev_doc_id={doc_id}
order by bullet_id
    """
    return get_data(sql)

@st.cache_data(ttl=TIME_DELTA)
def get_df_unit_entitled_benefit(doc_id):
    if (isinstance(doc_id, float) and np.isnan(doc_id)) or doc_id is None or doc_id == "":
        doc_id = -1
    
    sql = f"""
select bullet_id, info_id_ex, info_value, info_value_text, price_deduct_factor, unit_gp_id, unit_full_key, block, flat, floor, flat_appx,
    bedroom, store_room, saleable_area_ft, update_at, srpe_dev_doc_remark_info_id, srpe_dev_doc_remark_id 
from {VIEW_SRPE_DEV_DOC_REMARK_INFO_UNIT_AGG_DESC_FOR_PAYTERM_V}
where srpe_dev_doc_id={doc_id} and info_id not in ('payment_term','payment_plan')
order by bullet_id, info_id_ex, block, flat, floor
    """
    print(f'***\n{sql}')
    return get_data(sql)
    
@st.cache_data(ttl=SELECT_BOX_TIME_DELTA)
def get_df_dev_display_name():
    sql = """select dev_phase_name_en || ' (' || pid || '/' || dev_id || ')[' || parser_pl_enabled || ']' as dev_name_display_en, dev_id, pid from srpe_dev_desc_v 
order by dev_phase_name_en"""
    return get_data(sql)  

@st.cache_data(ttl=SELECT_BOX_TIME_DELTA)
def get_df_price_list(dev_id):
    sql = f"""select price_list_no || ' (' || to_char(revision_date, 'YYYY-MM-DD') || ')' || '[' || srpe_dev_doc_id || ']' ||
    '[' || case when file_name is not null then 'F' else 'N' end || '/' ||
    file_conv_status_part1 || file_conv_status_part2 || file_conv_status_part3 || ']'
    as price_list_no, srpe_dev_doc_id 
from srpe_dev_doc_desc_v where dev_id={dev_id} and doc_type='{DOC_TYPE_PRICE_LIST}'
order by price_list_no"""
    return get_data(sql)  

@st.cache_data(ttl=SELECT_BOX_TIME_DELTA)
def get_dev_doc_id(dev_id, price_list_no):
    sql = f"select doc_id from {TABLE_SRPE_DEV_DOC} where dev_id = {dev_id} and price_list_no = {price_list_no}"
    res_dict = st.session_state.rt_db_connector.query_to_dict(sql)
    return res_dict[0]['doc_id'] if len(res_dict) > 0 else None

@st.cache_data(ttl=SELECT_BOX_TIME_DELTA)
def get_file_info(doc_id):
    remark3_content = None
    sql = f"select dev_id, file_name from {TABLE_SRPE_DEV_DOC} where srpe_dev_doc_id = {doc_id}"
    res_dict = st.session_state.rt_db_connector.query_to_dict(sql)
    
    file_path_txt = 'Please contact Admin to download and generate'
    file_path_pdf = 'Please contact Admin to download and generate'
    
    file_ready = False
    if len(res_dict) > 0:
        if res_dict[0]['file_name'] is not None:
            file_ready = True
            file_base_name = os.path.splitext(res_dict[0]['file_name'])[0]
            file_path_txt = rf"{st.session_state.pdf_path}\{res_dict[0]['dev_id']}\price_list\remark\{file_base_name}_remark_formatted.txt"
            file_path_pdf = rf"{st.session_state.pdf_path}\{res_dict[0]['dev_id']}\price_list\{file_base_name}.pdf"

    remark3_content = None
    
    if file_ready:
        if os.path.exists(file_path_txt):
            with open(file_path_txt, mode='r', encoding='utf-8') as f:
                remark3_content = f.readlines()
    
    return file_path_txt, file_path_pdf, remark3_content

    
def create_common_column_config_for_st_dataframe(df):
    
    column_config ={}
    for column in df.columns:
    # width = None for auto-size not work
        if column in ['srpe_dev_doc_remark_info_id','srpe_dev_doc_remark_id','srpe_dev_doc_id', 'parent_srpe_dev_doc_remark_id', 'r_id', 'ops_id']:
            column_config[column] = st.column_config.NumberColumn(column, format="%d")            
        elif column in ['list_price']:
            column_config[column] = st.column_config.NumberColumn(column, width="medium")            
        elif column in ['salesable_area_ft']:
            column_config[column] = st.column_config.NumberColumn(column, width="medium")            
        elif column in ['info_id_ex', 'info_text', 'bullet_id']:
            column_config[column] = st.column_config.Column(column, width="medium")
        elif column in ['info_value_text']:
            column_config[column] = st.column_config.Column(column, width="large")
        elif column in ['date_from','date_to']:
            column_config[column] = st.column_config.DateColumn(column, format="YYYY-MM-DD", width="small")
        elif column in ['update_at']:
            column_config[column] = st.column_config.DatetimeColumn(column, width="medium")
    
    return column_config

# cannot use this as limited by local browser behavior to load local network resource
def open_page_by_file(file_path):
    file_path_safe = file_path.replace(' ','%20').replace('\\', '/')
    url = f"file:///{file_path_safe}"
    open_page(url)

def open_page(url):
    open_script = f"""
<script type="text/javascript">
    window.open('{url}', '_blank').focus();
</script>
    """
    components.html(open_script)

def show_result_form(doc_id):
    plan_group_id = -1

  
    st.session_state.df_plan = get_payment_plan(doc_id)
    st.session_state.df_plan_group_unit = get_plan_group_unit(plan_group_id)
    st.session_state.df_plan_group_info = get_plan_group_info(plan_group_id)
    st.session_state.df_remark_info_all = get_df_remark_info_all(doc_id)
    st.session_state.df_remark_info_no_unit_info = get_df_remark_info_no_unit_info(doc_id)
    st.session_state.df_price_list_unit = get_df_price_list_unit(doc_id)
    st.session_state.df_remark_info_unit = get_df_remark_info_unit(doc_id)
    st.session_state.df_remark_para = get_df_remark_para(doc_id)
    st.session_state.df_remark = get_df_remark(doc_id)
    st.session_state.df_unit_entitled_benefit = get_df_unit_entitled_benefit(doc_id)
    
    file_path_txt, file_path_pdf, remark3_content = get_file_info(doc_id)
    st.session_state.file_path_txt = file_path_txt
    st.session_state.file_path_pdf = file_path_pdf
    st.session_state.remark3_content = remark3_content
    
    builder = GridOptionsBuilder.from_dataframe(st.session_state.df_plan)
    builder.configure_pagination(enabled=True)    
    builder.configure_selection(selection_mode='single', use_checkbox=False)    
    
    on_first_data_rendered = JsCode("""
        function(event) {
            const api = event.api; 
                window.addEventListener('clear.rows', (e) => {
                    api.deselectAll(); 
                    console.log('row to be deselected');
                });    
            }                                    
    """)
        
    builder.configure_grid_options(onFirstDataRendered=on_first_data_rendered)
    
    # date format follow moment.js date format setting
    # https://momentjs.com/docs/#/displaying/
    for field in ('issue_date', 'limited_rebate_per_period_end', 'limited_time_rebate_period_end', 'limited_club_offer_period_end', 'limited_club_per_period_end', 'limited_disc_period_end', 'stamp_duty_period_end', 'revision_date'):
        builder.configure_column(field, type=["customDateTimeFormat"], custom_format_string='yyyy-MM-dd')

    for field in ('update_at', 'create_at'):
        builder.configure_column(field, type=["customDateTimeFormat"], custom_format_string='yyyy-MM-dd HH:mm:ss')
        
    grid_options = builder.build()

    # column width unit is under "px"
    column_defs = grid_options["columnDefs"]
    for col_def in column_defs:
        col_name = col_def["field"]    
        if col_name in ( 'issue_date', 'unit_gp_id', 'first_mortgage', 'second_mortgage', 'ssd_base2', 'rec_status', 'update_by'):
            col_def["width"] = 100
        elif col_name in ('payment_term', 'no_of_date', 'last_repay_per'):
            col_def["width"] = 130
        elif col_name in ('dev_id', 'type'):
            col_def["width"] = 80
        elif col_name in ('limited_time_club_offer_per', 'limited_club_per_period_end', 'limited_time_club_offer'):
            col_def["width"] = 200
        elif col_name in ('furniture_subsidy_disc_per', 'furniture_subsidy_disc'):
            col_def["width"] = 180
        elif col_name in ('limited_club_offer_period_end'):
            col_def["width"] = 210
        elif re.search(r"(period|bef_discount|time_rebate|time_discount|ad_valorem)", col_name):
            col_def["width"] = 200
        elif col_name in ('file_name'):
            col_def["width"] = 300
        elif re.search(r"(stamp)", col_name):
            col_def["width"] = 150
        elif re.search(r"(rebate|early|offer|furniture)", col_name):
            col_def["width"] = 150
        elif re.search(r"_(percent|per)$", col_name):
            col_def["width"] = 100
        elif re.search(r"_(discount)$", col_name):
            col_def["width"] = 120

        if col_name == 'first_mortgage':
            col_def['headerName'] = '1st Mort'
        elif col_name == 'second_mortgage':
            col_def['headerName'] = '2nd Mort'
        else:
            col_def['headerName'] = re.sub(r"(.*)(_percent|_per)$", '\g<1> %', col_name)
    
    # file_path_txt, file_path_pdf = None, None
    # if len(st.session_state.df_plan.index) > 0:
    #     dev_id=st.session_state.df_plan["dev_id"].iloc[0]
    #     file_name=os.path.splitext(st.session_state.df_plan["file_name"][0])[0]
    #     file_path_txt = rf"{st.session_state.pdf_path}\{dev_id}\price_list\remark\{file_name}_remark_formatted.txt"
    #     file_path_pdf = rf"{st.session_state.pdf_path}\{dev_id}\price_list\{file_name}.pdf"
    #     file_path_safe = file_path_txt.replace(' ','%20')

        # add link here in order to open in new file
        # st.markdown(f'<a href="file:///{file_path_safe}" target="_blank">Formatted document</a>', unsafe_allow_html=True)

    st.write('#### Payment Plan Information ####')
    st.write('##### File Information #####')
    # should add "2" space char before next line \n
    doc_grid = grid([1, 15], [1, 15],  vertical_align="center")
    doc_grid.write(f'Formatted Doc:')
    # doc_grid.button('Open', on_click=open_page_by_file, args=(st.session_state.file_path_txt,), key='open_text_file')
    doc_grid.code(f'{st.session_state.file_path_txt}')
    doc_grid.write(f'Original PDF:')
    # doc_grid.button('Open', on_click=open_page_by_file, args=(st.session_state.file_path_pdf,), key='open_pdf_file')
    doc_grid.code(f'{st.session_state.file_path_pdf}')

    # get payment plan per document 
    # "res_plan" will be returned
    # 1) on create
    # 2) on row selected
    res_plan = AgGrid(
        st.session_state.df_plan,
        gridOptions=grid_options,
        allow_unsafe_jscode=True,
        ColumnsAutoSizeMode=ColumnsAutoSizeMode.FIT_CONTENTS,
        key='grid_plan',
    )
    # columns_auto_size_mode=ColumnsAutoSizeMode.FIT_CONTENTS,

    # based on row select which is returned from res_plan, query information PER "group id"
    if res_plan is not None:
        selected_data = res_plan.selected_data
        if (selected_data is not None) and ('srpe_dev_doc_payment_plan_group_id' in selected_data):
            plan_group_id = selected_data['srpe_dev_doc_payment_plan_group_id'][0] if selected_data['srpe_dev_doc_payment_plan_group_id'][0] is not None else -1
        else:
            plan_group_id = -1
    else:
        plan_group_id = -1                            


    st.session_state.df_plan_group_unit = get_plan_group_unit(plan_group_id)                    
    st.session_state.df_plan_group_info = get_plan_group_info(plan_group_id)
       
        
    tabs = st.tabs(['Agg. Info w/o Unit', 'Agg. Info with Unit', 'Price List Unit', 'Benefit linked to which Unit'])        
    
    with tabs[0]:
        search_tab0 = row([1, 2], vertical_align="bottom")
        # if text_input more than one, should input key as unique identify to prevent duplication
        # query = search_tab0.empty()
        query = search_tab0.text_input("Filter Data", key='txt_tab0_filter')

        if query and len(st.session_state.df_remark_info_no_unit_info.index > 0):
            mask = st.session_state.df_remark_info_no_unit_info.map(lambda x: query.lower() in str(x).lower()).any(axis=1)
            filtered_tab0_df = st.session_state.df_remark_info_no_unit_info[mask]        
        else:
            filtered_tab0_df = st.session_state.df_remark_info_no_unit_info.copy()            
        
        column_config = create_common_column_config_for_st_dataframe(st.session_state.df_remark_info_no_unit_info)                
        st.dataframe(filtered_tab0_df, column_config=column_config, hide_index=True)        

    with tabs[1]:
        c_col1, c_col2 = st.columns([7,13])
        
        with c_col1:
            search_tab1 = row([3, 1], vertical_align="middle")
            
            query_tab1_col1_filter = search_tab1.text_input("Filter Data", key='txt_tab1_unit_filter')
            query_tab1_col1_by_regex = search_tab1.checkbox('By regex', key='chk_tab1_unit_filter_regex')

            if query_tab1_col1_filter and len(st.session_state.df_plan_group_unit.index > 0) and (not query_tab1_col1_by_regex):
                mask = st.session_state.df_plan_group_unit.map(lambda x: query_tab1_col1_filter.lower() in str(x).lower()).any(axis=1)
                filtered_tab1_unit_df = st.session_state.df_plan_group_unit[mask]        
            elif query_tab1_col1_filter and len(st.session_state.df_plan_group_unit.index > 0) and (query_tab1_col1_by_regex):
                st.session_state.logger.info(f'query_tab1 : {query_tab1_col1_filter}')
                str_pattern = re.compile(query_tab1_col1_filter)
                mask = st.session_state.df_plan_group_unit.map(lambda x: re.search(str_pattern, str(x)) if x is not None else False).any(axis=1)
                filtered_tab1_unit_df = st.session_state.df_plan_group_unit[mask]                        
            else:
                filtered_tab1_unit_df = st.session_state.df_plan_group_unit.copy()            
            column_config = create_common_column_config_for_st_dataframe(st.session_state.df_plan_group_unit)                            
            st.dataframe(filtered_tab1_unit_df, column_config=column_config, hide_index=True)
            st.write(f'Unit Count: {len(filtered_tab1_unit_df.index)}')

        with c_col2:
            query = st.text_input("Filter Data", key='txt_tab1_info_filter')

            if query and len(st.session_state.df_plan_group_info.index > 0):
                mask = st.session_state.df_plan_group_info.map(lambda x: query.lower() in str(x).lower()).any(axis=1)
                filtered_tab1_info_df = st.session_state.df_plan_group_info[mask]        
            else:
                filtered_tab1_info_df = st.session_state.df_plan_group_info.copy()            
            column_config = create_common_column_config_for_st_dataframe(st.session_state.df_plan_group_info)                                        
            st.dataframe(filtered_tab1_info_df, column_config=column_config, hide_index=True)
        
    with tabs[2]:
        search_tab2 = row([1, 3], vertical_align="center")
        
        query_tab2 = search_tab2.text_input("Filter Data", key='txt_tab2_filter')
        query_by_regex = search_tab2.checkbox('By regex')
        if query_tab2 and len(st.session_state.df_price_list_unit.index > 0) and (not query_by_regex):
            mask = st.session_state.df_price_list_unit.map(lambda x: query_tab2.lower() in str(x).lower()).any(axis=1)
            filtered_tab2_df = st.session_state.df_price_list_unit[mask]        
        elif query_tab2 and len(st.session_state.df_price_list_unit.index > 0) and (query_by_regex):
            st.session_state.logger.info(f'query_tab2 : {query_tab2}')
            str_pattern = re.compile(query_tab2)
            mask = st.session_state.df_price_list_unit.map(lambda x: re.search(str_pattern, str(x)) if x is not None else False).any(axis=1)
            filtered_tab2_df = st.session_state.df_price_list_unit[mask]        
        else:
            filtered_tab2_df = st.session_state.df_price_list_unit.copy()          
        column_config = create_common_column_config_for_st_dataframe(st.session_state.df_price_list_unit)
        st.dataframe(filtered_tab2_df, column_config=column_config, hide_index=True)
        st.write(f'Unit Count: {len(filtered_tab2_df.index)}')        

    with tabs[3]:
        search_tab3 = row([1, 2], vertical_align="center")

        query = search_tab3.text_input("Filter Data", key='txt_tab3_filter')
        if query and len(st.session_state.df_unit_entitled_benefit.index > 0):
            mask = st.session_state.df_unit_entitled_benefit.map(lambda x: query.lower() in str(x).lower()).any(axis=1)
            filtered_tab3_df = st.session_state.df_unit_entitled_benefit[mask]        
        else:
            filtered_tab3_df = st.session_state.df_unit_entitled_benefit.copy()            
        column_config = create_common_column_config_for_st_dataframe(st.session_state.df_unit_entitled_benefit)
        st.dataframe(filtered_tab3_df, column_config=column_config, hide_index=True)

        st.write(f'Record Count: {len(filtered_tab3_df.index)}')
        
    # read text file 
    st.write('#### Remark 3 Formatted Document ####')
    remark3_content = "".join(st.session_state.remark3_content) if st.session_state.remark3_content is not None and len(st.session_state.remark3_content) > 0 else ""
    out_text = st.text_area("",  remark3_content, height= 500 )

    st.write('#### Overall remark info detail ####')                
                
    tab_remark_infos = st.tabs(['srpe_dev_doc_remark_info_agg_desc_for_payterm_v', 'srpe_dev_doc_remark_info_unit_desc_v', 'srpe_dev_doc_remark_para_desc_v', 'srpe_dev_doc_remark_desc_v'])        

    with tab_remark_infos[0]:
        search_ri_0 = row([1, 2], vertical_align="center")
        query = search_ri_0.text_input("Filter Data", key='txt_search_ri_0')
        if query and len(st.session_state.df_remark_info_all.index > 0):
            mask = st.session_state.df_remark_info_all.map(lambda x: query.lower() in str(x).lower()).any(axis=1)
            filtered_search_ri_0_df = st.session_state.df_remark_info_all[mask]        
        else:
            filtered_search_ri_0_df = st.session_state.df_remark_info_all.copy()     
                    
        column_config = create_common_column_config_for_st_dataframe(st.session_state.df_remark_info_all)                                        
        st.dataframe(filtered_search_ri_0_df, column_config=column_config, hide_index=True)            

    with tab_remark_infos[1]:
        
        search_ri_1 = row([1, 2], vertical_align="center")
        query = search_ri_1.text_input("Filter Data", key='txt_search_ri_1')
        if query and len(st.session_state.df_remark_info_unit.index > 0):
            mask = st.session_state.df_remark_info_unit.map(lambda x: query.lower() in str(x).lower()).any(axis=1)
            filtered_search_ri_1_df = st.session_state.df_remark_info_unit[mask]        
        else:
            filtered_search_ri_1_df = st.session_state.df_remark_info_unit.copy()     
                    
        
        column_config = create_common_column_config_for_st_dataframe(st.session_state.df_remark_info_unit)                                        
        st.dataframe(filtered_search_ri_1_df, column_config=column_config, hide_index=True)   
        
    with tab_remark_infos[2]:
        
        search_ri_1 = row([1, 2], vertical_align="center")
        query = search_ri_1.text_input("Filter Data", key='txt_search_ri_2')
        if query and len(st.session_state.df_remark_para.index > 0):
            mask = st.session_state.df_remark_para.map(lambda x: query.lower() in str(x).lower()).any(axis=1)
            filtered_search_ri_2_df = st.session_state.df_remark_para[mask]        
        else:
            filtered_search_ri_2_df = st.session_state.df_remark_para.copy()     
                    
        
        column_config = create_common_column_config_for_st_dataframe(st.session_state.df_remark_para)                                        
        st.dataframe(filtered_search_ri_2_df, column_config=column_config, hide_index=True)                     


    with tab_remark_infos[3]:
        
        search_ri_1 = row([1, 2], vertical_align="center")
        query = search_ri_1.text_input("Filter Data", key='txt_search_ri_3')
        if query and len(st.session_state.df_remark.index > 0):
            mask = st.session_state.df_remark.map(lambda x: query.lower() in str(x).lower()).any(axis=1)
            filtered_search_ri_3_df = st.session_state.df_remark[mask]        
        else:
            filtered_search_ri_3_df = st.session_state.df_remark.copy()     
                    
        
        column_config = create_common_column_config_for_st_dataframe(st.session_state.df_remark)                                        
        st.dataframe(filtered_search_ri_3_df, column_config=column_config, hide_index=True)                     

    
if 'rt_db_connector' in st.session_state:
    show_search_form()        
else:
    print('Initalisation not ready.')    