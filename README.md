# Food Market Price Monitor (Rwanda & Uganda)

Automated food market price monitoring and early-warning alert pipeline built using the [World Bank Reproducible Research Repository Template](https://github.com/worldbank/template). The pipeline ingests World Food Programme (WFP) food price data for **Rwanda** and **Uganda**, standardizes prices per kilogram, detects month-over-month price spikes exceeding **15%**, generates summary visualizations, and dispatches email alerts for newly detected anomalies.

## Repository Structure

- `CITATION.cff` — Project citation metadata
- `LICENSE` & `WB-IGO-RIDER.md` — World Bank template license and rider
- `pyproject.toml` — Python project metadata & dependencies
- `src/market_monitor.py` — Main ETL, spike detection, visualization, and alert script
- `data/`, `docs/`, `notebooks/` — Standard template directories
- `outputs/` — Generated CSV datasets (`all_prices.csv`, `monthly_prices.csv`, `flagged_prices.csv`, `new_alerts.csv`), `sent_alerts.json`, and PNG summary charts

## Usage & Getting Started

1. Install dependencies: `pip install pandas matplotlib requests python-dotenv`
2. Copy `.env.example` to `.env` and add your SMTP credentials if using email alerts (`.env` is ignored by Git).
3. Run the pipeline from the root folder: `python market_monitor.py`

## Streamlit Dashboard

Install the project dependencies and start the dashboard from the repository root:

```bash
pip install -r requirements.txt
streamlit run app.py
```

The dashboard reads the generated CSV files in `outputs/`. Run the market monitor pipeline to create or refresh those files. To deploy on Streamlit Community Cloud, select this repository and set `app.py` as the app file; dependencies are installed from `requirements.txt`.

## Methodology

1. **Standardization:** Converts raw WFP market prices for Rwanda and Uganda into standardized price per kg (`price_per_kg`).
2. **Monthly Aggregation:** Computes monthly average prices by country, market, and commodity (`outputs/monthly_prices.csv`).
3. **Spike Detection (>15%):** Flags records where Month-over-Month price increases exceed 15% (`outputs/flagged_prices.csv`).
4. **Alerting & Charts:** Saves unseen spikes to `outputs/new_alerts.csv`, logs sent alerts in `outputs/sent_alerts.json`, and exports summary PNG plots.

## Contributors## Contributors (Group 3 — AIMS Rwanda)

1. **Samuel Nshimiyimana** — [@samuel-aims](https://github.com/samuel-aims)
2. **Emmanuel Ayipey** — [@Ayipey0604](https://github.com/Ayipey0604)
3. **Rita Mwende Katunge** — [@ritamwende-pixel](https://github.com/ritamwende-pixel)
4. **Oratile Moeda** — [@oratilemoeda-spec](https://github.com/oratilemoeda-spec)
5. **Ines Mbabazi** — [@inesmbabazi](https://github.com/inesmbabazi)
6. **Rofiat Oluwadamilola Noah** — [@noahdamilola0](https://github.com/noahdamilola0)

   
## License

## License & Data Attribution

- **Code License:** This project adapts the World Bank Reproducible Research Repository Template and is distributed under the **MIT License** (subject to the terms in `WB-IGO-RIDER.md`). See [LICENSE](LICENSE) and [WB-IGO-RIDER.md](WB-IGO-RIDER.md) for full details.
- **Data Attribution:** Food market price datasets are sourced from the **World Food Programme (WFP)** via the Humanitarian Data Exchange (HDX) under the Creative Commons Attribution for Intergovernmental Organisations (**CC BY-IGO**) license.




