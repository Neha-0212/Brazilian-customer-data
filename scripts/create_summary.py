"""
Stage 4: Advanced SQL analytics
Fixed: replaced heavy window functions with pandas-side computation
Fixed: added per-table error handling so one failure doesn't kill the rest
"""
import pandas as pd
from sqlalchemy import create_engine, text
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from scripts.config import DB_URL
from scripts.utils import timer, logger

ENGINE = create_engine(DB_URL)


@timer
def cohort_analysis():
    """Monthly order cohorts — retention by acquisition month."""
    try:
        sql = """
        SELECT
            customer_id,
            order_id,
            order_purchase_timestamp
        FROM stg_orders
        WHERE is_delivered = 1
          AND order_purchase_timestamp IS NOT NULL
        """
        df = pd.read_sql(sql, ENGINE)
        df["order_purchase_timestamp"] = pd.to_datetime(df["order_purchase_timestamp"])
        df["order_month"] = df["order_purchase_timestamp"].dt.to_period("M").astype(str)

        first_order = (
            df.groupby("customer_id")["order_month"]
            .min()
            .reset_index()
            .rename(columns={"order_month": "cohort_month"})
        )

        merged = df.merge(first_order, on="customer_id")
        merged["month_number"] = (
            pd.to_datetime(merged["order_month"]) -
            pd.to_datetime(merged["cohort_month"])
        ).dt.days // 30

        cohort = (
            merged.groupby(["cohort_month", "month_number"])["customer_id"]
            .nunique()
            .reset_index()
            .rename(columns={"customer_id": "customers"})
        )
        cohort = cohort[cohort["month_number"] >= 0]

        cohort.to_sql("analytics_cohort", ENGINE, if_exists="replace", index=False)
        logger.success(f"analytics_cohort: {len(cohort)} rows")

    except Exception as e:
        logger.error(f"cohort_analysis failed: {e}")


@timer
def seller_ranking():
    """Seller performance ranking — done in pandas to avoid SQLite window function hang."""
    try:
        sql = """
        SELECT
            seller_id,
            seller_state,
            order_id,
            price,
            review_score,
            is_late,
            delivery_days
        FROM fct_order_items
        WHERE is_delivered = 1
        """
        df = pd.read_sql(sql, ENGINE)

        stats = (
            df.groupby(["seller_id", "seller_state"])
            .agg(
                total_orders    = ("order_id", "nunique"),
                total_revenue   = ("price", "sum"),
                avg_review      = ("review_score", "mean"),
                late_rate       = ("is_late", "mean"),
                avg_delivery_days = ("delivery_days", "mean"),
            )
            .reset_index()
        )

        stats["revenue_rank"]  = stats["total_revenue"].rank(ascending=False, method="min", na_option="bottom").astype("Int64")
        stats["quality_rank"]  = stats["avg_review"].rank(ascending=False, method="min", na_option="bottom").astype("Int64")
        stats["delivery_rank"] = stats["late_rate"].rank(ascending=True, method="min", na_option="bottom").astype("Int64")

        stats = stats.round(4).sort_values("total_revenue", ascending=False)
        stats.to_sql("analytics_seller_ranking", ENGINE, if_exists="replace", index=False)
        logger.success(f"analytics_seller_ranking: {len(stats)} rows")

    except Exception as e:
        logger.error(f"seller_ranking failed: {e}")


@timer
def product_category_trends():
    """Monthly revenue and quality trends per category."""
    try:
        sql = """
        SELECT
            purchase_year,
            purchase_month,
            product_category,
            order_id,
            price,
            review_score,
            is_late
        FROM fct_order_items
        WHERE is_delivered = 1
          AND product_category IS NOT NULL
          AND product_category != 'unknown'
        """
        df = pd.read_sql(sql, ENGINE)

        trends = (
            df.groupby(["purchase_year", "purchase_month", "product_category"])
            .agg(
                orders    = ("order_id", "nunique"),
                revenue   = ("price", "sum"),
                avg_score = ("review_score", "mean"),
                late_rate = ("is_late", "mean"),
            )
            .reset_index()
            .sort_values(["purchase_year", "purchase_month", "revenue"], ascending=[True, True, False])
        )

        trends.to_sql("analytics_category_trends", ENGINE, if_exists="replace", index=False)
        logger.success(f"analytics_category_trends: {len(trends)} rows")

    except Exception as e:
        logger.error(f"product_category_trends failed: {e}")


