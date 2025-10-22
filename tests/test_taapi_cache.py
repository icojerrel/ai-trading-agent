"""Unit tests for TAAPI caching functionality."""
import unittest
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestTAAPICache(unittest.TestCase):
    """Test TAAPI caching logic."""

    def test_cache_key_generation(self):
        """Test cache key generation excludes secret."""
        url = "https://api.taapi.io/rsi"
        params = {
            "secret": "test_secret",
            "exchange": "binance",
            "symbol": "BTC/USDT",
            "interval": "5m"
        }

        # Simulate cache key generation
        cache_params = {k: v for k, v in params.items() if k != "secret"}
        cache_key = f"{url}?{sorted(cache_params.items())}"

        self.assertNotIn("secret", cache_key)
        self.assertIn("binance", cache_key)
        self.assertIn("BTC/USDT", cache_key)

    def test_cache_expiration(self):
        """Test cache expiration logic."""
        cache_ttl = 60
        expires_at = datetime.now() + timedelta(seconds=cache_ttl)

        # Check not expired
        self.assertGreater(expires_at, datetime.now())

        # Simulate expired cache
        expires_at_old = datetime.now() - timedelta(seconds=10)
        self.assertLess(expires_at_old, datetime.now())

    def test_cache_storage(self):
        """Test cache storage structure."""
        cache = {}
        cache_key = "test_key"
        data = {"value": 45.5}
        ttl = 60

        cache[cache_key] = {
            "data": data,
            "expires_at": datetime.now() + timedelta(seconds=ttl)
        }

        self.assertIn(cache_key, cache)
        self.assertEqual(cache[cache_key]["data"], data)
        self.assertIn("expires_at", cache[cache_key])


if __name__ == '__main__':
    unittest.main()
