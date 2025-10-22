"""
Unit tests for Hyperliquid API client.
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch


class TestHyperliquidAPI:
    """Test Hyperliquid API client functionality."""

    def test_validate_order_params_invalid_asset(self):
        """Test order validation rejects invalid assets."""
        from src.trading.hyperliquid_api import HyperliquidAPI

        # Mock the wallet and clients to avoid real initialization
        with patch('src.trading.hyperliquid_api.Account'), \
             patch('src.trading.hyperliquid_api.Info'), \
             patch('src.trading.hyperliquid_api.Exchange'):
            api = HyperliquidAPI()

            with pytest.raises(ValueError, match="Invalid asset"):
                api._validate_order_params("", 10.0)

            with pytest.raises(ValueError, match="Invalid asset"):
                api._validate_order_params(None, 10.0)

    def test_validate_order_params_invalid_amount(self):
        """Test order validation rejects invalid amounts."""
        from src.trading.hyperliquid_api import HyperliquidAPI

        with patch('src.trading.hyperliquid_api.Account'), \
             patch('src.trading.hyperliquid_api.Info'), \
             patch('src.trading.hyperliquid_api.Exchange'):
            api = HyperliquidAPI()

            with pytest.raises(ValueError, match="Invalid amount"):
                api._validate_order_params("BTC", 0)

            with pytest.raises(ValueError, match="Invalid amount"):
                api._validate_order_params("BTC", -1.0)

    def test_validate_order_params_invalid_price(self):
        """Test order validation rejects invalid prices."""
        from src.trading.hyperliquid_api import HyperliquidAPI

        with patch('src.trading.hyperliquid_api.Account'), \
             patch('src.trading.hyperliquid_api.Info'), \
             patch('src.trading.hyperliquid_api.Exchange'):
            api = HyperliquidAPI()

            with pytest.raises(ValueError, match="Invalid price"):
                api._validate_order_params("BTC", 10.0, 0)

            with pytest.raises(ValueError, match="Invalid price"):
                api._validate_order_params("BTC", 10.0, -100.0)

    def test_validate_order_params_valid(self):
        """Test order validation accepts valid params."""
        from src.trading.hyperliquid_api import HyperliquidAPI

        with patch('src.trading.hyperliquid_api.Account'), \
             patch('src.trading.hyperliquid_api.Info'), \
             patch('src.trading.hyperliquid_api.Exchange'):
            api = HyperliquidAPI()

            # Should not raise
            api._validate_order_params("BTC", 10.0)
            api._validate_order_params("ETH", 5.5, 2000.0)

    def test_round_size(self):
        """Test size rounding respects szDecimals."""
        from src.trading.hyperliquid_api import HyperliquidAPI

        with patch('src.trading.hyperliquid_api.Account'), \
             patch('src.trading.hyperliquid_api.Info'), \
             patch('src.trading.hyperliquid_api.Exchange'):
            api = HyperliquidAPI()

            # Mock meta cache
            api._meta_cache = [
                {
                    "universe": [
                        {"name": "BTC", "szDecimals": 4},
                        {"name": "ETH", "szDecimals": 3},
                    ]
                }
            ]

            assert api.round_size("BTC", 1.23456789) == 1.2346
            assert api.round_size("ETH", 5.6789) == 5.679
            # Unknown asset defaults to 8 decimals
            assert api.round_size("UNKNOWN", 1.123456789123) == 1.12345679

    def test_extract_oids(self):
        """Test OID extraction from order results."""
        from src.trading.hyperliquid_api import HyperliquidAPI

        with patch('src.trading.hyperliquid_api.Account'), \
             patch('src.trading.hyperliquid_api.Info'), \
             patch('src.trading.hyperliquid_api.Exchange'):
            api = HyperliquidAPI()

            # Test with resting orders
            result = {
                "response": {
                    "data": {
                        "statuses": [
                            {"resting": {"oid": 12345}},
                            {"filled": {"oid": 67890}},
                        ]
                    }
                }
            }
            oids = api.extract_oids(result)
            assert oids == [12345, 67890]

            # Test with empty result
            assert api.extract_oids({}) == []
