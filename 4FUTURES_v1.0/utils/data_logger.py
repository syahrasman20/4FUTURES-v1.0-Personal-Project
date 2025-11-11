# utils/data_logger.py
import csv
from pathlib import Path
from datetime import datetime
from threading import Lock
from .logger import logger

class DataLogger:
    """
    Handles writing trade data to a CSV file in a thread-safe manner.
    """
    def __init__(self, file_path='data/trade_history.csv'):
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
                        writer.writerow([
                            "timestamp", "pair", "type", "side", "size", 
                            "price", "leverage", "pnl", "reason"
                        ])
                    logger.info(f"Created trade history file at: {self.file_path}")
                except Exception as e:
                    logger.error(f"Failed to initialize trade history file: {e}")

    def log_trade(self, pair, trade_type, side, size, price, leverage, pnl=0.0, reason=""):
        """
        Logs a single trade entry or exit to the CSV file.
        """
        timestamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        row = [timestamp, pair, trade_type, side, size, price, leverage, pnl, reason]
        
        with self.lock:
            try:
                with open(self.file_path, 'a', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(row)
                logger.debug(f"Logged trade to CSV: {row}")
            except Exception as e:
                logger.error(f"Failed to write to trade history file: {e}")

data_logger = DataLogger()