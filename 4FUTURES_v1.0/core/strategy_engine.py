from utils.logger import logger
from utils.config_loader import config
import pandas as pd

class StrategyEngine:
    """
    Orchestrates the trading strategy, now with Multi-Timeframe Analysis (MTA).
    """
    def __init__(self, connector, risk_manager, position_handler, feature_engine, predictor):
        self.connector = connector
        self.risk_manager = risk_manager
        self.position_handler = position_handler
        self.feature_engine = feature_engine
        self.predictor = predictor
        self.trading_pairs = config.get('TRADING_PAIRS', [])
        self.mta_settings = config.get('MTA_SETTINGS', {})
        logger.info(f"Strategy Engine initialized for pairs: {self.trading_pairs}")

    def _get_market_data(self, pair, timeframe, limit):
        """Fetches and prepares market data for a given pair and timeframe."""
        instId = f"{pair}-SWAP"
        logger.info(f"Fetching {limit} candles for {instId} at {timeframe} interval...")
        candle_data = self.connector.get_historical_candles(instId, bar=timeframe, limit=str(limit))
        
        if not (candle_data and candle_data.get('code') == '0' and candle_data.get('data')):
            logger.error(f"Could not fetch market data for {instId} at {timeframe}: {candle_data.get('msg') if candle_data else 'No response'}")
            return pd.DataFrame()

        df = pd.DataFrame(candle_data['data'], columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'volCcy', 'volCcyQuote', 'confirm'])
        df['timestamp'] = pd.to_datetime(pd.to_numeric(df['timestamp']), unit='ms', utc=True)
        df.set_index('timestamp', inplace=True)
        df = df[['open', 'high', 'low', 'close', 'volume']].astype(float)
        return df.iloc[::-1]

    def run_strategy_cycle(self):
        """Executes one full cycle of the trading strategy for all configured pairs."""
        logger.info("--- Starting new strategy cycle ---")
        for pair in self.trading_pairs:
            self.analyze_and_trade(pair)

    def analyze_and_trade(self, pair):
        """Analyzes a single pair using MTA and executes a trade if a signal is found."""
        logger.info(f"--- Analyzing pair: {pair} ---")
        
        base_timeframe = config.get('FEATURE_SETTINGS', {}).get('CANDLESTICK_INTERVAL', '15m')
        lookback_period = config.get('FEATURE_SETTINGS', {}).get('LOOKBACK_PERIOD', 100)
        
        base_df = self._get_market_data(pair, timeframe=base_timeframe, limit=lookback_period)
        if base_df.empty: return

        higher_df = None
        if self.mta_settings.get('ENABLED', False):
            higher_timeframe = self.mta_settings.get('HIGHER_TIMEFRAME', '1h')
            higher_df = self._get_market_data(pair, timeframe=higher_timeframe, limit=lookback_period)

        funding_rate_history = self.connector.get_funding_rate_history(f"{pair}-SWAP", limit='100')
        funding_rate_df = pd.DataFrame()
        if funding_rate_history and funding_rate_history.get('code') == '0' and funding_rate_history.get('data'):
            funding_rate_df = pd.DataFrame(funding_rate_history['data'])
            logger.info(f"Fetched {len(funding_rate_df)} funding rate records for {pair}.")
        else:
            logger.warning(f"Could not fetch funding rate history for {pair}.")

        features_df = self.feature_engine.create_features(base_df, higher_df, funding_rate_df)
        if features_df.empty:
            logger.warning(f"Skipping {pair} as not enough data to generate features.")
            return

        feature_columns_only = features_df.drop(columns=['open', 'high', 'low', 'close', 'volume'], errors='ignore')
        signal, confidence = self.predictor.predict(feature_columns_only)

        if signal == 1:
            logger.info(f"Signal for {pair} is HOLD. No action taken.")
            return
        
        logger.info(f"Signal for {pair} is {'LONG' if signal == 2 else 'SHORT'} with {confidence:.2%} confidence.")

        if signal not in [0, 2]:
            logger.warning(f"Received unexpected signal '{signal}' for {pair}. Expected 0, 1, or 2. Aborting.")
            return
        
        self._handle_trade_signal(pair, signal, confidence, features_df)

    def _handle_trade_signal(self, pair, signal, confidence, features_df):
        """Calculates trade parameters and passes the signal to the PositionHandler."""
        # Based on ai/model.py: 0=Short, 2=Long
        signal_str = "long" if signal == 2 else "short"
        last_row = features_df.iloc[-1]
        current_price = last_row['close']
        atr = last_row.get('atr', 0)
        
        leverage = self.risk_manager.determine_leverage(atr / current_price if current_price > 0 else 0)
        position_size = self.risk_manager.calculate_position_size(pair, current_price, leverage)

        if not position_size or int(position_size) == 0:
            logger.warning(f"Could not calculate a valid position size for {pair}. Aborting trade.")
            return

        exit_prices = self.risk_manager.calculate_exit_prices(current_price, atr, signal_str)

        trade_params = {
            'size': position_size, 'leverage': leverage,
            'current_price': current_price, 'exit_prices': exit_prices,
            'confidence': confidence
        }
        
        self.position_handler.process_signal(pair=pair, signal=signal, trade_params=trade_params)

    def reload_model(self):
        """Reloads the AI model in the predictor."""
        self.predictor.reload_model()