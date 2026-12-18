# Banking & Investment Analytics

A Streamlit-hosted financial research terminal with a custom React/TypeScript frontend and Python analytics backend.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt  # optional, for tests
# Optional GARCH volatility extension only:
pip install -r requirements-optional.txt
streamlit run app.py
```

## Frontend build

The repository includes a prebuilt `frontend/dist` used by Streamlit's custom component. To rebuild it:

```bash
cd frontend
npm ci
npm run build
```

Commit the rebuilt `frontend/dist` when deploying, because Streamlit serves that directory at runtime.

## Tests

```bash
pytest -q
```

## Deploy to Streamlit Community Cloud

1. Push the repository to GitHub.
2. Create a Streamlit Community Cloud app pointing to `app.py`.
3. Ensure `frontend/dist` is committed and `requirements.txt` is at the repository root.
4. Configure required secrets in Streamlit's Secrets interface; never commit secrets.
5. Deploy and test data retrieval, exports and snapshot persistence.

## Persistence note

Saved analysis snapshots use SQLite. The default database is created under `data/analytics_history.db`, which is suitable for local use. Streamlit Community Cloud's local filesystem is not a durable database. For persistence across app restarts/redeployments, set `BANKSCOPE_DB_PATH` to a writable persistent mounted volume or replace SQLite with a managed database.

## Data and interpretation

Market data is retrieved through Yahoo Finance where available. Confirm the actual returned date range, adjusted-price field, trading calendar and missing observations before interpreting results. Historical backtests and model scores are not forecasts or guarantees.

## Project scope

Core quantitative modules include portfolio optimisation, econometric analysis, algorithmic trading and an evidence-weighted decision engine. GARCH is an optional extension and is not required for the base recommendation score. Install `requirements-optional.txt` only if you want the GARCH pages/exports enabled.
