"""Theme-aware Plotly chart builders with zero legend/title/modebar overlaps."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PLOTLY_CONFIG = {
    "displayModeBar": "hover",
    "displaylogo": False,
    "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
}


def render_plotly(fig: go.Figure) -> None:
    """Render Plotly figure cleanly with hover-only modebar and responsive container width."""
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


def _theme_palette(theme_mode: str) -> dict[str, str | list[str]]:
    if theme_mode == "light":
        return {
            "ink": "#292524",
            "muted": "#57534E",
            "grid": "#DDD8CE",
            "paper_bg": "rgba(0,0,0,0)",
            "accent": "#B47118",
            "cool": "#2D6BB3",
            "bench": "#475569",
            "ok": "#2E7D55",
            "bad": "#B93829",
            "series": ["#2D6BB3", "#B47118", "#2E7D55", "#B93829", "#7C3AED", "#0D9488", "#64748B", "#92400E"],
        }
    return {
        "ink": "#EEF2F7",
        "muted": "#94A3B8",
        "grid": "#2B3240",
        "paper_bg": "rgba(0,0,0,0)",
        "accent": "#E6A83A",
        "cool": "#5DA5E8",
        "bench": "#CBD5E1",
        "ok": "#4CC38A",
        "bad": "#E06C65",
        "series": ["#5DA5E8", "#E6A83A", "#4CC38A", "#E06C65", "#A78BFA", "#2DD4BF", "#94A3B8", "#F59E0B"],
    }


def apply_console_layout(
    fig: go.Figure,
    theme_mode: str = "dark",
    title: str = "",
    y_title: str = "",
    x_title: str = "",
    height: int = 390,
    show_legend: bool = True,
) -> go.Figure:
    """Apply Console hairline grid, Host Grotesk + Atkinson Hyperlegible Mono typography, and bottom legend."""
    pal = _theme_palette(theme_mode)
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(family="Host Grotesk, sans-serif", size=14, color=pal["ink"]),
            x=0.0,
            xanchor="left",
            y=0.96,
        ),
        paper_bgcolor=pal["paper_bg"],
        plot_bgcolor=pal["paper_bg"],
        font=dict(family="Host Grotesk, sans-serif", size=12, color=pal["muted"]),
        height=height,
        margin=dict(l=52, r=24, t=48 if title else 24, b=76 if show_legend else 46),
        hovermode="x unified",
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.22,
            xanchor="left",
            x=0.0,
            font=dict(size=11, color=pal["ink"]),
        ),
        xaxis=dict(
            title=dict(text=x_title, standoff=10, font=dict(color=pal["ink"], size=12)),
            gridcolor=pal["grid"],
            gridwidth=1,
            zeroline=False,
            automargin=True,
            tickfont=dict(family="Atkinson Hyperlegible Mono, monospace", size=11, color=pal["muted"]),
        ),
        yaxis=dict(
            title=dict(text=y_title, standoff=8, font=dict(color=pal["ink"], size=12)),
            gridcolor=pal["grid"],
            gridwidth=1,
            zerolinecolor=pal["grid"],
            automargin=True,
            tickfont=dict(family="Atkinson Hyperlegible Mono, monospace", size=11, color=pal["muted"]),
        ),
    )
    return fig


def line_comparison_chart(
    df: pd.DataFrame,
    theme_mode: str = "dark",
    title: str = "",
    y_title: str = "",
    highlight_col: str | None = None,
    height: int = 390,
) -> go.Figure:
    """Multi-series line chart with distinct dashed style for benchmark/highlight column."""
    pal = _theme_palette(theme_mode)
    fig = go.Figure()
    colors = pal["series"]
    color_idx = 0
    for col in df.columns:
        is_hl = col == highlight_col
        if is_hl:
            line_cfg = dict(color=pal["bench"], width=2.2, dash="dash")
        else:
            line_cfg = dict(color=colors[color_idx % len(colors)], width=1.9)
            color_idx += 1
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df[col],
                mode="lines",
                name=str(col),
                line=line_cfg,
            )
        )
    return apply_console_layout(fig, theme_mode=theme_mode, title=title, y_title=y_title, height=height)


def heatmap_chart(
    matrix: pd.DataFrame,
    theme_mode: str = "dark",
    title: str = "",
    zmin: float | None = -1.0,
    zmax: float | None = 1.0,
    fmt: str = ".2f",
    height: int = 360,
) -> go.Figure:
    """Annotated matrix heatmap for correlations, Granger p-values, or Markov transitions."""
    pal = _theme_palette(theme_mode)
    z = matrix.values.astype(float)
    text = [[f"{val:{fmt}}" if np.isfinite(val) else "-" for val in row] for row in z]
    colorscale = "RdBu" if zmin == -1.0 else "Blues"
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=[str(c) for c in matrix.columns],
            y=[str(i) for i in matrix.index],
            text=text,
            texttemplate="%{text}",
            textfont=dict(family="Atkinson Hyperlegible Mono, monospace", size=11),
            colorscale=colorscale,
            zmin=zmin,
            zmax=zmax,
            colorbar=dict(tickfont=dict(family="Atkinson Hyperlegible Mono, monospace", size=10, color=pal["muted"])),
        )
    )
    fig = apply_console_layout(fig, theme_mode=theme_mode, title=title, height=height, show_legend=False)
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(autorange="reversed")
    return fig


def efficient_frontier_chart(
    mc_df: pd.DataFrame,
    ef_df: pd.DataFrame,
    portfolios: list,
    theme_mode: str = "dark",
) -> go.Figure:
    """Plot Monte Carlo cloud, Markowitz Efficient Frontier, and optimal portfolio markers."""
    pal = _theme_palette(theme_mode)
    fig = go.Figure()

    if not mc_df.empty:
        fig.add_trace(
            go.Scatter(
                x=mc_df["Volatility (%)"],
                y=mc_df["Return (%)"],
                mode="markers",
                name="Random Portfolios",
                marker=dict(
                    size=4,
                    color=mc_df["Sharpe"],
                    colorscale="Viridis",
                    opacity=0.42,
                    showscale=True,
                    colorbar=dict(title="Sharpe", thickness=10, tickfont=dict(size=10)),
                ),
                hovertemplate="Vol: %{x:.2f}%<br>Ret: %{y:.2f}%<extra></extra>",
            )
        )

    if not ef_df.empty:
        fig.add_trace(
            go.Scatter(
                x=ef_df["Volatility (%)"],
                y=ef_df["Return (%)"],
                mode="lines",
                name="Efficient Frontier",
                line=dict(color=pal["cool"], width=2.4),
            )
        )

    markers = ["diamond", "star", "square", "circle", "triangle-up", "cross"]
    for i, p in enumerate(portfolios):
        fig.add_trace(
            go.Scatter(
                x=[p.ann_vol * 100.0],
                y=[p.ann_return * 100.0],
                mode="markers+text",
                name=p.name,
                text=[p.name],
                textposition="top center",
                textfont=dict(size=10, color=pal["ink"]),
                marker=dict(
                    size=11,
                    symbol=markers[i % len(markers)],
                    color=pal["series"][i % len(pal["series"])],
                    line=dict(width=1, color=pal["ink"]),
                ),
            )
        )

    fig = apply_console_layout(
        fig,
        theme_mode=theme_mode,
        title="Efficient Frontier & Portfolio Strategies",
        x_title="Annualised Volatility (%)",
        y_title="Annualised Return (%)",
        height=450,
    )
    fig.update_layout(hovermode="closest")
    return fig


def stacked_weights_chart(weights_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Horizontal stacked bar chart comparing asset allocation across portfolios."""
    pal = _theme_palette(theme_mode)
    fig = go.Figure()
    colors = pal["series"]
    for i, asset in enumerate(weights_df.columns):
        fig.add_trace(
            go.Bar(
                y=weights_df.index.astype(str),
                x=weights_df[asset] * 100.0,
                name=str(asset),
                orientation="h",
                marker=dict(color=colors[i % len(colors)]),
                hovertemplate=f"{asset}: %{{x:.1f}}%<extra></extra>",
            )
        )
    fig = apply_console_layout(
        fig,
        theme_mode=theme_mode,
        title="Portfolio Allocation Comparison (%)",
        x_title="Weight (%)",
        height=max(300, 52 * len(weights_df) + 120),
    )
    fig.update_layout(barmode="stack", hovermode="y unified", xaxis=dict(range=[0, 100]))
    return fig
