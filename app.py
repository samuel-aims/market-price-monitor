import base64
import hmac
import json
import os
import re
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

import pandas as pd
import requests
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


# --- Self-Service Alert Subscription & Admin Controls ---
_ROOT = Path(__file__).resolve().parent
_ENV_FILE = _ROOT / ".env"
if _ENV_FILE.exists():
    for _line in _ENV_FILE.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

try:
    for _k in ("EMAIL_SENDER", "EMAIL_PASSWORD", "EMAIL_RECEIVER", "EMAIL_ADMIN_PASSWORD", "GITHUB_TOKEN"):
        if _k in st.secrets:
            os.environ[_k] = str(st.secrets[_k])
except Exception:
    pass

_SUB_FILE = _ROOT / "outputs" / "subscribers.json"
_SUB_FILE.parent.mkdir(parents=True, exist_ok=True)


def _sync_subscribers_to_github(json_text, file_path="outputs/subscribers.json"):
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        return False

    url = f"https://api.github.com/repos/samuel-aims/market-price-monitor/contents/{file_path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }

    sha = None
    get_res = requests.get(url, headers=headers, timeout=15)
    if get_res.status_code == 200:
        sha = get_res.json().get("sha")

    payload = {
        "message": "chore: update subscribers.json from Streamlit dashboard",
        "content": base64.b64encode(json_text.encode("utf-8")).decode("utf-8"),
        "branch": "main",
    }
    if sha:
        payload["sha"] = sha

    put_res = requests.put(url, headers=headers, json=payload, timeout=15)
    return put_res.status_code in (200, 201)


def _load_subscribers():
    base = {r.strip().lower() for r in os.getenv("EMAIL_RECEIVER", "").split(",") if r.strip()}
    if _SUB_FILE.exists():
        try:
            base.update(e.strip().lower() for e in json.loads(_SUB_FILE.read_text()) if e.strip())
        except Exception:
            pass
    return sorted(base)


def _save_subscribers(emails):
    payload = json.dumps(sorted(set(emails)), indent=2)
    _SUB_FILE.write_text(payload)
    _sync_subscribers_to_github(payload)


with st.sidebar:
    st.divider()
    st.subheader("📩 Price Alert Subscriptions")
    subs = _load_subscribers()

    new_email = st.text_input("Enter email to receive alerts:", placeholder="name@example.com")
    if st.button("Subscribe", use_container_width=True):
        addr = new_email.strip().lower()
        if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", addr):
            if addr not in subs:
                subs.append(addr)
                _save_subscribers(subs)
                st.success(f"Subscribed {addr}!")
            else:
                st.info("Already subscribed.")
        else:
            st.error("Enter a valid email address.")

    with st.expander("🔒 Admin Controls"):
        admin_input = st.text_input("Admin password:", type="password", key="admin_pwd_input")
        expected_pwd = os.getenv("EMAIL_ADMIN_PASSWORD", "")
        is_admin = bool(expected_pwd) and hmac.compare_digest(admin_input, expected_pwd)

        if not expected_pwd:
            st.warning("Set EMAIL_ADMIN_PASSWORD in .env or Streamlit Secrets.")
        elif admin_input and not is_admin:
            st.error("Incorrect admin password.")
        elif is_admin:
            st.success("Admin unlocked")
            rem_email = st.selectbox("Select subscriber to remove:", [""] + subs)
            if st.button("Unsubscribe Selected", use_container_width=True) and rem_email:
                subs = [s for s in subs if s != rem_email]
                _save_subscribers(subs)
                st.warning(f"Removed {rem_email}.")
                st.rerun()

            st.caption(f"Active subscribers ({len(subs)}):")
            for s in subs:
                st.text(f"• {s}")

            if st.button("Send Latest Alerts Now", type="primary", use_container_width=True):
                sys.path.insert(0, str(_ROOT / "src"))
                from email_formatter import build_styled_email_html

                alert_csv = _ROOT / "outputs" / "new_alerts.csv"
                if not alert_csv.exists():
                    alert_csv = _ROOT / "src" / "outputs" / "new_alerts.csv"

                df_alerts = pd.read_csv(alert_csv) if alert_csv.exists() else pd.DataFrame()
                if df_alerts.empty:
                    flagged_csv = _ROOT / "outputs" / "flagged_prices.csv"
                    if not flagged_csv.exists():
                        flagged_csv = _ROOT / "src" / "outputs" / "flagged_prices.csv"
                    if flagged_csv.exists():
                        df_flag = pd.read_csv(flagged_csv)
                        if not df_flag.empty and "month" in df_flag.columns:
                            latest_m = df_flag.groupby("country")["month"].transform("max")
                            df_alerts = df_flag[df_flag["month"] == latest_m].copy()

                sender = (os.getenv("EMAIL_SENDER") or "").strip()
                password = (os.getenv("EMAIL_PASSWORD") or "").replace(" ", "").strip()
                if df_alerts.empty:
                    st.error("No flagged price spikes available to send.")
                elif not all([sender, password]) or not subs:
                    st.error("Missing sender credentials or subscribers.")
                else:
                    html_body, clean_df = build_styled_email_html(df_alerts, 15.0)
                    msg = EmailMessage()
                    msg["Subject"] = f"Food Market Price Alert ({len(clean_df)} Spikes >15%)"
                    msg["From"] = f"WFP Market Price Monitor <{sender}>"
                    msg["Reply-To"] = sender
                    msg["To"] = ", ".join(subs)
                    msg.set_content(f"{len(clean_df)} food price increases above 15%. See attached CSV.")
                    msg.add_alternative(html_body, subtype="html")
                    msg.add_attachment(clean_df.to_csv(index=False).encode(), maintype="text", subtype="csv", filename="new_price_alerts.csv")
                    try:
                        try:
                            with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as server:
                                server.ehlo()
                                server.starttls()
                                server.ehlo()
                                server.login(sender, password)
                                server.send_message(msg, from_addr=sender, to_addrs=subs)
                        except Exception:
                            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
                                server.login(sender, password)
                                server.send_message(msg, from_addr=sender, to_addrs=subs)
                        st.success(f"Sent {len(clean_df)} formatted alerts to {len(subs)} subscriber(s)!")
                    except Exception as e:
                        st.error(f"Email send failed ({type(e).__name__}): {e}. Check EMAIL_PASSWORD in Streamlit Secrets (must be a 16-char Google App Password with no spaces).")
