import psutil

def get_system_stats():
    
    cpu_percent = psutil.cpu_percent()
    mem_percent = psutil.virtual_memory().percent
    
    return cpu_percent, mem_percent
