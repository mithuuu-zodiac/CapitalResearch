# Banking & Investment Analytics

A browser-based quantitative research workspace for exploring listed equities, constructing portfolios, testing trading rules and examining financial time-series relationships. The application is hosted by Streamlit, with a React/TypeScript interface and a Python analytics engine.

The project began with four Indian private-sector banks as its default universe:

- Kotak Mahindra Bank
- Axis Bank
- HDFC Bank
- ICICI Bank

**The universe is configurable.** These four securities are defaults for a reproducible starting point, not a hard-coded limit. Users can select a broader set of supported Yahoo Finance tickers and a benchmark from the application.

## What the application covers

| Workspace | Purpose |
|---|---|
| Overview | Market-universe coverage, indexed performance and data-quality checks |
| Portfolio | Long-only portfolio construction, efficient frontier and risk decomposition |
| Trading | Rule-based strategies, transaction-cost-aware backtests and walk-forward evaluation |
| Econometrics | Time-series diagnostics, distributed-lag models, VAR/VECM and related analysis |
| Decisions | A transparent, configurable multi-pillar research score |
| Reports | Exportable research outputs and locally saved analysis snapshots |

## Data scope and interpretation

Market prices and benchmark series are retrieved through Yahoo Finance where available. The analysis is based on the returned market-data history (including adjusted-price and OHLCV fields where supplied by the provider).

This is **not currently a bank financial-statement database**. It does not independently ingest audited annual reports, quarterly results, capital adequacy, asset quality, NIM, CASA, provisions or other regulatory/accounting disclosures. Therefore, price performance, volatility and portfolio statistics should not be described as a complete assessment of a bank's financial health.

Before interpreting results, inspect the selected tickers, actual returned date range, price field, frequency, benchmark, missing observations and common sample window. Historical returns and model scores are descriptive research outputs, not forecasts or guarantees.

## Analytical methods

Depending on the selected data and installed optional dependencies, the application includes:

- Return, volatility, drawdown, Sharpe, Sortino, VaR/CVaR and benchmark-relative measures.
- Equal-weight, minimum-variance, maximum-Sharpe and volatility-constrained allocations.
- Efficient-frontier and random-portfolio exploration, concentration and risk-contribution analysis.
- Rule-based trading strategies with transaction costs, slippage and walk-forward validation.
- Unit-root and time-series diagnostics, distributed-lag specifications, VAR/VECM analysis and related impulse-response / variance-decomposition tools.
- A weighted decision framework with visible pillar scores and risk-appetite settings.

Model availability depends on sample size, data frequency, stationarity properties and successful estimation. A failed or unavailable model should be treated as unavailable evidence, not as a zero effect. Check diagnostics and sample coverage before comparing results.

## Interface and performance

The interface uses a restrained editorial research-studio visual system: warm paper surfaces, evergreen accents, brass details, compact data typography and reduced decorative chrome. The light theme is the default; a dark theme remains available.

Plotly is loaded on demand when a chart is first mounted rather than being included in the initial JavaScript bundle. Market-data metadata uses local preset labels and deterministic fallbacks instead of making a separate Yahoo `.info` request for every ticker. The Streamlit session also retains the assembled analytics payload across navigation reruns; it is rebuilt when the selected universe, data snapshot, analytical parameters or report/snapshot state changes.

Yahoo Finance remains an external provider, so first-time downloads and forced refreshes are still subject to network latency, rate limits and provider availability. Cached results are reused where possible; a forced refresh intentionally requests new market data.

## Technology

- **Host:** Streamlit
- **Frontend:** React, TypeScript, Vite, Motion and Plotly
- **Analytics:** Python, Pandas, NumPy and SciPy
- **Econometrics:** Statsmodels and related time-series tooling
- **Persistence:** SQLite for local analysis snapshots
- **Exports:** Excel and PDF

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt
pip install -r requirements-dev.txt  # optional: test dependencies
pip install -r requirements-optional.txt  # optional GARCH extension

streamlit run app.py
```

## Rebuild the frontend

The repository includes the compiled frontend in `frontend/dist`; Streamlit serves this directory at runtime.

```bash
cd frontend
npm ci
npm run build
```

Commit the rebuilt `frontend/dist` after changing frontend source files. The deployed app will not pick up edits to `frontend/src` alone.

## Tests

```bash
pytest -q
```

Live Yahoo Finance integration tests are opt-in:

```bash
RUN_LIVE_DATA_TESTS=1 pytest -q
```

Unit tests with synthetic data do not verify current provider availability or the live deployment. Run the live-data checks when network access is available and inspect the data-quality report in the app.

## Deploy to Streamlit Community Cloud

1. Push the repository to GitHub.
2. Create a Streamlit Community Cloud app pointing to `app.py`.
3. Ensure `frontend/dist` is committed and `requirements.txt` is at the repository root.
4. Add required secrets through Streamlit's Secrets interface; never commit credentials.
5. Verify data retrieval, scrolling, responsive layouts, exports and snapshot behaviour after deployment.

## Persistence

Saved snapshots use SQLite. The default database is created at `data/analytics_history.db`, suitable for local use. Streamlit Community Cloud's local filesystem should not be treated as durable across restarts or redeployments. For persistent hosted history, configure `BANKSCOPE_DB_PATH` to a durable mounted volume or replace SQLite with a managed database.

## Research and risk disclaimer

This project is an educational and analytical research tool. It does not provide personalised investment advice. Backtests are sensitive to sample selection, parameter choices, data quality, execution assumptions and survivorship/look-ahead risks. Review assumptions and diagnostics before drawing conclusions.
