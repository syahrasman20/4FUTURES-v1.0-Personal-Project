# test_telegram.py
from connectors.notifier import Notifier
from utils.logger import logger
from utils.config_loader import config # Ensure config is loaded for Notifier

def test_telegram_connection():
    """
    Initializes the Notifier and sends a test message.
    """
    logger.info("--- Starting Telegram Connection Test ---")
    try:
        # Re-enable notifier temporarily for this test if it was disabled
        original_notifier_status = config.get('NOTIFIER_ENABLED', False)
        if not original_notifier_status:
            config['NOTIFIER_ENABLED'] = True # Temporarily enable for test
            logger.info("Temporarily enabled notifier for Telegram test.")

        notifier = Notifier()
        if notifier.enabled:
            logger.info("Notifier is enabled. Sending test message...")
            # The Notifier class itself logs success/failure
            notifier.send_message("✅ **Telegram Connection Test**\nThis is a test message from the 4FUTURES AI Trading Bot.")
            logger.info("Test message sent. Please check your Telegram. Check logs for success/failure.")
        else:
            logger.warning("Notifier is disabled in the configuration. Test skipped. Please ensure NOTIFIER_ENABLED is True in settings.yaml or .env.")
    except Exception as e:
        logger.error(f"An error occurred during the Telegram test: {e}", exc_info=True)
    finally:
        # Restore original notifier status
        if not original_notifier_status:
            config['NOTIFIER_ENABLED'] = original_notifier_status
            logger.info("Restored original notifier status.")

if __name__ == '__main__':
    test_telegram_connection()
