"""Reusable Console UI components rendered cleanly via st.html() (zero CommonMark mangling)."""
from __future__ import annotations

import html
from pathlib import Path
from typing import Iterable

import streamlit as st

STYLES_DIR = Path(__file__).resolve().parent.parent / "styles"

TERMINAL_EMBLEM_HTML = (
    '<span class="terminal-emblem" aria-hidden="true">'
    '<span class="emblem-bar emblem-bar--1"></span>'
    '<span class="emblem-bar emblem-bar--2"></span>'
    '<span class="emblem-bar emblem-bar--3"></span>'
    '</span>'
)


def inject_console_theme(theme_mode: str = "dark") -> None:
    """Inject Google Fonts and Console tokens + stylesheet via st.html()."""
    tokens_css = (STYLES_DIR / "tokens.css").read_text(encoding="utf-8")
    terminal_css = (STYLES_DIR / "terminal.css").read_text(encoding="utf-8")

    theme_override = ""
    if theme_mode == "light":
        theme_override = """
        :root, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
          color-scheme: light;
          --background-color: oklch(97.5% 0.006 85);
          --secondary-background-color: oklch(94% 0.007 85);
          --text-color: oklch(18% 0.010 60);
          --color-paper: oklch(97.5% 0.006 85);
          --color-paper-2: oklch(94% 0.007 85);
          --color-paper-3: oklch(90.5% 0.008 85);
          --color-ink: oklch(18% 0.010 60);
          --color-ink-2: oklch(28% 0.010 60);
          --color-muted: oklch(44% 0.010 60);
          --color-rule: oklch(81% 0.010 75);
          --color-rule-2: oklch(66% 0.012 75);
          --color-accent: oklch(48% 0.14 70);
          --color-accent-ink: oklch(98% 0.006 85);
          --color-accent-soft: oklch(91% 0.04 75);
          --color-focus: oklch(48% 0.14 70);
          --color-cool: oklch(46% 0.14 250);
          --color-cool-soft: oklch(90% 0.04 250);
          --color-ok: oklch(44% 0.14 150);
          --color-ok-soft: oklch(91% 0.04 150);
          --color-bad: oklch(47% 0.17 25);
          --color-bad-soft: oklch(92% 0.04 25);
        }
        [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
        [data-testid="stSelectbox"] [data-baseweb="select"] > div,
        [data-testid="stTextInput"] [data-baseweb="base-input"],
        [data-testid="stDateInput"] [data-baseweb="base-input"],
        [data-testid="stNumberInput"] [data-baseweb="base-input"],
        [data-baseweb="base-input"],
        [data-baseweb="input"] > div,
        [data-baseweb="select"] > div {
          background-color: var(--color-paper-3) !important;
          color: var(--color-ink) !important;
          border-color: var(--color-rule-2) !important;
        }
        [data-testid="stMultiSelect"] input,
        [data-testid="stSelectbox"] [data-baseweb="select"] *,
        [data-testid="stTextInput"] input,
        [data-testid="stDateInput"] input,
        [data-testid="stNumberInput"] input,
        [data-baseweb="base-input"] input,
        [data-baseweb="input"] input,
        [data-baseweb="select"] input,
        [data-baseweb="select"] span,
        [data-testid="stWidgetLabel"] p {
          color: var(--color-ink) !important;
          -webkit-text-fill-color: var(--color-ink) !important;
        }
        [data-testid="stDataFrame"] {
          filter: invert(0.92) hue-rotate(180deg);
        }
        """

    fonts_link = (
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link href="https://fonts.googleapis.com/css2?family=Host+Grotesk:wght@400;500;600'
        '&family=Atkinson+Hyperlegible+Mono:wght@400;500&display=swap" rel="stylesheet">'
    )
    st.html(f"{fonts_link}<style>{tokens_css}\n{theme_override}\n{terminal_css}</style>")


def render_topbar(
    title: str,
    subtitle: str,
    chips: list[tuple[str, str]],
) -> None:
    """Render institutional masthead with Console emblem and hairline status chips."""
    chip_html = []
    for text, kind in chips:
        cls = f"console-chip console-chip--{kind}" if kind in ("instrument", "person", "ok", "bad") else "console-chip"
        chip_html.append(f'<span class="{cls}">{html.escape(text)}</span>')

    st.html(
        f'<div class="terminal-masthead">'
        f'<div class="terminal-brand">'
        f'{TERMINAL_EMBLEM_HTML}'
        f'<div>'
        f'<div class="terminal-brand-title">{html.escape(title)}</div>'
        f'<div class="terminal-brand-sub">{html.escape(subtitle)}</div>'
        f'</div>'
        f'</div>'
        f'<div class="terminal-meta-strip">{"".join(chip_html)}</div>'
        f'</div>'
    )


def render_section_header(title: str, caption: str = "", icon_key: str = "terminal") -> None:
    """Render a clean 1px-ruled section header with sentence-case title and optional caption."""
    cap_html = f'<span class="section-caption">{html.escape(caption)}</span>' if caption else ""
    st.html(
        f'<div class="section-header">'
        f'<h2 class="section-title">{html.escape(title)}</h2>'
        f'{cap_html}'
        f'</div>'
    )


def render_stat_strip(items: Iterable[dict[str, str]]) -> None:
    """Render a 1px hairline-divided grid of tabular-numeral figures."""
    cells = []
    for it in items:
        tone = it.get("tone", "")
        tone_cls = f"stat-note--{tone}" if tone in ("ok", "bad", "cool", "accent") else ""
        note_html = f'<div class="stat-note {tone_cls}">{html.escape(it["note"])}</div>' if it.get("note") else ""
        cells.append(
            f'<div class="stat-cell">'
            f'<div class="stat-label">{html.escape(it["label"])}</div>'
            f'<div class="stat-value">{html.escape(it["value"])}</div>'
            f'{note_html}'
            f'</div>'
        )
    st.html(f'<div class="stat-grid">{"".join(cells)}</div>')


def render_verdict_chip(status: str) -> str:
    """Return HTML chip matching Console semantics (ok=Aligned, person=Disagree/Cap Exceeded)."""
    v = str(status)
    if v == "Aligned":
        cls = "console-chip--ok"
    elif "INSUFFICIENT" in v:
        cls = ""
    else:
        cls = "console-chip--person"
    return f'<span class="console-chip {cls}">{html.escape(v)}</span>'


def render_badge_row(badges_html: list[str]) -> None:
    """Render a properly spaced horizontal strip of status chips inside dossiers."""
    st.html(f'<div class="badge-row">{"".join(badges_html)}</div>')


def render_disclosure(text: str) -> None:
    st.html(f'<div class="disclosure-box">{html.escape(text)}</div>')


def render_disagreement_banner(text: str) -> None:
    st.html(f'<div class="disagreement-box"><strong>Model Disagreement:</strong> {html.escape(text)}</div>')


def render_empty_state(title: str, action_hint: str) -> None:
    st.html(
        f'<div class="hairline-panel">'
        f'<div style="font-weight:500; margin-bottom:0.25rem;">{html.escape(title)}</div>'
        f'<div style="font-size:var(--text-sm); color:var(--color-muted);">{html.escape(action_hint)}</div>'
        f'</div>'
    )
