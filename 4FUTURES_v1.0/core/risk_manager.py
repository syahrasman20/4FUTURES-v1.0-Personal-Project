from utils.logger import logger
from utils.config_loader import config

class RiskManager:
    """
    Manages risk, including position sizing, dynamic leverage, and exit price calculation.
    """
    def __init__(self, okx_connector):
        self.connector = okx_connector
        self.max_capital_per_trade = config.get('MAX_POSITION_CAPITAL_PERCENTAGE', 0.05)
        self.default_leverage = config.get('DEFAULT_LEVERAGE', 10)
        self.atr_sl_multiplier = config.get('ATR_SL_MULTIPLIER', 2.0)
        logger.info("Risk Manager initialized.")

    def get_total_equity_usdt(self):
        """Fetches the total equity of the account in USDT."""
        balance_data = self.connector.get_account_balance()
        if not (balance_data and balance_data.get('code') == '0' and balance_data.get('data')):
            logger.error(f"Could not fetch account equity: {balance_data.get('msg') if balance_data else 'No response'}")
            return None
        try:
            return float(balance_data['data'][0]['totalEq'])
        except (IndexError, KeyError, ValueError) as e:
            logger.error(f"Could not parse account equity from response: {e}")
            return None

    def calculate_position_size(self, pair, entry_price, leverage):
        """Calculates the position size in contracts ('sz') based on the capital risk rule."""
        instId = f"{pair}-SWAP"
        instrument_data = self.connector.get_instrument_details(instId)
        
        if not (instrument_data and instrument_data.get('code') == '0' and instrument_data.get('data')):
            logger.error(f"Cannot calculate position size: Failed to get instrument details for {instId}.")
            return None
        
        instrument = instrument_data['data'][0]
        logger.debug(f"Instrument details for {instId}: {instrument}")

        try:
            ctVal = float(instrument['ctVal'])
            ctMult = float(instrument['ctMult'])
        except (KeyError, ValueError) as e:
            logger.error(f"Instrument details for {instId} are missing 'ctVal' or 'ctMult' fields. Full details: {instrument}. Error: {e}")
            return None

        total_equity = self.get_total_equity_usdt()
        if total_equity is None or entry_price <= 0:
            return None

        margin_for_trade = total_equity * self.max_capital_per_trade
        notional_value = margin_for_trade * leverage
        contract_usdt_value = ctVal * entry_price
        
        if contract_usdt_value == 0:
            return None
            
        calculated_size = notional_value / (contract_usdt_value * ctMult)
        final_size = int(calculated_size)

        if final_size == 0:
            logger.warning("Calculated position size is 0. Defaulting to minimum size of 1.")
            final_size = 1
        return str(final_size)

    def determine_leverage(self, atr_normalized=0.0):
        """Determines dynamic leverage based on normalized market volatility (ATR)."""
        if atr_normalized <= 0:
            return self.default_leverage
        if atr_normalized > 0.05:
            leverage = 5
        elif atr_normalized > 0.03:
            leverage = 8
        elif atr_normalized > 0.015:
            leverage = 12
        else:
            leverage = 15
        return leverage

    def _get_adaptive_risk_reward_ratio(self, market_conditions=None):
        """
        Determines the risk/reward ratio adaptively based on market conditions.
        Currently returns a default, but can be enhanced with AI analysis.
        """
        logger.debug(f"Determining adaptive risk/reward ratio for conditions: {market_conditions}")
        return config.get('RISK_REWARD_RATIO', 1.5)

    def calculate_exit_prices(self, entry_price, atr, side):
        """
        Calculates Stop Loss and Take Profit prices based on ATR.

        Args:
            entry_price (float): The entry price of the position.
            atr (float): The current Average True Range value.
            side (str): The side of the position ('long' or 'short').

        Returns:
            dict: A dictionary containing 'stop_loss' and 'take_profit' prices.
        """
        if atr == 0:
            logger.warning("ATR is zero, cannot calculate dynamic exit prices. Returning empty.")
            return {}

        adaptive_rr_ratio = self._get_adaptive_risk_reward_ratio()
        sl_distance = self.atr_sl_multiplier * atr
        tp_distance = sl_distance * adaptive_rr_ratio

        if side == 'long':
            stop_loss = entry_price - sl_distance
            take_profit = entry_price + tp_distance
        elif side == 'short':
            stop_loss = entry_price + sl_distance
            take_profit = entry_price - tp_distance
        else:
            return {}
            
        logger.info(f"Calculated exit prices for {side} trade from entry {entry_price:.4f}: SL={stop_loss:.4f}, TP={take_profit:.4f}")
        return {'stop_loss': f"{stop_loss:.4f}", 'take_profit': f"{take_profit:.4f}"}