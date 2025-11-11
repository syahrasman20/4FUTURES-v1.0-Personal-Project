import requests
from utils.logger import logger
from utils.config_loader import config

class Notifier:
    """
    Handles sending notifications to external services like Telegram.
    """
    def __init__(self):
        self.enabled = config.get('NOTIFIER_ENABLED', False)
        self.telegram_token = config.get('TELEGRAM_BOT_TOKEN')
        self.telegram_chat_id = config.get('TELEGRAM_CHAT_ID')

        if self.enabled:
            if self.telegram_token and self.telegram_chat_id:
                logger.info("Telegram notifier is enabled.")
            else:
                logger.warning("Notifier is enabled, but Telegram credentials are not fully set in config/.env.")
                self.enabled = False
        else:
            logger.info("Notifier is disabled.")

    def send_message(self, message):
        """
        Sends a message to all configured notification channels.
        """
        if not self.enabled:
            logger.debug(f"Notification suppressed (disabled): {message}")
            return

        self._send_telegram_message(message)

    def _send_telegram_message(self, message):
        """
        Sends a message to a Telegram chat.
        """
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        payload = {
            'chat_id': self.telegram_chat_id,
            'text': message,
            'parse_mode': 'Markdown'
        }
        try:
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            logger.info("Successfully sent notification to Telegram.")
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to send Telegram notification: {e}")
        except Exception as e:
            logger.error(f"An unexpected error occurred while sending Telegram notification: {e}")