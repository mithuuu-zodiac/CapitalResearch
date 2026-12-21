<div align="center">

<img src="assets/capitalresearch-logo.svg" alt="CapitalResearch — Financial Intelligence & Analytics" width="820" />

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

The default research universe includes four Indian private-sector banks:

- Kotak Mahindra Bank
- Axis Bank
- HDFC Bank
- ICICI Bank

The universe is configurable and is not limited to these four securities.

## Analytical workspaces

| Workspace | What it does |
|---|---|
| **Overview** | Market coverage, indexed performance, key metrics and data-quality checks |
| **Portfolio** | Portfolio construction, efficient frontier, allocation and risk analysis |
| **Trading** | Rule-based strategy testing, backtesting and performance evaluation |
| **Econometrics** | Time-series diagnostics, distributed-lag models, VAR/VECM and related analysis |
| **Decisions** | Multi-pillar research scoring and configurable risk-appetite settings |
| **Reports** | Exportable research outputs and analysis snapshots |

## Models & analytical methods

- **Performance & risk:** returns, realised volatility, drawdowns, Sharpe and Sortino ratios, VaR/CVaR and benchmark-relative measures.
- **Portfolio construction:** equal-weight, minimum-variance, maximum-Sharpe and volatility-constrained allocations.
- **Portfolio diagnostics:** efficient-frontier exploration, random portfolios, concentration and risk contribution.
- **Systematic trading:** rule-based strategies, transaction costs, slippage and walk-forward validation.
- **Econometrics:** time-series diagnostics, distributed-lag specifications, VAR/VECM and related impulse-response / variance-decomposition analysis.
- **Decision support:** weighted research pillars, component scores and risk-appetite settings.

Model availability depends on data coverage, sample size and estimation assumptions. Review diagnostics and sample windows before interpreting results.

## Technology stack

| Layer | Technologies |
|---|---|
| Application | Streamlit |
| Frontend | React, TypeScript, Vite |
| Visualisation | Plotly, Motion |
| Analytics | Python, Pandas, NumPy, SciPy |
| Econometrics | Statsmodels |
| Persistence | SQLite |
| Exports | Excel and PDF |

## Data scope & limitations

Market prices and benchmark series are retrieved through **Yahoo Finance**, where available. Analyses use the market history and adjusted-price / OHLCV fields supplied by the provider.

**This is a market-data analytics platform, not a comprehensive bank financial-statement database.** It does not independently ingest audited annual reports, quarterly results, capital adequacy, asset quality, NIM, CASA, provisions or other regulatory/accounting disclosures. Price performance and portfolio statistics should not be treated as a complete assessment of a bank's financial health.

Check the selected tickers, returned date range, price field, frequency, benchmark, missing observations and common sample window before interpreting results. Data retrieval is subject to external provider availability, network latency and rate limits.

## Run locally

```bash
git clone https://github.com/mithuuu-zodiac/financial-analytics-assignment.git
cd financial-analytics-assignment

python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

## Research disclaimer

CapitalResearch is an educational and analytical research tool, not a source of personalised investment advice. Backtests and model outputs depend on sample selection, parameter choices, data quality and execution assumptions. Historical performance does not guarantee future results. Review model assumptions and diagnostics before drawing conclusions.

---

<div align="center">

**CapitalResearch** · Invest thoughtfully. Test systematically. Analyse rigorously.

</div>
