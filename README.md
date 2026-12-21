<div align="center">

<img src="assets/nmims-bengaluru-logo.svg.png" alt="NMIMS Bengaluru" width="470" />

<br/>

<img src="assets/capitalresearch-logo.svg" alt="CapitalResearch — Financial Intelligence & Analytics" width="820" />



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
| **Overview** | Market coverage, indexed performance, return profile and downside-risk metrics |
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


## Research disclaimer

CapitalResearch is an educational and analytical research tool, not a source of personalised investment advice. Backtests and model outputs depend on sample selection, parameter choices, data quality and execution assumptions. Historical performance does not guarantee future results. Review model assumptions and diagnostics before drawing conclusions.

---

<div align="center">

**CapitalResearch** · Invest thoughtfully. Test systematically. Analyse rigorously.

</div>


## Institution logos (Logo.dev)

The dashboard uses [Logo.dev](https://www.logo.dev/) for institution logos. Add your **publishable key** to Streamlit Cloud under **App settings → Secrets**:

```toml
LOGO_DEV_PUBLISHABLE_KEY = "pk_your_publishable_key"
```

Use the `pk_` publishable key from the Logo.dev dashboard. Do **not** put the `sk_` secret key in this setting: Logo.dev's image CDN is designed for publishable keys, which are safe to use in browser image URLs. If the key is not configured or a logo is unavailable, the dashboard displays a bank monogram instead.
