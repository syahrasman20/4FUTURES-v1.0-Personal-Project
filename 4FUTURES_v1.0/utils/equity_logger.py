# utils/equity_logger.py
import csv
from pathlib import Path
from datetime import datetime
from threading import Lock
from .logger import logger

class EquityLogger:
    """
    Handles writing equity data to a CSV file in a thread-safe manner for dashboard charting.
    """
    def __init__(self, file_path='data/equity_history.csv'):
        self.file_path = Path(__file__).parent.parent / file_path
        self.lock = Lock()
        self._initialize_file()

    def _initialize_file(self):
        """Creates the CSV file with headers if it doesn't exist."""
        with self.lock:
            if not self.file_path.exists():
                try:
                    self.file_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(self.file_path, 'w', newline='') as f:
                        writer = csv.writer(f)
                        writer.writerow(["timestamp", "total_equity_usd"])
                    logger.info(f"Created equity history file at: {self.file_path}")
                except Exception as e:
                    logger.error(f"Failed to initialize equity history file: {e}")

    def log_equity(self, total_equity):
        """
        Logs the total account equity at a specific point in time.
        """
        if total_equity is None:
            return
            
        timestamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        row = [timestamp, total_equity]
        
        with self.lock:
            try:
                with open(self.file_path, 'a', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(row)
                logger.debug(f"Logged equity to CSV: {row}")
            except Exception as e:
                logger.error(f"Failed to write to equity history file: {e}")

equity_logger = EquityLogger()
