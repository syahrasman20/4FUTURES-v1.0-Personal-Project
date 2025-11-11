import requests
import json
import hmac
import base64
import hashlib
import datetime
import pytz
import time
from urllib.parse import urlencode
from utils.logger import logger
from utils.config_loader import config

class CustomOKXClient:
    """
    A custom client for interacting with the OKX API, bypassing the official SDK
    due to persistent issues. This client handles request signing and timestamp
    generation manually.
    """
    def __init__(self, api_key, secret_key, passphrase, demo_trading=True):
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.base_url = "https://www.okx.com"
        self.headers = {
            "Content-Type": "application/json",
            "OK-ACCESS-KEY": self.api_key,
            "OK-ACCESS-PASSPHRASE": self.passphrase,
        }
        if demo_trading:
            self.headers["x-simulated-trading"] = "1"

        logger.info(f"Custom OKX Client initialized for {'Demo Trading' if demo_trading else 'Live Trading'}.")
        
        if self.api_key:
            masked_key = self.api_key[:4] + '...' + self.api_key[-4:]
            logger.info(f"Verifying loaded API Key: {masked_key}")
        else:
            logger.error("API Key was not loaded!")

    def _get_iso_timestamp(self):
        """Generates a UTC timestamp in ISO 8601 format with milliseconds."""
        now_utc = datetime.datetime.now(pytz.utc)
        iso_timestamp = now_utc.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
        return iso_timestamp

    def _sign_request(self, timestamp, method, request_path, body=""):
        """Signs the request according to OKX API documentation."""
        message = timestamp + method.upper() + request_path + body
        mac = hmac.new(bytes(self.secret_key, encoding='utf-8'), bytes(message, encoding='utf-8'), digestmod='sha256')
        return base64.b64encode(mac.digest()).decode()

    def _send_request(self, method, endpoint, params=None, body=None, private=True):
        """Sends a request to the OKX API."""
        params = params or {}
        body = body or {}

        request_path = f"/api/v5{endpoint}"
        if params:
            request_path += "?" + urlencode(params)

        url = self.base_url + request_path
        
        headers = self.headers.copy()
        if private:
            timestamp = self._get_iso_timestamp()
            body_str = json.dumps(body) if body else ""
            headers["OK-ACCESS-TIMESTAMP"] = timestamp
            headers["OK-ACCESS-SIGN"] = self._sign_request(timestamp, method, request_path, body_str)

        try:
            if method.upper() == "GET":
                response = requests.get(url, headers=headers, timeout=10)
            elif method.upper() == "POST":
                response = requests.post(url, headers=headers, json=body, timeout=10)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP Error for {method} {url}: {e.response.status_code} - {e.response.text}")
            return e.response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Request Error for {method} {url}: {e}")
            return {"code": "NETWORK_ERROR", "msg": str(e)}

    def get_instruments(self, instType, instId=None):
        params = {'instType': instType}
        if instId:
            params['instId'] = instId
        return self._send_request("GET", "/public/instruments", params=params, private=False)

    def get_candlesticks(self, instId, bar, limit, after=None, before=None):
        params = {'instId': instId, 'bar': bar, 'limit': limit}
        if after:
            params['after'] = after
        if before:
            params['before'] = before
        return self._send_request("GET", "/market/candles", params=params, private=False)

    def get_funding_rate_history(self, instId, limit='100', after=None, before=None):
        params = {'instId': instId, 'limit': limit}
        if after:
            params['after'] = after
        if before:
            params['before'] = before
        return self._send_request("GET", "/public/funding-rate-history", params=params, private=False)

    def get_mark_price(self, instType, instId=None):
        params = {'instType': instType}
        if instId:
            params['instId'] = instId
        return self._send_request("GET", "/public/mark-price", params=params, private=False)

    def get_account_balance(self):
        return self._send_request("GET", "/account/balance")

    def get_positions(self, instType='SWAP'):
        return self._send_request("GET", "/account/positions", params={'instType': instType})
        
    def get_positions_history(self, instType='SWAP', limit='10'):
        return self._send_request("GET", "/account/positions-history", params={'instType': instType, 'limit': limit})

    def get_asset_balances(self, ccy=None):
        """Fetches balances for the funding account."""
        params = {}
        if ccy:
            params['ccy'] = ccy
        return self._send_request("GET", "/asset/balances", params=params)

    def set_leverage(self, instId, lever, mgnMode, posSide=None):
        body = {'instId': instId, 'lever': lever, 'mgnMode': mgnMode}
        if posSide:
            body['posSide'] = posSide
        return self._send_request("POST", "/account/set-leverage", body=body)

    def place_order(self, **kwargs):
        return self._send_request("POST", "/trade/order", body=kwargs)

    def amend_order(self, **kwargs):
        return self._send_request("POST", "/trade/amend-order", body=kwargs)

    def close_positions(self, instId, mgnMode, posSide):
        body = {'instId': instId, 'mgnMode': mgnMode, 'posSide': posSide}
        return self._send_request("POST", "/trade/close-position", body=body)