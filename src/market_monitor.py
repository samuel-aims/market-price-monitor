"""Food Market Price Monitor: Rwanda and Uganda."""
import os
from pathlib import Path
_env_file = Path(__file__).resolve().parent.parent / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
import json
import hashlib
import re
import smtplib
from email_formatter import build_styled_email_html
from pathlib import Path
from io import BytesIO
from email.message import EmailMessage

import requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from dotenv import load_dotenv

COUNTRIES = {'Rwanda': 'wfp-food-prices-for-rwanda',
             'Uganda': 'wfp-food-prices-for-uganda'}
FOODS = ['maize', 'beans', 'rice', 'cassava flour', 'potatoes']
THRESHOLD = 15
PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT = PROJECT_ROOT / 'outputs'
OUTPUT.mkdir(exist_ok=True)
SENT_HISTORY = OUTPUT / 'sent_history.json'
SUBSCRIBERS_FILE = OUTPUT / 'subscribers.json'
API = 'https://data.humdata.org/api/3/action/package_show'
GROUPS = ['country', 'province', 'district', 'market', 'category',
          'commodity', 'pricetype', 'currency', 'standard_unit']
load_dotenv(Path(__file__).resolve().parent / '.env')

HEADERS = {
    'User-Agent': 'AIMS-Rwanda-MarketPriceMonitor/1.0 (NGO Food Security Project)'
}


def collect_data(country, dataset):
    response = requests.get(API, params={'id': dataset}, timeout=60)
    response.raise_for_status()
    result = response.json()
    if not result['success']:
        raise RuntimeError(f'HDX request failed: {country}')
    for resource in result['result']['resources']:
        if resource.get('format', '').upper() != 'CSV':
            continue
        response = requests.get(resource['url'],headers =HEADERS, timeout=(30, 600))
        response.raise_for_status()
        df = pd.read_csv(BytesIO(response.content), low_memory=False)
        df.columns = df.columns.str.strip().str.lower()
        if {'date', 'commodity', 'price', 'market', 'unit', 'currency', 'pricetype'}.issubset(df.columns):
            df['country'] = country
            print(f'{country}: {len(df)} rows collected')
            return df
    raise ValueError(f'No suitable price CSV found for {country}')


def inspect_data(df):
    print(df.head())
    print('Shape:', df.shape)
    df.info()
    print('Missing values:\n', df.isna().sum())
    print('Duplicates:', df.duplicated().sum())
    print(df.describe(include='all'))
    for col in ['commodity', 'unit', 'currency', 'pricetype']:
        print(col, df[col].unique())


def clean_data(df):
    df = df.copy()
    for col in ['admin1', 'admin2', 'category', 'usdprice']:
        if col not in df:
            df[col] = np.nan
    cols = ['country', 'date', 'admin1', 'admin2', 'market', 'category',
            'commodity', 'unit', 'pricetype', 'currency', 'price', 'usdprice']
    df = df[cols].copy()
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    for col in ['price', 'usdprice']:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    for col in ['admin1', 'admin2', 'market', 'category', 'commodity', 'unit', 'pricetype', 'currency']:
        df[col] = df[col].astype('string').str.strip().str.lower().replace('', pd.NA)
    df = df.dropna(subset=['date', 'market', 'commodity', 'unit', 'pricetype', 'currency', 'price'])
    df = df.loc[np.isfinite(df['price']) & (df['price'] > 0)].copy()
    for col in ['admin1', 'admin2', 'category']:
        df[col] = df[col].fillna('unknown')
    df = df[df['commodity'].str.contains('|'.join(map(re.escape, FOODS)), na=False)]
    df = df.drop_duplicates().rename(columns={'admin1': 'province', 'admin2': 'district'})
    df['month'] = df['date'].dt.to_period('M')
    return df.reset_index(drop=True)


