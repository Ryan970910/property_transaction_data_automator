import sys
import os
import shutil
import time
import re
import logging
import traceback
import pdfplumber
import utils.logging_setup as logging_setup

import json
from prettytable import PrettyTable
from typing import List
from .pseudo_word import *
from anytree import AnyNode, RenderTree, Walker

class SrpeTextParser:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.doc = None
        logging_setup.setup_logging()
        
    def convert_text_to_pseudo_word(self, file_name: str) -> PseudoWordDoc:
        func_name = sys._getframe().f_code.co_name
        
        self.doc: PseudoWordDoc = PseudoWordDoc()
        with open(file_name, 'r', encoding='utf-8') as f:
            text_lines = f.readlines()
            f.close()
        for idx, text in enumerate(text_lines):
            paragraph: PseudoParagraph = PseudoParagraph()
            paragraph.Range.Text = text
            self.doc.Paragraphs.append(paragraph)
        if len(text_lines) == 0:
            self.logger.warning(f'{func_name}: {file_name} contain empty lines! Not convert to Pseudo word!')
        else:                                    
            self.logger.info(f'{func_name}: Complete text file {file_name} into Pseudo word')                        
        return self.doc           
    
    def generate_formatted_doc(self, root_node: AnyNode, file_name: str, pdf_rec: dict=None) -> None:
        """Generate Tree Like Document in server folder

        Args:
            root_node (AnyNode): Root of AnyNode Object
            file_name (str): file name with full path for generation
        """
        lines , prefix_next = [], ''
        for pre, fill, node in RenderTree(root_node):
            prefix = f"{pre}{node.bullet_id}"
            no_of_space = len(prefix)
            match = re.search('[├└]', prefix)
            if match is not None:
                prefix_next = f"{prefix[0: match.end()-1]}├".ljust(no_of_space)
            else:
                prefix_next = ""                                
            if len(node.paragraphs) > 0:
                for idx, paragraph in enumerate(node.paragraphs):
                    para_text = paragraph['text'].strip()
                    match_json = re.search('"regex_code"', para_text)
                    table = PrettyTable()
                    if match_json is not None:
                        try:
                            item_text_dict = json.loads(para_text)
                            max_col = 0
                            for i, row in enumerate(item_text_dict['table_dict']):
                                max_col = max(len(row), max_col)
                                
                            for i, row in enumerate(item_text_dict['table_dict']):
                                if len(row) < max_col:
                                    cols_to_add = max_col - len(row)
                                    for j in range(0, cols_to_add):
                                        item_text_dict['table_dict'][i].append('')
                                    
                            table.add_rows(item_text_dict['table_dict'])

                            text_lines = table.get_string(header=False).split('\n')
                        except Exception as error:
                            err_msg = error
                            err_traceback = traceback.format_exc()
                            self.logger.error(f'error: {error} for {para_text}')
                            self.logger.error(f'traceback: {traceback.format_exc()}') 
                    else: 
                        text_lines = [para_text]
                        
                    if idx == 0:
                        prefix_fmt = prefix
                    else:    
                        prefix_fmt = prefix_next   
                    
                    for text in text_lines:
                        lines.append(f"{prefix_fmt} {text}")
            else:                        
                lines.append(f"{prefix}")
        if len(lines) > 0:
            if pdf_rec is not None:
                for i in range(0, 2):
                    if re.search("(第三部份|其他資料|Part 3|Other Information)", lines[i]):
                        lines[i] += f" (srpe_dev_doc_id={pdf_rec['srpe_dev_doc_id']})"
                        break
        with open(file_name, mode='w',encoding='utf-8') as f:
            text = '\n'.join(lines)
            f.write(text)
            f.close()                       
                        