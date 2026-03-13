import os
import json
import platform

def get_app_config(config_path=None, app_config_file="app_config.json"):
    db_config, log_config_file, log_config_file_pl, env = None, None, None, None
    db_config_file = None
    
    if not (config_path):
        config_path = os.path.join(os.getcwd(), 'src', 'config')
    
    app_config_file_path = os.path.join(config_path, app_config_file)
    
    if not os.path.exists(app_config_file_path):
        print(f'App config file {app_config_file_path} do not exist. Pls check.')
        return db_config, log_config_file, log_config_file_pl, env
    else:
        with open(app_config_file_path, encoding='UTF-8') as f:
            app_config = json.load(f)       
        
        # read environment for program
        env = app_config['env']            
        if env in app_config['envs']:

            db_config_file = os.path.join(config_path, app_config['envs'][env]['db_config'])
            if not os.path.exists(db_config_file):
                print(f'App config file {db_config_file} do not exist. Pls check.')
            else:
                with open(db_config_file, encoding='UTF-8') as f:
                    db_config = json.load(f)

            log_config_file = os.path.join(config_path, app_config['envs'][env]['log_config'])
            if not os.path.exists(log_config_file):
                print(f'Log config file {log_config_file} do not exist. Pls check.')  
                 
            log_config_file_pl = os.path.join(config_path, app_config['envs'][env]['log_config_pl'])   
            if not os.path.exists(log_config_file_pl):
                print(f'Log config file {log_config_file_pl} do not exist. Pls check.')  
                    
        else:
            print(f'Environment to load {env} do not exist. Pls check.')

    return db_config, log_config_file, log_config_file_pl, app_config['envs'][env]  
 

def get_pdf_path_config(app_path):
    if not (app_path):
        app_path = os.getcwd()
    with open(os.path.join(app_path, 'config', 'pdf_path.dev.json')) as f:
        pdf_path_config = json.load(f)
    return pdf_path_config