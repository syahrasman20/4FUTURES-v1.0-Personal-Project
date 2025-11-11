import pandas as pd
import numpy as np
from utils.logger import logger

class FeatureEngine:
    """
    Generates trading features from market data, now with Multi-Timeframe Analysis (MTA).
    """
    def __init__(self, feature_settings=None):
        if feature_settings is None:
            feature_settings = {}
        self.settings = feature_settings
        logger.info("Feature Engine initialized with MTA capabilities.")

    def create_features(self, base_df, higher_df=None, funding_rate_df=None):
        """
        Adds technical analysis features, including from a higher timeframe and funding rates, to the base DataFrame.

        Args:
            base_df (pd.DataFrame): DataFrame with base timeframe OHLCV data.
            higher_df (pd.DataFrame, optional): DataFrame with higher timeframe OHLCV data.
            funding_rate_df (pd.DataFrame, optional): DataFrame with funding rate history.

        Returns:
            pd.DataFrame: The DataFrame with added feature columns.
        """
        if base_df.empty:
            logger.warning("Base DataFrame is empty. Cannot create features.")
            return base_df

        df = base_df.copy().sort_index(ascending=True)

        if funding_rate_df is not None and not funding_rate_df.empty:
            logger.debug("Adding funding rate feature.")
            fr_df = funding_rate_df.copy()
            fr_df['fundingRate'] = pd.to_numeric(fr_df['fundingRate'])
            fr_df['fundingTime'] = pd.to_numeric(fr_df['fundingTime'])
            fr_df['timestamp'] = pd.to_datetime(fr_df['fundingTime'], unit='ms', utc=True)
            fr_df.set_index('timestamp', inplace=True)
            fr_df = fr_df[['fundingRate']].sort_index()
            df = pd.merge_asof(df, fr_df, left_index=True, right_index=True, direction='backward')
            df['fundingRate'] = df['fundingRate'].ffill()
            logger.info("Merged funding rate feature.")

        if higher_df is not None and not higher_df.empty:
            logger.debug("Performing Multi-Timeframe Analysis.")
            higher_tf_name = self.settings.get('MTA_SETTINGS', {}).get('HIGHER_TIMEFRAME', 'htf')
            
            htf_sma_slow = higher_df['close'].rolling(window=self.settings.get('sma_slow_period', 50)).mean()
            
            htf_features = pd.DataFrame(index=higher_df.index)
            htf_features[f'{higher_tf_name}_sma_slow'] = htf_sma_slow
            htf_features[f'{higher_tf_name}_is_trending_up'] = (higher_df['close'] > htf_sma_slow).astype(int)

            df = pd.merge(df, htf_features, left_index=True, right_index=True, how='left')
            df.ffill(inplace=True)
            logger.info(f"Merged {len(htf_features.columns)} features from higher timeframe.")

        df['sma_fast'] = df['close'].rolling(window=self.settings.get('sma_fast_period', 10)).mean()
        df['sma_slow'] = df['close'].rolling(window=self.settings.get('sma_slow_period', 50)).mean()
        df['ema_fast'] = df['close'].ewm(span=self.settings.get('ema_fast_period', 12), adjust=False).mean()
        df['ema_slow'] = df['close'].ewm(span=self.settings.get('ema_slow_period', 26), adjust=False).mean()

        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0).ewm(alpha=1/self.settings.get('rsi_period', 14), adjust=False).mean()
        loss = -delta.where(delta < 0, 0).ewm(alpha=1/self.settings.get('rsi_period', 14), adjust=False).mean()
        rs = gain / loss
        df['rsi'] = 100 - (100 / (1 + rs))

        df['macd'] = df['ema_fast'] - df['ema_slow']
        df['macd_signal'] = df['macd'].ewm(span=self.settings.get('macd_signal_period', 9), adjust=False).mean()

        bb_window = self.settings.get('bb_period', 20)
        df['bb_mid'] = df['close'].rolling(window=bb_window).mean()
        std_dev = df['close'].rolling(window=bb_window).std()
        df['bb_upper'] = df['bb_mid'] + (std_dev * self.settings.get('bb_std_dev', 2))
        df['bb_lower'] = df['bb_mid'] - (std_dev * self.settings.get('bb_std_dev', 2))
        df['bb_width'] = (df['bb_upper'] - df['bb_lower']) / df['bb_mid']

        high_low = df['high'] - df['low']
        high_close = np.abs(df['high'] - df['close'].shift())
        low_close = np.abs(df['low'] - df['close'].shift())
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        df['atr'] = tr.ewm(alpha=1/self.settings.get('atr_period', 14), adjust=False).mean()
        
        df['log_return'] = np.log(df['close'] / df['close'].shift(1))

        df.dropna(inplace=True)
        return df