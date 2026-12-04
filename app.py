from pathlib import Path

import pandas as pd
import streamlit as st


OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"


st.set_page_config(page_title="Food Market Price Monitor", page_icon="🌾", layout="wide")
st.title("Food Market Price Monitor")
st.caption("Monthly food prices and price-spike alerts for Rwanda and Uganda.")


@st.cache_data
def load_data():
    files = {
        "prices": OUTPUT_DIR / "all_prices.csv",
        "monthly": OUTPUT_DIR / "monthly_prices.csv",
        "alerts": OUTPUT_DIR / "flagged_prices.csv",
    }
    for name, path in files.items():
        if not path.exists():
            raise FileNotFoundError(
                f"Missing {path.name}. Run the market monitor pipeline to generate dashboard data."
            )

    prices = pd.read_csv(files["prices"])
    monthly = pd.read_csv(files["monthly"])
    alerts = pd.read_csv(files["alerts"])

    required = {
        "prices": {"country", "month", "market", "commodity", "pricetype", "currency"},
        "monthly": {
            "country", "month", "market", "commodity", "pricetype", "currency",
            "price_per_kg", "percentage_change",
        },
        "alerts": {
            "country", "month", "market", "commodity", "pricetype", "currency",
            "price_per_kg", "percentage_change",
        },
    }
    for name, frame in (("prices", prices), ("monthly", monthly), ("alerts", alerts)):
        missing = required[name] - set(frame.columns)
        if missing:
            raise ValueError(f"{files[name].name} is missing columns: {', '.join(sorted(missing))}")
        frame["month"] = pd.to_datetime(frame["month"], errors="coerce")

    return prices, monthly, alerts


if st.sidebar.button("Reload dashboard data"):
    load_data.clear()

try:
    prices, monthly, alerts = load_data()
except (FileNotFoundError, ValueError, pd.errors.ParserError) as error:
    st.error(f"Could not load dashboard data: {error}")
    st.stop()

if monthly.empty:
    st.info("There are no monthly price records to display.")
    st.stop()

st.sidebar.header("Filters")
countries = sorted(monthly["country"].dropna().unique())
country = st.sidebar.selectbox("Country", countries)
monthly = monthly[monthly["country"] == country]
alerts = alerts[alerts["country"] == country]
prices = prices[prices["country"] == country]

commodities = sorted(monthly["commodity"].dropna().unique())
selected_commodities = st.sidebar.multiselect(
    "Food", commodities, default=commodities
)
price_types = sorted(monthly["pricetype"].dropna().unique())
default_types = ["retail"] if "retail" in price_types else price_types
selected_types = st.sidebar.multiselect("Price type", price_types, default=default_types)

currencies = sorted(monthly["currency"].dropna().unique())
currency = st.sidebar.selectbox("Currency", currencies)
markets = sorted(monthly["market"].dropna().unique())
market = st.sidebar.selectbox("Market", ["All markets", *markets])

month_values = sorted(monthly["month"].dropna().dt.strftime("%Y-%m").unique())
start_month = st.sidebar.selectbox("From month", month_values)
end_months = [month for month in month_values if month >= start_month]
end_month = st.sidebar.selectbox("To month", end_months, index=len(end_months) - 1)

start_date = pd.to_datetime(start_month)
end_date = pd.to_datetime(end_month) + pd.offsets.MonthEnd(1)

def apply_filters(frame):
    filtered = frame[
        frame["commodity"].isin(selected_commodities)
        & frame["pricetype"].isin(selected_types)
        & (frame["currency"] == currency)
        & frame["month"].between(start_date, end_date)
    ]
    if market != "All markets":
        filtered = filtered[filtered["market"] == market]
    return filtered


filtered_monthly = apply_filters(monthly)
filtered_alerts = apply_filters(alerts)
filtered_prices = apply_filters(prices)

if filtered_monthly.empty:
    st.warning("No prices match these filters. Try changing the selected food, price type, or date range.")
    st.stop()

latest_month = filtered_monthly["month"].max()
latest_prices = filtered_monthly[filtered_monthly["month"] == latest_month]
metric_columns = st.columns(4)
metric_columns[0].metric("Latest month", latest_month.strftime("%B %Y"))
metric_columns[1].metric(
    f"Average price ({currency.upper()}/kg)",
    f"{latest_prices['price_per_kg'].mean():,.2f}",
)
metric_columns[2].metric("Price-spike alerts", len(filtered_alerts))
metric_columns[3].metric("Markets", filtered_monthly["market"].nunique())

st.subheader("Monthly price trend")
trend = (
    filtered_monthly.groupby(["month", "commodity"], as_index=False)["price_per_kg"]
    .mean()
    .pivot(index="month", columns="commodity", values="price_per_kg")
    .sort_index()
)
st.line_chart(trend, y_label=f"Average price ({currency.upper()}/kg)")

left, right = st.columns([3, 2])
with left:
    st.subheader("Latest prices")
    latest_table = latest_prices[
        ["month", "market", "commodity", "pricetype", "price_per_kg", "percentage_change"]
    ].sort_values("price_per_kg", ascending=False)
    st.dataframe(
        latest_table,
        width="stretch",
        hide_index=True,
        column_config={
            "price_per_kg": st.column_config.NumberColumn("Price per kg", format="%.2f"),
            "percentage_change": st.column_config.NumberColumn("Monthly change (%)", format="%.1f%%"),
        },
    )
with right:
    st.subheader("Price-spike alerts")
    if filtered_alerts.empty:
        st.success("No price-spike alerts match these filters.")
    else:
        alert_table = filtered_alerts[
            ["month", "market", "commodity", "price_per_kg", "percentage_change"]
        ].sort_values("percentage_change", ascending=False)
        st.dataframe(
            alert_table,
            width="stretch",
            hide_index=True,
            column_config={
                "price_per_kg": st.column_config.NumberColumn("Price per kg", format="%.2f"),
                "percentage_change": st.column_config.NumberColumn("Monthly change (%)", format="%.1f%%"),
            },
        )

st.download_button(
    "Download filtered monthly prices",
    data=filtered_monthly.to_csv(index=False).encode("utf-8"),
    file_name="monthly_prices.csv",
    mime="text/csv",
)

with st.expander("View filtered price observations"):
    st.dataframe(filtered_prices, width="stretch", hide_index=True)
