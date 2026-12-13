"""AI Crypto Coin Watcher & Market Analyst — Showcase Dashboard."""

from __future__ import annotations

import html
import importlib
import json
import os
import sys
import tempfile
import threading
import time
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from plotly.subplots import make_subplots

# Ensure Streamlit hot-reloads pick up edits in helper modules automatically (prevents stale ImportErrors)
_HELPER_MODULES = (
    "data_fetcher",
    "ai_detector",
    "ai_analyst",
    "ui_theme",
    "payment_verifier",
    "user_store",
)
_FIRST_RELOAD_INIT = not hasattr(sys, "_crypto_watcher_mtimes")
_MOD_MTIMES: dict[str, float] = getattr(sys, "_crypto_watcher_mtimes", {})
for _mname in _HELPER_MODULES:
    _was_loaded = _mname in sys.modules
    _mod = importlib.import_module(_mname)
    _mfile = getattr(_mod, "__file__", None)
    if _mfile:
        _mtime = Path(_mfile).stat().st_mtime
        if (_was_loaded and _FIRST_RELOAD_INIT) or (_mname in _MOD_MTIMES and _MOD_MTIMES[_mname] != _mtime):
            importlib.reload(_mod)
        _MOD_MTIMES[_mname] = _mtime
sys._crypto_watcher_mtimes = _MOD_MTIMES

from ai_analyst import format_telegram_alert, generate_market_explanation, get_last_gemini_status
from ai_detector import analyze_market_data, forecast_short_horizon
from data_fetcher import (
    MAINSTREAM_COINS,
    POPULAR_EXTRA_COINS,
    clear_cache,
    fetch_all_coins_comparison,
    fetch_coin_history,
    fetch_coin_news,
    fetch_market_overview,
    format_usd,
    generate_mock_history,
    get_active_catalog,
    get_coin_options,
    is_history_cached,
    price_decimals,
    search_public_coins,
    sync_custom_coins,
)
from payment_verifier import (
    get_allowed_eth_networks,
    verify_ethereum_payment,
)
from telegram_bot import get_bot_status, start_bot_listener
from ui_theme import (
    COIN_THEMES,
    LOTTIE_LOADER_URL,
    build_ai_thinking_html,
    build_animated_profile_html,
    build_coin_hero_canvas,
    build_global_css,
    build_live_chart_canvas,
    build_lottie_loader_html,
    build_sparkle_burst_html,
    build_svg_sparkline,
    get_coin_theme,
)
from user_store import (
    FREE_WATCH_LIMIT,
    PRO_WATCH_LIMIT,
    PROFILE_ANIMATIONS,
    TELEGRAM_BOT_URL,
    TELEGRAM_BOT_USERNAME,
    add_custom_coin_to_user,
    clear_active_local_session,
    evaluate_watched_coin_alerts,
    generate_and_send_telegram_code,
    get_active_local_session,
    get_user_by_session_token,
    get_user_watch_limit,
    is_payment_ref_used,
    issue_account_vault_token,
    issue_signed_session_token,
    remove_custom_coin_from_user,
    save_active_local_session,
    send_instant_watchlist_summary,
    sign_in_or_register,
    sign_out_user,
    update_user_preferences,
    validate_credentials_before_otp,
)

st.set_page_config(
    page_title="AI Crypto Coin Watcher & Market Analyst",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PAGE_SIZE = 6
GRAPH_MODES = [
    ("Easy 2D Chart", "📈 Easy 2D Chart"),
    ("Candlestick", "🕯️ Candlestick"),
    ("All Coins Compare", "🌐 All 12 Coins"),
]

LEGAL_POLICIES_TEXT = """
**1. Educational & Showcase Purpose Only**  
Crypto Watcher AI is an educational school AI/ML demonstration project. Nothing in this application constitutes financial, investment, legal, tax, or brokerage advice.

**2. Predictions Only — Not Financial Advice (NFA)**  
All outputs, including `IsolationForest` anomaly scores, RSI, Z-scores, whale/volume interpretations, AI-generated summaries, and 1h/2h/6h/12h horizon forecasts ("highly likely chance to rise/dip"), are purely statistical **predictions** and mathematical estimates—never recommendations to buy, sell, or hold any asset.

**3. No Guarantee of Accuracy or Profit**  
Cryptocurrency markets are volatile and influenced by unforeseen global news, liquidity shocks, and protocol risks. Historical patterns do not guarantee future performance.

**4. High Risk of Capital Loss**  
Digital assets carry substantial risk of rapid loss. You bear 100% sole responsibility for any financial or trading decisions you make outside this educational tool.

**5. Simulated $9.99/mo Pro Subscription Notice**  
The `$9.99/mo` Pro unlock is a local showcase simulation demonstrating software tiering. No real credit card, billing, or monetary payment is processed.

**6. Third-Party Public Data & Latency Disclaimer**  
Live prices, historical candles, and headlines rely on free public APIs (CoinGecko, Binance Public CDN, CryptoCompare) that may experience delays, rate limits, outages, or discrepancies.

**7. Best-Effort Telegram Alert Simulation**  
Automated Telegram alerts for your selected coins are generated on demand during active dashboard sessions and are not guaranteed to deliver instantaneously during network interruptions.

**8. Generative AI Accuracy Disclosure**  
Explanations generated by Gemini or the local rule-based analyst summarize computed metrics and may contain errors or simplifications. Always verify numbers independently.

**9. Local Privacy & Data Handling**  
Account usernames, hashed PINs, Telegram handles, and coin watchlists are stored locally in `users_db.json` for demonstration only and are never sold or transmitted to third-party advertisers.

**10. Limitation of Liability & Hold Harmless**  
By using this application, you agree to hold the student author, contributors, and showcase organizers harmless from any direct, indirect, or consequential losses or damages.

**11. User Compliance & Eligibility**  
You confirm that you are viewing this software in accordance with local regulations and school showcase policies.

**12. Right to Modify or Reset**  
Features, supported coins, demo accounts, and predictive models may be updated, paused, or reset at any time without prior notice.
"""


def format_compact_usd(value: float) -> str:
    """Format large dollar volumes in billions/millions."""
    if value >= 1_000_000_000:
        return f"${value / 1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"${value / 1_000_000:.1f}M"
    return f"${value:,.0f}"


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    """Convert #RRGGBB hex to rgba(...) string for Plotly fills."""
    clean = hex_color.lstrip("#")
    r, g, b = int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


def build_easy_2d_chart(
    df: pd.DataFrame,
    coin_name: str,
    symbol: str,
    chart_mode: str,
    theme: dict[str, str],
) -> go.Figure:
    """Create a minimalist dark area chart (inspired by modern SaaS revenue HUDs) or 4H candlesticks."""
    p_min_all = float(df["price"].astype(float).min())
    p_dec = price_decimals(p_min_all)

    if chart_mode == "Candlestick":
        fig = make_subplots(
            rows=2,
            cols=1,
            shared_xaxes=True,
            vertical_spacing=0.05,
            row_heights=[0.74, 0.26],
        )
        ohlc = (
            df.set_index("timestamp")
            .resample("4h")
            .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
            .dropna()
            .reset_index()
        )
        fig.add_trace(
            go.Candlestick(
                x=ohlc["timestamp"],
                open=ohlc["open"],
                high=ohlc["high"],
                low=ohlc["low"],
                close=ohlc["close"],
                name=f"{symbol} (4H Candles)",
                increasing_line_color="#2DD4BF",
                decreasing_line_color="#FB7185",
            ),
            row=1,
            col=1,
        )
        anomalies = df[df["is_anomaly"]]
        if not anomalies.empty:
            fig.add_trace(
                go.Scatter(
                    x=anomalies["timestamp"],
                    y=anomalies["price"],
                    mode="markers",
                    name="AI Anomaly Alert",
                    marker={
                        "color": "#F43F5E",
                        "size": 8,
                        "symbol": "diamond",
                        "line": {"color": "#FFFFFF", "width": 1.2},
                    },
                    customdata=anomalies[["anomaly_score", "anomaly_reason", "rsi"]].to_numpy(),
                    hovertemplate=(
                        "<b>AI Anomaly</b><br>%{x|%a, %b %d · %H:%M UTC}<br>"
                        f"Price: $%{{y:,.{p_dec}f}}<br>Score: %{{customdata[0]:.0f}}/100<br>"
                        "%{customdata[1]}<extra></extra>"
                    ),
                ),
                row=1,
                col=1,
            )
        vol_colors = [
            "#F43F5E" if flag else "rgba(229, 231, 235, 0.32)"
            for flag in df["is_anomaly"]
        ]
        fig.add_trace(
            go.Bar(
                x=df["timestamp"],
                y=df["volume"],
                name="Volume",
                marker_color=vol_colors,
                hovertemplate="%{x|%b %d, %H:%M}<br>Volume: $%{y:,.0f}<extra></extra>",
            ),
            row=2,
            col=1,
        )
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#101216",
            plot_bgcolor="#101216",
            height=410,
            margin={"l": 14, "r": 14, "t": 18, "b": 14},
            xaxis_rangeslider_visible=False,
            uirevision=f"{coin_name}_{symbol}_candlestick",
            legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1.0},
            hovermode="x unified",
        )
        fig.update_yaxes(
            gridcolor="rgba(255,255,255,0.06)",
            griddash="dot",
            tickprefix="$",
            tickformat=f",.{p_dec}f",
            row=1,
            col=1,
        )
        fig.update_yaxes(gridcolor="rgba(255,255,255,0.05)", griddash="dot", row=2, col=1)
        fig.update_xaxes(showgrid=False)
        return fig

    # Minimal monochrome area chart matching the clean dark SaaS "over time" aesthetic
    prices = df["price"].astype(float).to_numpy()
    ts = df["timestamp"]
    p_min = float(np.min(prices))
    p_max = float(np.max(prices))
    span = max(p_max - p_min, abs(p_min) * 0.01, 1e-12)
    y_floor = p_min - span * 0.18

    band_35 = y_floor + (prices - y_floor) * 0.35
    band_70 = y_floor + (prices - y_floor) * 0.70

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=np.full_like(prices, y_floor),
            mode="lines",
            line={"width": 0},
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=band_35,
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(255, 255, 255, 0.025)",
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=band_70,
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(255, 255, 255, 0.045)",
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=prices,
            mode="lines",
            name=f"{symbol} Price",
            line={"color": "#E5E7EB", "width": 1.9},
            fill="tonexty",
            fillcolor="rgba(255, 255, 255, 0.075)",
            hovertemplate=f"<b>%{{x|%a, %b %d · %H:%M}}</b><br>● Price  $%{{y:,.{p_dec}f}}<extra></extra>",
        )
    )

    anomalies = df[df["is_anomaly"]]
    if not anomalies.empty:
        fig.add_trace(
            go.Scatter(
                x=anomalies["timestamp"],
                y=anomalies["price"],
                mode="markers",
                name="AI Anomaly",
                marker={
                    "color": "#F43F5E",
                    "size": 7.5,
                    "symbol": "circle",
                    "line": {"color": "#FFFFFF", "width": 1.3},
                },
                customdata=anomalies[["anomaly_score", "anomaly_reason"]].to_numpy(),
                hovertemplate=(
                    "<b>AI Anomaly</b> (%{customdata[0]:.0f}/100)<br>"
                    "%{customdata[1]}<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#101216",
        plot_bgcolor="#101216",
        height=340,
        margin={"l": 10, "r": 12, "t": 10, "b": 10},
        uirevision=f"{coin_name}_{symbol}_2d",
        showlegend=True,
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.01,
            "xanchor": "right",
            "x": 1.0,
            "font": {"size": 11, "color": "#9CA3AF"},
        },
        hovermode="x unified",
        hoverlabel={
            "bgcolor": "#181B22",
            "bordercolor": "rgba(255, 255, 255, 0.16)",
            "font": {"color": "#F9FAFB", "family": "Inter, sans-serif", "size": 12},
        },
    )
    fig.update_yaxes(
        range=[y_floor, p_max + span * 0.08],
        showgrid=True,
        gridcolor="rgba(255, 255, 255, 0.07)",
        griddash="dot",
        zeroline=False,
        tickprefix="$",
        tickformat=f",.{p_dec}f",
        nticks=5,
        tickfont={"color": "#717684", "size": 11, "family": "Inter, sans-serif"},
    )
    fig.update_xaxes(
        showgrid=False,
        nticks=7,
        tickformat="%b %d",
        tickfont={"color": "#717684", "size": 11, "family": "Inter, sans-serif"},
        showspikes=True,
        spikemode="across",
        spikethickness=1,
        spikedash="solid",
        spikecolor="rgba(255, 255, 255, 0.45)",
    )
    return fig


def build_all_coins_chart(comp_df: pd.DataFrame, active_coin: str, days_window: int) -> go.Figure:
    """Create a cleanly aligned % performance comparison across all active mainstream + custom coins."""
    fig = go.Figure()
    if comp_df.empty:
        return fig

    catalog = get_active_catalog()
    for cid in catalog:
        sub = comp_df[comp_df["coin_id"] == cid]
        if sub.empty:
            continue
        is_active = cid == active_coin
        sym = sub["symbol"].iloc[0]
        name = sub["name"].iloc[0]
        coin_color = get_coin_theme(cid)["accent"]
        last_pct = float(sub["pct_change"].iloc[-1])

        fig.add_trace(
            go.Scatter(
                x=sub["timestamp"],
                y=sub["pct_change"],
                mode="lines",
                name=f"{sym} ({last_pct:+.1f}%)",
                line={"color": coin_color, "width": 3.2 if is_active else 1.5},
                opacity=1.0 if is_active else 0.65,
                hovertemplate=(
                    f"<b>{name} ({sym})</b><br>"
                    "%{x|%b %d, %H:%M}<br>"
                    "Return: %{y:+.2f}%<extra></extra>"
                ),
            )
        )

    fig.add_hline(y=0.0, line_dash="dot", line_color="rgba(255,255,255,0.22)")
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#101216",
        plot_bgcolor="#101216",
        title=(
            f"All {len(catalog)} Tracked Coins — {days_window}-Day % Growth Comparison "
            "<span style='font-size:12px; color:#8C96B0;'>(Aligned timeline starting at 0%)</span>"
        ),
        height=380,
        margin={"l": 14, "r": 14, "t": 44, "b": 14},
        yaxis_title="% Change Since Start",
        hovermode="x unified",
        uirevision=f"all_coins_{active_coin}_{days_window}",
        hoverlabel={
            "bgcolor": "#181B22",
            "bordercolor": "rgba(255, 255, 255, 0.16)",
            "font": {"color": "#F9FAFB", "family": "Inter, sans-serif", "size": 12},
        },
        legend={"orientation": "v", "yanchor": "top", "y": 0.99, "xanchor": "left", "x": 1.01, "font": {"size": 11}},
    )
    fig.update_yaxes(gridcolor="rgba(255,255,255,0.07)", griddash="dot", ticksuffix="%")
    fig.update_xaxes(
        showgrid=False,
        nticks=7,
        tickformat="%b %d",
        showspikes=True,
        spikemode="across",
        spikethickness=1,
        spikedash="solid",
        spikecolor="rgba(255, 255, 255, 0.45)",
    )
    return fig


