"""
Stage 1: Load raw CSVs → SQLite database (raw schema)
"""
import pandas as pd
from sqlalchemy import create_engine, text
from scripts.config import PATHS, DB_URL, RAW_FILES, DATE_COLS
from scripts.utils import timer, logger, log_row_counts


@timer
def load_raw_csv(name: str) -> pd.DataFrame:
    path = PATHS["raw"] / RAW_FILES[name]
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    
    parse_dates = DATE_COLS.get(name, [])
    df = pd.read_csv(path, parse_dates=parse_dates, low_memory=False)
    log_row_counts(df, name)
    return df


@timer
def write_to_db(df: pd.DataFrame, table_name: str, engine):
    df.to_sql(f"raw_{table_name}", engine, if_exists="replace", index=False)
    logger.info(f"Written: raw_{table_name} ({len(df):,} rows)")


@timer
def run_ingestion():
    engine = create_engine(DB_URL)
    
    for name in RAW_FILES:
        if name == "geolocation":
            # Geolocation is 1M+ rows; deduplicate on prefix for performance
            df = load_raw_csv(name)
            df = df.drop_duplicates(subset=["geolocation_zip_code_prefix"])
            log_row_counts(df, f"{name}_deduped")
        else:
            df = load_raw_csv(name)
        write_to_db(df, name, engine)
    
    logger.success("All raw tables loaded into database.")


if __name__ == "__main__":
    run_ingestion()