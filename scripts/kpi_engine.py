"""
Stage 3: Compute all business KPIs and persist to kpi_summary table
"""
import pandas as pd
import numpy as np
from sqlalchemy import create_engine
from scripts.config import DB_URL
from scripts.utils import timer, logger


def get_fct(engine) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT * FROM fct_order_items WHERE is_delivered = 1",
        engine
    )


# ─── KPI FUNCTIONS ────────────────────────────────────────────────────────────

def kpi_total_revenue(df) -> float:
    """Sum of item price across all delivered orders."""
    return round(df["price"].sum(), 2)


def kpi_total_orders(df) -> int:
    """Unique delivered orders."""
    return df["order_id"].nunique()


def kpi_aov(df) -> float:
    """Average Order Value = Total Revenue / Unique Orders."""
    rev_per_order = df.groupby("order_id")["price"].sum()
    return round(rev_per_order.mean(), 2)


def kpi_avg_review_score(df) -> float:
    """Mean review score across delivered orders."""
    return round(df["review_score"].mean(), 3)


def kpi_late_delivery_rate(df) -> float:
    """% of delivered orders that arrived after estimated date."""
    return round(df.drop_duplicates("order_id")["is_late"].mean() * 100, 2)


def kpi_avg_delivery_days(df) -> float:
    """Average days from purchase to delivery."""
    return round(df.drop_duplicates("order_id")["delivery_days"].mean(), 1)


def kpi_repeat_customer_rate(df) -> float:
    """% customers with more than 1 order."""
    orders_per_customer = df.groupby("customer_id")["order_id"].nunique()
    return round((orders_per_customer > 1).mean() * 100, 2)


def kpi_credit_card_rate(df) -> float:
    """% orders paid by credit card."""
    order_level = df.drop_duplicates("order_id")
    return round(order_level["uses_credit_card"].mean() * 100, 2)


def kpi_avg_freight_pct(df) -> float:
    """Average freight as % of item revenue — measures shipping cost burden."""
    return round(df["shipping_pct"].mean() * 100, 2)


def kpi_top_categories(df, n=10) -> pd.DataFrame:
    return (
        df.groupby("product_category")
        .agg(revenue=("price", "sum"), orders=("order_id", "nunique"), avg_score=("review_score", "mean"))
        .sort_values("revenue", ascending=False)
        .head(n)
        .reset_index()
    )


def kpi_revenue_by_state(df) -> pd.DataFrame:
    return (
        df.groupby("customer_state")
        .agg(revenue=("price", "sum"), orders=("order_id", "nunique"))
        .sort_values("revenue", ascending=False)
        .reset_index()
    )


def kpi_monthly_revenue(df) -> pd.DataFrame:
    df["year_month"] = df["purchase_year"].astype(str) + "-" + df["purchase_month"].astype(str).str.zfill(2)
    return (
        df.groupby("year_month")
        .agg(revenue=("price", "sum"), orders=("order_id", "nunique"))
        .reset_index()
        .sort_values("year_month")
    )


def kpi_seller_performance(df) -> pd.DataFrame:
    return (
        df.groupby("seller_id")
        .agg(
            revenue       = ("price", "sum"),
            orders        = ("order_id", "nunique"),
            avg_score     = ("review_score", "mean"),
            avg_delay     = ("delivery_delay_days", "mean"),
            late_rate     = ("is_late", "mean"),
        )
        .sort_values("revenue", ascending=False)
        .reset_index()
    )


def kpi_rfm(df) -> pd.DataFrame:
    """RFM segmentation on customer level."""

    # Convert to datetime FIRST
    df["order_purchase_timestamp"] = pd.to_datetime(
        df["order_purchase_timestamp"],
        errors="coerce"
    )

    # Now get latest timestamp
    snapshot_date = df["order_purchase_timestamp"].max()

    rfm = (
        df.groupby("customer_id")
        .agg(
            recency   = ("order_purchase_timestamp",
                         lambda x: (snapshot_date - x.max()).days),
            frequency = ("order_id", "nunique"),
            monetary  = ("price", "sum"),
        )
        .reset_index()
    )

    rfm["R_score"] = pd.qcut(rfm["recency"],   q=4, labels=[4, 3, 2, 1])
    rfm["F_score"] = pd.qcut(rfm["frequency"].rank(method="first"), q=4, labels=[1, 2, 3, 4])
    rfm["M_score"] = pd.qcut(rfm["monetary"].rank(method="first"),  q=4, labels=[1, 2, 3, 4])
    rfm["RFM_score"] = rfm["R_score"].astype(str) + rfm["F_score"].astype(str) + rfm["M_score"].astype(str)
    rfm["RFM_total"] = rfm[["R_score", "F_score", "M_score"]].astype(int).sum(axis=1)

    def segment(row):
        if row["RFM_total"] >= 10: return "Champions"
        if row["R_score"] == 4:    return "Recent"
        if row["F_score"] >= 3:    return "Loyal"
        if row["RFM_total"] <= 5:  return "At Risk"
        return "Mid-tier"

    rfm["segment"] = rfm.apply(segment, axis=1)
    return rfm


def kpi_delivery_routes(df) -> pd.DataFrame:
    """Late delivery % by seller_state → customer_state route."""
    return (
        df.drop_duplicates("order_id")
        .groupby(["seller_state", "customer_state"])
        .agg(
            orders    = ("order_id", "count"),
            avg_days  = ("delivery_days", "mean"),
            late_pct  = ("is_late", "mean"),
            avg_score = ("review_score", "mean"),
        )
        .query("orders >= 10")
        .assign(late_pct=lambda x: round(x["late_pct"] * 100, 2))
        .sort_values("late_pct", ascending=False)
        .reset_index()
    )
    
@timer
def run_kpi_engine():
    engine = create_engine(DB_URL)
    df = get_fct(engine)
    logger.info(f"KPI Engine loaded {len(df):,} delivered order-item rows")

    # Scalar KPIs
    scalar_kpis = {
        "total_revenue_brl":     kpi_total_revenue(df),
        "total_delivered_orders":kpi_total_orders(df),
        "average_order_value":   kpi_aov(df),
        "avg_review_score":      kpi_avg_review_score(df),
        "late_delivery_rate_pct":kpi_late_delivery_rate(df),
        "avg_delivery_days":     kpi_avg_delivery_days(df),
        "repeat_customer_rate":  kpi_repeat_customer_rate(df),
        "credit_card_pct":       kpi_credit_card_rate(df),
        "avg_freight_pct":       kpi_avg_freight_pct(df),
    }

    kpi_df = pd.DataFrame(list(scalar_kpis.items()), columns=["kpi", "value"])
    kpi_df.to_sql("kpi_scalars", engine, if_exists="replace", index=False)

    # Dimensional KPIs
    kpi_top_categories(df).to_sql("kpi_top_categories",   engine, if_exists="replace", index=False)
    kpi_revenue_by_state(df).to_sql("kpi_state_revenue",  engine, if_exists="replace", index=False)
    kpi_monthly_revenue(df).to_sql("kpi_monthly_revenue", engine, if_exists="replace", index=False)
    kpi_seller_performance(df).to_sql("kpi_sellers",      engine, if_exists="replace", index=False)
    kpi_rfm(df).to_sql("kpi_rfm",                         engine, if_exists="replace", index=False)
    kpi_delivery_routes(df).to_sql("analytics_delivery_routes", engine, if_exists="replace", index=False)  # ← add this


    logger.success("All KPIs written to database.")
    for k, v in scalar_kpis.items():
        logger.info(f"  {k}: {v}")


if __name__ == "__main__":
    run_kpi_engine()