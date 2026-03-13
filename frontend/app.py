import sys
sys.path.insert(1, 'src')

import settings.execution
settings.execution.running_state = "frontend"

import streamlit as st
import os
import logging
import logging.config
from user_session import create_user_session
from st_pages import Page, Section, show_pages, hide_pages, add_page_title

add_page_title(layout="wide")
current_path = os.path.dirname(os.path.abspath(__file__))

show_pages(
    [
        Page(os.path.join(current_path, "pages/welcome.py"), "Home", icon="🏠"),
        Section(name="First Hand Residental", icon=":ledger:"),
        # Pages after a section will be indented
        Page(os.path.join(current_path, "pages/pl_payment_plan.py"), name="Price List Payment Plan", icon=":bookmark_tabs:"),
    ]
)

create_user_session()
