"""
Olist E-Commerce Analytics Dashboard
Run: streamlit run dashboard/streamlit_app.py
"""
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import create_engine
from scripts.config import DB_URL

# ─── PAGE CONFIG ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Olist Analytics",
    page_icon=" ",
    layout="wide",
    initial_sidebar_state="expanded"
)

ENGINE = create_engine(DB_URL)

# ─── ALL DATA LOADERS (must all be at top level, never inside if/elif) ────────

@st.cache_data(ttl=300)
def load_scalars():
    return pd.read_sql("SELECT * FROM kpi_scalars", ENGINE).set_index("kpi")["value"]

@st.cache_data(ttl=300)
def load_monthly():
    return pd.read_sql("SELECT * FROM kpi_monthly_revenue ORDER BY year_month", ENGINE)

@st.cache_data(ttl=300)
def load_categories():
    return pd.read_sql("SELECT * FROM kpi_top_categories", ENGINE)

@st.cache_data(ttl=300)
def load_states():
    return pd.read_sql("SELECT * FROM kpi_state_revenue", ENGINE)

@st.cache_data(ttl=300)
def load_sellers():
    return pd.read_sql("SELECT * FROM kpi_sellers ORDER BY revenue DESC", ENGINE)

@st.cache_data(ttl=300)
def load_rfm():
    return pd.read_sql("SELECT * FROM kpi_rfm", ENGINE)

@st.cache_data(ttl=300)
def load_fct():
    return pd.read_sql(
        "SELECT * FROM fct_order_items WHERE is_delivered = 1",
        ENGINE
    )

@st.cache_data(ttl=300)
def load_delivery_routes():
    try:
        return pd.read_sql(
            "SELECT * FROM analytics_delivery_routes ORDER BY late_pct DESC LIMIT 50",
            ENGINE
        )
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=300)
def load_hourly():
    try:
        return pd.read_sql(
            "SELECT * FROM analytics_hourly_orders ORDER BY purchase_hour",
            ENGINE
        )
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=300)
def load_dow():
    try:
        return pd.read_sql(
            "SELECT * FROM analytics_dow_orders",
            ENGINE
        )
    except Exception:
        return pd.DataFrame()

# ─── SIDEBAR ──────────────────────────────────────────────────────────────────
st.sidebar.title(" Olist Analytics")
st.sidebar.markdown("---")

page = st.sidebar.radio(
    "Navigate",
    [
        " Executive Overview",
        " Orders & Delivery",
        " Customer Intelligence",
        " Seller Performance",
        " Trends"
    ]
)

st.sidebar.markdown("---")
st.sidebar.caption("Olist Brazilian E-Commerce | Kaggle")
st.sidebar.caption("Python · Streamlit · Plotly · SQLite")

# ─── PAGE 1: EXECUTIVE OVERVIEW ───────────────────────────────────────────────
if page == " Executive Overview":
    st.title(" Executive Overview")
    st.caption("Olist Brazilian E-Commerce | 2016–2018 | Delivered Orders Only")

    kpis    = load_scalars()
    monthly = load_monthly()

    # KPI row
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(" Total Revenue",    f"R$ {kpis['total_revenue_brl']:,.0f}")
    c2.metric(" Total Orders",     f"{int(kpis['total_delivered_orders']):,}")
    c3.metric(" Avg Order Value",  f"R$ {kpis['average_order_value']:.2f}")
    c4.metric(" Avg Review Score", f"{kpis['avg_review_score']:.2f} / 5")
    c5.metric(" Late Delivery %",  f"{kpis['late_delivery_rate_pct']:.1f}%", delta_color="inverse")

    st.markdown("---")

    # Revenue trend
    fig_rev = px.area(
        monthly,
        x="year_month",
        y="revenue",
        title="Monthly Revenue Trend (R$)",
        color_discrete_sequence=["#7C3AED"]
    )
    fig_rev.update_layout(xaxis_title="Month", yaxis_title="Revenue (R$)")
    st.plotly_chart(fig_rev, use_container_width=True)

    col_a, col_b = st.columns(2)

    with col_a:
        cats = load_categories()
        fig_cat = px.bar(
            cats,
            x="revenue",
            y="product_category",
            orientation="h",
            title="Top 10 Categories by Revenue",
            color="avg_score",
            color_continuous_scale="Viridis",
            labels={"revenue": "Revenue (R$)", "product_category": "Category"}
        )
        fig_cat.update_layout(yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig_cat, use_container_width=True)

    with col_b:
        states = load_states().head(10)
        fig_state = px.bar(
            states,
            x="customer_state",
            y="revenue",
            title="Top 10 States by Revenue",
            color="revenue",
            color_continuous_scale="Blues",
            labels={"revenue": "Revenue (R$)", "customer_state": "State"}
        )
        st.plotly_chart(fig_state, use_container_width=True)

