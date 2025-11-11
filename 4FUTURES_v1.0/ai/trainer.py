import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
import time
import numpy as np
from utils.logger import logger
from utils.config_loader import config
from connectors.okx_futures import OKXFuturesConnector
from ai.feature_engine import FeatureEngine

class ModelTrainer:
    """
    Orchestrates training a new AI model with Multi-Timeframe Analysis (MTA) data.
    """
    def __init__(self):
        self.connector = OKXFuturesConnector()
        self.feature_engine = FeatureEngine(config)
        self.model_path = config.get('MODEL_PATH')
        self.scaler_path = config.get('SCALER_PATH')
        self.sequence_length = config.get('SEQUENCE_LENGTH', 60)
        self.training_pairs = config.get('TRADING_PAIRS', [])
        self.mta_settings = config.get('MTA_SETTINGS', {})
        self.num_classes = 3 
        self.model = None
        
        # Dynamically select the model class based on config
        model_arch = config.get('MODEL_ARCHITECTURE', 'LSTM')
        if model_arch == 'Transformer':
            from ai.transformer_model import TransformerTradingModel
            self.model_class = TransformerTradingModel
            logger.info("Using Transformer model architecture.")
        else:
            from ai.model import TradingModel
            self.model_class = TradingModel
            logger.info("Using LSTM model architecture.")

        logger.info("Model Trainer initialized.")

    def fetch_full_history(self, pair, timeframe, num_candles=2000):
        """Fetches a large batch of historical data, handling API pagination."""
        instId = f"{pair}-SWAP"
        logger.info(f"Fetching {num_candles} candles for {instId} at {timeframe} for training...")
        all_data = []
        end_ts = None
        
        while len(all_data) < num_candles:
            limit = min(num_candles - len(all_data), 100)
            params = {'instId': instId, 'bar': timeframe, 'limit': str(limit)}
            if end_ts:
                params['after'] = end_ts

            candle_data = self.connector.client.get_candlesticks(**params)
            
            if not (candle_data and candle_data.get('code') == '0' and candle_data.get('data')):
                logger.error(f"Failed to fetch training data for {instId}: {candle_data.get('msg')}")
                break
            
            new_data = candle_data['data']
            all_data.extend(new_data)
            end_ts = new_data[-1][0]
            
            if len(new_data) < 100:
                logger.info(f"Reached the end of available historical data for {timeframe}.")
                break
            time.sleep(0.2)

        if not all_data: return pd.DataFrame()

        df = pd.DataFrame(all_data, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'volCcy', 'volCcyQuote', 'confirm'])
        df['timestamp'] = pd.to_datetime(pd.to_numeric(df['timestamp']), unit='ms', utc=True)
        df.set_index('timestamp', inplace=True)
        df = df[['open', 'high', 'low', 'close', 'volume']].astype(float)
        return df.iloc[::-1]

    def run_training_pipeline(self):
        """Executes the full training pipeline with MTA."""
        model_arch = config.get('MODEL_ARCHITECTURE', 'LSTM')
        logger.info(f"--- Starting new model training pipeline with {model_arch} ---")
        
        combined_features = pd.DataFrame()
        base_timeframe = config.get('FEATURE_SETTINGS', {}).get('CANDLESTICK_INTERVAL', '15m')
        higher_timeframe = self.mta_settings.get('HIGHER_TIMEFRAME', '1H')
        mta_enabled = self.mta_settings.get('ENABLED', False)

        for pair in self.training_pairs:
            logger.info(f"Processing data for {pair}...")
            base_df = self.fetch_full_history(pair, timeframe=base_timeframe)
            
            higher_df = None
            if mta_enabled:
                higher_df = self.fetch_full_history(pair, timeframe=higher_timeframe)

            if not base_df.empty:
                funding_rate_history = self.connector.get_funding_rate_history(f"{pair}-SWAP", limit='100')
                funding_rate_df = pd.DataFrame()
                if funding_rate_history and funding_rate_history.get('code') == '0' and funding_rate_history.get('data'):
                    funding_rate_df = pd.DataFrame(funding_rate_history['data'])
                    logger.info(f"Fetched {len(funding_rate_df)} funding rate records for {pair}.")
                else:
                    logger.warning(f"Could not fetch funding rate history for {pair}.")

                features = self.feature_engine.create_features(base_df, higher_df, funding_rate_df)
                combined_features = pd.concat([combined_features, features])
        
        if combined_features.empty:
            logger.error("No data available for training. Aborting pipeline.")
            return
            
        logger.info(f"Total of {len(combined_features)} data points for training.")
        
        feature_cols_for_model = [col for col in combined_features.columns if col not in ['open', 'high', 'low', 'close', 'volume']]
        
        # Instantiate the selected model class
        self.model = self.model_class(
            model_path=self.model_path,
            scaler_path=self.scaler_path,
            sequence_length=self.sequence_length,
            num_features=len(feature_cols_for_model),
            num_classes=self.num_classes
        )
        
        self.model.train(combined_features)
        
        logger.info("--- Model training pipeline complete ---")

if __name__ == '__main__':
    trainer = ModelTrainer()
    trainer.run_training_pipeline()