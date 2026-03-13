import sys
import os
import pandas as pd
import textdistance
import re
import logging
import traceback
import pandas as pd
import unicodedata
from datetime import datetime
import utils.logging_setup as logging_setup
from providers import RtDbConnector

class PtyNameMapper:
    # def __init__(self, pty_name_path=None, dev_name_path=None, output_path=None):
    #     self.pty_name_path = pty_name_path if pty_name_path else os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp", "pty_name_2.xlsx")
    #     self.dev_name_path = dev_name_path if dev_name_path else os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp", "dev_name_2.xlsx")
    #     self.output_path = output_path if output_path else os.path.join(os.path.join(os.environ['USERPROFILE']), 'Downloads')
    #     self.logger = logging.getLogger(__name__)
    def __init__(self, rt_db_connector:RtDbConnector):
        self.rt_db_connector = rt_db_connector
        logging_setup.setup_logging()
        self.logger = logging.getLogger(__name__)
        
    def run_mapper(self):
        func_name = sys._getframe().f_code.co_name
        
        try:
            self.extract_mapping_info()
        
        except Exception as err:
            err_msg = err
            err_traceback = traceback.format_exc()
    
            self.logger.error(f'{func_name}: Error: {err_msg}')
            self.logger.error(f'{func_name}: Traceback: {err_traceback}')
              
    def to_uppercase(self, df):
        #Convert all to upper case
        for col in df.columns:
            df[col] = df[col].str.upper()
        return df 
    
    def remove_useless_words(self, df):
        for col in df.columns:
            df[col] = df[col].str.replace(r'\bBEFORE\b.*', '', regex=True)    
        return df
    
    def remove_brackets(self, df):
        #Remove brackets
        for col in df.columns:
            df[col] = df[col].str.replace(r"\(|\)", "", regex=True)
        return df 
    
    def remove_spaces(self, df):
        #Remove leading and trailing spaces for symbols
        for col in df.columns:
            df[col] = df[col].str.replace(r'\s*-\s*', '-', regex=True)
            df[col] = df[col].str.replace(r'\s*/\s*', '/', regex=True)
            df[col] = df[col].str.replace(r'\s*&\s*', '&', regex=True)
            #Format all dots to "."
            df[col] = df[col].str.replace(r'\s*‧\s*|\s*．\s*|\s*\.\s*', '.', regex=True)
            df[col] = df[col].str.replace(r'(phase)\s+([0-9])', r'\1\2', regex=True, flags=re.IGNORECASE)
            
        return df
     
    def remove_latin(self, text):
        if pd.isnull(text) or not isinstance(text, str):
            return text
        return ''.join(char for char in unicodedata.normalize('NFKD', text) if not unicodedata.combining(char))

    def turn_latin_to_unicode(self, df):
        for col in df.columns:
            df[col] = df[col].apply(self.remove_latin)
        return df

    def remove_roman(self, roman):
        if roman.strip() == " ":
            return ""
        roman_nums = {'I': 1, 'V': 5, 'X': 10}
        decimal, prev_value = 0, 0
        for char in reversed(roman):
            value = roman_nums[char]
            if value < prev_value:
                decimal -= value
            else:
                decimal += value
            prev_value = value
        return str(decimal)

    def convert_roman_in_string(self, text):
        if isinstance(text, str):
            pattern = r'\b(PHASE\s*)([IVX]+)(\s*[A-Z]?)\b'
            result = re.sub(pattern, lambda x: x.group(1) + self.remove_roman(x.group(2)) + x.group(3) if x.group(2) else x.group(0), text)
            return result

    def turn_roman_to_int(self, df):
        for col in df.columns:
            df[col] = df[col].apply(self.convert_roman_in_string)
        return df

    def format_phase(self, df):
        for col in df.columns:
            df[col] = df[col].str.replace(r'\bPh\.?\b|\bPH\.?\b', 'PHASE', regex=True)
        return df

    def remove_formerly_from_text(self, text):
        if text:
            index = text.upper().find("FORMERLY")
            if index != -1:
                return text[:index].strip()
        return text
    
    def apply_remove_formerly(self, df):
        for col in df.columns:
            df[col] = df[col].apply(self.remove_formerly_from_text)
        return df
    
    def add_phase_str(self, df):
        #Add "PHASE" for phase_no_en if not exist
        df['phase_no_en'] = df['phase_no_en'].apply(lambda x: '' if x is None else x)
        df.loc[(~df['phase_no_en'].str.startswith("PHASE")) & (df['phase_no_en']!=''), 'phase_no_en'] = "PHASE" + " " + df['phase_no_en']
        df = self.turn_roman_to_int(df)
        df = self.remove_spaces(df)
        return df
    
    def common_preprocess(self, df):
        df = self.to_uppercase(df)
        df = self.remove_brackets(df)
        df = self.remove_useless_words(df)
        df = self.remove_spaces(df)
        df = self.turn_latin_to_unicode(df)
        df = self.turn_roman_to_int(df)
        df = self.format_phase(df)
        df = self.apply_remove_formerly(df)
        return df

    def cross_join(self, A, B):
        return A.assign(key=1).merge(B.assign(key=1), on='key').drop('key', axis=1)

    def calculate_similarity(self, JaroWinkler, row, new_mapped_name):
        if isinstance(row[new_mapped_name], str):
            return JaroWinkler.normalized_similarity(row['pty_name'], row[new_mapped_name])
        return ''
    
    def concat_phase_name_and_no(self, df):
        df['dev_phase_name_concat_phase_no'] = df['dev_phase_name_en'].str.cat(df['phase_no_en'], sep=" ").str.strip()
        return df
    
    def select_row_with_longest_length(self, group):
        group['pid'] = pd.to_numeric(group['pid'], errors='coerce')
        group.reset_index(inplace = True)
        non_nan_counts = group.notna().sum(axis=1)

        longest_row_index = non_nan_counts.idxmax()
    
        return group.iloc[longest_row_index]
    
    def select_best_match(self, score_cols, group):
        # score_cols_copy = score_cols
        group['pid'] = pd.to_numeric(group['pid'], errors='coerce')

        max_score = -1
        best_match = None
                
        for col in score_cols:
            target_value_dict = {
                "score1_weighted": 0.35,
                "score2_weighted": 0.15,
                "score3_weighted": 0.15,
                "score4_weighted": 0.15,
                "score5_weighted": 0.15
                }           
            max_score_in_col = pd.to_numeric(group[col], errors="coerce").max()
            value_pair = {col:max_score_in_col}
            is_present = all(target_value_dict.get(k) == v for k, v in value_pair.items())
            if max_score_in_col > max_score and is_present:
                max_score = max_score_in_col
                best_match = group.loc[pd.to_numeric(group[col], errors="coerce").idxmax()]

        if best_match is not None:
            return best_match
        
        else:
            return None

    def rearrange_phase_text(self, text):
        #Turn PHASE X / Ph. X OF NAME to NAME PHASE X
        if text:
            parts = re.split(r"\b OF \b", text)
            revert_order = parts[-1] + " " + parts[0]
            rearrange_text = re.sub(r'\b(?:Ph(?:ase)?)(?:\.)?', "PHASE", revert_order, re.IGNORECASE)
            return rearrange_text
        return ''
        
    def remove_space_in_phase_text(self, text):
        #Remove space after PHASE in rearrange_phase_order_name
        if text:
            return re.sub(r'\bPHASE\s+(\d*[A-Z]*)\b', r'PHASE\1', str(text), re.IGNORECASE)
        
    def remove_symbols(self, text):
        if text:
            return re.sub(r'\s*-\s*|\s*/\s*|\s*&\s*|\s*‧\s*|\s*．\s*|\s*\.\s*', ' ', text)
        return ''
    
    def turn_int_to_roman(self, num_str):
        x = ["", "X", "XX", "XXX", "XL", "L", "LX", "LXX", "LXXX", "XC"]
        i = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"]
        tens = x[(int(num_str) % 100) // 10]
        ones = i[int(num_str) % 10]
        roman = tens + ones
        return roman

    def convert_int_to_roman(self, text):
        if isinstance(text, str):
            result = re.sub(r'\d+', lambda x: self.turn_int_to_roman(x.group()), text)
            return result
            
    def extract_mapping_info(self):
        try:
            pty_name_df = pd.DataFrame(self.rt_db_connector.get_info_from_pip_list_table(), dtype=str)
            dev_name_df = pd.DataFrame(self.rt_db_connector.get_record_that_missing_pid(), dtype=str)
            
            pty_name_df = pty_name_df[['pid', 'name', 'address', 'developer', 'sales_manager']].rename(columns={
                                                                                            'name': 'pty_name',
                                                                                            'address': 'pty_address'
                                                                                        })
            dev_name_df = dev_name_df[['srpe_dev_id', 'dev_phase_name_en', 'phase_no_en', 'address_en']]

            # pty_name_df = pd.read_excel(self.pty_name_path, dtype=str)
            # dev_name_df = pd.read_excel(self.dev_name_path, dtype=str)
            # pid_to_pty_name = dict(zip(pty_name_df['pid'], pty_name_df['pty_name']))
            # devid_to_dev_name = dict(zip(dev_name_df['dev_id'], dev_name_df['dev_phase_name_en']))
            
            pty_name_df = self.common_preprocess(pty_name_df)
            dev_name_df = self.common_preprocess(dev_name_df)
            dev_name_df = self.add_phase_str(dev_name_df)
                     
            JaroWinkler = textdistance.JaroWinkler()

            comparison = self.cross_join(pty_name_df, dev_name_df)
            matches = pd.DataFrame(columns=comparison.columns)

            def process_score(df, matches, score_col):
                # df_valid = df[df[score_col] != '']
                df[score_col] = pd.to_numeric(df[score_col], errors='coerce')
                df_valid = df[(df[score_col] != '')]
                if df_valid.empty:
                    return df, matches
                idx_max_scores = df_valid.groupby('pid')[score_col].idxmax()
                best_matches = df_valid.loc[idx_max_scores]
                best_matches = best_matches.loc[best_matches[score_col]>0.99]

                if not matches.empty:
                    matches = pd.concat([matches, best_matches], ignore_index=True)
                else:
                    matches = best_matches
                # #filter out bad matches for further processing
                df = df[df['pid'].isin(matches['pid'])]
                return matches

            comparison['score1'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'dev_phase_name_en'), axis=1)
            matches = process_score(comparison, matches, 'score1')

            comparison = self.concat_phase_name_and_no(comparison)
            comparison['score2'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'dev_phase_name_concat_phase_no'), axis=1)
            matches = process_score(comparison, matches, 'score2')

            comparison['rearrange_phase_order_name'] = comparison['dev_phase_name_en'].apply(self.rearrange_phase_text)
            comparison['score3'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'rearrange_phase_order_name'), axis=1)
            matches = process_score(comparison, matches, 'score3')

            comparison['convert_roman_phase_no_to_int_name'] = comparison['dev_phase_name_concat_phase_no'].apply(self.convert_roman_in_string)
            comparison['score4'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'convert_roman_phase_no_to_int_name'), axis=1)
            matches = process_score(comparison, matches, 'score4')

            # comparison['remove_phase_str_from_convert_roman_name'] = comparison['convert_roman_phase_no_to_int_name'].str.replace(r'\b PHASE[S]? \b', " ", regex=True)
            # comparison['score5'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'remove_phase_str_from_convert_roman_name'), axis=1)
            # matches = process_score(comparison, matches, 'score5')

            # comparison['remove_symbols_name'] = comparison['dev_phase_name_en'].apply(self.remove_symbols)
            # comparison['score6'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'remove_symbols_name'), axis=1)
            # matches = process_score(comparison, matches, 'score6')

            comparison['convert_int_to_roman_name'] = comparison['dev_phase_name_en'].apply(self.convert_int_to_roman)
            comparison['score5'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'convert_int_to_roman_name'), axis=1)
            matches = process_score(comparison, matches, 'score5')

            # comparison['keep_roman_convert_roman_phase_no_to_int_name'] = comparison['convert_roman_phase_no_to_int_name'].apply(self.convert_int_to_roman)
            # comparison['score8'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'keep_roman_convert_roman_phase_no_to_int_name'), axis=1)
            # matches = process_score(comparison, matches, 'score8')

            # comparison['keep_roman_remove_phase_str_from_convert_roman_name'] = comparison['remove_phase_str_from_convert_roman_name'].apply(self.convert_int_to_roman)
            # comparison['score9'] = comparison.apply(lambda row: self.calculate_similarity(JaroWinkler, row, 'keep_roman_remove_phase_str_from_convert_roman_name'), axis=1)
            # matches = process_score(comparison, matches, 'score9')

            comparison['score6'] = comparison.apply(lambda row: JaroWinkler.normalized_similarity(row['pty_address'], row['address_en']), axis=1)
            matches = process_score(comparison, matches, 'score6')

            # Combine perfect matches and remaining comparisons
            final_df = pd.concat([matches], ignore_index=True)
            score_cols = [col for col in final_df.columns if col.startswith('score')]
            weighting_list_dict = {"score1": 0.35,
                                   "score2": 0.15,
                                   "score3": 0.15,
                                   "score4": 0.15,
                                   "score5": 0.15,
                                   "score6": 0.05}
            
            for col in final_df.columns:
                if col in score_cols:
                    weighted_values = pd.to_numeric(final_df[col]) * weighting_list_dict.get(col)
                    final_df.insert(loc = final_df.columns.get_loc(col)+1, 
                                    column = col+'_weighted',
                                    value = weighted_values)
            
            weighted_score_cols = [col for col in final_df.columns if col.endswith('weighted')]

            final_df = final_df.groupby('pid').apply(lambda group: self.select_best_match(weighted_score_cols, group)).reset_index(drop=True)
            if not final_df.empty:
                final_df = final_df[['srpe_dev_id', 'pid']]
                final_df = final_df.dropna(how='all')
                self.logger.info(f'Number of matched result: {len(final_df)}')
                for index, row in final_df.iterrows():
                    self.logger.info(f'Uploading dev_id and pid mapping (srpe_dev_id: {int(row.iloc[0])}, pid: {int(row.iloc[1])}) to db')
                    self.rt_db_connector.update_pid_srpe_dev(srpe_dev_id = int(row.iloc[0]), mapped_pid = int(row.iloc[1]))
            
            else:
                self.logger.info(f'No matched result')
                        
        except Exception as err:
            self.logger.error(f"Error: {err}")
            self.logger.error(f"Traceback: {traceback.format_exc()}")
                