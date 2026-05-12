import time
import functools
from loguru import logger
from pathlib import Path
import sys

LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "pipeline.log"
logger.remove()
logger.add(sys.stdout, colorize=True, format="<green>{time:HH:mm:ss}</green> | <level>{level}</level> | {message}")
logger.add(str(LOG_PATH), rotation="10 MB", retention="30 days")


def timer(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        logger.info(f"START: {func.__name__}")
        result = func(*args, **kwargs)
        elapsed = round(time.time() - start, 2)
        logger.success(f"DONE:  {func.__name__} — {elapsed}s")
        return result
    return wrapper


def log_row_counts(df, label):
    logger.info(f"[{label}] rows={len(df):,} | cols={df.shape[1]}")


def validate_columns(df, required_cols, table_name):
    missing = set(required_cols) - set(df.columns)
    if missing:
        raise ValueError(f"[{table_name}] Missing columns: {missing}")
    logger.info(f"[{table_name}] Schema OK — all required columns present")