def _anchor_live_chart_df(analyzed_df: pd.DataFrame, current_price: float) -> pd.DataFrame:
    """Update or extend the latest chart point with the live spot price so the graph moves in real time."""
    if analyzed_df.empty or current_price <= 0:
        return analyzed_df
    live_df = analyzed_df.copy()
    last_idx = live_df.index[-1]
    last_ts = pd.to_datetime(live_df.loc[last_idx, "timestamp"], utc=True)
    now_ts = pd.Timestamp.now(tz="UTC")

    if (now_ts - last_ts).total_seconds() >= 900:
        new_row = live_df.loc[last_idx].copy()
        prev_price = float(live_df.loc[last_idx, "close"]) or current_price
        new_row["timestamp"] = now_ts
        new_row["open"] = prev_price
        new_row["close"] = current_price
        new_row["price"] = current_price
        new_row["high"] = max(prev_price, current_price)
        new_row["low"] = min(prev_price, current_price)
        new_row["is_anomaly"] = False
        live_df = pd.concat([live_df, pd.DataFrame([new_row])], ignore_index=True)
    else:
        live_df.loc[last_idx, "price"] = current_price
        live_df.loc[last_idx, "close"] = current_price
        if "high" in live_df.columns:
            live_df.loc[last_idx, "high"] = max(float(live_df.loc[last_idx, "high"]), current_price)
        if "low" in live_df.columns:
            live_df.loc[last_idx, "low"] = min(float(live_df.loc[last_idx, "low"]), current_price)
    return live_df


def _anchor_live_comparison_df(comp_df: pd.DataFrame, overview_df: pd.DataFrame) -> pd.DataFrame:
    """Update the final % change points of the multi-coin comparison chart from live spot prices."""
    if comp_df.empty or overview_df.empty:
        return comp_df
    out = comp_df.copy()
    live_rows = overview_df[overview_df["is_live"] == True] if "is_live" in overview_df.columns else overview_df
    price_map = {str(r["coin_id"]): float(r["current_price"]) for _, r in live_rows.iterrows() if float(r["current_price"] or 0) > 0}
    for cid, live_p in price_map.items():
        sub = out[out["coin_id"] == cid]
        if sub.empty:
            continue
        base_p = float(sub["price"].iloc[0]) or 1.0
        last_i = sub.index[-1]
        out.loc[last_i, "price"] = live_p
        out.loc[last_i, "pct_change"] = ((live_p - base_p) / base_p) * 100.0
    return out


