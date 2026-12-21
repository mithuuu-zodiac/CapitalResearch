export type PageName =
  | "Home"
  | "Portfolio Analytics"
  | "Algorithmic Trading"
  | "Econometrics"
  | "Investment Insights"
  | "Reports";

export type ThemeMode = "dark" | "light";
export type RiskAppetite = "Conservative" | "Moderate" | "Aggressive";
export type FrequencyType = "Daily" | "Weekly" | "Monthly";

export interface SeriesPanel {
  dates: string[];
  series: Record<string, Array<number | null>>;
}

export interface QualityRow {
  Ticker: string;
  Company: string;
  Currency: string;
  "Latest Price": number | null;
  "Total Return (%)": number | null;
  "Ann. Return (%)": number | null;
  "Ann. Volatility (%)": number | null;
  "Max Drawdown (%)": number | null;
  "Latest Volume": number;
  "Avg Volume": number;
  Observations: number;
  "Missing Bars": number;
  "Missing (%)": number;
  "5-Sigma Jumps": number;
  "Invalid Prices": number;
  "Start Date": string;
  "Last Updated": string;
  Status: string;
  sparkline: number[];
}

export interface ConfigPayload {
  tickers: string[];
  start_date: string;
  end_date: string;
  frequency: FrequencyType;
  benchmark_ticker: string;
  horizon_years: 1 | 5;
  risk_appetite: RiskAppetite;
  investment_amount: number;
  risk_free_rate: number;
  periods_per_year: number;
  preset_banks: Record<string, string>;
  benchmark_presets: Record<string, string>;
  appetite_profiles: Record<
    RiskAppetite,
    {
      max_single_weight: number;
      target_vol_cap: number;
      preferred_portfolio: string;
      risk_score_cap: number;
      description: string;
    }
  >;
}

export interface HomePayload {
  valid_tickers: string[];
  failed_tickers: Record<string, string>;
  warnings: string[];
  fetched_at: string;
  from_cache: boolean;
  common_start: string | null;
  common_end: string | null;
  common_obs: number;
  sufficient_portfolio: boolean;
  benchmark_ticker: string;
  benchmark_name: string;
  benchmark_return_pct: number | null;
  quality_rows: QualityRow[];
  normalized_series: SeriesPanel;
}

export interface PortfolioPayload {
  status: string;
  reason?: string;
  params: {
    max_weight_pct: number;
    target_vol_pct: number;
    gp_target_ret_pct: number;
    gp_max_vol_pct: number;
    gp_max_weight_pct: number;
    gp_max_cvar_pct: number;
    regime_target: string;
  };
  exploratory: Array<Record<string, unknown>>;
  correlation: { labels: string[]; matrix: number[][] };
  covariance: Array<Record<string, unknown>>;
  drawdowns: SeriesPanel;
  rolling_window: number;
  rolling_vol: SeriesPanel;
  rolling_ret: SeriesPanel;
  comparison: Array<Record<string, unknown>>;
  preferred_name: string;
  rationale: string;
  weights_by_port: Record<string, Record<string, number>>;
  port_markers: Array<{ name: string; vol: number; ret: number; sharpe: number }>;
  efficient_frontier: Array<{ "Volatility (%)": number; "Return (%)": number; Sharpe: number }>;
  monte_carlo: { vol: number[]; ret: number[]; sharpe: number[] };
  risk_reports: Record<
    string,
    {
      summary: Record<string, number>;
      contributions: Array<Record<string, unknown>>;
    }
  >;
  goal_programming: {
    sharpe: number;
    ann_return_pct: number;
    ann_vol_pct: number;
    audit: Array<Record<string, unknown>>;
    weights: Array<Record<string, unknown>>;
  };
  markov: {
    status: string;
    reason?: string;
    current_regime?: string;
    next_step_probs: Record<string, number>;
    transition_matrix: { labels: string[]; matrix: number[][] } | null;
    regime_stats: Array<Record<string, unknown>>;
  };
}

