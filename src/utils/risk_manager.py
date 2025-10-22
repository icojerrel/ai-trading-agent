"""
Risk Management Module

Enforces risk limits for trading:
- Position size limits per asset
- Maximum leverage enforcement
- Daily and weekly loss limits
- Portfolio-wide risk controls
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple
import json


logger = logging.getLogger(__name__)


class RiskManager:
    """Manages risk limits and enforcement."""

    def __init__(
        self,
        max_position_size_usd: Optional[float] = None,
        max_leverage: float = 5.0,
        daily_loss_limit_usd: Optional[float] = None,
        weekly_loss_limit_usd: Optional[float] = None,
        diary_path: str = "diary.jsonl"
    ):
        self.max_position_size_usd = max_position_size_usd
        self.max_leverage = max_leverage
        self.daily_loss_limit_usd = daily_loss_limit_usd
        self.weekly_loss_limit_usd = weekly_loss_limit_usd
        self.diary_path = diary_path

        logger.info(f"Risk Manager initialized:")
        logger.info(f"  Max position size: ${max_position_size_usd}" if max_position_size_usd else "  Max position size: None (unlimited)")
        logger.info(f"  Max leverage: {max_leverage}x")
        logger.info(f"  Daily loss limit: ${daily_loss_limit_usd}" if daily_loss_limit_usd else "  Daily loss limit: None")
        logger.info(f"  Weekly loss limit: ${weekly_loss_limit_usd}" if weekly_loss_limit_usd else "  Weekly loss limit: None")

    def check_position_size(self, allocation_usd: float, asset: str) -> Tuple[bool, Optional[str]]:
        """
        Check if position size is within limits.

        Returns:
            (is_valid, error_message)
        """
        if self.max_position_size_usd is None:
            return True, None

        if allocation_usd > self.max_position_size_usd:
            msg = f"{asset}: Position size ${allocation_usd:.2f} exceeds limit of ${self.max_position_size_usd:.2f}"
            logger.warning(msg)
            return False, msg

        return True, None

    def enforce_position_size(self, allocation_usd: float, asset: str) -> float:
        """
        Enforce position size limit by capping allocation.

        Returns:
            Adjusted allocation_usd
        """
        if self.max_position_size_usd is None:
            return allocation_usd

        if allocation_usd > self.max_position_size_usd:
            logger.warning(f"{asset}: Capping position from ${allocation_usd:.2f} to ${self.max_position_size_usd:.2f}")
            return self.max_position_size_usd

        return allocation_usd

    def check_leverage(self, allocation_usd: float, balance: float, existing_exposure: float = 0) -> Tuple[bool, Optional[str]]:
        """
        Check if adding this position would exceed max leverage.

        Args:
            allocation_usd: Proposed new position size
            balance: Available balance
            existing_exposure: Total notional exposure of existing positions

        Returns:
            (is_valid, error_message)
        """
        if balance <= 0:
            return False, "No available balance"

        total_exposure = existing_exposure + allocation_usd
        leverage = total_exposure / balance

        if leverage > self.max_leverage:
            msg = f"Total leverage {leverage:.2f}x exceeds limit of {self.max_leverage}x"
            logger.warning(msg)
            return False, msg

        return True, None

    def calculate_max_allocation(self, balance: float, existing_exposure: float = 0) -> float:
        """
        Calculate maximum allocation allowed given current leverage.

        Returns:
            Maximum allocation in USD
        """
        if balance <= 0:
            return 0

        max_total_exposure = balance * self.max_leverage
        max_new_allocation = max_total_exposure - existing_exposure

        return max(0, max_new_allocation)

    def get_losses_since(self, since: datetime) -> float:
        """
        Calculate total losses since a given timestamp from diary.

        Returns:
            Total loss amount (positive number for losses, negative for gains)
        """
        total_loss = 0.0

        try:
            with open(self.diary_path, 'r') as f:
                for line in f:
                    try:
                        entry = json.loads(line)
                        entry_time_str = entry.get('timestamp', '')
                        if not entry_time_str:
                            continue

                        # Parse timestamp
                        entry_time = datetime.fromisoformat(entry_time_str.replace('Z', '+00:00'))

                        # Only consider entries after 'since'
                        if entry_time < since:
                            continue

                        # Only count closed trades
                        if entry.get('action') in ['close', 'reconcile_close']:
                            pnl = entry.get('pnl', 0)
                            # Sum negative PnL (losses)
                            if pnl < 0:
                                total_loss += abs(pnl)

                    except (json.JSONDecodeError, ValueError, KeyError) as e:
                        logger.debug(f"Error parsing diary entry: {e}")
                        continue

        except FileNotFoundError:
            logger.debug(f"Diary file {self.diary_path} not found")
            return 0.0
        except Exception as e:
            logger.error(f"Error reading diary for loss calculation: {e}", exc_info=True)
            return 0.0

        return total_loss

    def check_daily_loss_limit(self) -> Tuple[bool, Optional[str], float]:
        """
        Check if daily loss limit has been exceeded.

        Returns:
            (is_within_limit, error_message, current_daily_loss)
        """
        if self.daily_loss_limit_usd is None:
            return True, None, 0.0

        now = datetime.now(timezone.utc)
        start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

        daily_loss = self.get_losses_since(start_of_day)

        if daily_loss >= self.daily_loss_limit_usd:
            msg = f"Daily loss limit exceeded: ${daily_loss:.2f} / ${self.daily_loss_limit_usd:.2f}"
            logger.error(msg)
            return False, msg, daily_loss

        return True, None, daily_loss

    def check_weekly_loss_limit(self) -> Tuple[bool, Optional[str], float]:
        """
        Check if weekly loss limit has been exceeded.

        Returns:
            (is_within_limit, error_message, current_weekly_loss)
        """
        if self.weekly_loss_limit_usd is None:
            return True, None, 0.0

        now = datetime.now(timezone.utc)
        start_of_week = now - timedelta(days=now.weekday())  # Monday
        start_of_week = start_of_week.replace(hour=0, minute=0, second=0, microsecond=0)

        weekly_loss = self.get_losses_since(start_of_week)

        if weekly_loss >= self.weekly_loss_limit_usd:
            msg = f"Weekly loss limit exceeded: ${weekly_loss:.2f} / ${self.weekly_loss_limit_usd:.2f}"
            logger.error(msg)
            return False, msg, weekly_loss

        return True, None, weekly_loss

    def check_all_limits(
        self,
        allocation_usd: float,
        asset: str,
        balance: float,
        existing_exposure: float = 0
    ) -> Tuple[bool, List[str]]:
        """
        Check all risk limits at once.

        Returns:
            (all_passed, list_of_error_messages)
        """
        errors = []

        # Position size check
        size_ok, size_msg = self.check_position_size(allocation_usd, asset)
        if not size_ok:
            errors.append(size_msg)

        # Leverage check
        lev_ok, lev_msg = self.check_leverage(allocation_usd, balance, existing_exposure)
        if not lev_ok:
            errors.append(lev_msg)

        # Daily loss limit
        daily_ok, daily_msg, _ = self.check_daily_loss_limit()
        if not daily_ok:
            errors.append(daily_msg)

        # Weekly loss limit
        weekly_ok, weekly_msg, _ = self.check_weekly_loss_limit()
        if not weekly_ok:
            errors.append(weekly_msg)

        return len(errors) == 0, errors

    def get_risk_status(self, balance: float, existing_exposure: float = 0) -> Dict:
        """
        Get current risk status summary.

        Returns:
            Dictionary with current risk metrics
        """
        current_leverage = existing_exposure / balance if balance > 0 else 0
        daily_ok, _, daily_loss = self.check_daily_loss_limit()
        weekly_ok, _, weekly_loss = self.check_weekly_loss_limit()

        max_allocation = self.calculate_max_allocation(balance, existing_exposure)

        return {
            "current_leverage": current_leverage,
            "max_leverage": self.max_leverage,
            "leverage_utilization_pct": (current_leverage / self.max_leverage * 100) if self.max_leverage > 0 else 0,
            "daily_loss": daily_loss,
            "daily_loss_limit": self.daily_loss_limit_usd,
            "daily_limit_ok": daily_ok,
            "weekly_loss": weekly_loss,
            "weekly_loss_limit": self.weekly_loss_limit_usd,
            "weekly_limit_ok": weekly_ok,
            "max_position_size": self.max_position_size_usd,
            "max_new_allocation": max_allocation,
            "balance": balance,
            "existing_exposure": existing_exposure
        }