def _render_telemetry_strip(
    coin_id: str,
    days_window: int,
    theme: dict[str, str],
    analyzed_df: pd.DataFrame,
    stats: dict[str, object],
    coin_meta: dict[str, object],
    refresh_live_price: bool = False,
    live_override: tuple[float, float, float] | None = None,
) -> None:
    """Render the 4-column unified telemetry strip with inline 24h SVG sparklines."""
    safe_id = "".join(ch if ch.isalnum() else "_" for ch in coin_id)
    current_price = float(coin_meta["current_price"])
    change_24h = float(coin_meta["change_24h"])
    volume_24h = float(coin_meta["volume_24h"])

    if live_override is not None:
        current_price, change_24h, volume_24h = live_override
    elif refresh_live_price:
        overview_df, ov_source = fetch_market_overview(force_refresh=True)
        if ov_source.startswith("Live"):
            matched = overview_df[overview_df["coin_id"] == coin_id]
            if not matched.empty:
                row = matched.iloc[0]
                current_price = float(row["current_price"])
                change_24h = float(row["change_24h"])
                volume_24h = float(row["volume_24h"])

    delta_cls = "tone-up" if change_24h >= 0 else "tone-down"
    mom = str(stats["momentum"])
    mom_cls = "tone-up" if mom == "Bullish" else "tone-down" if mom == "Bearish" else "tone-warn"
    risk_cls = (
        "tone-down"
        if stats["risk_level"] == "High"
        else "tone-warn"
        if stats["risk_level"] == "Medium"
        else "tone-up"
    )

    df_spark = _anchor_live_chart_df(analyzed_df, current_price) if (refresh_live_price or live_override is not None) else analyzed_df
    spark_price = build_svg_sparkline(df_spark["price"], theme["accent"], f"sp_p_{safe_id}")
    spark_vol = build_svg_sparkline(analyzed_df["volume"], "#818CF8", f"sp_v_{safe_id}")
    spark_rsi = build_svg_sparkline(analyzed_df["rsi"], "#2DD4BF", f"sp_r_{safe_id}")
    spark_anom = build_svg_sparkline(analyzed_df["anomaly_score"], "#F43F5E", f"sp_a_{safe_id}")

    st.markdown(
        f"""
        <div class="telemetry-strip">
          <div class="telemetry-grid">
            <div class="metric-cell">
              <div class="metric-title">Live price</div>
              <div class="metric-row">
                <div>
                  <div class="metric-num">{html.escape(format_usd(current_price))}</div>
                  <div class="metric-delta {delta_cls}">{change_24h:+.2f}% (24h)</div>
                </div>
                {spark_price}
              </div>
            </div>
            <div class="metric-cell">
              <div class="metric-title">24h trading volume</div>
              <div class="metric-row">
                <div>
                  <div class="metric-num">{html.escape(format_compact_usd(volume_24h))}</div>
                  <div class="metric-delta" style="color:#8C96B0;">Vol Z: {stats['latest_volume_zscore']:+.2f}σ</div>
                </div>
                {spark_vol}
              </div>
            </div>
            <div class="metric-cell">
              <div class="metric-title">Momentum & RSI (14)</div>
              <div class="metric-row">
                <div>
                  <div class="metric-num {mom_cls}" style="font-size:1.22rem;">{html.escape(mom)}</div>
                  <div class="metric-delta" style="color:#8C96B0;">RSI {stats['rsi']:.1f} · Price Z {stats['latest_price_zscore']:+.2f}σ</div>
                </div>
                {spark_rsi}
              </div>
            </div>
            <div class="metric-cell-last">
              <div class="metric-title">AI anomaly score & risk</div>
              <div class="metric-row">
                <div>
                  <div class="metric-num">{stats['recent_peak_anomaly_score']:.0f}<span style="font-size:0.9rem; color:#8C96B0;">/100</span></div>
                  <div class="metric-delta {risk_cls}">Risk: {html.escape(str(stats['risk_level']))} · {stats['total_anomalies']} flags ({days_window}d)</div>
                </div>
                {spark_anom}
              </div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _is_loopback_request() -> bool:
    """Allow local disk session restore ONLY on single-user localhost, never on public/cloud hosts."""
    try:
        if os.getenv("STREAMLIT_SHARING_MODE") or os.getenv("STREAMLIT_RUNTIME_ENV"):
            return False
        host = str(st.context.headers.get("host", "")).strip().lower()
        hostname = host.split(":")[0]
        return hostname in {"localhost", "127.0.0.1"}
    except Exception:
        return False


def _sync_cloud_secrets() -> None:
    """Copy top-level Streamlit Cloud secrets into os.environ when deployed without a .env file."""
    try:
        for k, v in st.secrets.items():
            if isinstance(v, (str, int, float, bool)) and k not in os.environ:
                os.environ[k] = str(v)
    except Exception:
        pass


def _render_support_block() -> None:
    """Render Customer Support & Recommendations contact card."""
    st.markdown(
        "<div style='background:rgba(13,16,24,0.88); border:1px solid rgba(148,163,184,0.16); "
        "border-radius:14px; padding:14px 18px; margin-top:14px;'>"
        "  <div style='font-family:Space Grotesk,sans-serif; font-size:0.98rem; font-weight:700; color:#F1F5FF;'>"
        "    💬 Need Help? Customer Support & Recommendations"
        "  </div>"
        "  <div style='font-size:0.84rem; color:#9AA5C2; margin-top:5px; line-height:1.5;'>"
        "    Have questions about login OTP, Pro verification, or want to suggest a feature? Contact us anytime:"
        "    <br>"
        "    📧 Email: <a href='mailto:Himanshuman787@gmail.com' style='color:#2DD4BF; font-weight:600; text-decoration:none;'>Himanshuman787@gmail.com</a>"
        "    &nbsp;&nbsp;|&nbsp;&nbsp;"
        "    ✈️ Telegram: <a href='https://t.me/Himanshu_Saini111' target='_blank' style='color:#818CF8; font-weight:600; text-decoration:none;'>@Himanshu_Saini111</a>"
        "  </div>"
        "</div>",
        unsafe_allow_html=True,
    )


@contextmanager
def _lottie_loader(
    message: str = "Hang tight, we are loading your preferences!",
    compact: bool = False,
):
    """Display the custom Lottie animation + caption while an operation loads, then clear it."""
    slot = st.empty()
    height_px = 164 if compact else 208
    with slot:
        components.html(build_lottie_loader_html(message=message, compact=compact), height=height_px)
    try:
        yield
    finally:
        slot.empty()


@contextmanager
def _ai_thinking_loader():
    """Display the dedicated 'Thinking...' animation exclusively while the Ask bot generates a reply."""
    slot = st.empty()
    slot.markdown(build_ai_thinking_html(), unsafe_allow_html=True)
    try:
        yield
    finally:
        slot.empty()


def _get_browser_cookie_session() -> str:
    """Read this browser's private cw_session cookie safely across closed tabs & restarts."""
    try:
        val = st.context.cookies.get("cw_session", "")
        return unquote(str(val or "")).strip()
    except Exception:
        return ""


_SESSION_BRIDGE_HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  html, body { margin: 0; padding: 0; height: 0; overflow: hidden; background: transparent; }
</style>
</head>
<body>
<script>
(function() {
  function sendMsg(type, data) {
    var payload = Object.assign({ isStreamlitMessage: true, type: type }, data || {});
    window.parent.postMessage(payload, "*");
  }

  function readCookieFrom(doc, name) {
    try {
      var pairs = (doc.cookie || "").split(";");
      for (var i = 0; i < pairs.length; i++) {
        var part = pairs[i].trim();
        if (part.indexOf(name + "=") === 0) {
          return decodeURIComponent(part.slice(name.length + 1));
        }
      }
    } catch (e) {}
    return "";
  }

  function readToken() {
    var tok = "";
    try { tok = window.localStorage.getItem("cw_session") || ""; } catch (e) {}
    if (!tok) tok = readCookieFrom(document, "cw_session");
    if (!tok) {
      try { tok = window.parent.localStorage.getItem("cw_session") || ""; } catch (e) {}
    }
    if (!tok) {
      try { tok = readCookieFrom(window.parent.document, "cw_session"); } catch (e) {}
    }
    return (tok || "").trim();
  }

  function readVaults() {
    var raw = "";
    try { raw = window.localStorage.getItem("cw_account_vaults") || ""; } catch (e) {}
    if (!raw) {
      try { raw = window.parent.localStorage.getItem("cw_account_vaults") || ""; } catch (e) {}
    }
    try {
      var parsed = raw ? JSON.parse(raw) : {};
      return (parsed && typeof parsed === "object") ? parsed : {};
    } catch (e) {
      return {};
    }
  }

  function writeVault(uname, vtok) {
    if (!uname || !vtok) return;
    var map = readVaults();
    map[String(uname).toLowerCase()] = String(vtok);
    var jsonStr = JSON.stringify(map);
    try { window.localStorage.setItem("cw_account_vaults", jsonStr); } catch (e) {}
    try { window.parent.localStorage.setItem("cw_account_vaults", jsonStr); } catch (e) {}
  }

  function writeToken(tok) {
    var attrs = "; path=/; max-age=2592000; SameSite=Lax" + (window.location.protocol === "https:" ? "; Secure" : "");
    var encoded = encodeURIComponent(tok);
    try { window.localStorage.setItem("cw_session", tok); } catch (e) {}
    try { document.cookie = "cw_session=" + encoded + attrs; } catch (e) {}
    try { window.parent.localStorage.setItem("cw_session", tok); } catch (e) {}
    try { window.parent.document.cookie = "cw_session=" + encoded + attrs; } catch (e) {}
  }

  function clearToken() {
    var expired = "; path=/; max-age=0; SameSite=Lax" + (window.location.protocol === "https:" ? "; Secure" : "");
    try { window.localStorage.removeItem("cw_session"); } catch (e) {}
    try { window.sessionStorage.removeItem("cw_bridge_sent"); } catch (e) {}
    try { window.sessionStorage.removeItem("cw_vaults_sent"); } catch (e) {}
    try { document.cookie = "cw_session=" + expired; } catch (e) {}
    try { window.parent.localStorage.removeItem("cw_session"); } catch (e) {}
    try { window.parent.sessionStorage.removeItem("cw_bridge_sent"); } catch (e) {}
    try { window.parent.sessionStorage.removeItem("cw_vaults_sent"); } catch (e) {}
    try { window.parent.document.cookie = "cw_session=" + expired; } catch (e) {}
  }

  var lastEmittedKey = "";
  window.addEventListener("message", function(event) {
    if (!event.data || event.data.type !== "streamlit:render") return;
    var args = event.data.args || {};
    var action = args.action || "read";

    if (action === "clear") {
      clearToken();
      lastEmittedKey = "";
      sendMsg("streamlit:setFrameHeight", { height: 0 });
      return;
    }

    if (action === "save") {
      if (args.token) writeToken(String(args.token));
      if (args.vault_user && args.vault_token) {
        writeVault(String(args.vault_user), String(args.vault_token));
      }
      try { window.sessionStorage.removeItem("cw_bridge_sent"); } catch (e) {}
      lastEmittedKey = String(args.token || "");
      var savedVaults = readVaults();
      var savedVaultsStr = JSON.stringify(savedVaults);
      var sentV = "";
      try { sentV = window.sessionStorage.getItem("cw_vaults_sent") || ""; } catch (e) {}
      if (Object.keys(savedVaults).length > 0 && savedVaultsStr !== sentV) {
        try { window.sessionStorage.setItem("cw_vaults_sent", savedVaultsStr); } catch (e) {}
        sendMsg("streamlit:setComponentValue", { value: { token: "", vaults: savedVaults }, dataType: "json" });
      }
      sendMsg("streamlit:setFrameHeight", { height: 0 });
      return;
    }

    if (action === "read") {
      var saved = readToken();
      var vaults = readVaults();
      var vaultsStr = JSON.stringify(vaults);
      var hasVaults = Object.keys(vaults).length > 0;
      var emitKey = saved + "|" + vaultsStr;
      var sentTok = "";
      var sentVaults = "";
      try {
        sentTok = window.sessionStorage.getItem("cw_bridge_sent") || "";
        sentVaults = window.sessionStorage.getItem("cw_vaults_sent") || "";
      } catch (e) {}
      var needTok = Boolean(saved && saved !== sentTok);
      var needVaults = Boolean(hasVaults && vaultsStr !== sentVaults);
      if ((needTok || needVaults) && emitKey !== lastEmittedKey) {
        lastEmittedKey = emitKey;
        try {
          if (saved) window.sessionStorage.setItem("cw_bridge_sent", saved);
          if (hasVaults) window.sessionStorage.setItem("cw_vaults_sent", vaultsStr);
        } catch (e) {}
        sendMsg("streamlit:setComponentValue", { value: { token: saved, vaults: vaults }, dataType: "json" });
      }
      sendMsg("streamlit:setFrameHeight", { height: 0 });
    }
  });

  sendMsg("streamlit:componentReady", { apiVersion: 1 });
  sendMsg("streamlit:setFrameHeight", { height: 0 });
})();
</script>
</body>
</html>
"""


@st.cache_resource
def _get_session_bridge_component():
    """Serve a real same-origin bidirectional component so cookies & localStorage never hit srcdoc restrictions."""
    candidates = [
        Path(__file__).with_name("_cw_session_bridge"),
        Path(tempfile.gettempdir()) / "_cw_session_bridge",
    ]
    for target_dir in candidates:
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            idx = target_dir / "index.html"
            if not idx.exists() or idx.read_text(encoding="utf-8") != _SESSION_BRIDGE_HTML:
                idx.write_text(_SESSION_BRIDGE_HTML, encoding="utf-8")
            return components.declare_component("cw_session_bridge", path=str(target_dir))
        except Exception:
            continue
    return None


def _run_session_bridge(
    action: str,
    token: str = "",
    vault_user: str = "",
    vault_token: str = "",
) -> str:
    """Invoke the same-origin session bridge, cache account vaults, and return any restored token."""
    bridge = _get_session_bridge_component()
    if bridge is None:
        return ""
    with st.container(key="cw_bridge_slot"):
        val = bridge(
            action=action,
            token=token,
            vault_user=vault_user,
            vault_token=vault_token,
            key="cw_session_bridge",
            default=None,
        )
    if isinstance(val, dict):
        vaults = val.get("vaults")
        if isinstance(vaults, dict) and vaults:
            merged = dict(st.session_state.get("cw_vault_map") or {})
            for k, v in vaults.items():
                if k and v:
                    merged[str(k).lower()] = str(v)
            st.session_state["cw_vault_map"] = merged
        return str(val.get("token") or "").strip()
    return ""


def _perform_sign_out(user: dict[str, object] | None) -> None:
    """Clear active user session cleanly while keeping signed account vault intact for re-login."""
    if user and user.get("username"):
        # Snapshot vault before clearing session so Sign In restores full Pro/custom data even after server wipes
        vmap = dict(st.session_state.get("cw_vault_map") or {})
        uname_out = str(user["username"]).strip().lower()
        existing_vtok = str(vmap.get(uname_out) or "")
        vmap[uname_out] = issue_account_vault_token(user, existing_vault_token=existing_vtok)
        st.session_state["cw_vault_map"] = vmap
        sign_out_user(str(user["username"]))
    st.session_state["current_user"] = None
    for k in (
        "last_instant_summary",
        "show_watchlist_prompt",
        "show_add_currency_dialog",
        "pending_otp",
        "pending_selected_coin",
        "cw_session_bridge",
        "cw_rejected_bridge_tok",
    ):
        st.session_state.pop(k, None)
    for k in [k for k in list(st.session_state.keys()) if str(k).startswith(("pro_anim_select_", "pro_bio_input_"))]:
        st.session_state.pop(k, None)
    st.session_state["cw_clear_browser_session"] = True
    st.query_params.pop("session", None)
    st.rerun()


def _render_auth_page() -> None:
    """Render the dedicated minimal-animation Sign In / Sign Up & Pro Showcase screen."""
    if st.session_state.pop("play_sparkle", False):
        components.html(build_sparkle_burst_html(), height=58)

    top_l, top_r = st.columns([0.22, 0.78])
    if top_l.button("← Back to Dashboard", use_container_width=True):
        st.session_state["view_mode"] = "dashboard"
        st.rerun()

    existing_user = st.session_state.get("current_user")
    if existing_user:
        st.markdown(f"## Signed in as {html.escape(str(existing_user['display_name']))}")
        st.markdown(build_animated_profile_html(existing_user, PROFILE_ANIMATIONS), unsafe_allow_html=True)
        st.write("")
        c_d, c_o = st.columns(2)
        if c_d.button("Go to Dashboard", key="auth_already_dash", type="primary", use_container_width=True):
            st.session_state["view_mode"] = "dashboard"
            st.rerun()
        if c_o.button("Sign Out", key="auth_already_signout", use_container_width=True):
            _perform_sign_out(existing_user)
        return

    st.markdown("## Sign In / Create Watcher Account")
    st.caption(
        "Free accounts include coin-specific Telegram spike & drop tracking updates. "
        "AI 1h–12h predictions & custom animated profiles require the $9.99/mo Pro upgrade."
    )

    auth_col, pro_col = st.columns([0.52, 0.48], gap="large")

    with auth_col:
        with st.container(border=True):
            pending_otp = st.session_state.get("pending_otp")

            if not pending_otp:
                st.info(
                    f"**Before signing in (Required):** Open [{TELEGRAM_BOT_USERNAME}]({TELEGRAM_BOT_URL}) in Telegram and send **`/start`** first so the bot can deliver your 6-digit login code and price alerts with zero issues."
                )
                mode_tab = st.radio(
                    "Account Action",
                    ["Create Account (Sign Up)", "Sign In"],
                    horizontal=True,
                    label_visibility="collapsed",
                )
                is_signup = "Create" in mode_tab
                with st.form("dedicated_auth_form", clear_on_submit=False):
                    u_name = st.text_input("Username", placeholder="e.g., alex")
                    u_tg = st.text_input(
                        "Telegram Username",
                        placeholder="e.g., @alex_crypto",
                        help=f"Make sure you already sent /start to {TELEGRAM_BOT_USERNAME} on Telegram.",
                    )
                    st.caption(
                        f"Already sent `/start` to [{TELEGRAM_BOT_USERNAME}]({TELEGRAM_BOT_URL})? Enter your `@username` above."
                    )
                    u_pin = st.text_input("PIN / Password", type="password", placeholder="Minimum 3 characters")

                    with st.expander("Terms of Service, Privacy Policy & Risk Disclosures (12 Clauses)", expanded=False):
                        st.markdown(LEGAL_POLICIES_TEXT)

                    agreed = st.checkbox(
                        "I agree to the Terms of Service, Privacy Policy, and Risk Disclosures",
                        value=False,
                    )

                    submitted = st.form_submit_button(
                        "Send Telegram Login Code",
                        type="primary",
                        use_container_width=True,
                    )

                    if submitted:
                        if not agreed:
                            st.error("Please agree to the Terms of Service and Risk Disclosures to continue.")
                        else:
                            ok_cred, cred_msg = validate_credentials_before_otp(
                                u_name,
                                u_pin,
                                u_tg,
                                is_signup=is_signup,
                                vault_tokens=st.session_state.get("cw_vault_map"),
                            )
                            if not ok_cred:
                                st.error(cred_msg)
                            else:
                                load_dotenv(override=True)
                                with _lottie_loader(compact=True):
                                    otp_info = generate_and_send_telegram_code(u_tg)
                                st.session_state["pending_otp"] = {
                                    "username": u_name.strip(),
                                    "pin": u_pin.strip(),
                                    "telegram_username": otp_info["telegram_username"],
                                    "chat_id": otp_info.get("chat_id"),
                                    "code": otp_info["code"],
                                    "expires_at": otp_info["expires_at"],
                                    "delivered_real": otp_info["delivered_real"],
                                    "delivery_note": otp_info["delivery_note"],
                                }
                                st.rerun()
            else:
                st.markdown(f"**Telegram Verification for `{pending_otp['telegram_username']}`**")
                if pending_otp["delivered_real"]:
                    st.success(pending_otp["delivery_note"])
                else:
                    st.warning(pending_otp["delivery_note"])
                    has_bot_token = bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip())
                    if not has_bot_token:
                        st.markdown(
                            f"<div class='tg-shell' style='margin:8px 0 12px 0;'>"
                            f"  <div class='tg-topbar'>"
                            f"    <div class='tg-bot-id'><span class='tg-avatar'>AI</span>"
                            f"    <span class='tg-bot-name'>{html.escape(TELEGRAM_BOT_USERNAME)} → {html.escape(pending_otp['telegram_username'])}</span></div>"
                            f"    <span style='font-size:0.72rem; color:#2DD4BF;'>LOGIN OTP</span>"
                            f"  </div>"
                            f"  <div class='tg-bubble'>"
                            f"    <b>🔐 Telegram Login Verification</b>\n\n"
                            f"    Your 6-digit login code is: <b style='font-size:1.15rem; color:#FFFFFF; letter-spacing:2px;'>{html.escape(pending_otp['code'])}</b>\n"
                            f"    Expires in 5 minutes."
                            f"  </div>"
                            f"</div>",
                            unsafe_allow_html=True,
                        )

                with st.form("otp_verify_form", clear_on_submit=False):
                    entered_code = st.text_input(
                        "Enter 6-Digit Telegram Verification Code",
                        placeholder="e.g., 482913",
                        max_chars=6,
                    )
                    verify_otp_btn = st.form_submit_button(
                        "Verify Code & Sign In",
                        type="primary",
                        use_container_width=True,
                    )
                    if verify_otp_btn:
                        if time.time() > float(pending_otp["expires_at"]):
                            st.error("This login code expired. Click Resend Code below.")
                        elif entered_code.strip() != pending_otp["code"]:
                            st.error("Incorrect verification code. Please check Telegram and try again.")
                        else:
                            ok, msg, loaded_user = sign_in_or_register(
                                pending_otp["username"],
                                pending_otp["pin"],
                                pending_otp["telegram_username"],
                                chat_id=pending_otp.get("chat_id"),
                                vault_tokens=st.session_state.get("cw_vault_map"),
                            )
                            if ok and loaded_user:
                                st.session_state.pop("pending_otp", None)
                                st.session_state["current_user"] = loaded_user
                                if loaded_user.get("session_token"):
                                    st.query_params["session"] = str(loaded_user["session_token"])
                                    if _is_loopback_request():
                                        save_active_local_session(
                                            str(loaded_user["username"]),
                                            str(loaded_user["session_token"]),
                                        )
                                st.session_state["show_watchlist_prompt"] = True
                                st.session_state["view_mode"] = "dashboard"
                                st.toast(f"Telegram verified! {msg}", icon="✅")
                                st.rerun()
                            else:
                                st.error(msg)

                c_res, c_back = st.columns(2)
                if c_res.button("Resend Code", use_container_width=True):
                    load_dotenv(override=True)
                    otp_info = generate_and_send_telegram_code(pending_otp["telegram_username"])
                    pending_otp.update(otp_info)
                    st.session_state["pending_otp"] = pending_otp
                    st.rerun()
                if c_back.button("Edit Account Details", use_container_width=True):
                    st.session_state.pop("pending_otp", None)
                    st.rerun()

            st.markdown(
                "<div style='font-size:0.72rem; color:#6B7794; line-height:1.45; margin-top:8px;'>"
                "Fine print: All AI anomaly alerts, trend labels, and 1h/2h/6h/12h outlooks are probabilistic "
                "predictions generated for educational demonstration only — <b>not financial, investment, or trading advice</b>. "
                "The $9.99/mo Pro plan is a local showcase simulation with no real charges."
                "</div>",
                unsafe_allow_html=True,
            )

    with pro_col:
        with st.container(border=True):
            st.markdown("### 💎 Crypto Watcher Pro — `$9.99 / month` *(Demo)*")
            st.caption("Built to stand out at the school showcase — calm preview of Pro capabilities:")
            st.markdown(
                """
                - **🔮 AI Short-Horizon Predictions (`1h / 2h / 6h / 12h`) + Telegram `/predict [1-12]`**  
                  Probabilistic rise/fall outlook phrased in plain English (*"Highly likely chance to rise/dip"*) with confidence `%`, price range, and Pro-only `/predict` (e.g. `/predict 1` to `/predict 12`, 3h cooldown).
                - **📊 Watch Up to 12 Coins (vs. 4 on Standard)**  
                  Standard accounts track up to **4 coins**; Pro unlocks watching, Telegram alerts, and AI predictions for **up to 12 coins** at once!
                - **🎨 Custom Animated Profile Frames (Pro-Only)**  
                  Exclusive glowing profile badges (**Aurora Halo**, **Solar Orbit**, **Crimson Pulse**, **Lunar Frost**) with custom bio.
                - **📲 Automated Watchlist Telegram Alerts**  
                  Monitors **only the coins you pick** and triggers instant alerts on major spikes, drops, or AI anomalies.
                - **🔍 Whale & Live Catalyst Breakdown**  
                  Automatic plain-English explanation of why a coin suddenly surged or dropped.
                """
            )
            st.divider()
            st.markdown("**Included Pro Profile Frame Themes**")
            p_cols = st.columns(2)
            for idx, (k, style) in enumerate(PROFILE_ANIMATIONS.items()):
                p_cols[idx % 2].markdown(
                    f"<div style='background:rgba(13,16,24,0.85); border:1px solid rgba(148,163,184,0.16); "
                    f"border-radius:10px; padding:8px 10px; margin-bottom:8px;'>"
                    f"  <span style='display:inline-block; width:9px; height:9px; border-radius:50%; "
                    f"  background:linear-gradient(135deg,{style['colors']}); margin-right:6px;'></span>"
                    f"  <b style='font-size:0.84rem; color:#ECEFF7;'>{html.escape(style['name'])}</b><br>"
                    f"  <span style='font-size:0.74rem; color:#8C96B0;'>{html.escape(style['desc'])}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

    _render_support_block()


def _render_account_alerts_and_pro_section(coin_meta: dict[str, object], stats: dict[str, object]) -> None:
    """Render signed-in Watchlist Automation, Telegram Alerts & Pro Profile Studio."""
    user = st.session_state.get("current_user")
    st.markdown("---")

    if not user:
        c_info, c_btn = st.columns([0.72, 0.28])
        c_info.markdown(
            "### 📲 Personalized Telegram Alerts & Pro Features\n"
            "Sign in with your Telegram username to automate spike/drop alerts **only for your chosen coins** "
            "and unlock Pro `$9.99/mo` demo forecasts + custom animated profiles."
        )
        if c_btn.button("Sign In / Sign Up", key="bottom_signin_btn", type="primary", use_container_width=True):
            st.session_state["view_mode"] = "auth"
            st.session_state["play_sparkle"] = True
            st.rerun()
        return

    st.markdown("### 👤 Your Profile, Automated Telegram Watchlist & Pro Studio")
    col_profile, col_alerts = st.columns([0.46, 0.54], gap="large")

    with col_profile:
        if not user.get("is_pro"):
            with st.container(border=True):
                st.markdown("**💎 Upgrade to Crypto Watcher Pro — `$9.99 / month`**")
                st.markdown(
                    f"- Free accounts include **up to {FREE_WATCH_LIMIT} coins** & Telegram spike/drop alerts\n"
                    f"- Pro unlocks **Watch Up to {PRO_WATCH_LIMIT} Coins**, **AI 1h–12h Predictions + `/predict`**, & **Custom Animated Profiles**"
                )
                if st.button("Proceed to Payment ($9.99/mo)", key="acct_go_upgrade", type="primary", use_container_width=True):
                    st.session_state["view_mode"] = "upgrade"
                    st.rerun()
        else:
            if user.get("payment_method"):
                st.caption(f"Billing method: **{user['payment_method']}** · $9.99/mo (Demo)")
            with st.expander("🎨 Custom Animated Profile Studio (Pro Unlocked)", expanded=True):
                anim_keys = list(PROFILE_ANIMATIONS.keys())
                cur_anim = str(user.get("profile_anim") or "aurora_halo")
                if cur_anim not in anim_keys:
                    cur_anim = anim_keys[0]

                select_key = f"pro_anim_select_{user['username']}"
                if st.session_state.get(select_key) not in anim_keys:
                    st.session_state[select_key] = cur_anim

                chosen_anim = st.selectbox(
                    "Animated Ring Style",
                    options=anim_keys,
                    key=select_key,
                    format_func=lambda k: f"{PROFILE_ANIMATIONS[k]['name']} — {PROFILE_ANIMATIONS[k]['desc']}",
                )
                if chosen_anim != cur_anim:
                    updated = update_user_preferences(
                        str(user["username"]),
                        {"profile_anim": chosen_anim},
                    )
                    if updated:
                        st.session_state["current_user"] = updated
                        st.toast(
                            f"Animated ring updated to {PROFILE_ANIMATIONS[chosen_anim]['name']}!",
                            icon="✨",
                        )
                        st.rerun()

                bio_input = st.text_input(
                    "Profile Tagline",
                    value=user.get("profile_bio", "Crypto Showcase Explorer"),
                    key=f"pro_bio_input_{user['username']}",
                )
                c_save, c_cancel = st.columns(2)
                if c_save.button("Save Profile", key="save_pro_profile_btn", type="primary", use_container_width=True):
                    updated = update_user_preferences(
                        str(user["username"]),
                        {"profile_anim": chosen_anim, "profile_bio": bio_input.strip() or "Pro Member"},
                    )
                    if updated:
                        st.session_state["current_user"] = updated
                        st.toast("Profile saved!", icon="✅")
                        st.rerun()
                if c_cancel.button("Switch to Free Plan", use_container_width=True):
                    trimmed = list(user.get("watched_coins", ["bitcoin"]))[:FREE_WATCH_LIMIT] or ["bitcoin"]
                    updated = update_user_preferences(
                        str(user["username"]),
                        {"is_pro": False, "watched_coins": trimmed},
                    )
                    if updated:
                        st.session_state["current_user"] = updated
                        st.rerun()

        if st.button("Sign Out", use_container_width=True):
            _perform_sign_out(user)

    with col_alerts:
        st.markdown(f"**📲 Automated Telegram Spike & Drop Alerts → `{user['telegram_username']}`**")
        coin_options = get_coin_options(custom_coins=dict(user.get("custom_coins") or {}))
        all_ids = [cid for cid, _ in coin_options]
        labels = {cid: lbl for cid, lbl in coin_options}
        watch_limit = get_user_watch_limit(user)

        selected_watch = st.multiselect(
            f"Choose 1 to {watch_limit} coins for automated Telegram alerts",
            options=all_ids,
            default=[c for c in user.get("watched_coins", ["bitcoin", "solana"]) if c in all_ids][:watch_limit],
            max_selections=watch_limit,
            format_func=lambda cid: labels[cid],
        )
        if not user.get("is_pro"):
            st.caption(
                f"Standard plan limit: **up to {FREE_WATCH_LIMIT} coins**. "
                f"Upgrade to **Pro ($9.99/mo)** to watch and get alerts on **up to {PRO_WATCH_LIMIT} coins**!"
            )
        col_t, col_e = st.columns([0.65, 0.35])
        thresh = col_t.slider(
            "Major Spike / Drop Threshold (%)",
            min_value=1.0,
            max_value=10.0,
            value=float(user.get("spike_threshold_pct", 3.0)),
            step=0.5,
        )
        auto_on = col_e.toggle("Automation ON", value=bool(user.get("auto_alerts_enabled", True)))

        c_save_w, c_inst_w = st.columns(2)
        if c_save_w.button(f"Save Watchlist (1–{watch_limit})", use_container_width=True):
            if not selected_watch:
                st.error(f"Please select at least 1 coin (up to {watch_limit} max).")
            else:
                updated = update_user_preferences(
                    user["username"],
                    {
                        "watched_coins": selected_watch[:watch_limit],
                        "spike_threshold_pct": thresh,
                        "auto_alerts_enabled": auto_on,
                    },
                )
                if updated:
                    st.session_state["current_user"] = updated
                    user = updated
                    st.toast("Watchlist saved! Scanning your selected coins...", icon="✅")

        if c_inst_w.button("Send Instant Spike Scan", type="primary", use_container_width=True):
            if not selected_watch:
                st.error("Please select at least 1 coin first.")
            else:
                updated = update_user_preferences(
                    user["username"],
                    {
                        "watched_coins": selected_watch[:watch_limit],
                        "spike_threshold_pct": thresh,
                        "auto_alerts_enabled": auto_on,
                    },
                )
                if updated:
                    st.session_state["current_user"] = updated
                    user = updated
                    with _lottie_loader(compact=True):
                        sent_real, summary_txt = send_instant_watchlist_summary(updated)
                    st.session_state["last_instant_summary"] = (sent_real, summary_txt)
                    st.toast(
                        "Instant spike update sent to Telegram!" if sent_real else "Instant spike summary ready!",
                        icon="📡",
                    )

        if st.session_state.get("last_instant_summary"):
            s_real, s_txt = st.session_state["last_instant_summary"]
            st.caption("Delivered to Telegram" if s_real else "Instant Watchlist Preview")
            st.code(s_txt, language="text")

        triggered_alerts = evaluate_watched_coin_alerts(user)
        now_str = datetime.now(timezone.utc).strftime("%H:%M UTC")
        if not selected_watch:
            st.info("Select at least one coin above to enable automated Telegram alerts.")
        elif not user.get("auto_alerts_enabled", True):
            st.caption("Alert automation is currently paused.")
        elif triggered_alerts:
            for al in triggered_alerts:
                badge = "🚀 MAJOR SPIKE" if al["direction"] == "SPIKE" else "🚨 MAJOR DROP"
                msg_body = (
                    f"To: {al['telegram_to']}\n"
                    f"Coin: {al['name']} ({al['symbol']}) — ONLY from your watchlist\n"
                    f"Price: {format_usd(al['price'])} | 24h: {al['change_24h']:+.2f}% | 1h: {al['last_1h']:+.2f}%\n"
                    f"AI Anomaly Score: {al['anomaly_score']:.0f}/100\n"
                    f"Driver: {al['reason']}"
                )
                st.markdown(
                    f"<div class='tg-shell' style='margin-bottom:10px;'>"
                    f"  <div class='tg-topbar'>"
                    f"    <div class='tg-bot-id'><span class='tg-avatar'>AI</span>"
                    f"    <span class='tg-bot-name'>{html.escape(TELEGRAM_BOT_USERNAME)} → {html.escape(al['telegram_to'])}</span></div>"
                    f"    <span style='font-size:0.74rem; color:#FB7185; font-weight:600;'>{'SENT TO TELEGRAM' if al.get('sent_real') else 'AUTO PREVIEW'}</span>"
                    f"  </div>"
                    f"  <div class='tg-bubble tg-bubble-alert'><b>{badge} — {html.escape(al['symbol'])}</b>\n\n{html.escape(msg_body)}</div>"
                    f"  <div class='tg-time'>Automated Watchlist Trigger • {now_str} ✓✓</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            active_cat = get_active_catalog()
            watched_syms = ", ".join(active_cat[c]["symbol"] for c in selected_watch if c in active_cat)
            st.markdown(
                f"<div class='tg-shell'>"
                f"  <div class='tg-topbar'>"
                f"    <div class='tg-bot-id'><span class='tg-avatar'>AI</span>"
                f"    <span class='tg-bot-name'>{html.escape(TELEGRAM_BOT_USERNAME)} → {html.escape(user['telegram_username'])}</span></div>"
                f"    <span style='font-size:0.74rem; color:#2DD4BF;'>MONITORING</span>"
                f"  </div>"
                f"  <div class='tg-bubble'>Watching ONLY your selected coins: <b>{html.escape(watched_syms)}</b>.\n"
                f"No moves exceed ±{thresh:.1f}% or high AI anomaly right now.</div>"
                f"  <div class='tg-time'>Active Scan • {now_str}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )


def _render_custom_currency_manager(
    user: dict[str, object] | None,
    key_prefix: str = "inline",
    in_dialog: bool = False,
) -> None:
    """Shared UI to add popular or searched extra currencies beyond the 12 coins and save to profile."""
    if not user:
        c_msg, c_btn = st.columns([0.72, 0.28])
        c_msg.markdown(
            "Sign in to search and save **any extra cryptocurrency** (e.g., `SUI`, `PEPE`, `SHIB`, `XLM`, `KAS`, or live CoinGecko search) to your profile."
        )
        if c_btn.button("Sign In to Add Coins", key=f"{key_prefix}_custom_signin", type="primary", use_container_width=True):
            st.session_state["show_add_currency_dialog"] = False
            st.session_state["view_mode"] = "auth"
            st.session_state["play_sparkle"] = True
            st.rerun()
        return

    saved_custom: dict[str, dict[str, str]] = dict(user.get("custom_coins") or {})
    col_pick, col_saved = st.columns([0.55, 0.45], gap="large")

    with col_pick:
        with st.container(border=True):
            st.markdown("**1. Quick Add Popular Extra Currencies**")
            extra_ids = [cid for cid in POPULAR_EXTRA_COINS if cid not in saved_custom]
            if extra_ids:
                chosen_extra = st.selectbox(
                    "Popular Extra Currencies",
                    options=extra_ids,
                    format_func=lambda cid: f"{POPULAR_EXTRA_COINS[cid]['name']} ({POPULAR_EXTRA_COINS[cid]['symbol']})",
                    key=f"{key_prefix}_popular_extra_select",
                )
                if st.button("Add to My Profile", key=f"{key_prefix}_add_popular_btn", type="primary", use_container_width=True):
                    info = POPULAR_EXTRA_COINS[chosen_extra]
                    updated = add_custom_coin_to_user(
                        str(user["username"]),
                        chosen_extra,
                        info["name"],
                        info["symbol"],
                    )
                    if updated:
                        st.session_state["current_user"] = updated
                        st.session_state["pending_selected_coin"] = chosen_extra
                        if in_dialog:
                            st.session_state["show_add_currency_dialog"] = False
                        st.toast(f"Added {info['name']} ({info['symbol']}) to your profile!", icon="✅")
                        st.rerun()
            else:
                st.caption("All popular quick-pick currencies are already saved to your profile.")

            st.divider()
            st.markdown("**2. Search Any Currency (Live CoinGecko)**")
            search_q = st.text_input(
                "Search coin name or symbol",
                placeholder="e.g., render, kaspa, injective, bonk...",
                key=f"{key_prefix}_custom_coin_search_input",
            )
            if search_q.strip():
                matches = search_public_coins(search_q.strip(), limit=6)
                if matches:
                    for item in matches:
                        cid, cname, csym = item["coin_id"], item["name"], item["symbol"]
                        r_lbl, r_btn = st.columns([0.72, 0.28])
                        r_lbl.markdown(f"**{html.escape(cname)}** (`{html.escape(csym)}`)")
                        already = cid in saved_custom or cid in MAINSTREAM_COINS
                        if r_btn.button(
                            "Saved" if already else "+ Add",
                            key=f"{key_prefix}_add_search_{cid}",
                            disabled=already,
                            use_container_width=True,
                        ):
                            try:
                                updated = add_custom_coin_to_user(str(user["username"]), cid, cname, csym)
                                if updated:
                                    st.session_state["current_user"] = updated
                                    st.session_state["pending_selected_coin"] = cid
                                    if in_dialog:
                                        st.session_state["show_add_currency_dialog"] = False
                                    st.toast(f"Added {cname} ({csym}) to your profile!", icon="✅")
                                    st.rerun()
                                else:
                                    st.warning(f"Could not save {cname} ({csym}). Please try again.")
                            except Exception as exc:
                                st.error(f"Could not add {cname}: {type(exc).__name__}")
                else:
                    st.caption("No matching coins found. Try another name or ticker.")

    with col_saved:
        with st.container(border=True):
            st.markdown(f"**Saved Custom Currencies in Your Profile ({len(saved_custom)})**")
            if not saved_custom:
                st.caption(
                    "No extra currencies saved yet. Add one on the left and it will appear in your coin switcher, "
                    "charts, AI Analyst, and Telegram watchlist!"
                )
            else:
                for cid, meta in saved_custom.items():
                    cname = str(meta.get("name", cid))
                    csym = str(meta.get("symbol", cid[:4].upper()))
                    c_name, c_view, c_del = st.columns([0.52, 0.24, 0.24])
                    c_name.markdown(f"🪙 **{html.escape(cname)}** (`{html.escape(csym)}`)")
                    if c_view.button("Watch", key=f"{key_prefix}_view_custom_{cid}", use_container_width=True):
                        st.session_state["pending_selected_coin"] = cid
                        if in_dialog:
                            st.session_state["show_add_currency_dialog"] = False
                        st.rerun()
                    if c_del.button("Remove", key=f"{key_prefix}_del_custom_{cid}", use_container_width=True):
                        updated = remove_custom_coin_from_user(str(user["username"]), cid)
                        if updated:
                            st.session_state["current_user"] = updated
                            if st.session_state.get("selected_coin") == cid:
                                st.session_state["pending_selected_coin"] = "bitcoin"
                            st.rerun()


def _render_add_currency_dialog(user: dict[str, object] | None) -> None:
    """Modal popup triggered from the top '+ Coin' button or sidebar 'Add Other Currencies'."""
    if hasattr(st, "dialog"):
        @st.dialog("➕ Add & Watch Other Currencies", width="large")
        def _currency_dialog() -> None:
            _render_custom_currency_manager(user, key_prefix="dlg", in_dialog=True)
            if st.button("Close", key="dlg_close_custom_btn"):
                st.session_state["show_add_currency_dialog"] = False
                st.rerun()

        _currency_dialog()
    else:
        with st.container(border=True):
            st.markdown("#### ➕ Add & Watch Other Currencies")
            _render_custom_currency_manager(user, key_prefix="dlg", in_dialog=True)


def _render_custom_currencies_section(user: dict[str, object] | None) -> None:
    """Inline section allowing signed-in users to add currencies beyond the 12 mainstream coins."""
    st.markdown("---")
    st.markdown("### ➕ Add Other Currencies Beyond the 12")
    _render_custom_currency_manager(user, key_prefix="inline", in_dialog=False)


def _render_upgrade_page() -> None:
    """Render the dedicated Pro Upgrade page with aesthetic pricing at the top & clear benefits."""
    user = st.session_state.get("current_user")

    top_l, _ = st.columns([0.22, 0.78])
    if top_l.button("← Back to Dashboard", key="upg_back_btn", use_container_width=True):
        st.session_state["view_mode"] = "dashboard"
        st.rerun()

    # Hero Price & Aesthetic Typography at the Top
    st.markdown(
        """
        <div style="text-align:center; padding:26px 18px 22px 18px; margin:8px 0 22px 0;
                    background:radial-gradient(circle at 50% 0%, rgba(129, 140, 248, 0.16), rgba(11, 14, 24, 0.94) 65%);
                    border:1px solid rgba(255, 255, 255, 0.12); border-radius:22px;">
          <div style="font-family:'JetBrains Mono',monospace; font-size:0.78rem; letter-spacing:0.14em;
                      text-transform:uppercase; color:#A5B4FC; margin-bottom:10px;">
            Crypto Watcher Pro Membership
          </div>
          <div style="font-family:'Space Grotesk',sans-serif; font-size:clamp(2.8rem, 6vw, 4.4rem);
                      font-weight:700; letter-spacing:-0.04em; color:#FFFFFF; line-height:1;">
            $9.99<span style="font-size:1.15rem; font-weight:500; color:#9CA3AF; letter-spacing:0;"> / month</span>
          </div>
          <div style="font-family:'Inter',sans-serif; font-size:1.02rem; color:#CBD5E1; margin-top:12px;">
            Unlock short-horizon AI price predictions, custom animated profiles, and priority watchlist automation.
          </div>
          <div style="font-size:0.75rem; color:#6B7794; margin-top:8px;">
            Instant on-chain Ethereum verification — all AI predictions are probabilistic estimates, not financial advice.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Benefits Grid
    b1, b2 = st.columns(2, gap="large")
    benefits = [
        (
            f"Watch Up to {PRO_WATCH_LIMIT} Coins (vs. {FREE_WATCH_LIMIT} on Standard)",
            f"Standard accounts can watch up to {FREE_WATCH_LIMIT} coins; Pro unlocks monitoring, Telegram alerts, and AI predictions on up to {PRO_WATCH_LIMIT} coins!",
        ),
        (
            "AI Short-Horizon Predictions (1h, 2h, 6h, 12h) + Telegram /predict [1-12]",
            "Get directional rise/fall probability outlooks phrased clearly with confidence %, estimated price ranges, and Pro-only Telegram /predict (e.g. /predict 1 or /predict 12, 3h cooldown).",
        ),
        (
            "Custom Animated Profile Frames",
            "Stand out with Pro-exclusive spinning halo avatar rings (Aurora Halo, Solar Orbit, Crimson Pulse, Lunar Frost) and a custom bio tagline.",
        ),
        (
            "Automated Telegram Spike & Drop Alerts",
            f"Choose up to {PRO_WATCH_LIMIT} coins with Pro (vs. {FREE_WATCH_LIMIT} on Standard) and receive instant automated Telegram alerts whenever major spikes or AI anomalies hit.",
        ),
        (
            "Whale & Catalyst Telemetry Breakdown",
            "See plain-English explanations connecting sudden volume surges, whale sell-offs, and live crypto news headlines.",
        ),
    ]
    for idx, (title, desc) in enumerate(benefits):
        target = b1 if idx % 2 == 0 else b2
        target.markdown(
            f"<div style='background:#0E111A; border:1px solid rgba(255,255,255,0.10); border-radius:14px; "
            f"padding:18px 20px; margin-bottom:14px;'>"
            f"  <div style='font-family:Space Grotesk,sans-serif; font-size:1.06rem; font-weight:700; color:#F8FAFC;'>{html.escape(title)}</div>"
            f"  <div style='font-size:0.87rem; color:#9AA5C2; margin-top:6px; line-height:1.5;'>{html.escape(desc)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    # Payment Method & Checkout Section
    st.write("")
    if user and user.get("is_pro"):
        _, cta_col, _ = st.columns([0.24, 0.52, 0.24])
        pm_note = f" ({user['payment_method']})" if user.get("payment_method") else ""
        cta_col.success(f"Pro Membership is active for {user['display_name']}{pm_note}!")
        if cta_col.button("Return to Dashboard", key="upg_ret_dash", type="primary", use_container_width=True):
            st.session_state["view_mode"] = "dashboard"
            st.rerun()
    elif user:
        _, pay_col, _ = st.columns([0.18, 0.64, 0.18])
        with pay_col:
            with st.container(border=True):
                st.markdown("### Payment Method & Checkout — `$9.99 / month`")
                st.caption(
                    f"Upgrading account: **{user['display_name']}** ({user['telegram_username']}). "
                    "Choose Ethereum or PayPal below."
                )
                pay_method = st.radio(
                    "Select Payment Method",
                    ["Ethereum (ETH)", "PayPal"],
                    horizontal=True,
                )

                load_dotenv(override=True)
                merchant_eth = os.getenv("MERCHANT_ETH_ADDRESS", "").strip()
                paypal_url = os.getenv("PAYPAL_ME_URL", "").strip()

                eth_amt = 0.0030
                eth_price_usd = 0.0
                eth_amount_str = "~0.0030 ETH"
                try:
                    ov_df, _ = fetch_market_overview()
                    eth_row = ov_df[ov_df["coin_id"] == "ethereum"]
                    if not eth_row.empty and float(eth_row["current_price"].iloc[0]) > 0:
                        eth_price_usd = float(eth_row["current_price"].iloc[0])
                        eth_amt = 9.99 / eth_price_usd
                        eth_amount_str = f"{eth_amt:.5f} ETH"
                except Exception:
                    pass
                min_eth_amt = eth_amt * 0.90

                if pay_method == "Ethereum (ETH)":
                    eth_network = st.selectbox(
                        "Ethereum Network",
                        options=get_allowed_eth_networks(),
                        help="Send ETH on Ethereum Mainnet and paste your transaction hash below for instant verification.",
                    )
                    if merchant_eth:
                        rate_line = (
                            f"1 ETH ≈ `{format_usd(eth_price_usd)}` · "
                            if eth_price_usd > 0
                            else ""
                        )
                        st.info(
                            f"**Amount needed for `$9.99 USD` on `{eth_network}`:** `{eth_amount_str}`\n\n"
                            f"{rate_line}**Minimum amount that must be transferred:** **`{min_eth_amt:.5f} ETH`** "
                            f"*(transfers below `{min_eth_amt:.5f} ETH` will be rejected; gas fees are extra)*\n\n"
                            f"**Send to this address:**"
                        )
                        st.code(merchant_eth, language="text")
                    else:
                        st.warning("Merchant Ethereum address is not configured in `.env` (`MERCHANT_ETH_ADDRESS`).")

                    with st.form("eth_verify_form", clear_on_submit=False):
                        tx_hash = st.text_input(
                            "Paste Transaction Hash (0x..., 66 characters)",
                            placeholder="0x...",
                            help="After sending ETH in MetaMask/Wallet, copy the transaction hash and paste it here for instant on-chain verification.",
                        )
                        confirm_terms = st.checkbox(
                            "I confirm this payment and understand AI predictions are not financial advice.",
                            value=False,
                        )
                        verify_btn = st.form_submit_button("Verify Payment & Unlock Pro", type="primary", use_container_width=True)

                        if verify_btn:
                            if not merchant_eth:
                                st.error("MERCHANT_ETH_ADDRESS is missing in `.env`.")
                            elif not confirm_terms:
                                st.error("Please confirm the checkbox above.")
                            elif is_payment_ref_used(tx_hash):
                                st.error("This transaction hash has already been used to activate an account.")
                            else:
                                with _lottie_loader(compact=True):
                                    ok, msg, details = verify_ethereum_payment(
                                        tx_hash=tx_hash,
                                        merchant_address=merchant_eth,
                                        required_eth=eth_amt,
                                        network=eth_network,
                                    )
                                if ok:
                                    cleaned_tx = details["tx_hash"]
                                    masked_pm = f"Ethereum ({eth_network.split()[0]} · {cleaned_tx[:8]}...{cleaned_tx[-4:]})"
                                    updated = update_user_preferences(
                                        user["username"],
                                        {
                                            "is_pro": True,
                                            "payment_method": masked_pm,
                                            "payment_ref": cleaned_tx,
                                        },
                                    )
                                    if updated:
                                        st.session_state["current_user"] = updated
                                        st.session_state["view_mode"] = "dashboard"
                                        st.toast(f"{msg} Pro unlocked!", icon="💎")
                                        st.rerun()
                                    else:
                                        st.error("Account record not found. Please sign out and sign in again.")
                                else:
                                    st.error(msg)
                else:
                    st.info(
                        "🚧 **PayPal Checkout — Coming Soon!**\n\n"
                        "PayPal integration is currently being set up. Please select **Ethereum (ETH)** above for instant on-chain Pro activation."
                    )
    else:
        _, cta_col, _ = st.columns([0.24, 0.52, 0.24])
        cta_col.info("Sign in first to attach Pro ($9.99/mo) to your account. Free accounts include tracking alerts only.")
        if cta_col.button("Sign In to Upgrade", key="upg_signin_btn", type="primary", use_container_width=True):
            st.session_state["view_mode"] = "auth"
            st.session_state["play_sparkle"] = True
            st.rerun()

    _render_support_block()


def _render_post_login_watchlist_prompt(user: dict[str, object]) -> None:
    """Prompt newly logged-in user to pick watchlist coins & send instant Telegram spike updates."""
    coin_options = get_coin_options(custom_coins=dict(user.get("custom_coins") or {}))
    all_ids = [cid for cid, _ in coin_options]
    labels = {cid: lbl for cid, lbl in coin_options}
    watch_limit = get_user_watch_limit(user)
    default_coins = [c for c in user.get("watched_coins", ["bitcoin", "solana"]) if c in all_ids][:watch_limit] or ["bitcoin"]

    def _prompt_body() -> None:
        st.markdown(
            f"Welcome, **{user['display_name']}**! Pick **1 to {watch_limit} coins** to track on Telegram "
            f"(`{user['telegram_username']}`) and get instant spike/drop updates right away."
        )
        if not user.get("is_pro"):
            st.caption(
                f"Standard accounts can watch up to **{FREE_WATCH_LIMIT} coins** — upgrade to **Pro ($9.99/mo)** anytime to watch **up to {PRO_WATCH_LIMIT} coins**!"
            )
        picked = st.multiselect(
            f"Select 1 to {watch_limit} coins (min 1, max {watch_limit})",
            options=all_ids,
            default=default_coins,
            max_selections=watch_limit,
            format_func=lambda cid: labels[cid],
            key="login_prompt_coins",
        )
        thresh_val = st.slider(
            "Instant Spike / Drop Alert Threshold (%)",
            min_value=1.0,
            max_value=10.0,
            value=float(user.get("spike_threshold_pct", 2.5)),
            step=0.5,
            key="login_prompt_thresh",
        )
        c_go, c_skip = st.columns([0.62, 0.38])
        if c_go.button("Start Tracking", key="dialog_start_track_btn", type="primary", use_container_width=True):
            if len(picked) < 1:
                st.error(f"Please select at least 1 coin (up to {watch_limit} maximum).")
            else:
                updated = update_user_preferences(
                    str(user["username"]),
                    {
                        "watched_coins": picked[:watch_limit],
                        "spike_threshold_pct": thresh_val,
                        "auto_alerts_enabled": True,
                    },
                )
                if updated:
                    st.session_state["current_user"] = updated
                    st.session_state["show_watchlist_prompt"] = False
                    # Send instant Telegram summary asynchronously so the modal closes immediately (<0.1s)
                    threading.Thread(
                        target=send_instant_watchlist_summary,
                        args=(dict(updated),),
                        daemon=True,
                    ).start()
                    st.toast("Watchlist saved! Sending instant Telegram update...", icon="📡")
                    st.rerun()
        if c_skip.button("Keep Current", key="dialog_keep_curr_btn", use_container_width=True):
            st.session_state["show_watchlist_prompt"] = False
            st.rerun()

    if hasattr(st, "dialog"):
        @st.dialog(f"📲 Select 1–{watch_limit} Coins for Instant Telegram Alerts")
        def _modal_prompt() -> None:
            _prompt_body()

        _modal_prompt()
    else:
        with st.container(border=True):
            st.markdown(f"#### 📲 Select 1–{watch_limit} Coins for Instant Telegram Alerts")
            _prompt_body()


@st.cache_resource
def _ensure_bot_running() -> bool:
    """Start the @WatcherAI_1722_bot command listener (/start, /track) once in the background."""
    start_bot_listener()
    return True


def main() -> None:
    """Render the showcase dashboard, Sign In page, or Pro Upgrade page."""
    load_dotenv(override=True)
    _sync_cloud_secrets()
    _ensure_bot_running()

    if "selected_coin" not in st.session_state:
        st.session_state["selected_coin"] = "bitcoin"
    if "coin_page" not in st.session_state:
        st.session_state["coin_page"] = 0
    if "graph_mode" not in st.session_state:
        st.session_state["graph_mode"] = "Easy 2D Chart"
    if "view_mode" not in st.session_state:
        st.session_state["view_mode"] = "dashboard"

    is_local_host = _is_loopback_request()
    if not is_local_host:
        # Never allow shared server-wide disk auto-login on multi-user public/cloud deployments
        clear_active_local_session()

    # Restore signed-in session from ?session=, private browser cookie, localStorage bridge (or localhost file)
    clear_browser_session = bool(st.session_state.pop("cw_clear_browser_session", False))
    if not st.session_state.get("current_user") and not clear_browser_session:
        url_token = st.query_params.get("session", "")
        if isinstance(url_token, list):
            url_token = url_token[0] if url_token else ""
        cookie_token = _get_browser_cookie_session()
        restored = None
        for cand_tok in (str(url_token or "").strip(), cookie_token):
            if cand_tok:
                restored = get_user_by_session_token(cand_tok)
                if restored:
                    break
        if restored and is_local_host:
            save_active_local_session(str(restored["username"]), str(restored["session_token"]))
        elif not restored and is_local_host:
            restored = get_active_local_session()
        if restored:
            if not str(restored.get("session_token") or "").startswith("cw1."):
                new_tok = issue_signed_session_token(restored)
                updated_u = update_user_preferences(str(restored["username"]), {"session_token": new_tok})
                if updated_u:
                    restored = updated_u
                else:
                    restored["session_token"] = new_tok
            st.session_state["current_user"] = restored
            if restored.get("session_token"):
                st.query_params["session"] = str(restored["session_token"])
    elif st.session_state.get("current_user"):
        curr_u = st.session_state["current_user"]
        tok_now = str(curr_u.get("session_token") or "")
        if not tok_now.startswith("cw1."):
            tok_now = issue_signed_session_token(curr_u)
            updated_u = update_user_preferences(str(curr_u["username"]), {"session_token": tok_now})
            if updated_u:
                curr_u = updated_u
                st.session_state["current_user"] = curr_u
        if tok_now and st.query_params.get("session") != tok_now:
            st.query_params["session"] = tok_now

    # Bidirectional same-origin bridge keeps session + account vault synced across Sign Out & cloud restarts
    if clear_browser_session:
        _run_session_bridge("clear")
    elif st.session_state.get("current_user"):
        cu = st.session_state["current_user"]
        uname_cu = str(cu.get("username") or "").strip().lower()
        vmap = dict(st.session_state.get("cw_vault_map") or {})
        existing_vtok = str(vmap.get(uname_cu) or "")
        vtok = ""
        # Avoid overwriting an unseen browser vault before pin_hash/vaults sync on cloud rehydration
        if uname_cu and (str(cu.get("pin_hash") or "").strip() or existing_vtok):
            vtok = issue_account_vault_token(cu, existing_vault_token=existing_vtok)
            if vtok:
                vmap[uname_cu] = vtok
                st.session_state["cw_vault_map"] = vmap
        _run_session_bridge(
            "save",
            token=str(cu.get("session_token") or ""),
            vault_user=uname_cu if vtok else "",
            vault_token=vtok,
        )
    else:
        bridge_tok = _run_session_bridge("read")
        rejected_tok = st.session_state.get("cw_rejected_bridge_tok")
        if bridge_tok and bridge_tok != rejected_tok:
            restored = get_user_by_session_token(bridge_tok)
            if restored:
                st.session_state["current_user"] = restored
                if restored.get("session_token"):
                    st.query_params["session"] = str(restored["session_token"])
                if is_local_host:
                    save_active_local_session(str(restored["username"]), str(restored["session_token"]))
                st.rerun()
            else:
                st.session_state["cw_rejected_bridge_tok"] = bridge_tok
                st.session_state["cw_clear_browser_session"] = True
                st.rerun()

    user = st.session_state.get("current_user")
    user_custom_coins = dict(user.get("custom_coins") or {}) if user else {}
    sync_custom_coins(user_custom_coins)

    active_catalog = get_active_catalog(custom_coins=user_custom_coins)
    coin_options = get_coin_options(include_custom=True, custom_coins=user_custom_coins)
    coin_ids = [cid for cid, _ in coin_options]
    coin_labels = {cid: label for cid, label in coin_options}
    total_pages = (len(coin_ids) + PAGE_SIZE - 1) // PAGE_SIZE

    pending_coin = st.session_state.pop("pending_selected_coin", None)
    if pending_coin and pending_coin in coin_ids:
        st.session_state["selected_coin"] = pending_coin

    if st.session_state["selected_coin"] not in coin_ids:
        st.session_state["selected_coin"] = "bitcoin"

    active_coin = st.session_state["selected_coin"]
    active_idx = coin_ids.index(active_coin) if active_coin in coin_ids else 0
    st.session_state["coin_page"] = active_idx // PAGE_SIZE
    current_page = st.session_state["coin_page"]

    theme = get_coin_theme(active_coin)
    st.markdown(build_global_css(active_coin, theme), unsafe_allow_html=True)

    # Top Utility Bar aligned right beside Deploy: Brand (+ Animated Profile when signed in) on left, Upgrade + Sign In / + Add Currencies on right
    with st.container(key="top_header_row"):
        col_weights = [0.62, 0.04, 0.14, 0.20] if user else [0.40, 0.20, 0.16, 0.24]
        h_brand, h_spacer, h_upgrade, h_right = st.columns(col_weights)
        with h_brand:
            top_profile_html = (
                build_animated_profile_html(user, PROFILE_ANIMATIONS, compact=True)
                if user
                else ""
            )
            st.markdown(
                f"<div class='nav-shell'>"
                f"<div class='brand-mark'>"
                f"<span class='brand-dot'></span>"
                f"<span>Crypto Watcher AI</span>"
                f"</div>"
                f"<span style='font-size:0.72rem; color:#8C96B0; white-space:nowrap;'>{current_page + 1}/{total_pages}</span>"
                f"{top_profile_html}"
                f"</div>",
                unsafe_allow_html=True,
            )

        upgrade_label = "Pro Active" if (user and user.get("is_pro")) else "Upgrade"
        if h_upgrade.button(upgrade_label, key="top_upgrade_btn", use_container_width=True):
            st.session_state["view_mode"] = "upgrade"
            st.rerun()

        if user:
            if h_right.button("+ Add Currencies", key="top_add_currencies_btn", use_container_width=True):
                st.session_state["view_mode"] = "dashboard"
                st.session_state["show_add_currency_dialog"] = True
                st.rerun()
        else:
            if h_right.button("Sign In", key="top_signin_btn", use_container_width=True):
                st.session_state["view_mode"] = "auth"
                st.session_state["play_sparkle"] = True
                st.rerun()

    # Dedicated Routes
    if st.session_state["view_mode"] == "auth":
        _render_auth_page()
        return
    if st.session_state["view_mode"] == "upgrade":
        _render_upgrade_page()
        return

    # Prompt newly logged-in user to select 1-5 coins & send instant Telegram spike summary
    if user and st.session_state.get("show_watchlist_prompt"):
        _render_post_login_watchlist_prompt(user)
    elif st.session_state.get("show_add_currency_dialog"):
        _render_add_currency_dialog(user)

    # 1. Full-Width Coin Switcher Bar: ‹ + 6 Coins + › + ↻ (never truncates!)
    start = current_page * PAGE_SIZE
    visible_ids = coin_ids[start : start + PAGE_SIZE]
    with st.container(key="coin_switcher_row"):
        nav_cols = st.columns([0.06, 0.136, 0.136, 0.136, 0.136, 0.136, 0.136, 0.06, 0.064])

        if nav_cols[0].button("‹", key="prev_coin_page", help="Previous coin", use_container_width=True):
            new_idx = (active_idx - 1) % len(coin_ids)
            st.session_state["selected_coin"] = coin_ids[new_idx]
            st.session_state["coin_page"] = new_idx // PAGE_SIZE
            st.rerun()

        for slot_idx in range(PAGE_SIZE):
            col = nav_cols[slot_idx + 1]
            if slot_idx < len(visible_ids):
                cid = visible_ids[slot_idx]
                sym = active_catalog[cid]["symbol"]
                if col.button(
                    sym,
                    key=f"quick_nav_{cid}",
                    type="primary" if cid == active_coin else "secondary",
                    use_container_width=True,
                ):
                    st.session_state["selected_coin"] = cid
                    st.rerun()

        if nav_cols[7].button("›", key="next_coin_btn", help="Next coin", use_container_width=True):
            new_idx = (active_idx + 1) % len(coin_ids)
            st.session_state["selected_coin"] = coin_ids[new_idx]
            st.session_state["coin_page"] = new_idx // PAGE_SIZE
            st.rerun()

        if nav_cols[8].button("↻", key="top_refresh", help="Refresh live market data", use_container_width=True):
            clear_cache()
            st.rerun()

    # Sidebar Controls
    with st.sidebar:
        st.markdown("### 🌙 Studio Controls")
        selected_coin = st.selectbox(
            "Select Coin",
            options=coin_ids,
            format_func=lambda cid: coin_labels[cid],
            key="selected_coin",
        )
        if st.button("➕ Add More Currencies", key="sidebar_add_coins_btn", use_container_width=True):
            st.session_state["show_add_currency_dialog"] = True
            st.rerun()
        days_window = st.slider("Lookback Window (Days)", min_value=7, max_value=30, value=30, step=1)
        live_auto = st.toggle("Auto-refresh live chart & metrics (20s)", value=True)
        force_refresh = st.button("🔄 Refresh Market Data", use_container_width=True)
        if force_refresh:
            clear_cache()

        st.divider()
        st.markdown(
            "**Data Sources**\n"
            "- CoinGecko Public API\n"
            "- Binance Public CDN + WebSocket\n"
            "- CryptoCompare Public API + Live News"
        )
        st.caption(f"Telegram Bot: {get_bot_status()}")
        st.caption("Need help? Himanshuman787@gmail.com · [@Himanshu_Saini111](https://t.me/Himanshu_Saini111)")

    theme = get_coin_theme(selected_coin)
    safe_id = "".join(ch if ch.isalnum() else "_" for ch in selected_coin)

    needs_loader = force_refresh or not is_history_cached(selected_coin, days_window)
    try:
        with (_lottie_loader() if needs_loader else nullcontext()):
            history_df, coin_meta = fetch_coin_history(
                selected_coin,
                days=days_window,
                force_refresh=force_refresh,
            )
            analyzed_df, stats = analyze_market_data(history_df)
    except Exception as exc:
        sync_custom_coins(user_custom_coins)
        fallback_df = generate_mock_history(selected_coin, days=days_window)
        analyzed_df, stats = analyze_market_data(fallback_df)
        info_fb = get_active_catalog(custom_coins=user_custom_coins).get(
            selected_coin,
            {"name": selected_coin.title(), "symbol": selected_coin[:4].upper(), "binance_pair": ""},
        )
        p_now = float(fallback_df["price"].iloc[-1])
        p_24 = float(fallback_df["price"].iloc[-25]) if len(fallback_df) >= 25 else float(fallback_df["price"].iloc[0])
        coin_meta = {
            "coin_id": selected_coin,
            "name": info_fb["name"],
            "symbol": info_fb["symbol"],
            "binance_pair": info_fb.get("binance_pair", ""),
            "current_price": p_now,
            "change_24h": ((p_now - p_24) / p_24) * 100.0 if p_24 else 0.0,
            "volume_24h": float(fallback_df["volume"].iloc[-1]),
            "source": "Fallback Preview",
            "cached": False,
            "note": f"Live chart unavailable for {info_fb['name']} ({type(exc).__name__}); showing fallback preview.",
        }
    news_items = fetch_coin_news(selected_coin, limit=4)

    # 2. ON TOP: Japan-Poster-Style Coin Animation & Floating Giant Coin Name
    hero_html = build_coin_hero_canvas(
        coin_meta=coin_meta,
        stats=stats,
        theme=theme,
        price_formatted=format_usd(float(coin_meta["current_price"])),
        days_window=days_window,
    )
    components.html(hero_html, height=256)

    if coin_meta.get("note"):
        st.info(coin_meta["note"], icon="ℹ️")

    # 3. GRAPH SHIFTED UP (Directly below the animation, ABOVE Live Price / 24h Volume!)
    with st.container(key="graph_mode_row"):
        mode_cols = st.columns([0.33, 0.33, 0.34])
        for idx, (mode_key, mode_label) in enumerate(GRAPH_MODES):
            dyn_label = f"🌐 All {len(active_catalog)} Coins" if mode_key == "All Coins Compare" else mode_label
            if mode_cols[idx].button(
                dyn_label,
                key=f"mode_btn_{mode_key}",
                type="primary" if st.session_state["graph_mode"] == mode_key else "secondary",
                use_container_width=True,
            ):
                st.session_state["graph_mode"] = mode_key
                st.rerun()

    active_graph_mode = st.session_state["graph_mode"]
    if active_graph_mode in {"Easy 2D Chart", "Candlestick"}:
        # Real-time ~1s Binance WebSocket canvas chart stays outside 20s fragment so stream never resets
        live_chart_html = build_live_chart_canvas(
            analyzed_df=analyzed_df,
            coin_meta=coin_meta,
            theme=theme,
            chart_mode=active_graph_mode,
            price_formatted=format_usd(float(coin_meta["current_price"])),
            enable_live_stream=live_auto,
        )
        components.html(live_chart_html, height=424)

        if live_auto and hasattr(st, "fragment"):
            @st.fragment(run_every=20)
            def _live_strip_fragment() -> None:
                _render_telemetry_strip(
                    selected_coin,
                    days_window,
                    theme,
                    analyzed_df,
                    stats,
                    coin_meta,
                    refresh_live_price=True,
                )

            _live_strip_fragment()
        else:
            _render_telemetry_strip(
                selected_coin,
                days_window,
                theme,
                analyzed_df,
                stats,
                coin_meta,
                refresh_live_price=False,
            )
    else:
        preloaded_comp_df = None
        with _lottie_loader(compact=True):
            preloaded_comp_df = fetch_all_coins_comparison(days=min(days_window, 14))

        def _render_live_comparison_and_telemetry(refresh_live: bool) -> None:
            live_price = float(coin_meta["current_price"])
            live_ch24 = float(coin_meta["change_24h"])
            live_vol24 = float(coin_meta["volume_24h"])
            live_df = analyzed_df
            comp_df_live = preloaded_comp_df

            if refresh_live:
                try:
                    ov_df_live, ov_src_live = fetch_market_overview(force_refresh=True)
                    if ov_src_live.startswith("Live"):
                        matched = ov_df_live[ov_df_live["coin_id"] == selected_coin]
                        if not matched.empty and bool(matched.iloc[0].get("is_live", True)):
                            row = matched.iloc[0]
                            cand_p = float(row["current_price"] or 0.0)
                            if cand_p > 0:
                                live_price = cand_p
                                live_ch24 = float(row["change_24h"] or 0.0)
                                live_vol24 = float(row["volume_24h"] or 0.0)
                                live_df = _anchor_live_chart_df(analyzed_df, live_price)
                        comp_base = comp_df_live if comp_df_live is not None else fetch_all_coins_comparison(days=min(days_window, 14))
                        comp_df_live = _anchor_live_comparison_df(comp_base, ov_df_live)
                except Exception:
                    pass

            with st.container(border=True):
                badge_bg = "rgba(34, 197, 94, 0.14)" if live_ch24 >= 0 else "rgba(239, 68, 68, 0.14)"
                badge_fg = "#4ADE80" if live_ch24 >= 0 else "#F87171"
                arrow = "↑" if live_ch24 >= 0 else "↓"
                st.markdown(
                    f"<div style='display:flex; justify-content:space-between; align-items:flex-start; "
                    f"background:#101216; padding:10px 14px 4px 14px; border-radius:12px 12px 0 0;'>"
                    f"  <div>"
                    f"    <div style='font-size:0.86rem; color:#9CA3AF; font-weight:500;'>"
                    f"      {html.escape(coin_meta['name'])} ({html.escape(coin_meta['symbol'])}) price over time"
                    f"    </div>"
                    f"    <div style='font-family:Space Grotesk,sans-serif; font-size:1.85rem; font-weight:700; color:#F9FAFB; margin-top:2px;'>"
                    f"      {html.escape(format_usd(live_price))}"
                    f"    </div>"
                    f"  </div>"
                    f"  <div style='display:inline-flex; align-items:center; gap:6px; background:{badge_bg}; color:{badge_fg}; "
                    f"  padding:5px 11px; border-radius:999px; font-size:0.80rem; font-weight:600; margin-top:6px;'>"
                    f"    <span>{arrow} {abs(live_ch24):.1f}%</span>"
                    f"    <span style='color:#9CA3AF; font-weight:400;'>vs 24h ago</span>"
                    f"  </div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

                comp_to_plot = comp_df_live if comp_df_live is not None else fetch_all_coins_comparison(days=min(days_window, 14))
                fig = build_all_coins_chart(comp_to_plot, active_coin=selected_coin, days_window=min(days_window, 14))
                st.plotly_chart(fig, use_container_width=True, key=f"live_chart_{safe_id}_{active_graph_mode}")

            _render_telemetry_strip(
                selected_coin,
                days_window,
                theme,
                live_df,
                stats,
                coin_meta,
                refresh_live_price=False,
                live_override=(live_price, live_ch24, live_vol24),
            )

        if live_auto and hasattr(st, "fragment"):
            @st.fragment(run_every=20)
            def _live_market_fragment() -> None:
                _render_live_comparison_and_telemetry(refresh_live=True)

            _live_market_fragment()
        else:
            _render_live_comparison_and_telemetry(refresh_live=False)

    # 5. Pro ($9.99/mo) AI Horizon Price Predictions (1h, 2h, 6h, 12h)
    st.markdown("#### 🔮 AI Short-Horizon Predictions — Next 1, 2, 6 & 12 Hours")
    is_pro_user = bool(user and user.get("is_pro"))
    if is_pro_user:
        forecasts = forecast_short_horizon(analyzed_df, stats)
        f_cols = st.columns(4)
        for idx, fc in enumerate(forecasts):
            tone = (
                "#2DD4BF"
                if fc["direction"] == "up"
                else "#FB7185"
                if fc["direction"] == "down"
                else "#FBBF24"
            )
            f_cols[idx].markdown(
                f"<div style='background:rgba(13,16,24,0.92); border:1px solid rgba(129,140,248,0.28); "
                f"border-top:3px solid {tone}; border-radius:14px; padding:14px;'>"
                f"  <div style='font-size:0.78rem; color:#8C96B0; font-weight:600;'>{html.escape(fc['horizon'])}</div>"
                f"  <div style='font-size:1.02rem; font-weight:700; color:{tone}; margin:6px 0;'>{html.escape(fc['headline'])}</div>"
                f"  <div style='font-family:JetBrains Mono,monospace; font-size:0.80rem; color:#E2E8F8;'>"
                f"    Est. range: {format_usd(fc['low_target'])} – {format_usd(fc['high_target'])}"
                f"  </div>"
                f"  <div style='font-size:0.76rem; color:#9AA5C2; margin-top:6px;'>Prediction confidence: <b>{fc['confidence']}%</b></div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        st.caption("Educational prediction only — all suggestions are statistical forecasts, not financial advice.")

        # Pro-Only Watchlist AI Signal Matrix & Instant Telegram Forecast Push
        watched_ids = [c for c in user.get("watched_coins", ["bitcoin", "solana"]) if c in active_catalog][:PRO_WATCH_LIMIT]
        with st.expander("💎 Pro Watchlist AI Signal Matrix & Instant Forecast Push (Pro Only)", expanded=False):
            matrix_rows = []
            for cid in watched_ids:
                try:
                    w_df, w_meta = fetch_coin_history(cid, days=14)
                    w_an, w_st = analyze_market_data(w_df)
                    w_fc = forecast_short_horizon(w_an, w_st)[1]
                    matrix_rows.append(
                        {
                            "Coin": f"{w_meta['name']} ({w_meta['symbol']})",
                            "Price": format_usd(float(w_meta["current_price"])),
                            "24h": f"{float(w_meta['change_24h']):+.2f}%",
                            "Momentum": w_st["momentum"],
                            "RSI": w_st["rsi"],
                            "Anomaly Peak": f"{w_st['recent_peak_anomaly_score']:.0f}/100",
                            "Pro 2h Outlook": f"{w_fc['headline']} ({w_fc['confidence']}%)",
                        }
                    )
                except Exception:
                    continue
            if matrix_rows:
                st.dataframe(pd.DataFrame(matrix_rows), use_container_width=True, hide_index=True)
            if st.button("Send Pro AI Forecast to Telegram Now", key="pro_push_tg_btn", type="primary"):
                sent_real, summary_txt = send_instant_watchlist_summary(user)
                st.session_state["last_instant_summary"] = (sent_real, summary_txt)
                st.success("Sent Pro AI Forecast + Spike Summary to Telegram!" if sent_real else "Generated Pro Forecast summary (view in Watchlist section below).")
    else:
        with st.container(border=True):
            c_lock, c_btn = st.columns([0.74, 0.26])
            c_lock.markdown(
                f"🔒 **Pro Feature (`$9.99/mo`):** Standard accounts include tracking **up to {FREE_WATCH_LIMIT} coins** & alerts only. "
                f"Upgrade via checkout to unlock **watching up to {PRO_WATCH_LIMIT} coins**, **1h, 2h, 6h & 12h AI Predictions + Telegram `/predict`**, and **Custom Animated Profile Frames**."
            )
            if user:
                if c_btn.button("Upgrade ($9.99/mo)", key="top_unlock_pro", type="primary", use_container_width=True):
                    st.session_state["view_mode"] = "upgrade"
                    st.rerun()
            else:
                if c_btn.button("Sign In / Upgrade", key="lock_signin_btn", type="primary", use_container_width=True):
                    st.session_state["view_mode"] = "upgrade"
                    st.rerun()

    # 6. Why Did It Move? (Live Whale / Volume Events & News) + Ask the AI Analyst
    st.markdown(f"#### 🔍 Why Did {coin_meta['name']} Move? & AI Analyst")
    ev_col, ai_col = st.columns([0.48, 0.52], gap="large")

    with ev_col:
        events = stats.get("events", [])
        if events:
            for ev in events[:3]:
                icon = "📉" if ev["kind"] == "drop" else "🚀" if ev["kind"] == "surge" else "⚖️"
                tone_hex = "#FB7185" if ev["kind"] == "drop" else "#2DD4BF" if ev["kind"] == "surge" else "#FBBF24"
                st.markdown(
                    f"<div style='background:rgba(13,16,24,0.88); border:1px solid rgba(148,163,184,0.14); "
                    f"border-left:3px solid {tone_hex}; border-radius:12px; padding:11px 14px; margin-bottom:9px;'>"
                    f"  <div style='display:flex; justify-content:space-between; align-items:center;'>"
                    f"    <b style='color:#F1F5FF; font-size:0.90rem;'>{icon} {html.escape(ev['title'])}</b>"
                    f"    <span style='font-family:JetBrains Mono,monospace; font-size:0.75rem; color:{tone_hex};'>{html.escape(ev['time'])}</span>"
                    f"  </div>"
                    f"  <div style='color:#9AA5C2; font-size:0.83rem; margin-top:4px;'>{html.escape(ev['detail'])}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

        if news_items:
            st.markdown("**Live Market Headlines**")
            for item in news_items[:3]:
                title_esc = html.escape(item["title"])
                src_esc = html.escape(item["source"])
                pub_esc = html.escape(item["published"])
                url_esc = html.escape(item["url"])
                link_html = f"<a href='{url_esc}' target='_blank' style='color:#E2E8F8; text-decoration:none;'>{title_esc}</a>" if url_esc else title_esc
                st.markdown(
                    f"<div style='background:rgba(13,16,24,0.72); border:1px solid rgba(148,163,184,0.12); "
                    f"border-radius:10px; padding:9px 12px; margin-bottom:7px;'>"
                    f"  <div style='font-size:0.83rem; font-weight:500; line-height:1.35;'>{link_html}</div>"
                    f"  <div style='font-size:0.73rem; color:#7E88A3; margin-top:3px;'>{src_esc} · {pub_esc}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

    with ai_col:
        q_state_key = f"ai_last_q_{safe_id}"
        is_signed_in = bool(user)

        if not is_signed_in:
            with st.container(border=True):
                c_ai_msg, c_ai_login = st.columns([0.65, 0.35])
                c_ai_msg.markdown("🔒 **Sign in required** to ask the AI Analyst or use quick questions.")
                if c_ai_login.button("Sign In to Ask", key=f"ai_lock_signin_{safe_id}", type="primary", use_container_width=True):
                    st.session_state["view_mode"] = "auth"
                    st.session_state["play_sparkle"] = True
                    st.rerun()

        # Quick-question chips (exact original 3-button layout)
        with st.container(key="ai_quick_btns_row"):
            b1, b2, b3 = st.columns(3)
            if b1.button("Why moved?", key=f"btn_dots_{safe_id}", disabled=not is_signed_in, use_container_width=True):
                st.session_state[q_state_key] = f"Why did {coin_meta['name']} move recently?"
            if b2.button("Risk level?", key=f"btn_risk_{safe_id}", disabled=not is_signed_in, use_container_width=True):
                st.session_state[q_state_key] = f"How risky is {coin_meta['name']} right now?"
            if b3.button("What is RSI?", key=f"btn_rsi_{safe_id}", disabled=not is_signed_in, use_container_width=True):
                st.session_state[q_state_key] = "What does the current RSI tell us?"

        # Single question input box + Ask button (Enter or Ask submits)
        with st.form(key=f"ai_ask_form_{safe_id}", clear_on_submit=False):
            c_q, c_ask = st.columns([0.80, 0.20])
            typed_q = c_q.text_input(
                "Ask AI Analyst",
                placeholder=f"Ask anything about {coin_meta['name']} or crypto..." if is_signed_in else "Sign in to ask the AI Analyst...",
                disabled=not is_signed_in,
                label_visibility="collapsed",
            )
            ask_clicked = c_ask.form_submit_button(
                "Ask",
                type="primary",
                disabled=not is_signed_in,
                use_container_width=True,
            )

        if is_signed_in and ask_clicked:
            st.session_state[q_state_key] = typed_q.strip()

        if is_signed_in:
            active_q = st.session_state.get(q_state_key, "")
            overview_df_ai, _ = fetch_market_overview()
            with _ai_thinking_loader():
                explanation, engine = generate_market_explanation(
                    coin_meta=coin_meta,
                    stats=stats,
                    user_question=active_q or None,
                    news_items=news_items,
                    overview_df=overview_df_ai,
                )
            with st.container(border=True):
                st.markdown(f"<span class='engine-pill'>✨ {html.escape(engine)}</span>", unsafe_allow_html=True)
                st.markdown(explanation)
                if "Fallback" in engine and get_last_gemini_status():
                    st.caption(f"Gemini status: {get_last_gemini_status()}")

    # 7. Add Other Currencies Beyond the 12 & Save to Profile
    _render_custom_currencies_section(user)

    # 8. Automated Telegram Watchlist & Pro Custom Profile Section
    _render_account_alerts_and_pro_section(coin_meta=coin_meta, stats=stats)

    with st.expander(f"Compare all {len(active_catalog)} tracked coins table", expanded=False):
        overview_df, ov_src = fetch_market_overview()
        st.caption(f"Source: {ov_src}")
        display_df = overview_df.copy()
        display_df["Price"] = display_df["current_price"].apply(format_usd)
        display_df["24h Change"] = display_df["change_24h"].apply(lambda x: f"{x:+.2f}%")
        display_df["24h Volume"] = display_df["volume_24h"].apply(format_compact_usd)
        st.dataframe(
            display_df[["name", "symbol", "Price", "24h Change", "24h Volume"]].rename(
                columns={"name": "Coin", "symbol": "Ticker"}
            ),
            use_container_width=True,
            hide_index=True,
        )

    _render_support_block()

    st.markdown(
        "<div style='text-align:center; font-size:0.72rem; color:#5F6982; padding:16px 0 8px 0;'>"
        "Disclaimer: All market signals, AI summaries, anomaly alerts, and 1h/2h/6h/12h forecasts are probabilistic "
        "predictions for educational showcase purposes only — not financial advice."
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
