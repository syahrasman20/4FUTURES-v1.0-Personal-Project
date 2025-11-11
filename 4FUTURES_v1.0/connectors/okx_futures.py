from functools import lru_cache
from utils.config_loader import config
from utils.logger import logger
from connectors.custom_okx_client import CustomOKXClient

class OKXFuturesConnector:
    """
    Handles communication with the OKX API, using a custom client and providing
    higher-level methods for fetching aggregated data.
    """
    def __init__(self):
        self.api_key = config.get('OKX_API_KEY')
        self.secret_key = config.get('OKX_SECRET_KEY')
        self.passphrase = config.get('OKX_PASSPHRASE')
        self.demo_trading = config.get('OKX_DEMO_TRADING', True)
        
        self.client = CustomOKXClient(
            api_key=self.api_key, secret_key=self.secret_key,
            passphrase=self.passphrase, demo_trading=self.demo_trading
        )
        logger.info(f"OKX Connector initialized using CustomOKXClient for {'Demo Trading' if self.demo_trading else 'Live Trading'}.")
        self._test_connection()

    def _test_connection(self):
        """Tests the API connection by fetching the aggregated account value."""
        total_value = self.get_total_account_value_usd()
        if total_value is not None and total_value > 0:
            logger.info("OKX API connection successful.")
        else:
            logger.error(f"OKX API connection test failed. Could not retrieve a valid total balance.")

    def get_total_account_value_usd(self):
        """
        Fetches and aggregates the total account value from both Trading and Funding accounts.
        """
        total_value = 0.0
        
        trading_balance_data = self.get_account_balance()
        if trading_balance_data and trading_balance_data.get('code') == '0' and trading_balance_data.get('data'):
            try:
                trading_eq = float(trading_balance_data['data'][0]['totalEq'])
                total_value += trading_eq
                logger.debug(f"Trading Account Equity: {trading_eq:,.2f} USD")
            except (ValueError, IndexError, KeyError):
                logger.error("Could not parse totalEq from trading account balance.")
        else:
            logger.warning("Could not fetch Trading Account balance.")

        funding_balance_data = self.client.get_asset_balances()
        if funding_balance_data and funding_balance_data.get('code') == '0' and funding_balance_data.get('data'):
            funding_total_usd = 0.0
            for asset in funding_balance_data['data']:
                try:
                    asset_value_usd = float(asset.get('eqUsd', 0))
                    funding_total_usd += asset_value_usd
                except (ValueError, KeyError):
                    continue
            total_value += funding_total_usd
            logger.debug(f"Funding Account Equity: {funding_total_usd:,.2f} USD")
        else:
            logger.warning("Could not fetch Funding Account balance.")
            
        logger.info(f"Aggregated Total Account Value: {total_value:,.2f} USD")
        return total_value if total_value > 0 else None

    def get_account_balance(self):
        """Fetches the trading account balance (Unified Account)."""
        return self.client.get_account_balance()

    @lru_cache(maxsize=128)
    def get_instrument_details(self, instId):
        """Fetches and caches instrument details."""
        return self.client.get_instruments(instType='SWAP', instId=instId)

    def get_historical_candles(self, instId, bar='15m', limit='100'):
        """Fetches historical candlestick data."""
        return self.client.get_candlesticks(instId=instId, bar=bar, limit=limit)

    def get_funding_rate_history(self, instId, limit='100', after=None, before=None):
        """Fetches historical funding rate data."""
        return self.client.get_funding_rate_history(instId=instId, limit=limit, after=after, before=before)

    def place_order(self, **kwargs):
        """Places a new order on the exchange."""
        return self.client.place_order(**kwargs)

    def amend_order(self, **kwargs):
        """Amends an existing order."""
        return self.client.amend_order(**kwargs)

    def get_mark_price(self, instId):
        """Fetches the current mark price for a specific instrument."""
        return self.client.get_mark_price(instType='SWAP', instId=instId)

    def close_position(self, instId, mgnMode, posSide):
        """Closes an entire position."""
        return self.client.close_positions(instId=instId, mgnMode=mgnMode, posSide=posSide)

    def get_open_positions(self, instType='SWAP'):
        """Retrieves all open positions."""
        return self.client.get_positions(instType=instType)
            
    def get_positions_history(self, instType='SWAP', limit='10'):
        """Retrieves the history of closed positions."""
        return self.client.get_positions_history(instType=instType, limit=limit)
