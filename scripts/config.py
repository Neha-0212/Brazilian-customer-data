import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

PATHS = {
    "raw":       BASE_DIR / "data" / "raw",
    "cleaned":   BASE_DIR / "data" / "cleaned",
    "processed": BASE_DIR / "data" / "processed",
    "database":  BASE_DIR / "database" / "analytics.db",
    "logs":      BASE_DIR / "logs",
    "reports":   BASE_DIR / "reports",
}

# Ensure directories exist
for p in PATHS.values():
    if not str(p).endswith(".db"):
        p.mkdir(parents=True, exist_ok=True)

DB_URL = f"sqlite:///{PATHS['database']}"

RAW_FILES = {
    "orders":               "olist_orders_dataset.csv",
    "order_items":          "olist_order_items_dataset.csv",
    "order_payments":       "olist_order_payments_dataset.csv",
    "order_reviews":        "olist_order_reviews_dataset.csv",
    "customers":            "olist_customers_dataset.csv",
    "products":             "olist_products_dataset.csv",
    "sellers":              "olist_sellers_dataset.csv",
    "geolocation":          "olist_geolocation_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

DATE_COLS = {
    "orders": [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
}