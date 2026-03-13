import os 
import logging
import coloredlogs

def setup_logging():
    env_value = os.getenv('NO_COLOR_LOG')

    if env_value is None:
        coloredlogs.install(level=logging.DEBUG)