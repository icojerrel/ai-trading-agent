"""
Exit Condition Evaluator

Parses and evaluates exit plans from the LLM.
Supports various technical indicator-based exit conditions.
"""

import re
import logging
from datetime import datetime
from typing import Dict, Any, Optional


logger = logging.getLogger(__name__)


class ExitConditionEvaluator:
    """Evaluates exit conditions for trades."""

    def __init__(self, taapi_client, hyperliquid_api):
        self.taapi = taapi_client
        self.hyperliquid = hyperliquid_api

    async def evaluate(self, trade: Dict[str, Any]) -> bool:
        """
        Evaluate whether exit conditions are met for a trade.

        Args:
            trade: Trade dictionary with 'exit_plan' and 'asset' keys

        Returns:
            True if exit conditions are met, False otherwise
        """
        plan = (trade.get("exit_plan") or "").lower().strip()
        if not plan:
            return False

        asset = trade.get("asset")
        if not asset:
            logger.warning("Trade missing asset, cannot evaluate exit condition")
            return False

        try:
            # Check cooldown conditions first
            if await self._check_cooldown(plan, trade):
                logger.debug(f"{asset}: Cooldown active, not exiting")
                return False

            # Price-based conditions
            if await self._check_price_condition(plan, asset):
                logger.info(f"{asset}: Price condition met")
                return True

            # EMA conditions
            if await self._check_ema_condition(plan, asset):
                logger.info(f"{asset}: EMA condition met")
                return True

            # MACD conditions
            if await self._check_macd_condition(plan, asset):
                logger.info(f"{asset}: MACD condition met")
                return True

            # RSI conditions
            if await self._check_rsi_condition(plan, asset):
                logger.info(f"{asset}: RSI condition met")
                return True

            # ATR conditions
            if await self._check_atr_condition(plan, asset):
                logger.info(f"{asset}: ATR condition met")
                return True

            # Time-based conditions
            if await self._check_time_condition(plan, trade):
                logger.info(f"{asset}: Time condition met")
                return True

            return False

        except Exception as e:
            logger.error(f"Error evaluating exit condition for {asset}: {e}", exc_info=True)
            return False

    async def _check_cooldown(self, plan: str, trade: Dict[str, Any]) -> bool:
        """Check if cooldown period is still active."""
        # Pattern: "cooldown_bars:3 until 2025-10-19T15:55Z"
        cooldown_match = re.search(r'until\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z?)', plan)
        if cooldown_match:
            try:
                cooldown_until = datetime.fromisoformat(cooldown_match.group(1).replace('Z', '+00:00'))
                now = datetime.now(cooldown_until.tzinfo or None)
                if now < cooldown_until:
                    return True  # Still in cooldown
            except Exception as e:
                logger.debug(f"Error parsing cooldown time: {e}")
        return False

    async def _check_price_condition(self, plan: str, asset: str) -> bool:
        """Check price-based exit conditions."""
        current_price = await self.hyperliquid.get_current_price(asset)

        # Pattern: "close above 50000" or "price below 40000"
        above_match = re.search(r'(?:close|price)\s+above\s+([\d.]+)', plan)
        if above_match:
            threshold = float(above_match.group(1))
            return current_price > threshold

        below_match = re.search(r'(?:close|price)\s+below\s+([\d.]+)', plan)
        if below_match:
            threshold = float(below_match.group(1))
            return current_price < threshold

        return False

    async def _check_ema_condition(self, plan: str, asset: str) -> bool:
        """Check EMA-based exit conditions."""
        current_price = await self.hyperliquid.get_current_price(asset)

        # Pattern: "close above ema50" or "price below ema20"
        ema_above_match = re.search(r'(?:close|price)\s+above\s+ema(\d+)', plan)
        if ema_above_match:
            period = int(ema_above_match.group(1))
            try:
                ema_value = self.taapi.fetch_value("ema", f"{asset}/USDT", "4h", params={"period": period}, key="value")
                if ema_value is not None:
                    return current_price > ema_value
            except Exception as e:
                logger.debug(f"Error fetching EMA{period}: {e}")
                return False

        ema_below_match = re.search(r'(?:close|price)\s+below\s+ema(\d+)', plan)
        if ema_below_match:
            period = int(ema_below_match.group(1))
            try:
                ema_value = self.taapi.fetch_value("ema", f"{asset}/USDT", "4h", params={"period": period}, key="value")
                if ema_value is not None:
                    return current_price < ema_value
            except Exception as e:
                logger.debug(f"Error fetching EMA{period}: {e}")
                return False

        # Pattern: "ema20 crosses ema50"
        cross_match = re.search(r'ema(\d+)\s+cross(?:es)?\s+(?:above|below)\s+ema(\d+)', plan)
        if cross_match:
            fast_period = int(cross_match.group(1))
            slow_period = int(cross_match.group(2))
            try:
                fast_ema = self.taapi.fetch_value("ema", f"{asset}/USDT", "4h", params={"period": fast_period}, key="value")
                slow_ema = self.taapi.fetch_value("ema", f"{asset}/USDT", "4h", params={"period": slow_period}, key="value")
                if fast_ema is not None and slow_ema is not None:
                    if "above" in plan:
                        return fast_ema > slow_ema
                    elif "below" in plan:
                        return fast_ema < slow_ema
            except Exception as e:
                logger.debug(f"Error checking EMA cross: {e}")
                return False

        return False

    async def _check_macd_condition(self, plan: str, asset: str) -> bool:
        """Check MACD-based exit conditions."""
        # Pattern: "macd below -50" or "macd above 0"
        macd_below_match = re.search(r'macd\s+below\s+([-\d.]+)', plan)
        if macd_below_match:
            threshold = float(macd_below_match.group(1))
            try:
                indicators = self.taapi.get_indicators(asset, "4h")
                macd = indicators.get("macd", {}).get("valueMACD")
                if macd is not None:
                    return macd < threshold
            except Exception as e:
                logger.debug(f"Error fetching MACD: {e}")
                return False

        macd_above_match = re.search(r'macd\s+above\s+([-\d.]+)', plan)
        if macd_above_match:
            threshold = float(macd_above_match.group(1))
            try:
                indicators = self.taapi.get_indicators(asset, "4h")
                macd = indicators.get("macd", {}).get("valueMACD")
                if macd is not None:
                    return macd > threshold
            except Exception as e:
                logger.debug(f"Error fetching MACD: {e}")
                return False

        # Pattern: "macd crosses below signal"
        if "macd" in plan and "cross" in plan and "signal" in plan:
            try:
                indicators = self.taapi.get_indicators(asset, "4h")
                macd_value = indicators.get("macd", {}).get("valueMACD")
                macd_signal = indicators.get("macd", {}).get("valueMADSignal")
                if macd_value is not None and macd_signal is not None:
                    if "below" in plan:
                        return macd_value < macd_signal
                    elif "above" in plan:
                        return macd_value > macd_signal
            except Exception as e:
                logger.debug(f"Error checking MACD cross: {e}")
                return False

        return False

    async def _check_rsi_condition(self, plan: str, asset: str) -> bool:
        """Check RSI-based exit conditions."""
        # Pattern: "rsi above 70" or "rsi below 30"
        rsi_above_match = re.search(r'rsi\s+above\s+([\d.]+)', plan)
        if rsi_above_match:
            threshold = float(rsi_above_match.group(1))
            try:
                rsi = self.taapi.fetch_value("rsi", f"{asset}/USDT", "4h", params={"period": 14}, key="value")
                if rsi is not None:
                    return rsi > threshold
            except Exception as e:
                logger.debug(f"Error fetching RSI: {e}")
                return False

        rsi_below_match = re.search(r'rsi\s+below\s+([\d.]+)', plan)
        if rsi_below_match:
            threshold = float(rsi_below_match.group(1))
            try:
                rsi = self.taapi.fetch_value("rsi", f"{asset}/USDT", "4h", params={"period": 14}, key="value")
                if rsi is not None:
                    return rsi < threshold
            except Exception as e:
                logger.debug(f"Error fetching RSI: {e}")
                return False

        return False

    async def _check_atr_condition(self, plan: str, asset: str) -> bool:
        """Check ATR-based exit conditions (for volatility-based exits)."""
        # Pattern: "if atr3 > 2x atr14" or "volatility spike"
        if "atr" in plan or "volatility" in plan:
            try:
                atr3 = self.taapi.fetch_value("atr", f"{asset}/USDT", "4h", params={"period": 3}, key="value")
                atr14 = self.taapi.fetch_value("atr", f"{asset}/USDT", "4h", params={"period": 14}, key="value")
                if atr3 is not None and atr14 is not None:
                    # Volatility spike detection
                    if "spike" in plan and atr3 > 2 * atr14:
                        return True
            except Exception as e:
                logger.debug(f"Error checking ATR condition: {e}")
                return False

        return False

    async def _check_time_condition(self, plan: str, trade: Dict[str, Any]) -> bool:
        """Check time-based exit conditions."""
        # Pattern: "hold for 24 hours" or "exit after 2025-10-20"
        hours_match = re.search(r'hold\s+for\s+(\d+)\s+hours?', plan)
        if hours_match:
            hours_to_hold = int(hours_match.group(1))
            opened_at = trade.get('opened_at')
            if opened_at:
                try:
                    opened_time = datetime.fromisoformat(opened_at)
                    now = datetime.now(opened_time.tzinfo or None)
                    hours_held = (now - opened_time).total_seconds() / 3600
                    return hours_held >= hours_to_hold
                except Exception as e:
                    logger.debug(f"Error parsing opened_at time: {e}")
                    return False

        # Pattern: "exit after 2025-10-20" or "close on 2025-10-20T15:00Z"
        after_match = re.search(r'(?:exit|close)\s+(?:after|on)\s+(\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?Z?)?)', plan)
        if after_match:
            try:
                exit_time = datetime.fromisoformat(after_match.group(1).replace('Z', '+00:00'))
                now = datetime.now(exit_time.tzinfo or None)
                return now >= exit_time
            except Exception as e:
                logger.debug(f"Error parsing exit time: {e}")
                return False

        return False
