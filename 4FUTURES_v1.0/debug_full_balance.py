import json
from connectors.okx_futures import OKXFuturesConnector
from utils.logger import logger

def fetch_and_print_all_balances():
    logger.info("--- Fetching All Account Balances for Deep Debugging ---")
    
    try:
        connector = OKXFuturesConnector()
        
        if not all([connector.api_key, connector.secret_key, connector.passphrase]):
            logger.error("API credentials are not set. Cannot run debug.")
            return

        # --- 1. Fetch Trading Account Balance ---
        logger.info("--- 1. Fetching Trading Account Balance (/account/balance) ---")
        trading_balance = connector.get_account_balance()
        if trading_balance:
            print(json.dumps(trading_balance, indent=2))
        else:
            logger.error("Failed to fetch trading account balance.")

        # --- 2. Fetch Funding Account Balance ---
        logger.info("\n--- 2. Fetching Funding Account Balance (/asset/balances) ---")
        funding_balance = connector.client.get_asset_balances()
        if funding_balance:
            print(json.dumps(funding_balance, indent=2))
        else:
            logger.error("Failed to fetch funding account balance.")
            
        logger.info("\n--- Debugging Complete ---")
        logger.info("Review the two JSON outputs above to understand how your total assets are distributed.")

    except Exception as e:
        logger.error(f"An unexpected error occurred during the debug run: {e}", exc_info=True)

if __name__ == '__main__':
    fetch_and_print_all_balances()
