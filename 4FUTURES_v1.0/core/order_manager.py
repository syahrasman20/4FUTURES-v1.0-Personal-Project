from utils.logger import logger
import time

class OrderManager:
    """
    Acts as a clean interface for placing, amending, and closing orders via the exchange connector.
    """
    def __init__(self, connector):
        self.connector = connector
        logger.info("Order Manager initialized.")

    def open_position(self, pair, side, size, leverage, exit_prices=None):
        """
        Opens a new position by placing a market order, and then places a separate
        conditional order for the stop loss.

        Returns:
            dict: A dictionary containing the responses for the entry and SL orders,
                  or None if the entry order fails.
                  {'entry_res': response, 'sl_ordId': sl_order_id}
        """
        instId = f"{pair}-SWAP"
        posSide = 'long' if side == 'buy' else 'short'
        
        # 1. Place the market order to open the position
        entry_order_params = {
            'instId': instId,
            'tdMode': 'cross',
            'side': side,
            'ordType': 'market',
            'sz': size,
            'posSide': posSide,
            'lever': str(leverage)
        }
        logger.info(f"Requesting to open a {posSide} position for {instId} with params: {entry_order_params}")
        entry_res = self.connector.place_order(**entry_order_params)

        if not (entry_res and entry_res.get('code') == '0' and entry_res['data'][0].get('sCode') == '0'):
            logger.error(f"Failed to place entry order for {instId}. Response: {entry_res}")
            return None

        logger.info(f"Entry order placed successfully for {instId}. Order ID: {entry_res['data'][0]['ordId']}")
        time.sleep(2)

        # 2. Place the stop-loss order
        sl_order_id = None
        if exit_prices and 'stop_loss' in exit_prices:
            sl_price = exit_prices['stop_loss']
            sl_side = 'sell' if side == 'buy' else 'buy'
            
            sl_order_params = {
                'instId': instId,
                'tdMode': 'cross',
                'side': sl_side,
                'ordType': 'stop',
                'sz': size,
                'posSide': posSide,
                'slTriggerPx': str(sl_price),
                'slOrdPx': '-1'
            }
            logger.info(f"Requesting to place a stop-loss order for {instId} with params: {sl_order_params}")
            sl_res = self.connector.place_order(**sl_order_params)

            if sl_res and sl_res.get('code') == '0' and sl_res['data'][0].get('sCode') == '0':
                sl_order_id = sl_res['data'][0]['ordId']
                logger.info(f"Stop-loss order placed successfully for {instId}. SL Order ID: {sl_order_id}")
            else:
                logger.error(f"Failed to place stop-loss order for {instId}. Response: {sl_res}")
                logger.critical(f"POSITION FOR {instId} IS OPEN WITHOUT A STOP LOSS!")

        return {
            'entry_res': entry_res,
            'sl_ordId': sl_order_id
        }

    def amend_order(self, instId, order_id, new_sl_price):
        """
        Amends an existing order, specifically for updating a stop-loss price.
        """
        logger.info(f"Requesting to amend SL order {order_id} for {instId} to new price: {new_sl_price}")
        return self.connector.amend_order(
            instId=instId,
            ordId=order_id,
            newSlTriggerPx=str(new_sl_price)
        )

    def close_position(self, pair, position_side):
        """
        Closes an entire position for a given pair and side.
        """
        instId = f"{pair}-SWAP"
        logger.info(f"Requesting to close {position_side} position for {instId}.")
        
        return self.connector.close_position(
            instId=instId,
            mgnMode='cross',
            posSide=position_side
        )
