"""Figures for the owner dashboard."""

from contextlib import closing
from datetime import date, timedelta

import pandas as pd

from restaurant.store import Store

DEMO_SESSION = "demo-data"


def orders(store: Store, since: date) -> pd.DataFrame:
    """One row per dish per order. Customer names are left out on purpose."""
    return _query(
        store,
        "SELECT o.id AS order_id, date(o.created_at) AS day, i.product_name AS dish, i.quantity,"
        " i.quantity * i.unit_price AS revenue, o.session_id = ? AS is_demo"
        " FROM orders o JOIN order_items i ON i.order_id = o.id WHERE date(o.created_at) >= ?",
        (DEMO_SESSION, since.isoformat()),
    )


def daily_revenue(lines: pd.DataFrame, since: date, until: date) -> pd.DataFrame:
    """Revenue per day, including the days without any orders."""
    days = [(since + timedelta(n)).isoformat() for n in range((until - since).days + 1)]
    revenue = lines.groupby("day")["revenue"].sum().reindex(days, fill_value=0.0)
    return revenue.rename_axis("day").reset_index()


def best_sellers(lines: pd.DataFrame, limit: int = 8) -> pd.DataFrame:
    totals = lines.groupby("dish", as_index=False)[["quantity", "revenue"]].sum()
    return totals.sort_values(["quantity", "revenue"], ascending=False).head(limit)


def agent_runs(store: Store, since: date) -> pd.DataFrame:
    return _query(
        store,
        "SELECT seconds, succeeded, tools, input_tokens + output_tokens AS tokens"
        " FROM agent_runs WHERE date(created_at) >= ?",
        (since.isoformat(),),
    )


def _query(store: Store, sql: str, parameters: tuple) -> pd.DataFrame:
    with closing(store.connect()) as conn:
        return pd.read_sql_query(sql, conn, params=parameters)
