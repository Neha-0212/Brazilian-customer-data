"""
Stage 2: Clean + enrich → staging + final analytics tables
"""
import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
from scripts.config import DB_URL
from scripts.utils import timer, logger, validate_columns


def get_engine():
    return create_engine(DB_URL)


@timer
def build_staging_orders(engine) -> pd.DataFrame:
    df = pd.read_sql("SELECT * FROM raw_orders", engine)
    
    validate_columns(df, [
        "order_id", "customer_id", "order_status",
        "order_purchase_timestamp"
    ], "orders")

    # Parse dates
    date_cols = [
        "order_purchase_timestamp", "order_approved_at",
        "order_delivered_carrier_date", "order_delivered_customer_date",
        "order_estimated_delivery_date"
    ]
    for col in date_cols:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    # Derived columns
    df["purchase_year"]  = df["order_purchase_timestamp"].dt.year
    df["purchase_month"] = df["order_purchase_timestamp"].dt.month
    df["purchase_dow"]   = df["order_purchase_timestamp"].dt.day_name()
    df["purchase_hour"]  = df["order_purchase_timestamp"].dt.hour

    df["delivery_days"] = (
        df["order_delivered_customer_date"] - df["order_purchase_timestamp"]
    ).dt.days

    df["estimated_days"] = (
        df["order_estimated_delivery_date"] - df["order_purchase_timestamp"]
    ).dt.days

    df["delivery_delay_days"] = df["delivery_days"] - df["estimated_days"]
    df["is_late"]             = df["delivery_delay_days"] > 0

    # Filter to delivered only for most KPIs
    df["is_delivered"] = df["order_status"] == "delivered"

    df.drop_duplicates(subset="order_id", inplace=True)
    df.to_sql("stg_orders", engine, if_exists="replace", index=False)
    logger.info(f"stg_orders: {len(df):,} rows")
    return df


@timer
def build_staging_order_items(engine) -> pd.DataFrame:
    df = pd.read_sql("SELECT * FROM raw_order_items", engine)

    validate_columns(df, [
        "order_id", "order_item_id", "product_id",
        "seller_id", "price", "freight_value"
    ], "order_items")

    df["item_revenue"]   = df["price"] + df["freight_value"]
    df["shipping_pct"]   = (df["freight_value"] / df["item_revenue"]).round(4)

    df.dropna(subset=["order_id", "product_id"], inplace=True)
    df.to_sql("stg_order_items", engine, if_exists="replace", index=False)
    logger.info(f"stg_order_items: {len(df):,} rows")
    return df


@timer
def build_staging_payments(engine) -> pd.DataFrame:
    df = pd.read_sql("SELECT * FROM raw_order_payments", engine)

    # Aggregate multiple payment methods per order
    agg = df.groupby("order_id").agg(
        total_payment       = ("payment_value", "sum"),
        payment_installments= ("payment_installments", "max"),
        payment_types       = ("payment_type", lambda x: "|".join(x.unique())),
    ).reset_index()

    agg["uses_credit_card"]   = agg["payment_types"].str.contains("credit_card")
    agg["uses_boleto"]        = agg["payment_types"].str.contains("boleto")
    agg["is_installment"]     = agg["payment_installments"] > 1

    agg.to_sql("stg_payments", engine, if_exists="replace", index=False)
    logger.info(f"stg_payments: {len(agg):,} rows")
    return agg


@timer
def build_staging_reviews(engine) -> pd.DataFrame:
    df = pd.read_sql("SELECT * FROM raw_order_reviews", engine)

    # Keep only latest review per order
    df["review_creation_date"] = pd.to_datetime(df["review_creation_date"], errors="coerce")
    df = df.sort_values("review_creation_date", ascending=False)
    df = df.drop_duplicates(subset="order_id", keep="first")

    df["is_positive"]  = df["review_score"] >= 4
    df["is_negative"]  = df["review_score"] <= 2
    df["is_neutral"]   = df["review_score"] == 3

    df.to_sql("stg_reviews", engine, if_exists="replace", index=False)
    logger.info(f"stg_reviews: {len(df):,} rows")
    return df


@timer
def build_staging_products(engine) -> pd.DataFrame:
    products = pd.read_sql("SELECT * FROM raw_products", engine)
    translation = pd.read_sql("SELECT * FROM raw_category_translation", engine)

    df = products.merge(translation, on="product_category_name", how="left")
    df["product_category_name_english"] = df["product_category_name_english"].fillna("unknown")
    df["product_volume_cm3"] = (
        df["product_length_cm"] * df["product_height_cm"] * df["product_width_cm"]
    )

    df.to_sql("stg_products", engine, if_exists="replace", index=False)
    logger.info(f"stg_products: {len(df):,} rows")
    return df


@timer
def build_final_analytics_table(engine):
    """
    Master denormalized table: one row per order_item with all context.
    This is the single source of truth for all dashboards.
    """
    sql = """
    CREATE TABLE IF NOT EXISTS fct_order_items AS
    SELECT
        oi.order_id,
        oi.order_item_id,
        oi.product_id,
        oi.seller_id,
        oi.price,
        oi.freight_value,
        oi.item_revenue,
        oi.shipping_pct,

        o.customer_id,
        o.order_status,
        o.purchase_year,
        o.purchase_month,
        o.purchase_dow,
        o.purchase_hour,
        o.delivery_days,
        o.delivery_delay_days,
        o.is_late,
        o.is_delivered,
        o.order_purchase_timestamp,

        py.total_payment,
        py.payment_installments,
        py.uses_credit_card,
        py.uses_boleto,
        py.is_installment,

        rv.review_score,
        rv.is_positive,
        rv.is_negative,

        p.product_category_name_english  AS product_category,
        p.product_weight_g,
        p.product_volume_cm3,

        c.customer_city,
        c.customer_state,

        s.seller_city,
        s.seller_state

    FROM stg_order_items oi
    LEFT JOIN stg_orders     o  ON oi.order_id   = o.order_id
    LEFT JOIN stg_payments   py ON oi.order_id   = py.order_id
    LEFT JOIN stg_reviews    rv ON oi.order_id   = rv.order_id
    LEFT JOIN stg_products   p  ON oi.product_id = p.product_id
    LEFT JOIN raw_customers  c  ON o.customer_id = c.customer_id
    LEFT JOIN raw_sellers    s  ON oi.seller_id  = s.seller_id
    """
    with engine.connect() as conn:
        conn.execute(text("DROP TABLE IF EXISTS fct_order_items"))
        conn.execute(text(sql))
        conn.commit()
    
    count = pd.read_sql("SELECT COUNT(*) AS n FROM fct_order_items", engine).iloc[0, 0]
    logger.success(f"fct_order_items built: {count:,} rows")


@timer
def run_transform():
    engine = get_engine()
    build_staging_orders(engine)
    build_staging_order_items(engine)
    build_staging_payments(engine)
    build_staging_reviews(engine)
    build_staging_products(engine)
    build_final_analytics_table(engine)
    logger.success("All staging + fact tables ready.")


if __name__ == "__main__":
    run_transform()