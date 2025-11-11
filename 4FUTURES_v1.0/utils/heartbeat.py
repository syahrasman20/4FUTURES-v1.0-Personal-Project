# utils/heartbeat.py
from pathlib import Path
from datetime import datetime, timezone, timedelta
from utils.logger import logger
from utils.config_loader import config

HEARTBEAT_FILE = Path(__file__).parent.parent / 'logs' / 'heartbeat.txt'

def write_heartbeat():
    """Writes the current UTC timestamp to the heartbeat file."""
    try:
        HEARTBEAT_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(HEARTBEAT_FILE, 'w') as f:
            f.write(datetime.now(timezone.utc).isoformat())
        logger.debug("Heartbeat written.")
    except Exception as e:
        logger.error(f"Could not write heartbeat file: {e}")

def check_heartbeat():
    """
    Checks the heartbeat file to determine if the bot is running.

    Returns:
        tuple: A tuple containing (is_running (bool), last_heartbeat (datetime|None)).
    """
    if not HEARTBEAT_FILE.exists():
        return False, None

    try:
        with open(HEARTBEAT_FILE, 'r') as f:
            last_heartbeat_str = f.read().strip()
        
        last_heartbeat = datetime.fromisoformat(last_heartbeat_str)
        
        cycle_interval = config.get('STRATEGY_CYCLE_INTERVAL_SECONDS', 900)
        # Add a grace period (e.g., 2 minutes) to the interval
        allowed_delay = timedelta(seconds=cycle_interval + 120)
        
        if (datetime.now(timezone.utc) - last_heartbeat) > allowed_delay:
            logger.warning(f"Heartbeat is stale. Last seen: {last_heartbeat}")
            return False, last_heartbeat # Stalled
        
        return True, last_heartbeat # Running
    except Exception as e:
        logger.error(f"Could not read or parse heartbeat file: {e}")
        return False, None
