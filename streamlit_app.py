#!/usr/bin/env python3
"""3D Streamlit dashboard for the Log File Analyzer.

Run with:
    streamlit run streamlit_app.py

It loads an existing ``reports/summary.json`` by default, or can re-run the
analyzer live against a chosen log directory from the sidebar.
"""

from __future__ import annotations

import json
import logging
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from log_analyzer import LogAnalyzer
from log_analyzer.exceptions import LogAnalyzerError

ROOT = Path(__file__).resolve().parent
DEFAULT_SUMMARY = ROOT / "reports" / "summary.json"

# Severity -> colour. A cohesive, deeper palette that stays vivid but reads
# with strong contrast on BOTH the dark and white themes (the old neon iOS
# tones looked washed-out and undefined against a white background).
LEVEL_COLORS = {
    "CRITICAL": "#9d0208",  # deep crimson
    "ERROR": "#e5383b",     # clear red
    "WARNING": "#f48c06",   # amber
    "INFO": "#3a86ff",      # blue
    "DEBUG": "#2dc653",     # green
    "UNKNOWN": "#8d99ae",   # slate grey
}

# Log file extensions recognised by the file/folder browser
LOG_EXTS = (".log", ".txt", ".json", ".jsonl")

# Two 3D themes: "Dark" and "White". Each drives the page CSS, the Plotly
# template/scene colours, and the Mesh3d / Surface lighting.
THEMES = {
    "Dark": {
        "template": "plotly_dark",
        "grid": "rgba(255,255,255,0.12)",
        "zero": "rgba(255,255,255,0.20)",
        "font": "#dfe6f7",
        "contour": "rgba(255,255,255,0.25)",
        "lighting": dict(ambient=0.45, diffuse=0.90, specular=0.60, roughness=0.25, fresnel=0.4),
        "lightpos": dict(x=100, y=200, z=120),
    },
    "White": {
        "template": "plotly_white",
        "grid": "rgba(20,35,80,0.12)",
        "zero": "rgba(20,35,80,0.26)",
        "font": "#000000",
        "contour": "rgba(20,35,80,0.28)",
        "lighting": dict(ambient=0.65, diffuse=0.85, specular=0.30, roughness=0.40, fresnel=0.15),
        "lightpos": dict(x=100, y=200, z=120),
    },
}

