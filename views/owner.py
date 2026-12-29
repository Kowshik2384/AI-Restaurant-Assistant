import hmac
from datetime import UTC, datetime, timedelta

import altair as alt
import streamlit as st

from restaurant import analytics
from restaurant.agent import TOOL_LABELS
from restaurant.config import OWNER_PASSWORD
from restaurant.session import get_store
from restaurant.store import rupees

BRAND, INK, GRID = "#a3341f", "#3d1410", "#eddcc4"
LOW_STOCK = 5

st.title("Owner dashboard")
if not st.session_state.get("is_owner"):
    with st.form("login"):
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            if hmac.compare_digest(password.encode(), OWNER_PASSWORD.encode()):
                st.session_state.is_owner = True
                st.rerun()
            st.error("Wrong password.")
    st.stop()

days = st.segmented_control(
    "Period", [7, 30, 90], default=30, format_func=lambda n: f"Last {n} days", required=True
)
store, today = get_store(), datetime.now(UTC).date()
since = today - timedelta(days - 1)
lines = analytics.orders(store, since)
if lines["is_demo"].any():
    st.caption("Includes sample orders created by scripts/seed_demo_orders.py.")

revenue, count = lines["revenue"].sum(), lines["order_id"].nunique()
for column, (label, value) in zip(
    st.columns(4),
    [
        ("Revenue", rupees(revenue)),
        ("Orders", count),
        ("Average order", rupees(round(revenue / count)) if count else "–"),
        ("Dishes sold", int(lines["quantity"].sum())),
    ],
):
    column.metric(label, value, border=True)


def styled(chart: alt.Chart, height: int) -> alt.Chart:
    return (
        chart.properties(height=height)
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=INK, gridColor=GRID, domain=False, ticks=False, title=None, labelLimit=200
        )
    )


sales, top = st.columns([3, 2], gap="large")
with sales:
    st.subheader("Revenue per day")
    daily = analytics.daily_revenue(lines, since, today)
    bars = (
        alt.Chart(daily)
        .mark_bar(color=BRAND, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X(
                "day:O",
                timeUnit="yearmonthdate",
                axis=alt.Axis(
                    format="%d %b", labelAngle=0, labelOverlap=True, labelPadding=8, grid=False
                ),
                scale=alt.Scale(paddingInner=0.3),
            ),
            y=alt.Y(
                "revenue:Q",
                axis=alt.Axis(format=",.0f", tickCount=4, labelExpr="'₹' + datum.label"),
            ),
            tooltip=[
                alt.Tooltip("day:T", title="Day", format="%d %b %Y"),
                alt.Tooltip("revenue:Q", title="Revenue (₹)", format=",.0f"),
            ],
        )
    )
    st.altair_chart(styled(bars, 300), width="stretch", theme=None)
with top:
    st.subheader("Best sellers")
    best = analytics.best_sellers(lines)
    if best.empty:
        st.info("No orders in this period yet.")
    else:
        base = alt.Chart(best).encode(
            x=alt.X("quantity:Q", axis=None),
            y=alt.Y("dish:N", sort=None, axis=alt.Axis(grid=False)),
            tooltip=[
                alt.Tooltip("dish:N", title="Dish"),
                alt.Tooltip("quantity:Q", title="Sold"),
                alt.Tooltip("revenue:Q", title="Revenue (₹)", format=",.0f"),
            ],
        )
        chart = base.mark_bar(color=BRAND, height=16, cornerRadiusEnd=4) + base.mark_text(
            align="left", dx=6, color=INK
        ).encode(text="quantity:Q")
        st.altair_chart(styled(chart, 300), width="stretch", theme=None)

with st.expander("View the figures as tables"):
    left, right = st.columns(2)
    money = st.column_config.NumberColumn("Revenue", format="₹%.0f")
    left.dataframe(daily, hide_index=True, column_config={"day": "Day", "revenue": money})
    right.dataframe(
        best, hide_index=True, column_config={"dish": "Dish", "quantity": "Sold", "revenue": money}
    )

stock, assistant = st.columns([2, 3], gap="large")
with stock:
    st.subheader("Low stock")
    low = sorted((p for p in store.products() if p.stock <= LOW_STOCK), key=lambda p: p.stock)
    for product in low:
        status = "⛔ sold out" if product.stock == 0 else f"⚠️ {product.stock} left"
        st.write(f"**{product.name}**: {status}")
    if not low:
        st.write("✅ Every dish is well stocked.")
with assistant:
    st.subheader("AI assistant")
    runs = analytics.agent_runs(store, since)
    if runs.empty:
        st.info("No conversations in this period yet.")
    else:
        done = runs[runs["succeeded"] == 1]
        for column, (label, value) in zip(
            st.columns(4),
            [
                ("Replies", len(runs)),
                ("Failed", len(runs) - len(done)),
                ("Median time", f"{done['seconds'].median():.1f} s" if len(done) else "–"),
                ("Tokens / reply", f"{done['tokens'].mean():,.0f}" if len(done) else "–"),
            ],
        ):
            column.metric(label, value)
        used = runs["tools"].str.split(",").explode()
        used = used[used != ""].map(lambda name: TOOL_LABELS.get(name, name)).value_counts()
        if not used.empty:
            st.dataframe(used.rename_axis("What it did").reset_index(name="Times"), hide_index=True)