export interface TradingPayload {
  status: string;
  params: {
    ticker: string;
    mode: "long_only" | "long_short";
    cost_bps: number;
    slippage_bps: number;
    sma_fast: number;
    sma_slow: number;
    rsi_low: number;
    rsi_high: number;
    z_entry: number;
    wf_splits: number;
    garch_dist: string;
    garch_horizon: number;
  };
  best_strategy: string;
  best_stats: {
    ann_return: number;
    cum_return: number;
    sharpe: number;
    max_drawdown: number;
    win_rate: number;
    n_trades: number;
    bh_sharpe: number;
    bh_max_dd: number;
  };
  summary: Array<Record<string, unknown>>;
  equity_curves: SeriesPanel;
  price_dates: string[];
  close: number[];
  sma_fast_line: Array<number | null>;
  sma_slow_line: Array<number | null>;
  sma_12_line: Array<number | null>;
  sma_26_line: Array<number | null>;
  bh_drawdown: number[];
  signals_by_strat: Record<
    string,
    {
      buy_dates: string[];
      buy_prices: number[];
      sell_dates: string[];
      sell_prices: number[];
      drawdown: number[];
    }
  >;
  walk_forward: {
    status: string;
    reason?: string;
    oos_cum_return: number | null;
    bh_cum_return: number | null;
    oos_sharpe: number | null;
    bh_sharpe: number | null;
    avg_train_sharpe: number | null;
    sharpe_decay: number | null;
    folds: Array<Record<string, unknown>>;
    equity_curve: SeriesPanel;
  };
  garch: {
    status: string;
    reason?: string;
    latest_cond_vol_ann: number | null;
    unconditional_vol_ann: number | null;
    persistence: number | null;
    alpha1: number | null;
    beta1: number | null;
    vol_percentile: number | null;
    regime: string | null;
    aic: number | null;
    bic: number | null;
    lb_sq_pvalue: number | null;
    cond_vol_panel: SeriesPanel;
    params_table: Array<Record<string, unknown>>;
    forecast: Array<Record<string, unknown>>;
  };
}

export interface EconometricsPayload {
  status: string;
  params: {
    dep_var: string;
    indep_var: string;
    max_lags: number;
    ic: string;
    irf_horizon: number;
    asset_options: string[];
    exog_options: string[];
  };
  adf: Array<Record<string, unknown>>;
  almon: {
    status: string;
    coef_table: Array<Record<string, unknown>>;
    f_stat: number | null;
    f_pvalue: number | null;
    restriction_valid: boolean | null;
  };
  koyck: {
    status: string;
    lambda: number | null;
    valid_decay: boolean | null;
    mean_lag: number | null;
    median_lag: number | null;
    short_run: number | null;
    b0_pvalue: number | null;
    long_run: number | null;
    dw: number | null;
    weights: Array<{ Lag: string; Weight: number }>;
  };
  lag_comparison: Array<Record<string, unknown>>;
  ardl: {
    status: string;
    reason?: string;
    exog_cols: string[];
    order: string | null;
    n_obs: number | null;
    i2_warning: string[];
    ect: number | null;
    ect_pvalue: number | null;
    half_life_bars: number | null;
    bounds_F: number | null;
    bounds_I0_95: number | null;
    bounds_I1_95: number | null;
    bounds_verdict: string | null;
    long_run: Array<Record<string, unknown>>;
    short_run: Array<Record<string, unknown>>;
  };
  var: {
    status: string;
    reason?: string;
    k_ar: number | null;
    is_stable: boolean | null;
    max_modulus: number | null;
    aic: number | null;
    bic: number | null;
    whiteness_p: number | null;
    variables: string[];
    lag_selection: Array<Record<string, unknown>>;
    granger_matrix: Array<Array<number | null>> | null;
    orth_irfs: number[][][] | null;
    fevd_decomp: number[][][] | null;
  };
  vecm: {
    status: string;
    reason?: string;
    coint_rank: number | null;
    johansen_table: Array<Record<string, unknown>>;
    beta: Array<Record<string, unknown>>;
    alpha: Array<Record<string, unknown>>;
  };
  garch_table: Array<Record<string, unknown>>;
  garch_panel: SeriesPanel;
  diagnostics_table: Array<Record<string, unknown>>;
}

export interface DecisionStock {
  ticker: string;
  company_name: string;
  overall_score: number | null;
  risk_score: number | null;
  return_potential: string;
  portfolio_suitability: string;
  suggested_weight_pct: number;
  suggested_amount: number;
  horizon_suitability: string;
  classification: string;
  disagreement_flag: boolean;
  disagreement_summary: string;
  pillar_scores: Record<string, number>;
  pillar_contributions: Record<string, number>;
  key_metrics: Record<string, unknown>;
  what_models_found: string[];
  influencing_metrics: string[];
  score_explanation: string;
  invalidation_risks: string[];
  appetite_sensitivity: Array<Record<string, unknown>>;
}

export interface DecisionPayload {
  status: string;
  pillar_labels: Record<string, string>;
  default_weights: Record<RiskAppetite, Record<string, number>>;
  risk_score_caps: Record<RiskAppetite, number>;
  decisions: DecisionStock[];
}

export interface ReportsPayload {
  saved_snapshots: Array<Record<string, unknown>>;
  loaded_snapshot: {
    id: number;
    label: string;
    created_at: string;
    summary: Array<Record<string, unknown>>;
  } | null;
  files_ready: boolean;
  filename_ts: string | null;
  xlsx_b64: string | null;
  pdf_b64: string | null;
}

export interface AppPayload {
  logo_dev_publishable_key?: string;
  active_page: PageName;
  config: ConfigPayload;
  home: HomePayload;
  portfolio: PortfolioPayload;
  trading: TradingPayload;
  econometrics: EconometricsPayload;
  decision: DecisionPayload;
  reports: ReportsPayload;
}
