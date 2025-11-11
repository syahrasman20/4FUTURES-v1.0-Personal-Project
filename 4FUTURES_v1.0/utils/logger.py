# utils/logger.py
import logging
import sys
from pathlib import Path

def setup_logger(log_level="INFO", log_file="logs/bot_run.log"):
    """
    Sets up a centralized logger for the application.
    """
    log_file_path = Path(__file__).parent.parent / log_file
    log_file_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("4FUTURES_BOT")
    logger.setLevel(log_level)

    # Prevent duplicate handlers
    if logger.hasHandlers():
        logger.handlers.clear()

    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    file_handler = logging.FileHandler(log_file_path)
    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger

# Initialize logger with default settings; can be reconfigured in main.py
logger = setup_logger()
