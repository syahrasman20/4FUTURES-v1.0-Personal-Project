import time
import pandas as pd
from pathlib import Path
from utils.logger import logger, setup_logger
from utils.config_loader import config
from connectors.okx_futures import OKXFuturesConnector
from connectors.notifier import Notifier
from core.risk_manager import RiskManager
from core.order_manager import OrderManager
from core.position_handler import PositionHandler
from core.strategy_engine import StrategyEngine
from ai.feature_engine import FeatureEngine
from ai.predictor import Predictor
from ai.trainer import ModelTrainer
from utils.heartbeat import write_heartbeat
from utils.equity_logger import equity_logger

trades_at_last_retrain = 0


def count_completed_trades():
    """Counts the number of completed trades (exits) in the history file."""
    history_file = Path(config.get('TRADE_HISTORY_FILE'))
    if not history_file.exists():
        return 0
    try:
        df = pd.read_csv(history_file)
        return len(df[df['type'] == 'EXIT'])
    except pd.errors.EmptyDataError:
        return 0
    except Exception as e:
        logger.error(f"Could not count trades in history file: {e}")
        return 0

def check_and_trigger_retraining(strategy_engine):
    """Checks if the retraining threshold has been met and triggers the process."""
    global trades_at_last_retrain
    
    if not config.get('AUTO_RETRAIN_ENABLED', False):
        return

    retrain_threshold = config.get('RETRAIN_AFTER_N_TRADES', 50)
    completed_trades = count_completed_trades()
    
    if (completed_trades - trades_at_last_retrain) >= retrain_threshold:
        logger.info(f"Trade threshold reached ({completed_trades} trades). Triggering automated retraining.")
        
        try:
            trainer = ModelTrainer()
            trainer.run_training_pipeline()
            
            logger.info("Reloading model in strategy engine to use the newly trained model.")
            strategy_engine.reload_model()
            
            trades_at_last_retrain = completed_trades
            
            notifier = Notifier()
            notifier.send_message("✅ **Auto-Retraining Complete**\nBot is now using the newly trained AI model.")
            
        except Exception as e:
            logger.error(f"An error occurred during automated retraining: {e}", exc_info=True)
            notifier = Notifier()
            notifier.send_message(f"🔥 **ERROR**\nAn error occurred during automated retraining:\n`{e}`")

def main():
    """
    Initializes all components and starts the main trading loop.
    """
    
    global trades_at_last_retrain
    
    setup_logger(config.get('LOG_LEVEL', 'INFO').upper(), config.get('LOG_FILE', 'logs/bot_run.log'))
    logger.info("=============================================")
    logger.info("=== Starting 4FUTURES AI Trading Bot ===")
    logger.info("=============================================")

    try:
        notifier = Notifier()
        connector = OKXFuturesConnector()
        
        if not all([connector.api_key, connector.secret_key, connector.passphrase]):
            logger.critical("API credentials are not fully set. Exiting.")
            return

        risk_manager = RiskManager(connector)
        order_manager = OrderManager(connector)
        position_handler = PositionHandler(connector, order_manager)
        feature_engine = FeatureEngine(config)
        predictor = Predictor(config.get('MODEL_PATH'))
        
        strategy_engine = StrategyEngine(
            connector=connector, risk_manager=risk_manager, position_handler=position_handler,
            feature_engine=feature_engine, predictor=predictor
        )
        logger.info("All components initialized successfully.")
        notifier.send_message("✅ **4FUTURES Bot Started**\nComponents initialized. Auto-retraining enabled.")
        
        trades_at_last_retrain = count_completed_trades()
        logger.info(f"Initial completed trades count: {trades_at_last_retrain}")

    except Exception as e:
        logger.critical(f"Failed to initialize bot components: {e}", exc_info=True)
        return

    cycle_interval_seconds = config.get('STRATEGY_CYCLE_INTERVAL_SECONDS', 900)
    tsl_check_interval_seconds = 15 # Check for TSL every 15 seconds
    next_strategy_run_time = time.time()
    logger.info(f"Starting main trading loop. Strategy cycle: {cycle_interval_seconds}s, TSL check: {tsl_check_interval_seconds}s.")

    while True:
        try:
            if time.time() >= next_strategy_run_time:
                strategy_engine.run_strategy_cycle()
                
                # Log equity for dashboard
                current_equity = risk_manager.get_total_equity_usdt()
                if current_equity:
                    equity_logger.log_equity(current_equity)

                check_and_trigger_retraining(strategy_engine)
                write_heartbeat()
                
                logger.info(f"Strategy cycle complete. Next run in ~{cycle_interval_seconds} seconds.")
                next_strategy_run_time = time.time() + cycle_interval_seconds

            # Always run the TSL management
            position_handler.manage_trailing_stops()

            # Sleep for the shorter interval
            time.sleep(tsl_check_interval_seconds)

        except KeyboardInterrupt:
            logger.info("Bot shutdown requested by user.")
            notifier.send_message("🛑 **4FUTURES Bot Shut Down**")
            break
        except Exception as e:
            logger.error(f"An unexpected error in main loop: {e}", exc_info=True)
            notifier.send_message(f"🔥 **ERROR**\nAn unexpected error occurred in the main loop:\n`{e}`")
            time.sleep(60)

    logger.info("==========================================")
    logger.info("=== 4FUTURES AI Trading Bot Shut Down ===")
    logger.info("==========================================")

if __name__ == '__main__':
    main()