# ─── PAGE 2: ORDERS & DELIVERY ────────────────────────────────────────────────
elif page == " Orders & Delivery":
    st.title(" Orders & Delivery Analysis")

    kpis   = load_scalars()
    fct    = load_fct()
    routes = load_delivery_routes()
    hourly = load_hourly()
    dow    = load_dow()

    # KPI row
    c1, c2, c3 = st.columns(3)
    c1.metric("⏱ Avg Delivery Days", f"{kpis['avg_delivery_days']:.1f}")
    c2.metric(" Late Rate",         f"{kpis['late_delivery_rate_pct']:.1f}%")
    c3.metric(" Avg Freight %",     f"{kpis['avg_freight_pct']:.1f}%")

    st.markdown("---")

    # Delivery delay distribution
    orders_only = fct.drop_duplicates("order_id")
    delay_data  = orders_only["delivery_delay_days"].dropna()
    delay_data  = delay_data[delay_data.between(-30, 60)]

    fig_delay = px.histogram(
        delay_data,
        nbins=60,
        title="Delivery Delay Distribution  (positive = arrived late, negative = arrived early)",
        labels={"value": "Days Late vs Estimate", "count": "Orders"},
        color_discrete_sequence=["#EF4444"]
    )
    fig_delay.add_vline(
        x=0, line_dash="dash", line_color="green",
        annotation_text="On Time", annotation_position="top right"
    )
    st.plotly_chart(fig_delay, use_container_width=True)

    # Worst delivery routes
    st.subheader(" Worst Seller → Customer State Routes (by Late %)")
    if routes.empty:
        st.warning(
            "Table `analytics_delivery_routes` not found. "
            "Run `python scripts/create_summary.py` to generate it."
        )
    else:
        display_routes = (
            routes[["seller_state", "customer_state", "orders", "avg_days", "late_pct", "avg_score"]]
            .rename(columns={
                "seller_state":   "Seller State",
                "customer_state": "Customer State",
                "orders":         "Orders",
                "avg_days":       "Avg Days",
                "late_pct":       "Late %",
                "avg_score":      "Avg Score"
            })
            .head(20)
        )
        st.dataframe(
            display_routes.style.background_gradient(subset=["Late %"], cmap="Reds"),
            use_container_width=True
        )

    st.markdown("---")

    col_a, col_b = st.columns(2)

    with col_a:
        if hourly.empty:
            st.warning("Hourly orders table missing. Re-run `create_summary.py`.")
        else:
            fig_hourly = px.bar(
                hourly,
                x="purchase_hour",
                y="orders",
                title="Order Volume by Hour of Day",
                labels={"purchase_hour": "Hour", "orders": "Orders"},
                color_discrete_sequence=["#3B82F6"]
            )
            st.plotly_chart(fig_hourly, use_container_width=True)

    with col_b:
        if dow.empty:
            st.warning("Day-of-week orders table missing. Re-run `create_summary.py`.")
        else:
            dow_order  = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            dow_sorted = (
                dow.set_index("purchase_dow")
                .reindex(dow_order)
                .reset_index()
            )
            fig_dow = px.bar(
                dow_sorted,
                x="purchase_dow",
                y="orders",
                title="Order Volume by Day of Week",
                labels={"purchase_dow": "Day", "orders": "Orders"},
                color_discrete_sequence=["#8B5CF6"]
            )
            st.plotly_chart(fig_dow, use_container_width=True)