def standardise_units(df):
    df = df.copy()
    factors = {'kg': 1, '1 kg': 1, 'kilogram': 1, 'kilograms': 1,
               'g': .001, 'gram': .001, '500 g': .5, '500g': .5,
               '5 kg': 5, '10 kg': 10, '25 kg': 25, '50 kg': 50,
               '100 kg': 100, '50 kg bag': 50, '100 kg bag': 100,
               'tonne': 1000}
    df['conversion_factor'] = df['unit'].map(factors)
    df['price_per_kg'] = df['price'] / df['conversion_factor']
    df['usd_per_kg'] = df['usdprice'] / df['conversion_factor']
    df['standard_unit'] = np.where(df['conversion_factor'].notna(), 'kg', 'unconverted')
    print('Unconverted units:', df.loc[df['conversion_factor'].isna(), 'unit'].unique())
    return df


def monthly_prices(df):
    return (df.dropna(subset=['price_per_kg'])
            .groupby(GROUPS + ['month'], as_index=False, dropna=False)
            .agg(price_per_kg=('price_per_kg', 'mean'),
                 usd_per_kg=('usd_per_kg', 'mean'),
                 observations=('price_per_kg', 'count')))


def calculate_changes(df):
    df = df.sort_values(GROUPS + ['month']).reset_index(drop=True)
    grouped = df.groupby(GROUPS, dropna=False)
    df['previous_price'] = grouped['price_per_kg'].shift()
    df['previous_month'] = grouped['month'].shift()
    consecutive = df['previous_month'] == df['month'] - 1
    df['percentage_change'] = np.where(
        consecutive & (df['previous_price'] > 0),
        100 * (df['price_per_kg'] - df['previous_price']) / df['previous_price'],
        np.nan)
    df['alert'] = df['percentage_change'] > THRESHOLD
    return df


def save_outputs(data, monthly, flagged):
    for name, frame in [('all_prices', data), ('monthly_prices', monthly), ('flagged_prices', flagged)]:
        frame.to_csv(OUTPUT / f'{name}.csv', index=False)


def visualise(monthly, flagged):
    for col, name, title in [('country', 'alerts_by_country', 'Alerts by country'),
                             ('commodity', 'alerts_by_food', 'Alerts by food')]:
        counts = flagged.groupby(col).size().sort_values(ascending=False).head(10)
        fig, ax = plt.subplots(figsize=(9, 5))
        if counts.empty:
            ax.text(.5, .5, 'No flagged prices', ha='center', va='center')
        else:
            counts.plot.bar(ax=ax, color='gray', edgecolor='black')
        ax.set_title(title)
        ax.set_ylabel('Number of alerts')
        fig.tight_layout()
        fig.savefig(OUTPUT / f'{name}.png', dpi=200)
        plt.close(fig)
    # Choose one actual retail price series per country for a trend plot.
    for country, frame in monthly[monthly['pricetype'] == 'retail'].groupby('country'):
        if frame.empty:
            continue
        _, series = max(frame.groupby(GROUPS), key=lambda item: len(item[1]))
        series = series.sort_values('month')
        latest = series['month'].max()
        trend = series.set_index('month')['price_per_kg'].reindex(pd.period_range(latest-11, latest, freq='M'))
        fig, ax = plt.subplots(figsize=(9, 5))
        ax.plot(trend.index.to_timestamp(), trend.values, marker='o', color='black')
        ax.set_title(f"{country}: {series['commodity'].iloc[0]} — {series['market'].iloc[0]}")
        ax.set_ylabel(f"Price ({series['currency'].iloc[0].upper()}/kg)")
        fig.autofmt_xdate()
        fig.tight_layout()
        fig.savefig(OUTPUT / f'trend_{country.lower()}.png', dpi=200)
        plt.close(fig)



def get_all_recipients():
    env_rec = os.getenv('EMAIL_RECEIVER', '')
    emails = {r.strip().lower() for r in env_rec.split(',') if r.strip()}
    sub_file = Path(__file__).resolve().parent.parent / 'outputs' / 'subscribers.json'
    if sub_file.exists():
        try:
            emails.update(e.strip().lower() for e in json.loads(sub_file.read_text()) if e.strip())
        except Exception:
            pass
    return sorted(emails)


