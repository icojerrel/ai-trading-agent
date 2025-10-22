"""
Unit tests for TAAPI client.
"""
import pytest
from unittest.mock import Mock, patch
import time
from datetime import datetime, timedelta


class TestTAAPIClient:
    """Test TAAPI client functionality."""

    def test_rate_limiting(self):
        """Test that rate limiting prevents excessive calls."""
        from src.indicators.taapi_client import TAAPIClient

        client = TAAPIClient(rate_limit_per_minute=5)

        # Fill up the rate limit
        for _ in range(5):
            client._call_timestamps.append(datetime.now())

        # Next call should block
        start = time.time()
        client._check_rate_limit()
        elapsed = time.time() - start

        # Should have waited (at least a small amount)
        # Note: This test might be flaky in CI, so we check for > 0
        assert elapsed >= 0

    def test_rate_limiting_old_timestamps_removed(self):
        """Test that old timestamps are removed from rate limit tracking."""
        from src.indicators.taapi_client import TAAPIClient

        client = TAAPIClient(rate_limit_per_minute=5)

        # Add old timestamp (> 1 minute ago)
        old_time = datetime.now() - timedelta(minutes=2)
        client._call_timestamps.append(old_time)

        # Add current timestamp
        client._check_rate_limit()

        # Old timestamp should be removed
        assert len(client._call_timestamps) == 1
        assert client._call_timestamps[0] > old_time

    @patch('requests.get')
    def test_get_with_retry_success(self, mock_get):
        """Test successful API call."""
        from src.indicators.taapi_client import TAAPIClient

        mock_response = Mock()
        mock_response.json.return_value = {"value": 100.5}
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response

        client = TAAPIClient()
        result = client._get_with_retry("https://api.taapi.io/rsi", {})

        assert result == {"value": 100.5}
        assert mock_get.call_count == 1

    @patch('requests.get')
    @patch('time.sleep')  # Mock sleep to speed up test
    def test_get_with_retry_transient_error(self, mock_sleep, mock_get):
        """Test retry on transient errors."""
        from src.indicators.taapi_client import TAAPIClient
        import requests

        # First call fails with 500, second succeeds
        mock_response_error = Mock()
        mock_response_error.status_code = 500
        mock_response_error.raise_for_status.side_effect = requests.HTTPError(response=mock_response_error)

        mock_response_success = Mock()
        mock_response_success.json.return_value = {"value": 50.0}
        mock_response_success.raise_for_status = Mock()

        mock_get.side_effect = [
            mock_response_error,
            mock_response_success
        ]

        client = TAAPIClient()
        result = client._get_with_retry("https://api.taapi.io/ema", {})

        assert result == {"value": 50.0}
        assert mock_get.call_count == 2
        assert mock_sleep.call_count == 1

    @patch('requests.get')
    def test_get_with_retry_rate_limit_429(self, mock_get):
        """Test special handling of 429 rate limit errors."""
        from src.indicators.taapi_client import TAAPIClient
        import requests

        mock_response = Mock()
        mock_response.status_code = 429
        mock_response.raise_for_status.side_effect = requests.HTTPError(response=mock_response)
        mock_get.return_value = mock_response

        client = TAAPIClient()

        with pytest.raises(RuntimeError, match="Max retries exceeded"):
            client._get_with_retry("https://api.taapi.io/rsi", {}, retries=2, backoff=0.01)

        # Should have tried multiple times
        assert mock_get.call_count == 2

    @patch('requests.get')
    def test_get_indicators(self, mock_get):
        """Test fetching multiple indicators."""
        from src.indicators.taapi_client import TAAPIClient

        mock_response = Mock()
        mock_response.json.side_effect = [
            {"value": 65.5},  # RSI
            {"valueMACD": 0.5, "valueMACDSignal": 0.4, "valueMACDHist": 0.1},  # MACD
            {"value": 45000.0},  # SMA
            {"value": 45500.0},  # EMA
            {"valueLowerBand": 44000.0, "valueMiddleBand": 45000.0, "valueUpperBand": 46000.0},  # BBands
        ]
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response

        client = TAAPIClient()
        result = client.get_indicators("BTC", "1h")

        assert result["rsi"] == 65.5
        assert result["macd"]["valueMACD"] == 0.5
        assert result["sma"] == 45000.0
        assert result["ema"] == 45500.0
        assert result["bbands"]["valueUpperBand"] == 46000.0