# ─── PAGE 3: CUSTOMER INTELLIGENCE ───────────────────────────────────────────
elif page == " Customer Intelligence":
    st.title(" Customer Intelligence")

    rfm  = load_rfm()
    kpis = load_scalars()

    c1, c2 = st.columns(2)
    c1.metric(" Repeat Customer Rate", f"{kpis['repeat_customer_rate']:.2f}%")
    c2.metric(" Credit Card Rate",     f"{kpis['credit_card_pct']:.1f}%")

    st.markdown("---")

    col_a, col_b = st.columns(2)

    with col_a:
        seg_counts = rfm["segment"].value_counts().reset_index()
        seg_counts.columns = ["Segment", "Customers"]
        fig_pie = px.pie(
            seg_counts,
            names="Segment",
            values="Customers",
            title="Customer RFM Segments",
            color_discrete_sequence=px.colors.qualitative.Bold
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    with col_b:
        seg_summary = (
            rfm.groupby("segment")
            .agg(
                Customers     = ("customer_id", "count"),
                Avg_Recency   = ("recency",     "mean"),
                Avg_Frequency = ("frequency",   "mean"),
                Avg_Monetary  = ("monetary",    "mean"),
            )
            .round(1)
            .reset_index()
            .rename(columns={"segment": "Segment"})
        )
        st.subheader("Segment Summary")
        st.dataframe(seg_summary, use_container_width=True)

    # RFM scatter
    sample = rfm.sample(min(5000, len(rfm)), random_state=42)
    fig_scatter = px.scatter(
        sample,
        x="recency",
        y="monetary",
        color="segment",
        size="frequency",
        title="RFM Scatter: Recency vs Monetary Value  (bubble size = purchase frequency)",
        hover_data=["customer_id", "RFM_total"],
        opacity=0.6,
        labels={"recency": "Recency (days)", "monetary": "Total Spend (R$)"}
    )
    st.plotly_chart(fig_scatter, use_container_width=True)

    st.download_button(
        "⬇ Download Full RFM Table",
        rfm.to_csv(index=False),
        "rfm_customers.csv",
        "text/csv"
    )

# ─── PAGE 4: SELLER PERFORMANCE ───────────────────────────────────────────────
elif page == " Seller Performance":
    st.title(" Seller Performance")

    sellers = load_sellers()
    top_n   = st.slider("Show Top N Sellers by Revenue", 10, 100, 25)
    top     = sellers.head(top_n).copy()

    fig_bubble = px.scatter(
        top,
        x="avg_score",
        y="late_rate",
        size="revenue",
        color="orders",
        hover_name="seller_id",
        title="Seller Quality vs Delivery Reliability  (bubble = revenue)",
        labels={
            "avg_score": "Avg Review Score",
            "late_rate": "Late Delivery Rate",
            "orders":    "Total Orders"
        },
        color_continuous_scale="Bluered_r"
    )
    fig_bubble.add_vline(
        x=4.0, line_dash="dash",
        annotation_text="Score ≥ 4 threshold", annotation_position="top left"
    )
    fig_bubble.add_hline(
        y=0.2, line_dash="dash",
        annotation_text="Late rate warning (20%)", annotation_position="bottom right"
    )
    st.plotly_chart(fig_bubble, use_container_width=True)

    st.subheader("Top Sellers Table")
    st.dataframe(
        top[["seller_id", "revenue", "orders", "avg_score", "late_rate", "avg_delay"]]
        .rename(columns={
            "seller_id": "Seller ID",
            "revenue":   "Revenue (R$)",
            "orders":    "Orders",
            "avg_score": "Avg Score",
            "late_rate": "Late Rate",
            "avg_delay": "Avg Delay (days)"
        })
        .style.format({
            "Revenue (R$)":    "R$ {:,.0f}",
            "Late Rate":       "{:.1%}",
            "Avg Delay (days)":"{:.1f}"
        })
        .background_gradient(subset=["Late Rate"], cmap="Reds"),
        use_container_width=True
    )

    st.download_button(
        "⬇ Download Full Seller Data",
        sellers.to_csv(index=False),
        "seller_performance.csv",
        "text/csv"
    )

# ─── PAGE 5: TRENDS ───────────────────────────────────────────────────────────
elif page == " Trends":
    st.title(" Category & Growth Trends")

    monthly = load_monthly().copy()
    monthly["mom_growth"] = monthly["revenue"].pct_change() * 100

    fig_mom = px.bar(
        monthly.dropna(subset=["mom_growth"]),
        x="year_month",
        y="mom_growth",
        title="Month-over-Month Revenue Growth (%)",
        color="mom_growth",
        color_continuous_scale="RdYlGn",
        color_continuous_midpoint=0,
        labels={"year_month": "Month", "mom_growth": "MoM Growth (%)"}
    )
    st.plotly_chart(fig_mom, use_container_width=True)

    cats = load_categories()
    fig_tree = px.treemap(
        cats,
        path=["product_category"],
        values="revenue",
        color="avg_score",
        color_continuous_scale="RdYlGn",
        title="Category Revenue Treemap  (color = avg review score, size = revenue)"
    )
    st.plotly_chart(fig_tree, use_container_width=True)

    # Orders trend
    fig_orders = px.line(
        monthly,
        x="year_month",
        y="orders",
        title="Monthly Order Volume Trend",
        markers=True,
        color_discrete_sequence=["#F59E0B"],
        labels={"year_month": "Month", "orders": "Orders"}
    )
    st.plotly_chart(fig_orders, use_container_width=True)