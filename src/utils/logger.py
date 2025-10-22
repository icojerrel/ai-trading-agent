import logging
import sys
import traceback
from typing import Any, Optional
from datetime import datetime


class TradingLogger:
    """Enhanced logging utility for the trading agent."""

    def __init__(self, name: str, log_file: Optional[str] = None):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)

        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        console_handler.setFormatter(console_formatter)
        self.logger.addHandler(console_handler)

        # File handler if specified
        if log_file:
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.DEBUG)
            file_formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
            )
            file_handler.setFormatter(file_formatter)
            self.logger.addHandler(file_handler)

    def log_exception(self, context: str, exception: Exception, **kwargs):
        """Log an exception with full traceback and context."""
        error_details = {
            'context': context,
            'exception_type': type(exception).__name__,
            'exception_message': str(exception),
            'traceback': traceback.format_exc(),
            'timestamp': datetime.now().isoformat(),
            **kwargs
        }
        self.logger.error(
            f"{context}: {type(exception).__name__}: {str(exception)}",
            extra=error_details
        )
        self.logger.debug(f"Full traceback: {traceback.format_exc()}")
        return error_details

    def log_trade_error(self, asset: str, action: str, exception: Exception, **kwargs):
        """Log a trade execution error."""
        return self.log_exception(
            f"Trade execution error for {asset} ({action})",
            exception,
            asset=asset,
            action=action,
            **kwargs
        )

    def log_api_error(self, api_name: str, endpoint: str, exception: Exception, **kwargs):
        """Log an API call error."""
        return self.log_exception(
            f"API error: {api_name} - {endpoint}",
            exception,
            api=api_name,
            endpoint=endpoint,
            **kwargs
        )

    def info(self, message: str, **kwargs):
        """Log info message."""
        self.logger.info(message, extra=kwargs)

    def warning(self, message: str, **kwargs):
        """Log warning message."""
        self.logger.warning(message, extra=kwargs)

    def error(self, message: str, **kwargs):
        """Log error message."""
        self.logger.error(message, extra=kwargs)

    def debug(self, message: str, **kwargs):
        """Log debug message."""
        self.logger.debug(message, extra=kwargs)


def get_logger(name: str, log_file: Optional[str] = None) -> TradingLogger:
    """Get a logger instance."""
    return TradingLogger(name, log_file)
