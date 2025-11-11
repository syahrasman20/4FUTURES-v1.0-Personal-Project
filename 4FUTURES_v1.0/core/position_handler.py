from utils.logger import logger
from utils.data_logger import data_logger
import time

class PositionHandler:
    """
    Manages the lifecycle of positions: opening, monitoring, and closing.
    Includes logic for trailing stop-loss.
    """
    def __init__(self, connector, order_manager):
        self.connector = connector
        self.order_manager = order_manager
        self.open_positions = {}
        self.tracked_trades = {}
        self.refresh_open_positions()
        logger.info("Position Handler initialized.")

    def refresh_open_positions(self):
        """Refreshes the cache of open positions from the exchange."""
        logger.debug("Refreshing open positions cache...")
        positions_data = self.connector.get_open_positions()
        self.open_positions.clear()
        if positions_data and positions_data.get('code') == '0' and positions_data.get('data'):
            for pos in positions_data['data']:
                if float(pos.get('pos', 0)) != 0:
                    self.open_positions[pos['instId']] = pos
            logger.info(f"Refreshed positions. Found {len(self.open_positions)} open positions.")
        else:
            logger.debug("Could not refresh open positions or none found.")

    def get_position_for_pair(self, pair):
        """Gets the open position for a specific pair from the cache."""
        return self.open_positions.get(f"{pair}-SWAP")

    def _calculate_activation_threshold(self, confidence):
        """Calculates a dynamic TSL activation threshold based on model confidence."""
        if confidence > 0.9:
            return 0.015 # 1.5% for very high confidence
        elif confidence > 0.75:
            return 0.012 # 1.2% for high confidence
        else:
            return 0.008 # 0.8% for standard confidence

    def _log_entry(self, pair, side, trade_params, order_results):
        """Logs a trade entry."""
        entry_order_id = order_results['entry_res']['data'][0]['ordId']
        sl_order_id = order_results['sl_ordId']
        reason = f"Signal from AI. EntryID: {entry_order_id}, SL_ID: {sl_order_id}"
        
        data_logger.log_trade(
            pair=pair, trade_type='ENTRY', side=side,
            size=trade_params['size'], price=trade_params['current_price'],
            leverage=trade_params['leverage'], reason=reason
        )

    def _log_exit(self, pair, pos_to_close, reason):
        """Logs a trade exit by fetching its PnL from history."""
        time.sleep(2)
        history = self.connector.get_positions_history(instType='SWAP', limit='5')
        pnl = 0.0
        
        if history and history.get('code') == '0' and history.get('data'):
            for closed_pos in history['data']:
                if closed_pos['instId'] == pos_to_close['instId']:
                    pnl = float(closed_pos.get('pnl', 0.0))
                    logger.info(f"Found closed position in history with PnL: {pnl}")
                    break
        
        data_logger.log_trade(
            pair=pair, trade_type='EXIT', side=pos_to_close['posSide'],
            size=pos_to_close['pos'], price=pos_to_close['avgPx'],
            leverage=pos_to_close['lever'], pnl=pnl, reason=reason
        )

    def process_signal(self, pair, signal, trade_params):
        """Processes a trading signal and manages positions accordingly."""
        self.refresh_open_positions()
        current_position = self.get_position_for_pair(pair)
        
        signal_str = "LONG" if signal == 2 else "SHORT"
        pos_side = current_position['posSide'] if current_position else "None"
        
        logger.info(f"Processing signal for {pair}. Signal: {signal_str}, Current Position: {pos_side}")

        # Case 1: No position, and we get a LONG or SHORT signal
        if not current_position and signal in [0, 2]:
            side = 'buy' if signal == 2 else 'sell'
            order_results = self.order_manager.open_position(
                pair, side, trade_params['size'], trade_params['leverage'], trade_params.get('exit_prices')
            )
            if order_results and order_results.get('sl_ordId'):
                self._log_entry(pair, signal_str, trade_params, order_results)
                # Start tracking for TSL
                instId = f"{pair}-SWAP"
                self.tracked_trades[instId] = {
                    "sl_order_id": order_results['sl_ordId'],
                    "activation_threshold": self._calculate_activation_threshold(trade_params['confidence']),
                    "trailing_distance": 0.008, # 0.8% trailing distance
                    "is_activated": False,
                    "highest_price": 0,
                    "lowest_price": float('inf')
                }
                logger.info(f"Started tracking trade {instId} for Trailing Stop Loss.")
            return

        # Case 2: In a position, and we get an opposite signal (flip)
        if current_position:
            is_long = (pos_side == 'long')
            is_short = (pos_side == 'short')
            
            if (is_long and signal == 0) or (is_short and signal == 2):
                flip_to = "SHORT" if is_long else "LONG"
                logger.info(f"Flipping from {pos_side.upper()} to {flip_to} for {pair}.")
                
                # Close the current position
                close_res = self.order_manager.close_position(pair, pos_side)
                if close_res and close_res.get('code') == '0':
                    self._log_exit(pair, current_position, f"Signal flip to {flip_to}")
                
                # Stop tracking the old trade
                if current_position['instId'] in self.tracked_trades:
                    del self.tracked_trades[current_position['instId']]

                # Open the new position
                self.process_signal(pair, signal, trade_params) # Recursive call to open new position
            else:
                logger.info(f"Signal is {signal_str} and already in a {pos_side.upper()} position. Holding.")

    def manage_trailing_stops(self):
        """
        Main loop to manage trailing stop losses for all tracked trades.
        This should be called periodically from the main bot loop.
        """
        if not self.tracked_trades:
            return

        logger.info(f"Managing trailing stops for {len(self.tracked_trades)} tracked trades.")
        self.refresh_open_positions()
        
        # Create a copy of keys to iterate over, as the dictionary may be modified
        for instId in list(self.tracked_trades.keys()):
            tracked_trade = self.tracked_trades[instId]
            position = self.open_positions.get(instId)

            # If position is no longer open, stop tracking it
            if not position:
                logger.info(f"Position {instId} seems to be closed. Stopping TSL tracking.")
                del self.tracked_trades[instId]
                continue

            # Fetch current mark price
            mark_price_data = self.connector.get_mark_price(instId)
            if not (mark_price_data and mark_price_data.get('code') == '0' and mark_price_data['data']):
                logger.warning(f"Could not fetch mark price for {instId}. Skipping TSL check.")
                continue
            
            mark_price = float(mark_price_data['data'][0]['markPx'])
            entry_price = float(position['avgPx'])
            pos_side = position['posSide']
            
            # Logic for LONG positions
            if pos_side == 'long':
                if mark_price > tracked_trade['highest_price']:
                    tracked_trade['highest_price'] = mark_price

                # Activation logic
                if not tracked_trade['is_activated']:
                    if mark_price >= entry_price * (1 + tracked_trade['activation_threshold']):
                        tracked_trade['is_activated'] = True
                        logger.info(f"TSL activated for LONG {instId} at price {mark_price}.")
                
                # Trailing logic
                if tracked_trade['is_activated']:
                    new_sl_price = tracked_trade['highest_price'] * (1 - tracked_trade['trailing_distance'])
                    self.order_manager.amend_order(instId, tracked_trade['sl_order_id'], new_sl_price)

            # Logic for SHORT positions
            elif pos_side == 'short':
                if mark_price < tracked_trade['lowest_price']:
                    tracked_trade['lowest_price'] = mark_price

                # Activation logic
                if not tracked_trade['is_activated']:
                    if mark_price <= entry_price * (1 - tracked_trade['activation_threshold']):
                        tracked_trade['is_activated'] = True
                        logger.info(f"TSL activated for SHORT {instId} at price {mark_price}.")

                # Trailing logic
                if tracked_trade['is_activated']:
                    new_sl_price = tracked_trade['lowest_price'] * (1 + tracked_trade['trailing_distance'])
                    self.order_manager.amend_order(instId, tracked_trade['sl_order_id'], new_sl_price)
