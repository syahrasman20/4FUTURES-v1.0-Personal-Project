import pandas as pd
import numpy as np
from pathlib import Path
from utils.logger import logger
from utils.config_loader import config
from ai.model import TradingModel
from ai.transformer_model import TransformerTradingModel

class Predictor:
    """
    Loads a trained model and scaler, and uses them to make trading predictions.
    The model architecture (LSTM or Transformer) is determined by the config file.
    """
    def __init__(self, model_path=None, scaler_path=None, sequence_length=None):
        self.model_path = Path(model_path or config.get('MODEL_PATH', 'data/model_weights/lstm_model.keras'))
        self.scaler_path = Path(scaler_path or config.get('SCALER_PATH', 'data/model_weights/scaler.pkl'))
        self.sequence_length = sequence_length or config.get('SEQUENCE_LENGTH', 60)
        
        model_arch = config.get('MODEL_ARCHITECTURE', 'LSTM')
        if model_arch == 'Transformer':
            model_class = TransformerTradingModel
            logger.info("Predictor using Transformer model architecture.")
        else:
            model_class = TradingModel
            logger.info("Predictor using LSTM model architecture.")

        self.trading_model = model_class(
            model_path=self.model_path,
            scaler_path=self.scaler_path,
            sequence_length=self.sequence_length
        )
        logger.info(f"Predictor initialized with {model_arch} model.")

    def reload_model(self):
        """Reloads the model and scaler from disk. Useful after automated retraining."""
        logger.info(f"Reloading {self.trading_model.__class__.__name__} and scaler...")
        self.trading_model._load_model()
        self.trading_model._load_scaler()

    def predict(self, latest_features_df):
        """
        Makes a prediction based on the latest available features using the TradingModel.

        Args:
            latest_features_df (pd.DataFrame): A DataFrame containing the most recent
                                               sequence of features for prediction.

        Returns:
            tuple: A tuple containing (signal, confidence).
                   - signal (int): The predicted signal (0 for Short, 1 for Hold, 2 for Long).
                   - confidence (float): The probability of the predicted signal.
                   Returns (1, 0.0) if prediction fails.
        """
        return self.trading_model.predict(latest_features_df)