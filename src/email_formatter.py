import pandas as pd

DISPLAY_COLS = [
    "country", "market", "commodity", "pricetype", "month",
    "currency", "previous_price", "price_per_kg", "percentage_change"
]

RENAME_MAP = {
    "country": "Country",
    "market": "Market",
    "commodity": "Commodity",
    "pricetype": "Price Type",
    "month": "Month",
    "currency": "Currency",
    "previous_price": "Previous Price",
    "price_per_kg": "Current Price/kg",
    "percentage_change": "% Change"
}

def build_styled_email_html(df: pd.DataFrame, threshold: float = 15.0) -> tuple[str, pd.DataFrame]:
    cols = [c for c in DISPLAY_COLS if c in df.columns]
    clean = df[cols].copy()
    if "month" in clean.columns:
        clean["month"] = clean["month"].astype(str).str[:10]
    for c in ["previous_price", "price_per_kg", "percentage_change"]:
        if c in clean.columns:
            clean[c] = pd.to_numeric(clean[c], errors="coerce").round(2)
    if "percentage_change" in clean.columns:
        clean = clean.sort_values("percentage_change", ascending=False)

    pretty = clean.rename(columns=RENAME_MAP)

    rows_html = []
    for _, row in pretty.iterrows():
        bg = "#ffffff" if len(rows_html) % 2 == 0 else "#f8fafc"
        cells = []
        for col_name, val in row.items():
            if col_name == "% Change":
                badge_bg = "#fee2e2" if float(val) >= 25 else "#fef3c7"
                badge_fg = "#b91c1c" if float(val) >= 25 else "#b45309"
                cells.append(
                    f'<td style="padding:10px 12px;border-bottom:1px solid #e2e8f0;text-align:right;">'
                    f'<span style="background:{badge_bg};color:{badge_fg};font-weight:700;'
                    f'padding:3px 8px;border-radius:12px;font-size:12px;">+{val:.2f}%</span></td>'
                )
            elif col_name in ("Previous Price", "Current Price/kg"):
                cells.append(
                    f'<td style="padding:10px 12px;border-bottom:1px solid #e2e8f0;text-align:right;'
                    f'font-variant-numeric:tabular-nums;">{val:,.2f}</td>'
                )
            else:
                fw = "600" if col_name in ("Country", "Commodity") else "400"
                cells.append(
                    f'<td style="padding:10px 12px;border-bottom:1px solid #e2e8f0;font-weight:{fw};'
                    f'color:#1e293b;">{val}</td>'
                )
        rows_html.append(f'<tr style="background:{bg};">{"".join(cells)}</tr>')

    headers_html = "".join(
        f'<th style="padding:11px 12px;background:#0f172a;color:#ffffff;text-align:{"right" if h in ("Previous Price","Current Price/kg","% Change") else "left"};'
        f'font-size:12px;text-transform:uppercase;letter-spacing:0.04em;">{h}</th>'
        for h in pretty.columns
    )

    countries = ", ".join(sorted(clean["country"].unique())) if "country" in clean.columns else "Monitored Markets"
    max_spike = clean["percentage_change"].max() if "percentage_change" in clean.columns and not clean.empty else 0

    html = f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;max-width:860px;margin:0 auto;color:#0f172a;">
      <div style="background:linear-gradient(135deg,#0f172a,#1e3a8a);color:#ffffff;padding:20px 24px;border-radius:10px 10px 0 0;">
        <h2 style="margin:0 0 6px 0;font-size:20px;">📊 Food Market Price Spike Alert</h2>
        <p style="margin:0;font-size:13px;color:#cbd5e1;">
          <strong>{len(clean)}</strong> commodities exceeded the <strong>+{threshold:.0f}%</strong> threshold across <strong>{countries}</strong>
          (Highest spike: <strong>+{max_spike:.1f}%</strong>)
        </p>
      </div>
      <div style="border:1px solid #e2e8f0;border-top:none;border-radius:0 0 10px 10px;overflow-x:auto;background:#ffffff;">
        <table style="width:100%;border-collapse:collapse;font-size:13px;">
          <thead><tr>{headers_html}</tr></thead>
          <tbody>{"".join(rows_html)}</tbody>
        </table>
      </div>
      <p style="font-size:12px;color:#64748b;margin-top:12px;">
        Full dataset attached as <code>new_price_alerts.csv</code>. Generated automatically by the WFP Market Monitor.
      </p>
    </div>
    """
    return html, pretty
