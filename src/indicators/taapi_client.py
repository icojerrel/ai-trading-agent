import requests
import os
import time
import logging
from typing import Any
from collections import deque
from datetime import datetime, timedelta
from src.config_loader import CONFIG

class TAAPIClient:
    """
    Client for interacting with TAAPI.io technical indicators API.

    Implements rate limiting to prevent API quota exhaustion and retry logic
    for transient failures.
    """

    def __init__(self, rate_limit_per_minute: int = 30):
        """
        Initialize TAAPI client with rate limiting.

        Args:
            rate_limit_per_minute: Maximum API calls per minute (default: 30)
        """
        self.api_key = CONFIG["taapi_api_key"]
        self.base_url = "https://api.taapi.io/"
        self.rate_limit_per_minute = rate_limit_per_minute
        self._call_timestamps: deque[datetime] = deque(maxlen=rate_limit_per_minute)

    def _check_rate_limit(self) -> None:
        """
        Check and enforce rate limiting.

        Blocks if rate limit would be exceeded, removing old timestamps
        and sleeping if necessary.
        """
        now = datetime.now()
        cutoff = now - timedelta(minutes=1)

        # Remove timestamps older than 1 minute
        while self._call_timestamps and self._call_timestamps[0] < cutoff:
            self._call_timestamps.popleft()

        # If at limit, wait until oldest call is > 1 minute old
        if len(self._call_timestamps) >= self.rate_limit_per_minute:
            sleep_time = (self._call_timestamps[0] + timedelta(minutes=1) - now).total_seconds()
            if sleep_time > 0:
                logging.warning(f"TAAPI rate limit reached, sleeping {sleep_time:.2f}s")
                time.sleep(sleep_time)
                # Refresh after sleep
                now = datetime.now()
                cutoff = now - timedelta(minutes=1)
                while self._call_timestamps and self._call_timestamps[0] < cutoff:
                    self._call_timestamps.popleft()

        self._call_timestamps.append(now)

    def _get_with_retry(self, url: str, params: dict[str, Any], retries: int = 3, backoff: float = 0.5) -> dict[str, Any]:
        """
        GET request with exponential backoff retry and rate limiting.

        Args:
            url: API endpoint URL
            params: Query parameters
            retries: Maximum retry attempts
            backoff: Initial backoff time in seconds

        Returns:
            JSON response as dictionary

        Raises:
            requests.HTTPError: For non-retryable HTTP errors
            RuntimeError: If max retries exceeded
        """
        self._check_rate_limit()

        for attempt in range(retries):
            try:
                resp = requests.get(url, params=params, timeout=10)
                resp.raise_for_status()
                data = resp.json()

                # Check for API error responses
                if isinstance(data, dict) and "error" in data:
                    logging.error(f"TAAPI API error: {data.get('error')}")

                return data
            except requests.HTTPError as e:
                if e.response.status_code >= 500 and attempt < retries - 1:
                    wait = backoff * (2 ** attempt)
                    logging.warning(f"TAAPI {e.response.status_code}, retrying in {wait}s")
                    time.sleep(wait)
                elif e.response.status_code == 429:  # Rate limit
                    wait = backoff * (2 ** (attempt + 2))  # Longer wait for rate limits
                    logging.warning(f"TAAPI rate limit (429), waiting {wait}s")
                    time.sleep(wait)
                    if attempt < retries - 1:
                        continue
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

    def get_indicators(self, asset: str, interval: str) -> dict[str, Any]:
        """
        Fetch multiple standard indicators for an asset.

        Args:
            asset: Asset symbol (e.g., "BTC")
            interval: Time interval (e.g., "5m", "1h", "4h")

        Returns:
            Dictionary with indicator values
        """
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

    def get_historical_indicator(
        self,
        indicator: str,
        symbol: str,
        interval: str,
        results: int = 10,
        params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """
        Fetch historical data for a specific indicator.

        Args:
            indicator: Indicator name (e.g., "ema", "rsi", "macd")
            symbol: Trading pair (e.g., "BTC/USDT")
            interval: Time interval
            results: Number of historical data points
            params: Additional parameters (e.g., {"period": 20})

        Returns:
            Historical indicator data
        """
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

    def fetch_series(
        self,
        indicator: str,
        symbol: str,
        interval: str,
        results: int = 10,
        params: dict[str, Any] | None = None,
        value_key: str = "value"
    ) -> list[float]:
        """
        Fetch historical series data for an indicator.

        TAAPI returns {"value": [array]} for simple indicators or
        {"valueMACD": [...], ...} for complex ones.

        Args:
            indicator: Indicator name
            symbol: Trading pair
            interval: Time interval
            results: Number of data points
            params: Additional parameters
            value_key: Key to extract from response (e.g., "value", "valueMACD")

        Returns:
            List of indicator values
        """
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

    def fetch_value(
        self,
        indicator: str,
        symbol: str,
        interval: str,
        params: dict[str, Any] | None = None,
        key: str = "value"
    ) -> float | None:
        """
        Fetch single indicator value (no results param).

        TAAPI returns {"value": number}.

        Args:
            indicator: Indicator name
            symbol: Trading pair
            interval: Time interval
            params: Additional parameters
            key: Key to extract from response

        Returns:
            Indicator value or None if error
        """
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
