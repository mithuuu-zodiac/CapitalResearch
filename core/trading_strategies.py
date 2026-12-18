"""Algorithmic trading strategies, strict no-look-ahead backtesting, and walk-forward validation."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from core.feature_engineering import compute_drawdowns, compute_technical_indicators

TradingMode = Literal["long_only", "long_short"]


@dataclass
class BacktestResult:
    name: str
    mode: str
    cum_return: float
    ann_return: float
    ann_vol: float
    sharpe: float
    sortino: float
    max_drawdown: float
    calmar: float
    trade_win_rate: float
    bar_win_rate: float
    n_trades: int
    cost_drag_pct: float
    time_in_market_pct: float
    series: pd.DataFrame
    signals: pd.DataFrame


def _periodic_rf(rf: float, periods_per_year: int) -> float:
    return (1.0 + rf) ** (1.0 / periods_per_year) - 1.0


def _stateful_signal(
    long_entry: pd.Series,
    long_exit: pd.Series,
    short_entry: pd.Series | None = None,
    short_exit: pd.Series | None = None,
    allow_short: bool = False,
) -> pd.Series:
    """
    Causally propagate discrete entry/exit triggers into target position in {-1, 0, 1}.
    Iterates sequentially over bar `t` using only triggers at bar `t`.
    """
    idx = long_entry.index
    le = long_entry.fillna(False).to_numpy()
    lx = long_exit.fillna(False).to_numpy()
    se = short_entry.fillna(False).to_numpy() if short_entry is not None else np.zeros(len(idx), dtype=bool)
    sx = short_exit.fillna(False).to_numpy() if short_exit is not None else np.zeros(len(idx), dtype=bool)

    out = np.zeros(len(idx), dtype=float)
    state = 0.0
    for i in range(len(idx)):
        if state == 0.0:
            if le[i]:
                state = 1.0
            elif allow_short and se[i]:
                state = -1.0
        elif state == 1.0:
            if allow_short and se[i]:
                state = -1.0
            elif lx[i]:
                state = 0.0
        elif state == -1.0:
            if le[i]:
                state = 1.0
            elif sx[i] or not allow_short:
                state = 0.0
        out[i] = state
    return pd.Series(out, index=idx, dtype=float)


def generate_strategy_positions(
    ind: pd.DataFrame,
    mode: TradingMode = "long_only",
    rsi_low: float = 30.0,
    rsi_high: float = 70.0,
    z_entry: float = 1.5,
) -> dict[str, pd.Series]:
    """
    Generate raw target positions (at close of bar `t`) for all 7 technical strategies.
    Every condition uses only indicators computed from prices <= t.
    """
    allow_short = mode == "long_short"
    short_val = -1.0 if allow_short else 0.0

    # 1. Custom SMA Crossover (Fast / Slow)
    sma_up = (ind["SMA_fast"] > ind["SMA_slow"]) & ind["SMA_slow"].notna()
    sma_dn = (ind["SMA_fast"] < ind["SMA_slow"]) & ind["SMA_slow"].notna()
    pos_sma = pd.Series(np.where(sma_up, 1.0, np.where(sma_dn, short_val, 0.0)), index=ind.index)

    # 2. SMA 12 and 26
    sma12_up = (ind["SMA_12"] > ind["SMA_26"]) & ind["SMA_26"].notna()
    sma12_dn = (ind["SMA_12"] < ind["SMA_26"]) & ind["SMA_26"].notna()
    pos_sma1226 = pd.Series(np.where(sma12_up, 1.0, np.where(sma12_dn, short_val, 0.0)), index=ind.index)

    # 3. RSI (14)
    rsi = ind["RSI"]
    pos_rsi = _stateful_signal(
        long_entry=(rsi < rsi_low),
        long_exit=(rsi > 55.0) if allow_short else (rsi > rsi_high),
        short_entry=(rsi > rsi_high),
        short_exit=(rsi < 45.0),
        allow_short=allow_short,
    )

    # 4. MACD (12, 26, 9)
    macd_up = ind["MACD"] > ind["MACD_signal"]
    macd_dn = ind["MACD"] < ind["MACD_signal"]
    pos_macd = pd.Series(np.where(macd_up, 1.0, np.where(macd_dn, short_val, 0.0)), index=ind.index)

    # 5. Volume-Based Signal (Volume surge + OBV confirmation + SMA_12 trend)
    if ind["Vol_MA20"].notna().any():
        vol_surge = ind["Volume"] > ind["Vol_MA20"]
        obv_bull = ind["OBV"] > ind["OBV_MA20"]
        obv_bear = ind["OBV"] < ind["OBV_MA20"]
        pos_vol = _stateful_signal(
            long_entry=vol_surge & obv_bull & sma12_up,
            long_exit=obv_bear | sma12_dn,
            short_entry=vol_surge & obv_bear & sma12_dn,
            short_exit=obv_bull | sma12_up,
            allow_short=allow_short,
        )
    else:
        pos_vol = pd.Series(0.0, index=ind.index)

    # 6. Mean Reversion (Rolling Z-Score)
    z = ind["Z_Score"]
    pos_mr = _stateful_signal(
        long_entry=(z < -abs(z_entry)),
        long_exit=(z >= 0.0),
        short_entry=(z > abs(z_entry)),
        short_exit=(z <= 0.0),
        allow_short=allow_short,
    )

    # 7. Combined Technical Strategy (Multi-indicator consensus vote)
    vote_sma = np.where(sma12_up, 1.0, np.where(sma12_dn, -1.0, 0.0))
    vote_macd = np.where(macd_up, 1.0, np.where(macd_dn, -1.0, 0.0))
    vote_rsi = np.where(rsi < 45.0, 1.0, np.where(rsi > 65.0, -1.0, 0.0))
    vote_vol = np.where(ind["OBV"] > ind["OBV_MA20"], 1.0, np.where(ind["OBV"] < ind["OBV_MA20"], -1.0, 0.0)) if ind["OBV_MA20"].notna().any() else 0.0
    score = pd.Series(vote_sma + vote_macd + 0.75 * vote_rsi + 0.75 * vote_vol, index=ind.index)
    pos_comb = pd.Series(
        np.where(score >= 1.5, 1.0, np.where(allow_short & (score <= -1.5), -1.0, 0.0)),
        index=ind.index,
    )

    return {
        "SMA Crossover": pos_sma,
        "SMA 12/26": pos_sma1226,
        "RSI (14)": pos_rsi,
        "MACD": pos_macd,
        "Volume Signal": pos_vol,
        "Mean Reversion": pos_mr,
        "Combined Strategy": pos_comb,
    }


def _round_trip_win_rate(strat_ret: pd.Series, exec_pos: pd.Series) -> tuple[float, int]:
    """Return completed-trade win rate and number of trade episodes entered.

    A position flip closes the current episode and opens another. An open final
    episode is counted in trade count but excluded from win-rate calculation.
    """
    if len(exec_pos) == 0:
        return 0.0, 0
    positions = exec_pos.fillna(0.0).astype(float).to_numpy()
    returns = strat_ret.reindex(exec_pos.index).fillna(0.0).astype(float).to_numpy()
    trade_returns: list[float] = []
    trade_count = 0
    current_side = 0.0
    current_growth = 1.0

    for period_return, side in zip(returns, positions):
        side = float(np.sign(side))
        if side != current_side:
            if current_side != 0.0:
                trade_returns.append(current_growth - 1.0)
            if side != 0.0:
                trade_count += 1
                current_growth = 1.0
            current_side = side
        if current_side != 0.0:
            current_growth *= 1.0 + float(period_return)

    # The final open position is an entered trade but not a completed trade.
    wins = sum(1 for trade_return in trade_returns if trade_return > 0.0)
    win_rate = float(wins / len(trade_returns) * 100.0) if trade_returns else 0.0
    return win_rate, trade_count


def run_backtest(
    close: pd.Series,
    raw_position: pd.Series,
    name: str,
    mode: str = "long_only",
    periods_per_year: int = 252,
    rf: float = 0.065,
    cost_bps: float = 10.0,
    slippage_bps: float = 5.0,
) -> BacktestResult:
    """
    Execute causal backtest:
    Signal generated at close of bar `t` enters position for bar `t+1` (`shift(1)`).
    Charges brokerage + slippage on every unit change in executed position.
    """
    close = pd.to_numeric(close, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna().sort_index()
    if len(close) < 2 or (close <= 0).any():
        raise ValueError("Backtesting requires at least two finite, strictly positive closing prices.")
    raw_position = raw_position.reindex(close.index).fillna(0.0).clip(-1.0, 1.0)
    ret = close.pct_change().fillna(0.0)
    exec_pos = raw_position.shift(1).fillna(0.0)
    turnover = exec_pos.diff().abs().fillna(exec_pos.abs())
    cost_rate = (cost_bps + slippage_bps) / 10_000.0
    gross_ret = exec_pos * ret
    cost_series = turnover * cost_rate
    net_ret = gross_ret - cost_series

    # Skip leading bar where return is undefined (index 0)
    if len(net_ret) > 1:
        net_ret_eval = net_ret.iloc[1:]
        gross_eval = gross_ret.iloc[1:]
        pos_eval = exec_pos.iloc[1:]
        bh_eval = ret.iloc[1:]
    else:
        net_ret_eval = net_ret
        gross_eval = gross_ret
        pos_eval = exec_pos
        bh_eval = ret

    n = max(len(net_ret_eval), 1)
    p_rf = _periodic_rf(rf, periods_per_year)
    cum_ret = float((1.0 + net_ret_eval).prod() - 1.0)
    gross_cum = float((1.0 + gross_eval).prod() - 1.0)
    growth = float((1.0 + net_ret_eval).prod())
    ann_return = float(growth ** (periods_per_year / n) - 1.0) if growth > 0 else -1.0
    ann_vol = float(net_ret_eval.std(ddof=1) * np.sqrt(periods_per_year)) if n > 1 else 0.0
    excess = net_ret_eval - p_rf
    downside = np.minimum(0.0, excess)
    down_dev = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(periods_per_year))

    sharpe = float((excess.mean() * periods_per_year) / ann_vol) if ann_vol > 1e-12 else 0.0
    sortino = float((excess.mean() * periods_per_year) / down_dev) if down_dev > 1e-12 else 0.0
    dd_series, mdd = compute_drawdowns(net_ret_eval)
    calmar = float(ann_return / abs(mdd)) if mdd < -1e-12 else np.nan
    trade_wr, n_trades = _round_trip_win_rate(net_ret_eval, pos_eval)
    active_bars = net_ret_eval[pos_eval != 0.0]
    bar_wr = float((active_bars > 0.0).mean() * 100.0) if len(active_bars) > 0 else 0.0
    time_in_mkt = float((pos_eval != 0.0).mean() * 100.0)

    series_df = pd.DataFrame({
        "Close": close.loc[net_ret_eval.index],
        "AssetReturn": bh_eval,
        "ExecPosition": pos_eval,
        "StrategyReturn": net_ret_eval,
        "Equity": (1.0 + net_ret_eval).cumprod(),
        "BuyHoldEquity": (1.0 + bh_eval).cumprod(),
        "Drawdown": dd_series,
    })

    pos_diff = pos_eval.diff().fillna(pos_eval)
    signals_df = pd.DataFrame({
        "BuySignal": pos_diff > 0,
        "SellSignal": pos_diff < 0,
        "Close": close.loc[net_ret_eval.index],
        "ExecPosition": pos_eval,
    })

    return BacktestResult(
        name=name,
        mode=mode,
        cum_return=cum_ret * 100.0,
        ann_return=ann_return * 100.0,
        ann_vol=ann_vol * 100.0,
        sharpe=sharpe,
        sortino=sortino,
        max_drawdown=float(mdd) * 100.0,
        calmar=calmar,
        trade_win_rate=trade_wr,
        bar_win_rate=bar_wr,
        n_trades=n_trades,
        cost_drag_pct=(gross_cum - cum_ret) * 100.0,
        time_in_market_pct=time_in_mkt,
        series=series_df,
        signals=signals_df,
    )


def run_all_strategies(
    close: pd.Series,
    volume: pd.Series | None = None,
    mode: TradingMode = "long_only",
    periods_per_year: int = 252,
    rf: float = 0.065,
    cost_bps: float = 10.0,
    slippage_bps: float = 5.0,
    sma_fast: int = 20,
    sma_slow: int = 50,
    rsi_low: float = 30.0,
    rsi_high: float = 70.0,
    z_entry: float = 1.5,
) -> dict[str, Any]:
    """Run all 7 strategies plus Buy & Hold benchmark and return comparison table + results."""
    ind = compute_technical_indicators(
        close=close,
        volume=volume,
        sma_fast=sma_fast,
        sma_slow=sma_slow,
    )
    positions = generate_strategy_positions(ind, mode=mode, rsi_low=rsi_low, rsi_high=rsi_high, z_entry=z_entry)

    results: dict[str, BacktestResult] = {}
    for name, pos in positions.items():
        results[name] = run_backtest(
            close=close,
            raw_position=pos,
            name=name,
            mode=mode,
            periods_per_year=periods_per_year,
            rf=rf,
            cost_bps=cost_bps,
            slippage_bps=slippage_bps,
        )

    bh_pos = pd.Series(1.0, index=close.index)
    bh_res = run_backtest(
        close=close,
        raw_position=bh_pos,
        name="Buy & Hold (Benchmark)",
        mode="long_only",
        periods_per_year=periods_per_year,
        rf=rf,
        cost_bps=0.0,
        slippage_bps=0.0,
    )
    results["Buy & Hold (Benchmark)"] = bh_res

    rows = []
    for res in results.values():
        rows.append({
            "Strategy": res.name,
            "Mode": res.mode,
            "Cumulative Return (%)": round(res.cum_return, 2),
            "Annualised Return (%)": round(res.ann_return, 2),
            "Annualised Vol (%)": round(res.ann_vol, 2),
            "Sharpe Ratio": round(res.sharpe, 3),
            "Sortino Ratio": round(res.sortino, 3),
            "Max Drawdown (%)": round(res.max_drawdown, 2),
            "Trade Win Rate (%)": round(res.trade_win_rate, 1),
            "Trades": res.n_trades,
            "Cost Drag (%)": round(res.cost_drag_pct, 2),
            "Time in Market (%)": round(res.time_in_market_pct, 1),
        })
    summary_df = pd.DataFrame(rows)

    algo_only = summary_df[summary_df["Strategy"] != "Buy & Hold (Benchmark)"]
    best_strategy = str(algo_only.loc[algo_only["Sharpe Ratio"].idxmax(), "Strategy"])

    return {
        "indicators": ind,
        "positions": positions,
        "results": results,
        "summary": summary_df,
        "best_strategy": best_strategy,
    }


def walk_forward_validation(
    close: pd.Series,
    volume: pd.Series | None = None,
    mode: TradingMode = "long_only",
    periods_per_year: int = 252,
    rf: float = 0.065,
    cost_bps: float = 10.0,
    slippage_bps: float = 5.0,
    n_splits: int = 4,
    initial_train_frac: float = 0.50,
    sma_fast: int = 20,
    sma_slow: int = 50,
) -> dict[str, Any]:
    """
    Expanding-window Walk-Forward Validation:
    - Computes causal indicators once (each point t only depends on <= t)
    - Splits into `n_splits` consecutive OOS folds after `initial_train_frac`
    - On each fold, selects the best Sharpe strategy strictly on the training window
      and evaluates that frozen strategy on the unseen test window.
    """
    close = pd.to_numeric(close, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna().sort_index()
    if not 2 <= n_splits <= 10:
        return {"status": "invalid_parameters", "reason": "n_splits must be between 2 and 10."}
    if not 0.30 <= initial_train_frac <= 0.80:
        return {"status": "invalid_parameters", "reason": "initial_train_frac must be between 0.30 and 0.80."}
    n = len(close)
    if n < 80:
        return {
            "status": "insufficient_data",
            "reason": f"Walk-forward validation requires at least 80 bars (got {n}).",
        }

    ind = compute_technical_indicators(close=close, volume=volume, sma_fast=sma_fast, sma_slow=sma_slow)
    positions = generate_strategy_positions(ind, mode=mode)

    train_end_0 = max(int(n * initial_train_frac), 40)
    oos_total = n - train_end_0
    fold_len = oos_total // n_splits
    if fold_len < 10:
        n_splits = max(2, oos_total // 10)
        fold_len = oos_total // n_splits

    if fold_len < 8:
        return {"status": "insufficient_data", "reason": "Insufficient out-of-sample bars for walk-forward folds."}

    folds_meta: list[dict[str, Any]] = []
    oos_strat_rets: list[pd.Series] = []
    oos_bh_rets: list[pd.Series] = []

    for f_idx in range(n_splits):
        split_idx = train_end_0 + f_idx * fold_len
        end_idx = (split_idx + fold_len) if f_idx < n_splits - 1 else n

        train_close = close.iloc[:split_idx]
        test_close = close.iloc[split_idx:end_idx]

        # Rank all 7 strategies strictly on training segment
        best_name = ""
        best_tr_sharpe = -np.inf
        for name, pos in positions.items():
            bt_tr = run_backtest(
                train_close, pos.loc[train_close.index], name, mode, periods_per_year, rf, cost_bps, slippage_bps
            )
            if np.isfinite(bt_tr.sharpe) and bt_tr.sharpe > best_tr_sharpe:
                best_tr_sharpe = bt_tr.sharpe
                best_name = name
        if not best_name:
            return {"status": "failed", "reason": f"No valid training strategy selected for fold {f_idx + 1}."}

        # Evaluate frozen winner on unseen OOS fold (keep 1 overlap bar so shift(1) reflects boundary)
        eval_slice = close.iloc[max(split_idx - 1, 0):end_idx]
        eval_pos = positions[best_name].loc[eval_slice.index]
        bt_te = run_backtest(eval_slice, eval_pos, best_name, mode, periods_per_year, rf, cost_bps, slippage_bps)

        bh_te = run_backtest(
            eval_slice, pd.Series(1.0, index=eval_slice.index), "Buy & Hold", "long_only", periods_per_year, rf, 0.0, 0.0
        )

        te_series = bt_te.series.loc[test_close.index.intersection(bt_te.series.index)]
        bh_series = bh_te.series.loc[test_close.index.intersection(bh_te.series.index)]

        oos_strat_rets.append(te_series["StrategyReturn"])
        oos_bh_rets.append(bh_series["AssetReturn"])

        folds_meta.append({
            "Fold": f_idx + 1,
            "Train End": train_close.index[-1].strftime("%Y-%m-%d"),
            "Test Period": f"{test_close.index[0].strftime('%Y-%m-%d')} → {test_close.index[-1].strftime('%Y-%m-%d')}",
            "OOS Bars": len(te_series),
            "Selected Strategy": best_name,
            "Train Sharpe": round(best_tr_sharpe, 3),
            "OOS Sharpe": round(bt_te.sharpe, 3),
            "OOS Return (%)": round(bt_te.cum_return, 2),
            "Buy & Hold OOS (%)": round(bh_te.cum_return, 2),
        })

    stitched_strat = pd.concat(oos_strat_rets)
    stitched_bh = pd.concat(oos_bh_rets)
    p_rf = _periodic_rf(rf, periods_per_year)

    n_oos = max(len(stitched_strat), 1)
    oos_cum = float((1.0 + stitched_strat).prod() - 1.0) * 100.0
    bh_cum = float((1.0 + stitched_bh).prod() - 1.0) * 100.0
    oos_ann = float((1.0 + stitched_strat).prod() ** (periods_per_year / n_oos) - 1.0) * 100.0
    oos_vol = float(stitched_strat.std(ddof=1) * np.sqrt(periods_per_year) * 100.0) if n_oos > 1 else 0.0
    oos_sharpe = float(((stitched_strat - p_rf).mean() * periods_per_year) / (oos_vol / 100.0)) if oos_vol > 1e-9 else 0.0
    bh_vol = float(stitched_bh.std(ddof=1) * np.sqrt(periods_per_year) * 100.0) if n_oos > 1 else 0.0
    bh_sharpe = float(((stitched_bh - p_rf).mean() * periods_per_year) / (bh_vol / 100.0)) if bh_vol > 1e-9 else 0.0

    folds_df = pd.DataFrame(folds_meta)
    avg_train_sharpe = float(folds_df["Train Sharpe"].mean())
    sharpe_decay = avg_train_sharpe - oos_sharpe

    equity_df = pd.DataFrame({
        "Walk-Forward OOS": (1.0 + stitched_strat).cumprod(),
        "Buy & Hold OOS": (1.0 + stitched_bh).cumprod(),
    })

    return {
        "status": "ok",
        "folds": folds_df,
        "equity_curve": equity_df,
        "oos_cum_return": oos_cum,
        "bh_cum_return": bh_cum,
        "oos_ann_return": oos_ann,
        "oos_ann_vol": oos_vol,
        "oos_sharpe": oos_sharpe,
        "bh_sharpe": bh_sharpe,
        "avg_train_sharpe": avg_train_sharpe,
        "sharpe_decay": sharpe_decay,
    }
