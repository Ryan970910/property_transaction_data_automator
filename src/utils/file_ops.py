import os
import shutil

def backup_file(full_file_name):
    backuped_file = None
    if os.path.exists(full_file_name):
        for i in range(1, 100):
            backuped_file = full_file_name + f'.bk{i}'
            if not os.path.exists(backuped_file):
                shutil.move(full_file_name, backuped_file)
                return backuped_file
            
    return backuped_file            


def move_file_with_backup(file, folder_path):
    target_file = os.path.join(folder_path, os.path.basename(file))
    backup_file(target_file)
    shutil.move(file, folder_path)