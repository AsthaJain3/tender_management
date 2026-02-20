"""Logging configuration"""

import logging
import sys
from typing import Optional
from src.config import config


def setup_logger(name: str, level: Optional[str] = None) -> logging.Logger:
    """
    Set up and configure logger
    
    Args:
        name: Logger name (typically __name__)
        level: Log level (defaults to config.log_level)
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    
    if not logger.handlers:
        log_level = level or config.log_level
        logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        
        # Console handler
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logger.level)
        
        # Formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        
        logger.addHandler(handler)
        logger.propagate = False
    
    return logger