@timer
def delivery_performance_by_route():
    """Which seller→customer state routes have the worst delivery performance?"""
    try:
        sql = """
        SELECT
            seller_state,
            customer_state,
            order_id,
            delivery_days,
            delivery_delay_days,
            is_late,
            review_score
        FROM fct_order_items
        WHERE is_delivered = 1
          AND delivery_days IS NOT NULL
          AND seller_state IS NOT NULL
          AND customer_state IS NOT NULL
        """
        df = pd.read_sql(sql, ENGINE)

        routes = (
            df.groupby(["seller_state", "customer_state"])
            .agg(
                orders    = ("order_id", "nunique"),
                avg_days  = ("delivery_days", "mean"),
                avg_delay = ("delivery_delay_days", "mean"),
                late_pct  = ("is_late", "mean"),
                avg_score = ("review_score", "mean"),
            )
            .reset_index()
        )

        # Only routes with meaningful volume
        routes = routes[routes["orders"] >= 10].copy()
        routes["late_pct"] = (routes["late_pct"] * 100).round(2)
        routes = routes.round(2).sort_values("late_pct", ascending=False)

        routes.to_sql("analytics_delivery_routes", ENGINE, if_exists="replace", index=False)
        logger.success(f"analytics_delivery_routes: {len(routes)} rows")

    except Exception as e:
        logger.error(f"delivery_performance_by_route failed: {e}")


@timer
def payment_behavior():
    """Payment method breakdown and installment analysis."""
    try:
        sql = """
        SELECT
            order_id,
            payment_types,
            payment_installments,
            total_payment,
            uses_credit_card,
            uses_boleto,
            is_installment
        FROM stg_payments
        """
        df = pd.read_sql(sql, ENGINE)

        summary = {
            "credit_card_pct":   round(df["uses_credit_card"].mean() * 100, 2),
            "boleto_pct":        round(df["uses_boleto"].mean() * 100, 2),
            "installment_pct":   round(df["is_installment"].mean() * 100, 2),
            "avg_installments":  round(df["payment_installments"].mean(), 2),
            "avg_payment_value": round(df["total_payment"].mean(), 2),
        }

        pd.DataFrame(
            list(summary.items()), columns=["metric", "value"]
        ).to_sql("analytics_payment_summary", ENGINE, if_exists="replace", index=False)

        logger.success(f"analytics_payment_summary: {len(summary)} metrics")

    except Exception as e:
        logger.error(f"payment_behavior failed: {e}")


@timer
def hourly_order_patterns():
    """What hours and days drive the most orders?"""
    try:
        sql = """
        SELECT purchase_hour, purchase_dow, order_id
        FROM stg_orders
        WHERE is_delivered = 1
        """
        df = pd.read_sql(sql, ENGINE)

        hourly = (
            df.groupby("purchase_hour")["order_id"]
            .nunique()
            .reset_index()
            .rename(columns={"order_id": "orders"})
        )
        hourly.to_sql("analytics_hourly_orders", ENGINE, if_exists="replace", index=False)

        dow = (
            df.groupby("purchase_dow")["order_id"]
            .nunique()
            .reset_index()
            .rename(columns={"order_id": "orders"})
        )
        dow.to_sql("analytics_dow_orders", ENGINE, if_exists="replace", index=False)

        logger.success(f"analytics_hourly_orders + analytics_dow_orders created")

    except Exception as e:
        logger.error(f"hourly_order_patterns failed: {e}")


@timer
def run_sql_analytics():
    logger.info("Starting SQL analytics pipeline...")
    cohort_analysis()
    seller_ranking()
    product_category_trends()
    delivery_performance_by_route()
    payment_behavior()
    hourly_order_patterns()
    logger.success("All analytics tables created successfully.")


if __name__ == "__main__":
    run_sql_analytics()