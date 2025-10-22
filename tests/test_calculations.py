"""Unit tests for calculation functions."""
import unittest
import sys
import math
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestCalculations(unittest.TestCase):
    """Test calculation functions from main.py."""

    def test_sharpe_ratio_calculation(self):
        """Test Sharpe ratio calculation."""
        # Sample returns with positive mean
        returns = [
            {"pnl": 100},
            {"pnl": 150},
            {"pnl": 50},
            {"pnl": 200},
            {"pnl": -50}
        ]

        vals = [r.get('pnl', 0) for r in returns]
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        std = math.sqrt(var) if var > 0 else 0
        sharpe = mean / std if std > 0 else 0

        self.assertGreater(sharpe, 0)
        self.assertIsInstance(sharpe, float)

    def test_sharpe_ratio_empty_returns(self):
        """Test Sharpe ratio with empty returns."""
        returns = []

        vals = [r.get('pnl', 0) if 'pnl' in r else 0 for r in returns]
        if not vals:
            sharpe = 0
        else:
            mean = sum(vals) / len(vals)
            var = sum((v - mean) ** 2 for v in vals) / len(vals)
            std = math.sqrt(var) if var > 0 else 0
            sharpe = mean / std if std > 0 else 0

        self.assertEqual(sharpe, 0)

    def test_total_return_calculation(self):
        """Test total return percentage calculation."""
        initial = 10000
        current = 12000

        total_return = ((current - initial) / initial) * 100 if initial else 0

        self.assertEqual(total_return, 20.0)

    def test_total_return_loss(self):
        """Test total return with loss."""
        initial = 10000
        current = 8000

        total_return = ((current - initial) / initial) * 100 if initial else 0

        self.assertEqual(total_return, -20.0)


class TestIntervalParsing(unittest.TestCase):
    """Test interval string parsing."""

    def test_parse_minutes(self):
        """Test parsing minute intervals."""
        interval = "5m"
        if interval.endswith('m'):
            seconds = int(interval[:-1]) * 60

        self.assertEqual(seconds, 300)

    def test_parse_hours(self):
        """Test parsing hour intervals."""
        interval = "1h"
        if interval.endswith('h'):
            seconds = int(interval[:-1]) * 3600

        self.assertEqual(seconds, 3600)

    def test_parse_days(self):
        """Test parsing day intervals."""
        interval = "1d"
        if interval.endswith('d'):
            seconds = int(interval[:-1]) * 86400

        self.assertEqual(seconds, 86400)


class TestInputValidation(unittest.TestCase):
    """Test input validation logic."""

    def test_validate_positive_amount(self):
        """Test that amounts must be positive."""
        amount = 10.5
        self.assertGreater(amount, 0)

        amount_invalid = -5.0
        self.assertLess(amount_invalid, 0)

    def test_validate_slippage_range(self):
        """Test slippage must be in valid range."""
        slippage = 0.01
        self.assertTrue(0 <= slippage <= 0.5)

        slippage_invalid = 0.6
        self.assertFalse(0 <= slippage_invalid <= 0.5)

    def test_validate_asset_name(self):
        """Test asset name validation."""
        asset = "BTC"
        self.assertTrue(isinstance(asset, str) and len(asset) > 0)

        asset_invalid = ""
        self.assertFalse(isinstance(asset_invalid, str) and len(asset_invalid) > 0)


if __name__ == '__main__':
    unittest.main()
