<div align="center">

<img src="assets/capitalresearch-logo.svg" alt="CapitalResearch logo" width="760" />

<br/>

<img src="assets/capitalresearch-banner.svg" alt="CapitalResearch — Financial Intelligence & Analytics" width="100%" />

<br/>

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-3178C6?style=flat-square&logo=react&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-C6A15B?style=flat-square)
![Stars](https://img.shields.io/github/stars/mithuuu-zodiac/financial-analytics-assignment?style=flat-square)

**An end-to-end financial analytics platform for portfolio optimisation, systematic trading, volatility modelling and financial econometrics.**

</div>

---

## About the project

**CapitalResearch** is a modular financial research platform that brings long-term investing, active trading and advanced econometric analysis into one interactive application. It combines financial theory with market data and transparent analytical workflows to help users explore risk, evaluate strategies and understand relationships across financial time series.

The project began with four Indian private-sector banks as its default research universe:

- Kotak Mahindra Bank
- Axis Bank
- HDFC Bank
- ICICI Bank

The universe is configurable. These four securities provide a consistent starting point rather than a hard-coded limit.

## Analytical workspaces

| Workspace | What it does |
|---|---|
| **Overview** | Market-universe coverage, indexed performance, key metrics and data-quality checks |
| **Portfolio** | Portfolio construction, efficient frontier, allocation analysis and risk decomposition |
| **Trading** | Rule-based strategy testing, transaction-cost-aware backtests and walk-forward evaluation |
| **Econometrics** | Time-series diagnostics, distributed-lag models, VAR/VECM and related analysis |
| **Decisions** | Transparent multi-pillar research scoring with configurable risk-appetite settings |
| **Reports** | Exportable research outputs and locally saved analysis snapshots |

## Models & analytical methods

Depending on the selected data, sample size and available dependencies, the platform includes:

- **Performance & risk:** returns, realised volatility, drawdowns, Sharpe ratio, Sortino ratio, VaR/CVaR and benchmark-relative measures.
- **Portfolio construction:** equal-weight, minimum-variance, maximum-Sharpe and volatility-constrained allocations.
- **Portfolio diagnostics:** efficient-frontier exploration, random portfolios, concentration and risk-contribution analysis.
- **Systematic trading:** rule-based strategies with transaction costs, slippage and walk-forward validation.
- **Econometrics:** unit-root and time-series diagnostics, distributed-lag specifications, VAR/VECM analysis and related impulse-response / variance-decomposition tools.
- **Decision support:** weighted research pillars, visible component scores and risk-appetite settings.

Model availability depends on data coverage and estimation assumptions. Review diagnostics and sample windows before interpreting or comparing outputs.

## Technology stack

| Layer | Technologies |
|---|---|
| Application host | Streamlit |
| Frontend | React, TypeScript, Vite |
| Visualisation | Plotly, Motion |
| Analytics | Python, Pandas, NumPy, SciPy |
| Econometrics | Statsmodels and related time-series tooling |
| Local persistence | SQLite |
| Exports | Excel and PDF |

## Data scope & limitations

Market prices and benchmark series are retrieved through **Yahoo Finance**, where available. Analyses use the returned market-data history, including adjusted-price and OHLCV fields where supplied by the provider.

**Important:** this is currently a market-data analytics platform, not a comprehensive bank financial-statement database. It does not independently ingest audited annual reports, quarterly results, capital adequacy, asset quality, NIM, CASA, provisions or other regulatory/accounting disclosures. Price performance and portfolio statistics should therefore not be treated as a complete assessment of a bank's financial health.

Before interpreting results, check the selected tickers, actual returned date range, price field, frequency, benchmark, missing observations and common sample window. Yahoo Finance is an external provider; first-time downloads and forced refreshes remain subject to network latency, rate limits and provider availability.

## Run locally

### 1. Clone the repository

```bash
git clone https://github.com/mithuuu-zodiac/financial-analytics-assignment.git
cd financial-analytics-assignment
```

### 2. Create and activate a virtual environment

```bash
python -m venv .venv

# Windows
.venv\\Scripts\\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt

# Optional development / test dependencies
pip install -r requirements-dev.txt

# Optional GARCH extension
pip install -r requirements-optional.txt
```

### 4. Launch the application

```bash
streamlit run app.py
```

## Rebuild the frontend

The compiled frontend is committed in `frontend/dist`, which Streamlit serves at runtime.

```bash
cd frontend
npm ci
npm run build
```

When frontend source files change, commit the rebuilt `frontend/dist` bundle as well.

## Tests

Run the automated test suite:

```bash
pytest -q
```

Live Yahoo Finance integration tests are opt-in:

```bash
RUN_LIVE_DATA_TESTS=1 pytest -q
```

Unit tests using synthetic data do not establish current provider availability or validate a live deployment. Use the application's data-quality checks when working with live market data.

## Deployment

The application can be deployed to Streamlit Community Cloud:

1. Push the repository to GitHub.
2. Create a Streamlit Community Cloud app pointing to `app.py`.
3. Confirm `frontend/dist` and the root `requirements.txt` are committed.
4. Add any required secrets through the platform's Secrets interface. Never commit credentials.
5. Test data retrieval, navigation, scrolling, responsive layouts, exports and saved-snapshot behaviour after deployment.

## Persistence

Saved analysis snapshots use SQLite. The default local database is created at `data/analytics_history.db`. A hosted platform's local filesystem may not be durable across restarts or redeployments. For persistent hosted history, configure `BANKSCOPE_DB_PATH` to a durable mounted volume or use a managed database.

## Research disclaimer

CapitalResearch is an educational and analytical research tool, not a source of personalised investment advice. Backtests and model outputs are sensitive to sample selection, parameter choices, data quality, execution assumptions and survivorship/look-ahead risks. Historical performance does not guarantee future results. Always review model assumptions and diagnostics before drawing conclusions.

---

<div align="center">

**CapitalResearch** · Invest thoughtfully. Test systematically. Analyse rigorously.

</div>
