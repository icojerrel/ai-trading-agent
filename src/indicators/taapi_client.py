import requests
import os
import time
import logging
from src.config_loader import CONFIG
from datetime import datetime, timedelta

class TAAPIClient:
    def __init__(self):
        self.api_key = CONFIG["taapi_api_key"]
        self.base_url = "https://api.taapi.io/"
        self.cache_ttl = CONFIG.get("taapi_cache_ttl", 60)  # Default 60 seconds
        self._cache = {}  # {cache_key: {"data": response, "expires_at": timestamp}}

    def _get_cache_key(self, url, params):
        """Generate cache key from URL and params."""
        # Exclude secret from cache key
        cache_params = {k: v for k, v in params.items() if k != "secret"}
        return f"{url}?{sorted(cache_params.items())}"

    def _get_cached(self, cache_key):
        """Get cached response if valid."""
        if cache_key in self._cache:
            cached = self._cache[cache_key]
            if datetime.now() < cached["expires_at"]:
                logging.debug(f"TAAPI cache hit: {cache_key}")
                return cached["data"]
            else:
                # Expired, remove from cache
                del self._cache[cache_key]
        return None

    def _set_cache(self, cache_key, data):
        """Store response in cache."""
        self._cache[cache_key] = {
            "data": data,
            "expires_at": datetime.now() + timedelta(seconds=self.cache_ttl)
        }

    def _get_with_retry(self, url, params, retries=3, backoff=0.5):
        """GET with exponential backoff retry and caching."""
        # Check cache first
        cache_key = self._get_cache_key(url, params)
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        # Not in cache, make request
        for attempt in range(retries):
            try:
                resp = requests.get(url, params=params, timeout=10)
                resp.raise_for_status()
                data = resp.json()
                # Cache successful response
                self._set_cache(cache_key, data)
                return data
            except requests.HTTPError as e:
                if e.response.status_code >= 500 and attempt < retries - 1:
                    wait = backoff * (2 ** attempt)
                    logging.warning(f"TAAPI {e.response.status_code}, retrying in {wait}s")
                    time.sleep(wait)
                else:
                    raise
            except requests.Timeout as e:
                if attempt < retries - 1:
                    wait = backoff * (2 ** attempt)
                    logging.warning(f"TAAPI timeout, retrying in {wait}s")
                    time.sleep(wait)
                else:
                    raise
        raise RuntimeError("Max retries exceeded")

    def get_indicators(self, asset, interval):
        params = {
            "secret": self.api_key,
            "exchange": "binance",
            "symbol": f"{asset}/USDT",
            "interval": interval
        }
        rsi_response = self._get_with_retry(f"{self.base_url}rsi", params)
        macd_response = self._get_with_retry(f"{self.base_url}macd", params)
        sma_response = self._get_with_retry(f"{self.base_url}sma", params)
        ema_response = self._get_with_retry(f"{self.base_url}ema", params)
        bbands_response = self._get_with_retry(f"{self.base_url}bbands", params)
        return {
            "rsi": rsi_response.get("value"),
            "macd": macd_response,
            "sma": sma_response.get("value"),
            "ema": ema_response.get("value"),
            "bbands": bbands_response
        }

    def get_historical_indicator(self, indicator, symbol, interval, results=10, params=None):
        base_params = {
            "secret": self.api_key,
            "exchange": "binance",
            "symbol": symbol,
            "interval": interval,
            "results": results
        }
        if params:
            base_params.update(params)
        response = self._get_with_retry(f"{self.base_url}{indicator}", base_params)
        return response

    def fetch_series(self, indicator: str, symbol: str, interval: str, results: int = 10, params: dict | None = None, value_key: str = "value") -> list:
        """Fetch historical series. TAAPI returns {"value": [array]} for simple indicators or {"valueMACD": [...], ...} for complex ones."""
        try:
            data = self.get_historical_indicator(indicator, symbol, interval, results=results, params=params)
            if isinstance(data, dict):
                # Simple indicators: {"value": [1,2,3]}
                if value_key in data and isinstance(data[value_key], list):
                    return [round(v, 4) if isinstance(v, (int, float)) else v for v in data[value_key]]
                # Error response
                if "error" in data:
                    import logging
                    logging.error(f"TAAPI error for {indicator} {symbol} {interval}: {data.get('error')}")
                    return []
            return []
        except Exception as e:
            import logging
            logging.error(f"TAAPI fetch_series exception for {indicator}: {e}")
            return []

    def fetch_value(self, indicator: str, symbol: str, interval: str, params: dict | None = None, key: str = "value"):
        """Fetch single value (no results param). TAAPI returns {"value": number}."""
        try:
            base_params = {
                "secret": self.api_key,
                "exchange": "binance",
                "symbol": symbol,
                "interval": interval
            }
            if params:
                base_params.update(params)
            data = self._get_with_retry(f"{self.base_url}{indicator}", base_params)
            if isinstance(data, dict):
                val = data.get(key)
                return round(val, 4) if isinstance(val, (int, float)) else val
            return None
        except Exception:
            return None
