import ctypes  # An included library with Python install.   

BUTTON_TYPE_OK = 0
BUTTON_TYPE_OK_CANCEL = 1
BUTTON_TYPE_ABORT_RETRY_IGNORE = 2
BUTTON_TYPE_YES_NO_CANCEL = 3
BUTTON_TYPE_YES_NO = 4
BUTTON_TYPE_RETRY_CANCEL = 5
BUTTON_TYPE_CANCEL_TRYAGAIN_CONTINUE = 6

def show_message(title, message, button_type):
    return ctypes.windll.user32.MessageBoxW(0, message, title, button_type)