def compute_batch_hash(alerts):
    cols = [c for c in ['country', 'market', 'commodity', 'pricetype', 'month', 'price_per_kg', 'percentage_change'] if c in alerts.columns]
    canonical = alerts[cols].astype(str).sort_values(cols).to_csv(index=False)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:16]


def load_sent_history():
    if SENT_HISTORY.exists():
        try:
            data = json.loads(SENT_HISTORY.read_text())
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_sent_history(history):
    temp = SENT_HISTORY.with_suffix('.tmp')
    temp.write_text(json.dumps(history, indent=2, sort_keys=True))
    temp.replace(SENT_HISTORY)


def send_email(alerts, recipients):
    sender = os.getenv('EMAIL_SENDER')
    password = os.getenv('EMAIL_PASSWORD')
    if not all([sender, password]) or not recipients:
        print('Email credentials or recipients missing; alerts saved locally.')
        return False
    cols = ['country', 'market', 'commodity', 'pricetype', 'month', 'currency',
            'previous_price', 'price_per_kg', 'percentage_change']
    table = alerts[cols].round(2)
    msg = EmailMessage()
    msg['Subject'] = 'Food Market Price Alert'
    msg['From'] = f'WFP Market Price Monitor <{sender}>'
    msg['Reply-To'] = sender
    msg['To'] = ', '.join(recipients)
    msg.set_content(f'{len(alerts)} food price increases above {THRESHOLD}%. See attached CSV.')
    html_body, _ = build_styled_email_html(alerts, THRESHOLD)
    msg.add_alternative(html_body, subtype='html')
    msg.add_attachment(table.to_csv(index=False).encode(), maintype='text', subtype='csv', filename='new_price_alerts.csv')
    with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=60) as server:
        server.login(sender, password)
        server.send_message(msg, from_addr=sender, to_addrs=recipients)
    return True


def process_alerts(monthly, flagged):
    latest = monthly.groupby('country')['month'].max()
    alerts = flagged[flagged['month'] == flagged['country'].map(latest)].copy()
    alerts.to_csv(OUTPUT / 'new_alerts.csv', index=False)
    if alerts.empty:
        print('No price spikes above threshold in the latest month.')
        return
    batch_hash = compute_batch_hash(alerts)
    history = load_sent_history()
    recipients = get_all_recipients()
    def already_sent(email):
        val = history.get(email)
        if isinstance(val, list):
            return batch_hash in val
        return val == batch_hash

    unsent_recipients = [e for e in recipients if not already_sent(e)]
    if not unsent_recipients:
        print(f'All {len(recipients)} subscribers already received latest alert batch ({batch_hash}).')
        return
    print(f'Sending latest alerts ({batch_hash}) to {len(unsent_recipients)} new/un-notified recipient(s)...')
    if send_email(alerts, unsent_recipients):
        for email in unsent_recipients:
            val = history.get(email)
            if isinstance(val, list):
                if batch_hash not in val:
                    val.append(batch_hash)
            else:
                history[email] = batch_hash
        save_sent_history(history)
        print(f'Email sent to {len(unsent_recipients)} recipient(s); sent_history.json updated.')

def main():
    raw = pd.concat([collect_data(c, d) for c, d in COUNTRIES.items()], ignore_index=True)
    inspect_data(raw)
    data = standardise_units(clean_data(raw))
    monthly = calculate_changes(monthly_prices(data))
    flagged = monthly[monthly['alert']].sort_values('percentage_change', ascending=False).copy()
    save_outputs(data, monthly, flagged)
    visualise(monthly, flagged)
    print('Cleaned observations:', len(data))
    print('Monthly observations:', len(monthly))
    print('Flagged observations:', len(flagged))
    print('Latest months:\n', monthly.groupby('country')['month'].max())
    print('Alerts by food:\n', flagged.groupby(['country', 'commodity']).size())
    process_alerts(monthly, flagged)
    return data, monthly, flagged


if __name__ == '__main__':
    data, monthly, flagged = main()