st.set_page_config(
    page_title="Log Analyzer · Dashboard",
    page_icon="🧊",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------------------------------- #
# Styling — glassmorphism / depth "3D" chrome
# --------------------------------------------------------------------------- #
# Per-theme CSS tokens for the page chrome (dark vs white).
CSS_PALETTES = {
    "Dark": {
        "app_bg": ("radial-gradient(1200px 600px at 10% -10%, #1b2a4a 0%, transparent 55%),"
                   "radial-gradient(1000px 500px at 110% 10%, #3a1b4a 0%, transparent 50%),"
                   "linear-gradient(160deg, #0b1020 0%, #0e1428 60%, #0a0f1e 100%)"),
        "text": "#e8ecf5",
        "hero_bg": "linear-gradient(135deg, rgba(255,255,255,0.10), rgba(255,255,255,0.02))",
        "hero_border": "rgba(255,255,255,0.14)",
        "hero_shadow": "0 24px 50px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.22)",
        "hero_p": "#aeb8d0",
        "card_bg": "linear-gradient(145deg, rgba(255,255,255,0.09), rgba(255,255,255,0.02))",
        "card_border": "rgba(255,255,255,0.12)",
        "card_shadow": ("0 18px 34px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,255,255,0.28),"
                        "inset 0 -14px 26px rgba(0,0,0,0.28)"),
        "card_hover": "0 26px 46px rgba(0,0,0,0.6), inset 0 1px 0 rgba(255,255,255,0.35)",
        "label": "#9aa6c4", "value": "#f4f7ff", "value_shadow": "rgba(0,0,0,0.5)", "sub": "#8b96b4",
        "section": "#dfe6f7",
        "chart_bg": "rgba(255,255,255,0.03)", "chart_border": "rgba(255,255,255,0.08)",
        "chart_shadow": "0 18px 40px rgba(0,0,0,0.45)",
        "sidebar_bg": "linear-gradient(180deg, #0d1428 0%, #0a0f1e 100%)",
        "sidebar_border": "rgba(255,255,255,0.08)",
        "widget_bg": "rgba(255,255,255,0.06)", "widget_border": "rgba(255,255,255,0.16)",
        "muted": "#aeb8d0",
        "hero_title_css": ("background: linear-gradient(90deg, #4a7bff, #8b5cff, #ff5ca8);"
                           "-webkit-background-clip: text; -webkit-text-fill-color: transparent;"),
        # per-chart box tints (subtle over the dark page)
        "box_levels": "rgba(58,134,255,0.12)", "box_levels_bd": "rgba(58,134,255,0.35)",
        "box_errors": "rgba(229,56,59,0.12)", "box_errors_bd": "rgba(229,56,59,0.35)",
        "box_rpm": "rgba(139,92,255,0.14)", "box_rpm_bd": "rgba(139,92,255,0.38)",
        # 5 metric-card tints + matching accent-bar colours (subtle over dark)
        "mc1": "rgba(58,134,255,0.14)", "mc2": "rgba(45,198,83,0.14)",
        "mc3": "rgba(229,56,59,0.14)", "mc4": "rgba(244,140,6,0.15)",
        "mc5": "rgba(139,92,255,0.16)",
        "ma1": "#4a7bff", "ma2": "#2dc653", "ma3": "#e5383b", "ma4": "#f48c06", "ma5": "#8b5cff",
        # matching card borders (5 colours)
        "mb1": "rgba(74,123,255,0.55)", "mb2": "rgba(45,198,83,0.55)",
        "mb3": "rgba(229,56,59,0.55)", "mb4": "rgba(244,140,6,0.55)",
        "mb5": "rgba(139,92,255,0.55)",
    },
    "White": {
        # clean, bright backdrop with a faint cool tint so solid-white cards
        # and charts read with crisp separation (high clarity)
        "app_bg": ("radial-gradient(1100px 560px at 12% -8%, #e9f0fb 0%, transparent 60%),"
                   "radial-gradient(900px 480px at 108% 6%, #f0eafb 0%, transparent 55%),"
                   "linear-gradient(160deg, #f8fafd 0%, #eef2f8 100%)"),
        # White theme: ALL letters are pure black for maximum clarity.
        "text": "#000000",
        # colourful hero box (soft blue -> lavender -> pink gradient)
        "hero_bg": "linear-gradient(120deg, #dfecff 0%, #ece2ff 50%, #ffe4ef 100%)",
        "hero_border": "rgba(139,92,255,0.40)",
        "hero_shadow": "0 18px 40px rgba(120,90,200,0.20), inset 0 1px 0 #ffffff",
        "hero_p": "#000000",
        # solid white cards + layered shadow for clear depth on a light page
        "card_bg": "#ffffff",
        "card_border": "rgba(20,35,80,0.18)",
        "card_shadow": ("0 10px 24px rgba(25,45,95,0.14), 0 2px 6px rgba(25,45,95,0.10),"
                        "inset 0 1px 0 #ffffff"),
        "card_hover": "0 18px 38px rgba(25,45,95,0.22)",
        # every text token is black; numbers stay crisp (no blur)
        "label": "#000000", "value": "#000000", "value_shadow": "transparent", "sub": "#000000",
        "section": "#000000",
        "chart_bg": "#ffffff", "chart_border": "rgba(20,35,80,0.14)",
        "chart_shadow": "0 10px 26px rgba(25,45,95,0.14)",
        "sidebar_bg": "linear-gradient(180deg, #f2f5fb 0%, #e8edf6 100%)",
        "sidebar_border": "rgba(20,35,80,0.12)",
        "widget_bg": "#ffffff", "widget_border": "rgba(20,35,80,0.32)",
        "muted": "#000000",
        "hero_title_css": "color: #000000; -webkit-text-fill-color: #000000;",
        # per-chart box tints — three distinct light colours on white
        "box_levels": "#e8f1ff", "box_levels_bd": "rgba(58,134,255,0.45)",
        "box_errors": "#ffecee", "box_errors_bd": "rgba(229,56,59,0.40)",
        "box_rpm": "#f1ebff", "box_rpm_bd": "rgba(139,92,255,0.45)",
        # 5 metric-card tints + matching accent-bar colours (light on white)
        "mc1": "#e8f1ff", "mc2": "#e7f8ee", "mc3": "#ffecee", "mc4": "#fff3e0", "mc5": "#f1ebff",
        "ma1": "#3a86ff", "ma2": "#2dc653", "ma3": "#e5383b", "ma4": "#f48c06", "ma5": "#8b5cff",
        # matching card borders (5 colours)
        "mb1": "rgba(58,134,255,0.60)", "mb2": "rgba(45,198,83,0.60)",
        "mb3": "rgba(229,56,59,0.55)", "mb4": "rgba(244,140,6,0.60)",
        "mb5": "rgba(139,92,255,0.60)",
    },
}


def inject_css(theme_name: str) -> None:
    c = CSS_PALETTES[theme_name]
    st.markdown(
        f"""
        <style>
        .stApp {{ background: {c['app_bg']}; color: {c['text']}; }}
        #MainMenu, footer {{ visibility: hidden; }}
        header, [data-testid="stHeader"] {{ visibility: hidden; height: 0 !important; }}
        /* ---- compact layout: strip extra vertical space to fit one page ---- */
        .block-container, .stMainBlockContainer {{
            padding-top: 1.1rem !important; padding-bottom: 0.8rem !important;
        }}
        [data-testid="stVerticalBlock"] {{ gap: 0.5rem !important; }}
        [data-testid="stElementContainer"] {{ margin-bottom: 0 !important; }}

        /* main-page view tabs */
        .stTabs [data-baseweb="tab-list"] {{ gap: 6px; }}
        .stTabs [data-baseweb="tab"] {{
            border-radius: 12px 12px 0 0; padding: 8px 16px; font-weight: 600;
        }}

        .hero {{
            border-radius: 22px; padding: 16px 30px; margin-bottom: 4px;
            background: {c['hero_bg']};
            border: 1px solid {c['hero_border']};
            box-shadow: {c['hero_shadow']};
            backdrop-filter: blur(14px);
        }}
        .hero h1 {{
            margin: 0; font-size: 2.15rem; font-weight: 800; letter-spacing: -0.02em;
            {c['hero_title_css']}
        }}
        .hero p {{ margin: 6px 0 0; color: {c['hero_p']}; font-size: 0.95rem; }}

        /* 3D metric cards */
        .card {{
            position: relative; border-radius: 18px; padding: 20px 22px;
            background: {c['card_bg']};
            border: 1px solid {c['card_border']};
            box-shadow: {c['card_shadow']};
            transition: transform .18s ease, box-shadow .18s ease;
            transform: perspective(800px) rotateX(2deg);
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            height: 220px;
            min-height: 220px;
        }}
        .card:hover {{
            transform: perspective(800px) rotateX(0deg) translateY(-4px);
            box-shadow: {c['card_hover']};
        }}
        /* five metric cards, each its own colour + matching accent bar */
        .card.mc1 {{ background: {c['mc1']}; border: 1.5px solid {c['mb1']}; }}
        .card.mc2 {{ background: {c['mc2']}; border: 1.5px solid {c['mb2']}; }}
        .card.mc3 {{ background: {c['mc3']}; border: 1.5px solid {c['mb3']}; }}
        .card.mc4 {{ background: {c['mc4']}; border: 1.5px solid {c['mb4']}; }}
        .card.mc5 {{ background: {c['mc5']}; border: 1.5px solid {c['mb5']}; }}
        .card.mc1 .accent-bar {{ background: {c['ma1']}; box-shadow: 0 0 12px {c['ma1']}; }}
        .card.mc2 .accent-bar {{ background: {c['ma2']}; box-shadow: 0 0 12px {c['ma2']}; }}
        .card.mc3 .accent-bar {{ background: {c['ma3']}; box-shadow: 0 0 12px {c['ma3']}; }}
        .card.mc4 .accent-bar {{ background: {c['ma4']}; box-shadow: 0 0 12px {c['ma4']}; }}
        .card.mc5 .accent-bar {{ background: {c['ma5']}; box-shadow: 0 0 12px {c['ma5']}; }}
        .card .label {{
            font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.14em;
            color: {c['label']};
        }}
        .card .value {{
            font-size: 1.9rem; font-weight: 800; margin-top: 6px; color: {c['value']};
            text-shadow: 0 2px 10px {c['value_shadow']};
        }}
        .card .sub {{ font-size: 0.78rem; color: {c['sub']}; margin-top: 2px; }}
        .accent-bar {{
            height: 4px; width: 42px; border-radius: 4px; margin-top: 12px;
            background: linear-gradient(90deg, #4a7bff, #8b5cff);
            box-shadow: 0 0 14px rgba(90,120,255,0.6);
        }}

        .section-title {{
            font-size: 1.05rem; font-weight: 700; color: {c['section']};
            margin: 8px 0 2px; letter-spacing: 0.01em;
        }}
        .stPlotlyChart {{
            border-radius: 18px; padding: 6px;
            background: {c['chart_bg']};
            border: 1px solid {c['chart_border']};
            box-shadow: {c['chart_shadow']};
        }}
        /* three chart boxes, each its own colour */
        .st-key-box_levels .stPlotlyChart {{
            background: {c['box_levels']}; border-color: {c['box_levels_bd']};
        }}
        .st-key-box_errors .stPlotlyChart {{
            background: {c['box_errors']}; border-color: {c['box_errors_bd']};
        }}
        .st-key-box_rpm .stPlotlyChart {{
            background: {c['box_rpm']}; border-color: {c['box_rpm_bd']};
        }}
        section[data-testid="stSidebar"] {{
            background: {c['sidebar_bg']};
            border-right: 1px solid {c['sidebar_border']};
        }}

        /* ---- text + widget legibility (fixes White-theme clarity) ---- */
        .stApp, .stApp p, .stApp span, .stApp li,
        .stApp h1, .stApp h2, .stApp h3, .stApp h4,
        .stApp [data-testid="stMarkdownContainer"],
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {{
            color: {c['text']};
        }}
        .stApp label, .stApp [data-testid="stWidgetLabel"] p {{ color: {c['text']}; }}
        .stApp small, .stApp [data-testid="stCaptionContainer"] {{ color: {c['muted']}; }}

        /* input / select / multiselect boxes */
        .stApp [data-baseweb="input"],
        .stApp [data-baseweb="select"] > div,
        .stApp [data-baseweb="textarea"],
        .stApp input, .stApp textarea {{
            background-color: {c['widget_bg']} !important;
            color: {c['text']} !important;
            border-color: {c['widget_border']} !important;
        }}
        .stApp [data-baseweb="select"] div,
        .stApp [data-baseweb="select"] span {{ color: {c['text']}; }}
        /* dropdown menu popover */
        [data-baseweb="popover"] li {{ color: {c['text']}; }}
        /* radio / checkbox label text */
        .stApp [role="radiogroup"] label, .stApp [data-testid="stRadio"] label {{ color: {c['text']}; }}
        /* file uploader dropzone */
        .stApp [data-testid="stFileUploaderDropzone"] {{
            background-color: {c['widget_bg']};
            border: 1px dashed {c['widget_border']};
            color: {c['text']};
        }}
        .stApp [data-testid="stFileUploaderDropzone"] * {{ color: {c['text']} !important; }}

        /* ---- action buttons + upload "Browse files" -> RED call-to-action --- */
        .stApp .stButton > button,
        .stApp [data-testid="stFileUploaderDropzone"] button {{
            background: linear-gradient(135deg, #e5383b, #b3122b) !important;
            color: #ffffff !important;
            border: 1px solid #b3122b !important;
            font-weight: 700 !important;
            box-shadow: 0 6px 16px rgba(179,18,43,0.30) !important;
        }}
        .stApp .stButton > button *,
        .stApp [data-testid="stFileUploaderDropzone"] button * {{ color: #ffffff !important; }}
        .stApp .stButton > button:hover,
        .stApp [data-testid="stFileUploaderDropzone"] button:hover {{
            background: linear-gradient(135deg, #ff5457, #c1121f) !important;
            border-color: #c1121f !important; color: #ffffff !important;
        }}

        /* ---- themed "files processed" list (replaces the dark JSON box) ---- */
        .file-list {{ display: flex; flex-direction: column; gap: 8px; margin-top: 4px; }}
        .file-row {{
            display: flex; align-items: center; gap: 12px;
            padding: 10px 16px; border-radius: 12px;
            background: {c['card_bg']};
            border: 1px solid {c['card_border']};
            box-shadow: {c['chart_shadow']};
        }}
        .file-idx {{
            flex: 0 0 auto; width: 26px; height: 26px; border-radius: 8px;
            display: inline-flex; align-items: center; justify-content: center;
            font-size: 0.75rem; font-weight: 700; color: #ffffff;
            background: linear-gradient(135deg, #4a7bff, #8b5cff);
        }}
        .file-name {{ font-weight: 700; color: {c['value']}; }}
        .file-path {{ color: {c['muted']}; font-size: 0.82rem; word-break: break-all; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- #
# Data loading
# --------------------------------------------------------------------------- #
def load_summary(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def result_to_summary(result) -> dict:
    """Convert a live AnalysisResult into the same shape as summary.json."""
    return {
        "generated_at": datetime.now().isoformat(),
        "summary": {
            "total_lines": result.total_lines,
            "parsed_lines": result.parsed_lines,
            "unparsed_lines": result.unparsed_lines,
            "processing_seconds": result.processing_seconds,
            "files_processed": result.files_processed,
        },
        "level_counts": result.level_counts,
        "top_errors": [
            {"rank": i, "message": msg, "count": cnt}
            for i, (msg, cnt) in enumerate(result.top_errors, start=1)
        ],
        "requests_per_minute": result.requests_per_minute,
        "execution_time_stats": result.execution_time_stats,
    }


@st.cache_data(show_spinner=False)
def run_analysis(log_dir: str) -> dict:
    analyzer = LogAnalyzer(log_dir=log_dir, use_multiprocessing=False)
    return result_to_summary(analyzer.analyze())


def list_subdirs(base: Path) -> list[Path]:
    """Return immediate sub-folders of ``base`` (for the folder browser)."""
    if not base.exists() or not base.is_dir():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir())


def list_log_files(base: Path) -> list[Path]:
    """Return all log files under ``base`` matching known extensions."""
    if not base.exists() or not base.is_dir():
        return []
    return sorted(
        p for p in base.rglob("*")
        if p.is_file() and p.suffix.lower() in LOG_EXTS
    )


@st.cache_data(show_spinner=False)
def analyze_files(file_paths: tuple[str, ...]) -> dict:
    """Analyze a specific set of files (not a whole directory)."""
    from log_analyzer.worker import process_file

    analyzer = LogAnalyzer(log_dir=".")  # only used for its _merge() logic
    partials = [process_file(p) for p in file_paths]
    result = analyzer._merge(partials)
    result.files_processed = list(file_paths)
    result.processing_seconds = 0.0
    return result_to_summary(result)


def analyze_uploaded(uploaded_files) -> dict:
    """Save uploaded log files or archives to a temp folder and analyze them."""
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="log_upload_"))
    paths: list[str] = []
    for uf in uploaded_files:
        dest = tmp / uf.name
        dest.write_bytes(uf.getbuffer())
        suffix = dest.suffix.lower()
        if suffix == ".zip":
            try:
                with zipfile.ZipFile(dest, "r") as zf:
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        member_path = Path(info.filename)
                        if member_path.suffix.lower() in LOG_EXTS:
                            extracted = tmp / "zip_contents" / member_path.name
                            extracted.parent.mkdir(parents=True, exist_ok=True)
                            extracted.write_bytes(zf.read(info))
                            paths.append(str(extracted))
            except zipfile.BadZipFile as exc:
                raise LogAnalyzerError(f"Uploaded ZIP archive is invalid: {exc}") from exc
        elif suffix in LOG_EXTS:
            paths.append(str(dest))

    if not paths:
        raise LogAnalyzerError(
            "No supported log files were found in the uploaded files or archive."
        )

    summary = analyze_files(tuple(paths))
    summary["summary"]["files_processed"] = [Path(p).name for p in paths]
    return summary


# --------------------------------------------------------------------------- #
# 2D charts — clean, flat visualisations with a refined palette
# --------------------------------------------------------------------------- #
# Warm sequential ramp used to shade the "top errors" leaderboard by severity:
# low counts = amber, high counts = crimson.
ERROR_RAMP = ("#ffd166", "#f8961e", "#f3722c", "#e63946", "#c1121f")
# Accent used for the requests-per-minute area/line.
RPM_LINE = "#6c5ce7"
RPM_FILL = "rgba(108,92,231,0.22)"


def _theme(theme: dict | None) -> dict:
    """Fall back to the Dark theme when none is supplied."""
    return theme or THEMES["Dark"]


def _parse_color(color: str) -> tuple[int, int, int]:
    """Parse ``#rrggbb`` or ``rgb()/rgba()`` into an (r, g, b) tuple."""
    color = color.strip()
    if color.startswith("#"):
        h = color.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    inside = color[color.find("(") + 1:color.find(")")]
    parts = [float(p) for p in inside.split(",")[:3]]
    return (int(parts[0]), int(parts[1]), int(parts[2]))


def _ramp(frac: float, stops: tuple[str, ...] = ERROR_RAMP) -> str:
    """Interpolate a colour along ``stops`` for frac in [0, 1]."""
    frac = max(0.0, min(1.0, frac))
    seg = frac * (len(stops) - 1)
    lo = int(seg)
    hi = min(lo + 1, len(stops) - 1)
    a, b = _parse_color(stops[lo]), _parse_color(stops[hi])
    m = seg - lo
    return "rgb({},{},{})".format(*(int(a[i] + (b[i] - a[i]) * m) for i in range(3)))


def _layout2d(fig: go.Figure, theme: dict, xtitle: str = "", ytitle: str = "") -> go.Figure:
    """Apply the shared flat 2D layout (transparent bg, themed grid/font)."""
    t = _theme(theme)
    fig.update_layout(
        template=t["template"],
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=20, t=24, b=8),
        height=360,
        font=dict(color=t["font"]),
        showlegend=False,
        bargap=0.35,
    )
    # Force axis tick labels AND axis titles to the theme font colour (black on
    # White) — the plotly template otherwise renders them in faint grey.
    axis = dict(
        gridcolor=t["grid"], zerolinecolor=t["zero"], linecolor=t["grid"],
        tickfont=dict(color=t["font"], size=12),
        title_font=dict(color=t["font"], size=13),
    )
    fig.update_xaxes(title=xtitle, **axis)
    fig.update_yaxes(title=ytitle, **axis)
    return fig


def chart_level_bars(level_counts: dict, theme=None) -> go.Figure:
    """2D vertical bar chart, one coloured bar per log level."""
    t = _theme(theme)
    fig = go.Figure()
    items = sorted(level_counts.items(), key=lambda kv: -kv[1])
    if not items:
        return _layout2d(fig, theme, ytitle="Count")
    labels = [lvl for lvl, _ in items]
    values = [cnt for _, cnt in items]
    colors = [LEVEL_COLORS.get(lvl.upper(), "#7fb4ff") for lvl in labels]
    fig.add_trace(go.Bar(
        x=labels, y=values,
        marker=dict(
            color=colors,
            line=dict(color=t["contour"], width=1.4),  # crisp edge on any bg
            opacity=0.96,
        ),
        text=[f"{v:,}" for v in values], textposition="outside",
        textfont=dict(color=t["font"], size=14, family="Arial Black, sans-serif"),
        hovertemplate="%{x}: %{y:,}<extra></extra>",
        cliponaxis=False,
        width=0.62,
    ))
    return _layout2d(fig, theme, ytitle="Count")


def chart_rpm_area(rpm: dict, theme=None) -> go.Figure:
    """2D filled area/line of requests-per-minute over time."""
    t = _theme(theme)
    fig = go.Figure()
    minutes = list(rpm.keys())
    values = [float(v) for v in rpm.values()]
    n = len(values)
    if n == 0:
        return _layout2d(fig, theme, ytitle="Requests")
    fig.add_trace(go.Scatter(
        x=minutes, y=values, mode="lines",
        line=dict(color=RPM_LINE, width=2.5, shape="spline"),
        fill="tozeroy", fillcolor=RPM_FILL,
        hovertemplate="%{x}: %{y:.0f}<extra></extra>",
    ))
    # highlight the busiest minute
    peak_i = int(np.argmax(values))
    fig.add_trace(go.Scatter(
        x=[minutes[peak_i]], y=[values[peak_i]], mode="markers+text",
        text=[f"peak {int(values[peak_i])}"], textposition="top center",
        marker=dict(size=9, color=RPM_LINE, line=dict(color="#fff", width=1)),
        textfont=dict(color=t["font"], size=11), hoverinfo="skip",
    ))
    fig = _layout2d(fig, theme, ytitle="Requests")
    step = max(1, n // 10)
    fig.update_xaxes(
        tickmode="array",
        tickvals=[minutes[i] for i in range(0, n, step)],
        ticktext=[minutes[i][-5:] for i in range(0, n, step)],
        tickangle=-40,
    )
    return fig


def chart_top_errors(top_errors: list, theme=None) -> go.Figure:
    """2D horizontal ranking bars — the #1 error sits at the top.

    Bars are shaded along a warm amber→crimson ramp so the worst offenders
    read hottest.
    """
    t = _theme(theme)
    fig = go.Figure()
    if not top_errors:
        return _layout2d(fig, theme, xtitle="Count")
    # ascending so the largest lands at the TOP of a horizontal bar chart
    ordered = sorted(top_errors, key=lambda e: e["count"])
    max_c = max(e["count"] for e in ordered)
    counts = [e["count"] for e in ordered]
    colors = [_ramp(c / max_c) for c in counts]

    def _short(msg: str, n: int = 42) -> str:
        return msg if len(msg) <= n else msg[: n - 1] + "…"

    labels = [f"#{e['rank']}  {_short(e['message'])}" for e in ordered]
    fig.add_trace(go.Bar(
        x=counts, y=labels, orientation="h", marker=dict(color=colors),
        text=[f"{c:,}" for c in counts], textposition="outside",
        textfont=dict(color=t["font"], size=12),
        hovertext=[f"#{e['rank']} · {e['count']:,}×<br>{e['message']}" for e in ordered],
        hoverinfo="text", cliponaxis=False,
    ))
    fig = _layout2d(fig, theme, xtitle="Count")
    fig.update_layout(bargap=0.4)
    return fig


# --------------------------------------------------------------------------- #
# UI pieces
# --------------------------------------------------------------------------- #
def load_data() -> dict | None:
    """Render the data-source controls in the left sidebar and return the
    loaded analysis data, or ``None`` if nothing is available yet."""
    sb = st.sidebar
    sb.markdown("### ⚙️ Data source")
    mode = sb.radio(
        "Choose how to load data",
        ["Existing report (summary.json)", "Run analyzer live", "Upload log files or folder"],
        label_visibility="collapsed",
    )

    data: dict | None = None
    if mode.startswith("Existing"):
        summary_path = Path(sb.text_input("summary.json path", str(DEFAULT_SUMMARY)))
        if summary_path.exists():
            data = load_summary(summary_path)
        else:
            sb.error("File not found.")
    elif mode.startswith("Upload"):
        # ---- Upload files & folders --------------------------------------- #
        sb.markdown("#### ⬆️ Upload log files or enter a folder path")
        uploaded = sb.file_uploader(
            "Drag & drop log files, select multiple files, or upload a zip archive of a folder",
            type=[e.lstrip(".") for e in LOG_EXTS] + ["zip"],
            accept_multiple_files=True,
        )
        folder_path = sb.text_input("Local folder path", "")
        folder_data: bool = False
        if folder_path:
            folder = Path(folder_path)
            if folder.exists() and folder.is_dir():
                sb.caption(f"📁 Folder ready: {folder}")
                folder_data = True
            else:
                sb.error("Folder not found. Enter a valid local folder path.")

        if sb.button("🚀 Analyze uploads", use_container_width=True):
            if folder_data:
                try:
                    with st.spinner("Analyzing folder logs…"):
                        data = run_analysis(str(folder))
                except LogAnalyzerError as exc:
                    sb.error(f"Analysis failed: {exc}")
            elif uploaded:
                try:
                    with st.spinner("Analyzing uploaded logs…"):
                        data = analyze_uploaded(uploaded)
                except LogAnalyzerError as exc:
                    sb.error(f"Analysis failed: {exc}")
            else:
                sb.warning("Please upload files or enter a valid local folder path.")
    else:
        # ---- Files & folders browser -------------------------------------- #
        sb.markdown("#### 📁 Files & folders")
        base = Path(sb.text_input("Base folder", str(ROOT / "sample_logs")))

        subdirs = list_subdirs(base)
        sub_labels = ["· (this folder)"] + [d.name for d in subdirs]
        chosen_sub = sb.selectbox("Folder", sub_labels)
        scan_dir = base if chosen_sub.startswith("·") else base / chosen_sub

        files = list_log_files(scan_dir)
        rel_files = [str(f.relative_to(scan_dir)) for f in files]
        sb.caption(f"🗂️ {len(files)} log file(s) found in `{scan_dir.name or scan_dir}`")

        scope = sb.radio("Scope", ["Whole folder", "Selected files"], horizontal=True)
        selected = sb.multiselect(
            "Log files", rel_files, default=rel_files,
            disabled=(scope == "Whole folder"),
        )

        if sb.button("🚀 Analyze", use_container_width=True):
            try:
                with st.spinner("Analyzing logs…"):
                    if scope == "Whole folder":
                        data = run_analysis(str(scan_dir))
                    elif selected:
                        paths = tuple(str(scan_dir / r) for r in selected)
                        data = analyze_files(paths)
                    else:
                        sb.warning("No files selected.")
            except LogAnalyzerError as exc:
                sb.error(f"Analysis failed: {exc}")
        elif DEFAULT_SUMMARY.exists():
            data = load_summary(DEFAULT_SUMMARY)

    return data


def metric_card(col, label: str, value: str, sub: str = "", variant: str = "") -> None:
    cls = f"card {variant}".strip()
    col.markdown(
        f"""
        <div class="{cls}">
            <div class="label">{label}</div>
            <div class="value">{value}</div>
            <div class="sub">{sub}</div>
            <div class="accent-bar"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def upload_panel() -> dict | None:
    """Dashboard-page control to upload log files or connect to a folder path.

    Returns the loaded analysis ``dict`` when the user runs an analysis here,
    otherwise ``None`` (so the sidebar data source stays in effect).
    """
    data: dict | None = None
    tab_upload, tab_folder = st.tabs(["📤 Upload files", "📂 Folder path"])

    # ---- Upload individual files (or every file inside a folder) --------- #
    with tab_upload:
        uploaded = st.file_uploader(
            "Drag & drop log files, select multiple files, or upload a zip archive of a folder.",
            type=[e.lstrip(".") for e in LOG_EXTS] + ["zip"],
            accept_multiple_files=True,
            key="page_uploader",
        )
        st.caption("Upload log files directly, or upload a zip archive containing a folder of logs.")
        if uploaded:
            st.caption(f"🗂️ {len(uploaded)} file(s) ready")
            try:
                with st.spinner("Analyzing uploaded logs…"):
                    data = analyze_uploaded(uploaded)
            except LogAnalyzerError as exc:
                st.error(f"Analysis failed: {exc}")
        if st.button("🚀 Analyze uploads", key="page_analyze_uploads",
                     use_container_width=True):
            if uploaded:
                try:
                    with st.spinner("Analyzing uploaded logs…"):
                        data = analyze_uploaded(uploaded)
                except LogAnalyzerError as exc:
                    st.error(f"Analysis failed: {exc}")
            else:
                st.warning("Please upload at least one log file.")

    # ---- Connect to a folder on this machine ----------------------------- #
    with tab_folder:
        folder = st.text_input(
            "Folder path on this machine",
            str(ROOT / "sample_logs"),
            key="page_folder",
        )
        p = Path(folder)
        if p.exists() and p.is_dir():
            st.caption(f"🗂️ {len(list_log_files(p))} log file(s) found in `{p.name or p}`")
        else:
            st.caption("⚠️ Folder not found")
        if st.button("🚀 Analyze folder", key="page_analyze_folder",
                     use_container_width=True):
            if p.exists() and p.is_dir():
                try:
                    with st.spinner("Analyzing folder…"):
                        data = run_analysis(str(p))
                except LogAnalyzerError as exc:
                    st.error(f"Analysis failed: {exc}")
            else:
                st.warning("Enter a valid folder path.")

    return data


def main() -> None:
    # ---- Theme state: single source of truth for the whole page ---------- #
    if "theme_name" not in st.session_state:
        st.session_state.theme_name = "Dark"
    inject_css(st.session_state.theme_name)

    # ---- One heading row: Upload/connect (left) + Theme (right) ----------- #
    up_col, theme_col = st.columns([3, 1], gap="large")
    with up_col:
        st.markdown('<div class="section-title">📁 Upload / connect folders & files</div>',
                    unsafe_allow_html=True)
        page_data = upload_panel()
    with theme_col:
        st.radio(
            "Theme", ["Dark", "White"], horizontal=True,
            label_visibility="collapsed", key="theme_name",
        )

    theme_name = st.session_state.theme_name
    theme = THEMES[theme_name]

    # Sidebar data source stays available; a run started on the page wins.
    sidebar_data = load_data()
    data = page_data or sidebar_data

    if not data:
        st.info("No analysis data yet — upload files or connect a folder above, "
                "or pick a source in the left sidebar.")
        return

    summary = data.get("summary", {})
    generated = data.get("generated_at", "")

    # Hero
    st.markdown(
        f"""
        <div class="hero">
            <h1>📊 Log Analyzer — Dashboard</h1>
            <p>{summary.get('total_lines', 0):,} lines across
            {len(summary.get('files_processed', []))} files ·
            generated {generated[:19].replace('T', ' ')}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- Everything on one single scrolling page ------------------------- #
    # Metric cards
    parsed = summary.get("parsed_lines", 0)
    total = summary.get("total_lines", 0) or 1
    pct = f"{parsed / total * 100:.1f}%"
    errors = data.get("level_counts", {}).get("ERROR", 0)
    stats = data.get("execution_time_stats", {})

    c1, c2, c3, c4, c5 = st.columns(5)
    metric_card(c1, "Total Lines", f"{summary.get('total_lines', 0):,}",
                f"{summary.get('files_processed', []).__len__()} files", variant="mc1")
    metric_card(c2, "Parsed", f"{parsed:,}", f"{pct} success", variant="mc2")
    metric_card(c3, "Errors", f"{errors:,}", "ERROR level", variant="mc3")
    metric_card(c4, "Mean Time", f"{stats.get('mean_ms', 0)} ms",
                f"max {stats.get('max_ms', 0)} ms", variant="mc4")
    metric_card(c5, "Proc. Time", f"{summary.get('processing_seconds', 0)} s",
                f"{summary.get('unparsed_lines', 0)} unparsed", variant="mc5")

    # Log levels — bar chart (blue box)
    st.markdown('<div class="section-title">📊 Log levels — bar chart</div>',
                unsafe_allow_html=True)
    with st.container(key="box_levels"):
        st.plotly_chart(chart_level_bars(data.get("level_counts", {}), theme),
                        use_container_width=True)

    # Top errors — ranking (rose box)
    st.markdown('<div class="section-title">🔥 Top errors — ranking</div>',
                unsafe_allow_html=True)
    with st.container(key="box_errors"):
        st.plotly_chart(chart_top_errors(data.get("top_errors", []), theme),
                        use_container_width=True)
    with st.expander("📋 Top error details"):
        st.dataframe(pd.DataFrame(data.get("top_errors", [])),
                     use_container_width=True, hide_index=True)

    # Requests per minute — area chart (lavender box)
    st.markdown('<div class="section-title">📈 Requests per minute — area chart</div>',
                unsafe_allow_html=True)
    with st.container(key="box_rpm"):
        st.plotly_chart(chart_rpm_area(data.get("requests_per_minute", {}), theme),
                        use_container_width=True)

    # Files processed — themed list (readable in both Dark and White)
    st.markdown('<div class="section-title">🗂️ Files processed</div>',
                unsafe_allow_html=True)
    files = summary.get("files_processed", [])
    if files:
        rows = "".join(
            f'<div class="file-row">'
            f'<span class="file-idx">{i}</span>'
            f'<span class="file-name">{Path(str(f)).name}</span>'
            f'<span class="file-path">{f}</span>'
            f'</div>'
            for i, f in enumerate(files, start=1)
        )
        st.markdown(f'<div class="file-list">{rows}</div>', unsafe_allow_html=True)
    else:
        st.caption("No files processed.")


if __name__ == "__main__":
    logging.getLogger("log_analyzer").setLevel(logging.WARNING)
    main()
