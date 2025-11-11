import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from tensorflow import keras
from tensorflow.keras import layers
from keras.utils import to_categorical
from keras.callbacks import EarlyStopping, ReduceLROnPlateau
import joblib
from pathlib import Path
from utils.logger import logger

def transformer_encoder(inputs, head_size, num_heads, ff_dim, dropout=0):
    """A single transformer block."""
    # Normalization and Attention
    x = layers.LayerNormalization(epsilon=1e-6)(inputs)
    x = layers.MultiHeadAttention(
        key_dim=head_size, num_heads=num_heads, dropout=dropout
    )(x, x)
    x = layers.Dropout(dropout)(x)
    res = x + inputs

    # Feed Forward Part
    x = layers.LayerNormalization(epsilon=1e-6)(res)
    x = layers.Conv1D(filters=ff_dim, kernel_size=1, activation="relu")(x)
    x = layers.Dropout(dropout)(x)
    x = layers.Conv1D(filters=inputs.shape[-1], kernel_size=1)(x)
    return x + res

class TransformerTradingModel:
    """
    A Transformer-based deep learning model for time-series prediction.
    The architecture is adapted from the Keras documentation example for time series classification.
    """
    def __init__(self, model_path, scaler_path, sequence_length=60, num_features=None, num_classes=3):
        self.model_path = Path(model_path)
        self.scaler_path = Path(scaler_path)
        self.sequence_length = sequence_length
        self.num_features = num_features
        self.num_classes = num_classes
        self.model = None
        self.scaler = None
        self._load_scaler()

    def _build_model(self):
        """Builds the Transformer model architecture."""
        input_shape = (self.sequence_length, self.num_features)
        
        inputs = keras.Input(shape=input_shape)
        x = inputs
        
        # Stack multiple transformer blocks
        for _ in range(4): # num_transformer_blocks
            x = transformer_encoder(x, head_size=256, num_heads=4, ff_dim=4, dropout=0.1)

        x = layers.GlobalAveragePooling1D(data_format="channels_first")(x)
        
        # MLP head for classification
        for dim in [128]: # mlp_units
            x = layers.Dense(dim, activation="relu")(x)
            x = layers.Dropout(0.4)(x) # mlp_dropout
            
        outputs = layers.Dense(self.num_classes, activation="softmax")(x)
        
        model = keras.Model(inputs, outputs)
        model.compile(optimizer='adam', loss='categorical_crossentropy', metrics=['accuracy'])
        logger.info("Transformer model built successfully.")
        model.summary()
        return model

    def _prepare_data(self, features_df, target_horizon=5, buy_threshold=0.005, sell_threshold=-0.005):
        """
        Scales features and creates sequences for the Transformer model.
        Also creates a categorical target variable.
        (This method is identical to the one in the LSTM model)
        """
        df = features_df.copy()
        
        df['future_return'] = df['close'].pct_change(periods=target_horizon).shift(-target_horizon)
        df['target'] = 1 # Default to Hold
        df.loc[df['future_return'] > buy_threshold, 'target'] = 2 # Long
        df.loc[df['future_return'] < sell_threshold, 'target'] = 0 # Short
        df.dropna(subset=['target', 'future_return'], inplace=True)
        
        feature_cols = [col for col in df.columns if col not in ['open', 'high', 'low', 'close', 'volume', 'future_return', 'target']]
        self.num_features = len(feature_cols)
        
        if self.scaler is None:
            self.scaler = StandardScaler()
            scaled_features = self.scaler.fit_transform(df[feature_cols])
        else:
            scaled_features = self.scaler.transform(df[feature_cols])
            
        X, y = [], []
        for i in range(self.sequence_length, len(scaled_features)):
            X.append(scaled_features[i-self.sequence_length:i])
            y.append(df['target'].iloc[i])
            
        X, y = np.array(X), np.array(y)
        y = to_categorical(y, num_classes=self.num_classes)
        
        logger.info(f"Data prepared into sequences. X shape: {X.shape}, y shape: {y.shape}")
        return X, y

    def train(self, features_df, epochs=50, batch_size=32):
        """Trains the Transformer model."""
        logger.info("Starting Transformer model training...")
        X, y = self._prepare_data(features_df)
        
        if X.shape[0] == 0:
            logger.error("No data available for training after processing. Aborting.")
            return

        self.model = self._build_model()

        early_stopping = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True)
        lr_reduction = ReduceLROnPlateau(monitor='val_loss', patience=5, factor=0.5)

        history = self.model.fit(
            X, y,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=0.2,
            callbacks=[early_stopping, lr_reduction],
            verbose=1
        )
        
        val_accuracy = history.history['val_accuracy'][-1]
        logger.info(f"Model training complete. Final validation accuracy: {val_accuracy:.4f}")
        self.save_model_and_scaler()

    def save_model_and_scaler(self):
        """Saves the trained Keras model and the scaler object."""
        try:
            self.model_path.parent.mkdir(parents=True, exist_ok=True)
            self.model.save(self.model_path)
            logger.info(f"Keras model saved successfully to {self.model_path}")
            
            joblib.dump(self.scaler, self.scaler_path)
            logger.info(f"Scaler saved successfully to {self.scaler_path}")
        except Exception as e:
            logger.error(f"Error saving model or scaler: {e}")

    def _load_model(self):
        """Loads the Keras model from disk."""
        if self.model_path.exists():
            try:
                self.model = keras.models.load_model(self.model_path)
                logger.info("Keras model loaded successfully.")
            except Exception as e:
                logger.error(f"Could not load Keras model: {e}")
        else:
            logger.warning("Keras model file not found. Model needs to be trained.")

    def _load_scaler(self):
        """Loads the scaler object from disk."""
        if self.scaler_path.exists():
            try:
                self.scaler = joblib.load(self.scaler_path)
                logger.info("Scaler loaded successfully.")
            except Exception as e:
                logger.error(f"Could not load scaler: {e}")
        else:
            logger.warning("Scaler file not found. A new one will be created during training.")

    def predict(self, new_features_df):
        """Makes a prediction using the trained Transformer model."""
        if self.model is None: self._load_model()
        if self.scaler is None: self._load_scaler()

        if self.model is None or self.scaler is None:
            logger.error("Model or scaler not loaded. Cannot make predictions.")
            return 1, 0.0

        feature_cols = [col for col in new_features_df.columns if col not in ['open', 'high', 'low', 'close', 'volume', 'future_return', 'target']]
        
        try:
            scaled_features = self.scaler.transform(new_features_df[feature_cols])
            
            if scaled_features.shape[0] < self.sequence_length:
                logger.warning(f"Not enough data ({scaled_features.shape[0]}) for sequence length ({self.sequence_length}). Padding with zeros.")
                padded_features = np.zeros((self.sequence_length, scaled_features.shape[1]))
                padded_features[-scaled_features.shape[0]:] = scaled_features
                input_sequence = padded_features
            else:
                input_sequence = scaled_features[-self.sequence_length:]

            input_sequence = np.expand_dims(input_sequence, axis=0)
            
            prediction = self.model.predict(input_sequence)
            predicted_class = np.argmax(prediction, axis=1)[0]
            confidence = float(prediction[0][predicted_class])
            
            logger.debug(f"Prediction raw: {prediction}, Predicted class: {predicted_class}, Confidence: {confidence:.4f}")
            return predicted_class, confidence
        except Exception as e:
            logger.error(f"Error during prediction: {e}", exc_info=True)
            return 1, 0.0
