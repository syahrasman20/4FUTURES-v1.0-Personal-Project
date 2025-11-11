from connectors.okx_futures import OKXFuturesConnector
from utils.logger import logger
from utils.config_loader import config

def test_connection_and_balance():
    logger.info("--- Testing OKX API Connection and Balance ---")
    
    from utils.logger import setup_logger
    setup_logger(config.get('LOG_LEVEL', 'INFO').upper(), config.get('LOG_FILE', 'logs/bot_run.log'))

    try:
        connector = OKXFuturesConnector()
        
        if not all([connector.api_key, connector.secret_key, connector.passphrase]):
            logger.error("API credentials are not fully set in .env or config. Cannot test connection.")
            return

        logger.info("Attempting to fetch account balance...")
        balance_data = connector.get_account_balance()

        if balance_data and balance_data.get('code') == '0':
            logger.info("API Connection Successful!")
            total_equity = balance_data['data'][0]['totalEq']
            logger.info(f"Total Account Equity: {total_equity} USDT")
            details = balance_data['data'][0]['details']
            for detail in details:
                if float(detail['eq']) > 0:
                    logger.info(f"  Asset: {detail['ccy']}, Equity: {detail['eq']}, Available: {detail['availEq']}")
        else:
            logger.error("API Connection Failed or Invalid Credentials.")
            logger.error(f"Response: {balance_data}")

    except Exception as e:
        logger.error(f"An unexpected error occurred during API connection test: {e}", exc_info=True)

if __name__ == '__main__':
    test_connection_and_balance()
