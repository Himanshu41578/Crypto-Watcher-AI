"""Visual theme, per-coin HTML5 canvas animations, transitions, and SVG sparklines."""

from __future__ import annotations

import html
import json
from typing import Any

import pandas as pd

# Each mainstream coin gets a distinct moody palette + unique generative canvas animation
COIN_THEMES: dict[str, dict[str, str]] = {
    "bitcoin": {
        "accent": "#F59E0B",
        "secondary": "#FDE68A",
        "glow": "rgba(245, 158, 11, 0.22)",
        "anim": "orbital_genesis",
        "anim_label": "Orbital Genesis Rings",
        "tagline": "Digital gold • Layer-1 proof-of-work anchor",
    },
    "ethereum": {
        "accent": "#8B5CF6",
        "secondary": "#C4B5FD",
        "glow": "rgba(139, 92, 246, 0.24)",
        "anim": "prism_lattice",
        "anim_label": "Prism Lattice Field",
        "tagline": "Smart-contract settlement & DeFi backbone",
    },
    "solana": {
        "accent": "#2DD4BF",
        "secondary": "#818CF8",
        "glow": "rgba(45, 212, 191, 0.22)",
        "anim": "aurora_ribbon",
        "anim_label": "Luminous Aurora Ribbon",
        "tagline": "High-throughput execution & low-latency network",
    },
    "dogecoin": {
        "accent": "#FACC15",
        "secondary": "#FEF08A",
        "glow": "rgba(250, 204, 21, 0.22)",
        "anim": "lunar_orbit",
        "anim_label": "Lunar Rocket & Ð Crest",
        "tagline": "Community-driven momentum & sentiment barometer",
    },
    "ripple": {
        "accent": "#38BDF8",
        "secondary": "#BAE6FD",
        "glow": "rgba(56, 189, 248, 0.22)",
        "anim": "liquid_ripple",
        "anim_label": "XRP Wave Bridge & Ripples",
        "tagline": "Cross-border payment & liquidity rail",
    },
    "binancecoin": {
        "accent": "#EAB308",
        "secondary": "#FDE047",
        "glow": "rgba(234, 179, 8, 0.20)",
        "anim": "hex_beacon",
        "anim_label": "Hexagonal Beacon Matrix",
        "tagline": "Exchange ecosystem & BNB Chain gas token",
    },
    "cardano": {
        "accent": "#60A5FA",
        "secondary": "#BFDBFE",
        "glow": "rgba(96, 165, 250, 0.24)",
        "anim": "constellation",
        "anim_label": "Ada Starburst Mandala",
        "tagline": "Peer-reviewed proof-of-stake architecture",
    },
    "avalanche-2": {
        "accent": "#F43F5E",
        "secondary": "#FDA4AF",
        "glow": "rgba(244, 63, 94, 0.24)",
        "anim": "particle_ridge",
        "anim_label": "Avalanche Crimson Peak",
        "tagline": "Subnet consensus & high-speed finality",
    },
    "chainlink": {
        "accent": "#3B82F6",
        "secondary": "#93C5FD",
        "glow": "rgba(59, 130, 246, 0.24)",
        "anim": "oracle_mesh",
        "anim_label": "Oracle Hexagon Bridge",
        "tagline": "Decentralized data feeds & cross-chain messaging",
    },
    "polkadot": {
        "accent": "#EC4899",
        "secondary": "#F9A8D4",
        "glow": "rgba(236, 72, 153, 0.24)",
        "anim": "parachain_ring",
        "anim_label": "Polkadot Multi-Chain Ring",
        "tagline": "Multi-chain relay & shared security hub",
    },
    "litecoin": {
        "accent": "#CBD5E1",
        "secondary": "#F8FAFC",
        "glow": "rgba(203, 213, 225, 0.20)",
        "anim": "radar_sweep",
        "anim_label": "Silver Ł Crest & Lightning",
        "tagline": "Fast peer-to-peer silver-standard ledger",
    },
    "the-open-network": {
        "accent": "#22D3EE",
        "secondary": "#A5F3FC",
        "glow": "rgba(34, 211, 238, 0.24)",
        "anim": "crystal_wave",
        "anim_label": "TON Crystal Diamond",
        "tagline": "Sharded messaging-native Layer-1 network",
    },
}


def get_coin_theme(coin_id: str) -> dict[str, str]:
    """Return visual theme config for a coin (or a custom holographic theme for user-added coins)."""
    if coin_id in COIN_THEMES:
        return COIN_THEMES[coin_id]
    custom_palettes = [
        ("#2DD4BF", "#99F6E4", "rgba(45, 212, 191, 0.22)"),
        ("#818CF8", "#C7D2FE", "rgba(129, 140, 248, 0.22)"),
        ("#F59E0B", "#FDE68A", "rgba(245, 158, 11, 0.22)"),
        ("#EC4899", "#FBCFE8", "rgba(236, 72, 153, 0.22)"),
        ("#38BDF8", "#BAE6FD", "rgba(56, 189, 248, 0.22)"),
        ("#A78BFA", "#DDD6FE", "rgba(167, 139, 250, 0.22)"),
    ]
    accent, secondary, glow = custom_palettes[sum(ord(c) for c in coin_id) % len(custom_palettes)]
    return {
        "accent": accent,
        "secondary": secondary,
        "glow": glow,
        "anim": "custom_crest",
        "anim_label": "Holographic Coin Crest",
        "tagline": "Custom profile currency • Live AI anomaly tracking",
    }


def build_global_css(coin_id: str, theme: dict[str, str]) -> str:
    """Return moody obsidian CSS with coin-specific glow and fresh transition keyframes."""
    safe_id = "".join(ch if ch.isalnum() else "_" for ch in coin_id)
    accent = theme["accent"]
    secondary = theme["secondary"]
    glow = theme["glow"]

    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&family=Space+Grotesk:wght@500;600;700&display=swap');

    :root {{
        --coin-accent: {accent};
        --coin-secondary: {secondary};
        --coin-glow: {glow};
        --bg-void: #06070B;
        --bg-surface: #0D1018;
        --bg-surface-2: #121623;
        --hairline: rgba(148, 163, 184, 0.13);
        --text-main: #ECEFF7;
        --text-muted: #8C96B0;
    }}

    .stApp {{
        background:
            radial-gradient(circle at 14% 6%, {glow}, transparent 36%),
            radial-gradient(circle at 86% 12%, rgba(129, 140, 248, 0.10), transparent 34%),
            radial-gradient(circle at 50% 96%, rgba(15, 23, 42, 0.55), transparent 45%),
            #06070B;
        color: var(--text-main);
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    }}

    h1, h2, h3, h4 {{
        font-family: 'Space Grotesk', 'Inter', sans-serif;
        letter-spacing: -0.02em;
    }}

    section[data-testid="stSidebar"] {{
        background: linear-gradient(180deg, #090B11 0%, #06070B 100%);
        border-right: 1px solid var(--hairline);
    }}

    /* Align top utility row cleanly alongside Streamlit's Deploy toolbar & keep sticky on scroll */
    header[data-testid="stHeader"] {{
        background: transparent !important;
        pointer-events: none !important;
    }}
    header[data-testid="stHeader"] > div {{
        pointer-events: none !important;
    }}
    header[data-testid="stHeader"] [data-testid="stToolbar"],
    header[data-testid="stHeader"] [data-testid="stToolbar"] *,
    header[data-testid="stHeader"] [data-testid="stSidebarCollapsedControl"],
    header[data-testid="stHeader"] [data-testid="stSidebarCollapsedControl"] *,
    header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"],
    header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"] * {{
        pointer-events: auto !important;
        z-index: 1000005 !important;
    }}
    [data-testid="stMainBlockContainer"] {{
        padding-top: 0.45rem !important;
        padding-bottom: 2rem !important;
        overflow: visible !important;
    }}
    .st-key-cw_bridge_slot {{
        position: fixed !important;
        left: -9999px !important;
        top: 0 !important;
        width: 1px !important;
        height: 1px !important;
        overflow: hidden !important;
        opacity: 0 !important;
        pointer-events: none !important;
        margin: 0 !important;
        padding: 0 !important;
    }}
    .st-key-top_header_row {{
        position: sticky !important;
        top: 0.45rem !important;
        z-index: 1000001 !important;
        pointer-events: auto !important;
        background: rgba(6, 7, 11, 0.82);
        backdrop-filter: blur(14px);
        border: 1px solid rgba(255, 255, 255, 0.09);
        border-radius: 999px;
        padding: 5px 104px 5px 20px;
        margin-bottom: 10px;
    }}
    .st-key-top_header_row [data-testid="stHorizontalBlock"] {{
        align-items: center !important;
        gap: 0.5rem !important;
    }}
    .st-key-top_header_row [data-testid="stColumn"] {{
        display: flex !important;
        flex-direction: column !important;
        justify-content: center !important;
    }}
    .st-key-top_header_row [data-testid="stVerticalBlock"],
    .st-key-top_header_row [data-testid="stElementContainer"],
    .st-key-top_header_row [data-testid="stMarkdownContainer"],
    .st-key-top_header_row .stButton {{
        margin: 0 !important;
        padding: 0 !important;
    }}
    .st-key-top_header_row [data-testid="stMarkdownContainer"] > p {{
        margin: 0 !important;
    }}
    .st-key-top_header_row button {{
        pointer-events: auto !important;
        position: relative;
        z-index: 1000002 !important;
        min-height: 36px !important;
        height: 36px !important;
    }}
    @keyframes signInShimmer {{
        0% {{ box-shadow: 0 0 0 0 rgba(255, 255, 255, 0.35); }}
        50% {{ box-shadow: 0 0 18px 2px rgba(255, 255, 255, 0.25); }}
        100% {{ box-shadow: 0 0 0 0 rgba(255, 255, 255, 0.35); }}
    }}
    .st-key-top_signin_btn button,
    .st-key-top_add_currencies_btn button {{
        background: #FFFFFF !important;
        color: #06070B !important;
        border: 1px solid #FFFFFF !important;
        font-weight: 700 !important;
        letter-spacing: -0.01em;
        white-space: nowrap !important;
        transition: transform 0.16s ease, box-shadow 0.22s ease, background 0.16s ease !important;
    }}
    .st-key-top_signin_btn button:hover,
    .st-key-top_add_currencies_btn button:hover {{
        background: #F1F5F9 !important;
        color: #06070B !important;
        transform: translateY(-1px) scale(1.02);
        animation: signInShimmer 1.4s ease-in-out infinite;
    }}
    .st-key-top_signin_btn button:active,
    .st-key-top_add_currencies_btn button:active {{
        transform: scale(0.96);
    }}
    .st-key-top_upgrade_btn button {{
        background: rgba(255, 255, 255, 0.08) !important;
        color: #F8FAFC !important;
        border: 1px solid rgba(255, 255, 255, 0.26) !important;
        font-weight: 600 !important;
        white-space: nowrap !important;
        transition: all 0.18s ease !important;
    }}
    .st-key-top_upgrade_btn button:hover {{
        background: rgba(255, 255, 255, 0.16) !important;
        border-color: rgba(255, 255, 255, 0.55) !important;
        transform: translateY(-1px);
    }}

    /* Unique keyframe name per coin forces smooth re-animation on every coin switch */
    @keyframes coinStageEnter_{safe_id} {{
        0% {{
            opacity: 0.30;
            transform: translateY(10px) scale(0.995);
            filter: blur(2px);
        }}
        100% {{
            opacity: 1;
            transform: translateY(0) scale(1);
            filter: blur(0);
        }}
    }}

    /* Animate cards on coin switch WITHOUT applying transform/filter to stMainBlockContainer (preserves sticky header) */
    .telemetry-strip,
    .tg-shell {{
        animation: coinStageEnter_{safe_id} 0.52s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    .telemetry-grid {{
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 8px;
    }}
    @media (max-width: 960px) {{
        .telemetry-grid {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 14px;
        }}
    }}

    /* Unified overview metric strip (inspired by clean SaaS telemetry HUD) */
    .telemetry-strip {{
        background: linear-gradient(160deg, rgba(14, 17, 27, 0.92), rgba(9, 11, 17, 0.96));
        border: 1px solid var(--hairline);
        border-top: 1px solid {glow};
        border-radius: 18px;
        padding: 18px 20px;
        margin: 8px 0 18px 0;
        box-shadow: 0 16px 40px rgba(0, 0, 0, 0.45);
    }}

    .metric-cell {{
        padding: 4px 10px;
        border-right: 1px solid rgba(148, 163, 184, 0.09);
    }}
    .metric-cell-last {{
        padding: 4px 10px;
    }}
    .metric-title {{
        font-size: 0.80rem;
        color: var(--text-muted);
        font-weight: 500;
        margin-bottom: 6px;
    }}
    .metric-row {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
    }}
    .metric-num {{
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.48rem;
        font-weight: 700;
        color: #F4F6FC;
        font-variant-numeric: tabular-nums;
        line-height: 1.15;
    }}
    .metric-delta {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.78rem;
        margin-top: 5px;
    }}

    .tone-up {{ color: #2DD4BF; }}
    .tone-down {{ color: #FB7185; }}
    .tone-warn {{ color: #FBBF24; }}
    .tone-coin {{ color: {accent}; }}

    /* Top quick-nav brand mark inside sticky bar */
    .nav-shell {{
        background: transparent;
        border: none;
        min-height: 36px;
        height: auto;
        padding: 0 4px;
        display: flex;
        align-items: center;
        gap: 10px;
        flex-wrap: nowrap;
        overflow: visible;
    }}
    .top-profile-pill {{
        display: inline-flex;
        align-items: center;
        gap: 9px;
        padding: 1px 4px 1px 12px;
        margin-left: 2px;
        border-left: 1px solid rgba(255, 255, 255, 0.14);
        background: transparent;
        min-width: 0;
        max-width: 100%;
    }}
    .top-profile-meta {{
        display: flex;
        flex-direction: column;
        justify-content: center;
        min-width: 0;
        line-height: 1.18;
    }}
    .top-profile-row1 {{
        display: flex;
        align-items: center;
        gap: 6px;
        font-size: 0.80rem;
        font-weight: 700;
        color: #F8FAFC;
        white-space: nowrap;
    }}
    .top-profile-row2 {{
        font-size: 0.68rem;
        color: #8E99B6;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        max-width: 320px;
        margin-top: 1px;
    }}
    .top-ring-wrap {{
        position: relative;
        width: 32px;
        height: 32px;
        flex-shrink: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        border-radius: 50%;
    }}
    .top-ring-inner {{
        position: relative;
        z-index: 2;
        width: 24px;
        height: 24px;
        border-radius: 50%;
        background: #090C14;
        display: flex;
        align-items: center;
        justify-content: center;
        font-family: 'Space Grotesk', sans-serif;
        font-weight: 700;
        font-size: 0.69rem;
        color: #FFFFFF;
    }}
    .brand-mark {{
        display: flex;
        align-items: center;
        gap: 10px;
        font-family: 'Space Grotesk', sans-serif;
        font-weight: 700;
        font-size: 0.98rem;
        color: #F2F5FC;
        white-space: nowrap;
    }}
    .brand-dot {{
        width: 10px;
        height: 10px;
        border-radius: 50%;
        background: {accent};
        box-shadow: 0 0 12px {accent};
        display: inline-block;
    }}

    /* Engine pill & Telegram shell */
    .engine-pill {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: rgba(18, 22, 35, 0.9);
        border: 1px solid {glow};
        color: {secondary};
        border-radius: 999px;
        padding: 4px 12px;
        font-size: 0.76rem;
        font-weight: 600;
        margin-bottom: 10px;
    }}

    .tg-shell {{
        background: linear-gradient(180deg, #0B101B 0%, #080B12 100%);
        border: 1px solid rgba(148, 163, 184, 0.15);
        border-radius: 16px;
        padding: 16px;
        box-shadow: 0 12px 30px rgba(0, 0, 0, 0.40);
    }}
    .tg-topbar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        border-bottom: 1px solid rgba(148, 163, 184, 0.10);
        padding-bottom: 10px;
        margin-bottom: 12px;
    }}
    .tg-bot-id {{
        display: flex;
        align-items: center;
        gap: 9px;
    }}
    .tg-avatar {{
        width: 30px;
        height: 30px;
        border-radius: 50%;
        background: linear-gradient(135deg, {accent}, #6366F1);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 0.92rem;
        color: #06070B;
        font-weight: 700;
    }}
    .tg-bot-name {{
        font-weight: 600;
        color: #E2ECFA;
        font-size: 0.92rem;
    }}
    .tg-bubble {{
        background: rgba(20, 29, 46, 0.78);
        border-left: 3px solid {accent};
        border-radius: 10px;
        padding: 13px 15px;
        color: #DCE6F7;
        font-size: 0.86rem;
        line-height: 1.54;
        white-space: pre-wrap;
    }}
    .tg-bubble-alert {{
        border-left-color: #F43F5E;
        background: rgba(44, 18, 30, 0.78);
    }}
    .tg-time {{
        text-align: right;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.70rem;
        color: #6B7794;
        margin-top: 8px;
    }}

    /* Clean dark buttons */
    .stButton > button {{
        border-radius: 999px;
        border: 1px solid rgba(148, 163, 184, 0.18);
        background: rgba(15, 19, 30, 0.88);
        color: #D7E0F5;
        font-weight: 500;
        transition: all 0.18s ease;
    }}
    .stButton > button:hover {{
        border-color: {accent};
        color: #FFFFFF;
        box-shadow: 0 0 16px {glow};
    }}
    .stButton > button[kind="primary"] {{
        background: linear-gradient(135deg, {accent}, {secondary});
        color: #06070B;
        border: none;
        font-weight: 700;
    }}

    /* Pro-Only Custom Animated Profile Avatar Rings */
    @keyframes proOrbitSpin {{
        0% {{ transform: rotate(0deg); }}
        100% {{ transform: rotate(360deg); }}
    }}
    @keyframes proPulseGlow {{
        0%, 100% {{ box-shadow: 0 0 12px rgba(129, 140, 248, 0.35); }}
        50% {{ box-shadow: 0 0 26px rgba(45, 212, 191, 0.65); }}
    }}
    .pro-profile-card {{
        display: flex;
        align-items: center;
        gap: 14px;
        background: linear-gradient(135deg, rgba(16, 20, 34, 0.94), rgba(9, 11, 18, 0.96));
        border: 1px solid rgba(129, 140, 248, 0.30);
        border-radius: 16px;
        padding: 14px 16px;
        animation: proPulseGlow 3.2s ease-in-out infinite;
    }}
    .pro-ring-wrap {{
        position: relative;
        width: 54px;
        height: 54px;
        flex-shrink: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        border-radius: 50%;
    }}
    .pro-ring-spin {{
        position: absolute;
        inset: 0;
        border-radius: 50%;
        padding: 3px;
        animation: proOrbitSpin 2.6s linear infinite;
        will-change: transform;
    }}
    .pro-ring-inner {{
        position: relative;
        z-index: 2;
        width: 44px;
        height: 44px;
        border-radius: 50%;
        background: #0B0E18;
        display: flex;
        align-items: center;
        justify-content: center;
        font-family: 'Space Grotesk', sans-serif;
        font-weight: 700;
        font-size: 1.05rem;
        color: #FFFFFF;
    }}
    .free-profile-card {{
        display: flex;
        align-items: center;
        gap: 14px;
        background: rgba(13, 16, 24, 0.85);
        border: 1px solid rgba(148, 163, 184, 0.16);
        border-radius: 16px;
        padding: 14px 16px;
    }}

    /* Phone-only responsive layout (<=768px): desktop/laptop layout stays 100% untouched */
    @media (max-width: 768px) {{
        [data-testid="stMainBlockContainer"] {{
            padding-top: 2.85rem !important;
            padding-left: 0.65rem !important;
            padding-right: 0.65rem !important;
        }}
        .st-key-top_header_row {{
            position: relative !important;
            top: 0 !important;
            padding: 8px 10px !important;
            border-radius: 14px !important;
            margin-bottom: 8px !important;
        }}
        .st-key-top_header_row [data-testid="stHorizontalBlock"] {{
            flex-direction: row !important;
            flex-wrap: wrap !important;
            gap: 6px !important;
            align-items: center !important;
        }}
        .st-key-top_header_row [data-testid="stHorizontalBlock"] > div:nth-child(1) {{
            flex: 1 1 100% !important;
            width: 100% !important;
            min-width: 100% !important;
        }}
        .st-key-top_header_row [data-testid="stHorizontalBlock"] > div:nth-child(2) {{
            display: none !important;
        }}
        .st-key-top_header_row [data-testid="stHorizontalBlock"] > div:nth-child(3),
        .st-key-top_header_row [data-testid="stHorizontalBlock"] > div:nth-child(4) {{
            flex: 1 1 calc(50% - 4px) !important;
            width: calc(50% - 4px) !important;
            min-width: 0 !important;
        }}
        .st-key-top_header_row button {{
            min-height: 34px !important;
            padding: 4px 8px !important;
            font-size: 0.78rem !important;
        }}
        .nav-shell {{
            height: auto !important;
            padding: 2px 4px !important;
            gap: 6px !important;
            flex-wrap: wrap !important;
        }}
        .top-profile-pill {{
            flex: 1 1 100% !important;
            border-left: none !important;
            border-top: 1px solid rgba(255, 255, 255, 0.10) !important;
            padding: 6px 2px 2px 2px !important;
            margin-left: 0 !important;
        }}
        .top-profile-row2 {{
            max-width: 100% !important;
            white-space: normal !important;
            font-size: 0.67rem !important;
        }}
        .brand-mark {{
            font-size: 0.90rem !important;
        }}

        /* Compact 2-row grid for Coin Switcher on mobile instead of 9 full-width stacked bars */
        .st-key-coin_switcher_row [data-testid="stHorizontalBlock"] {{
            flex-direction: row !important;
            flex-wrap: wrap !important;
            gap: 4px !important;
        }}
        .st-key-coin_switcher_row [data-testid="stHorizontalBlock"] > div {{
            flex: 1 1 17% !important;
            width: auto !important;
            min-width: 44px !important;
        }}
        .st-key-coin_switcher_row button {{
            min-height: 34px !important;
            height: 34px !important;
            padding: 2px 6px !important;
            font-size: 0.76rem !important;
        }}

        /* Keep 3 graph toggles & 3 AI quick-question pills on one compact row */
        .st-key-graph_mode_row [data-testid="stHorizontalBlock"],
        .st-key-ai_quick_btns_row [data-testid="stHorizontalBlock"] {{
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            gap: 5px !important;
        }}
        .st-key-graph_mode_row [data-testid="stHorizontalBlock"] > div,
        .st-key-ai_quick_btns_row [data-testid="stHorizontalBlock"] > div {{
            flex: 1 1 0 !important;
            width: 0 !important;
            min-width: 0 !important;
        }}
        .st-key-graph_mode_row button,
        .st-key-ai_quick_btns_row button {{
            min-height: 34px !important;
            padding: 4px 5px !important;
            font-size: 0.71rem !important;
            white-space: nowrap !important;
        }}

        /* Compact 2-column telemetry HUD on mobile */
        .telemetry-strip {{
            padding: 12px 10px !important;
            border-radius: 14px !important;
        }}
        .telemetry-grid {{
            grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            gap: 10px !important;
        }}
        .metric-cell, .metric-cell-last {{
            border-right: none !important;
            border-bottom: 1px solid rgba(148, 163, 184, 0.09);
            padding: 4px 6px 8px 6px !important;
        }}
        .metric-num {{
            font-size: 1.10rem !important;
        }}
        .metric-delta {{
            font-size: 0.70rem !important;
        }}
        .telemetry-grid svg {{
            width: 58px !important;
            height: 26px !important;
        }}
    }}
    </style>
    """


def build_svg_sparkline(series: pd.Series, stroke_color: str, fill_id: str) -> str:
    """Build a crisp inline SVG sparkline from the recent 24-hour price curve."""
    values = series.tail(24).astype(float).tolist()
    if len(values) < 2:
        return ""

    width = 92
    height = 34
    pad = 3
    v_min = min(values)
    v_max = max(values)
    span = max(v_max - v_min, 1e-9)

    coords: list[tuple[float, float]] = []
    for idx, val in enumerate(values):
        x = pad + (idx / (len(values) - 1)) * (width - 2 * pad)
        y = (height - pad) - ((val - v_min) / span) * (height - 2 * pad)
        coords.append((x, y))

    points_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    area_points = f"{coords[0][0]:.1f},{height} {points_str} {coords[-1][0]:.1f},{height}"
    last_x, last_y = coords[-1]

    return (
        f"<svg width='{width}' height='{height}' viewBox='0 0 {width} {height}' "
        f"xmlns='http://www.w3.org/2000/svg' style='overflow:visible; flex-shrink:0;'>"
        f"  <defs>"
        f"    <linearGradient id='{fill_id}' x1='0' y1='0' x2='0' y2='1'>"
        f"      <stop offset='0%' stop-color='{stroke_color}' stop-opacity='0.30'/>"
        f"      <stop offset='100%' stop-color='{stroke_color}' stop-opacity='0.0'/>"
        f"    </linearGradient>"
        f"  </defs>"
        f"  <polygon points='{area_points}' fill='url(#{fill_id})'/>"
        f"  <polyline fill='none' stroke='{stroke_color}' stroke-width='1.9' "
        f"stroke-linecap='round' stroke-linejoin='round' points='{points_str}'/>"
        f"  <circle cx='{last_x:.1f}' cy='{last_y:.1f}' r='2.6' fill='{stroke_color}'/>"
        f"</svg>"
    )


def build_coin_hero_canvas(
    coin_meta: dict[str, Any],
    stats: dict[str, Any],
    theme: dict[str, str],
    price_formatted: str,
    days_window: int,
) -> str:
    """Build an interactive HTML5 canvas hero with per-coin animation and live WebSocket price ticks."""
    payload = json.dumps(
        {
            "coinId": coin_meta["coin_id"],
            "name": coin_meta["name"],
            "symbol": coin_meta["symbol"],
            "binancePair": coin_meta.get("binance_pair", f"{coin_meta['symbol']}USDT"),
            "accent": theme["accent"],
            "secondary": theme["secondary"],
            "anim": theme["anim"],
            "anomalyScore": float(stats["recent_peak_anomaly_score"]),
            "isAlert": stats["momentum"] == "High Volatility Alert",
        }
    )

    change_24h = float(coin_meta["change_24h"])
    delta_color = "#2DD4BF" if change_24h >= 0 else "#FB7185"
    is_live = str(coin_meta["source"]).startswith("Live")
    src_color = "#2DD4BF" if is_live else "#FBBF24"
    mom_color = (
        "#2DD4BF"
        if stats["momentum"] == "Bullish"
        else "#FB7185"
        if stats["momentum"] == "Bearish"
        else "#FBBF24"
    )

    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500;600&family=Space+Grotesk:wght@600;700&display=swap');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: transparent;
    overflow: hidden;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    color: #F1F5FF;
  }}
  .hero-wrap {{
    position: relative;
    width: 100%;
    height: 252px;
    border-radius: 20px;
    overflow: hidden;
    background:
      radial-gradient(circle at 50% 62%, {theme['glow']}, rgba(10, 14, 26, 0.94) 58%),
      linear-gradient(180deg, #161F38 0%, #0A0E1B 58%, #05060A 100%);
    border: 1px solid rgba(148, 163, 184, 0.16);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06), 0 18px 42px rgba(0, 0, 0, 0.50);
    animation: heroReveal 0.55s cubic-bezier(0.22, 1, 0.36, 1) both;
  }}
  @keyframes heroReveal {{
    0% {{ opacity: 0; transform: scale(0.985) translateY(8px); }}
    100% {{ opacity: 1; transform: scale(1) translateY(0); }}
  }}
  /* Layer 1: Giant floating coin name behind the animated mountain/orb centerpiece (Japan poster style) */
  .giant-word {{
    position: absolute;
    inset: 0;
    z-index: 1;
    display: flex;
    align-items: flex-start;
    justify-content: center;
    padding-top: 22px;
    font-family: 'Space Grotesk', 'Inter', sans-serif;
    font-size: clamp(56px, 11vw, 126px);
    font-weight: 800;
    letter-spacing: 0.04em;
    line-height: 0.92;
    text-transform: uppercase;
    color: rgba(248, 250, 252, 0.92);
    text-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
    user-select: none;
    pointer-events: none;
    white-space: nowrap;
  }}
  canvas {{
    position: absolute;
    inset: 0;
    z-index: 2;
    width: 100%;
    height: 100%;
    display: block;
  }}
  .hud-grid {{
    position: relative;
    z-index: 3;
    height: 100%;
    padding: 16px 22px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    pointer-events: none;
  }}
  .top-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }}
  .bottom-row {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 12px;
  }}
  .coin-tag {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 5px 12px;
    border-radius: 999px;
    background: rgba(9, 12, 22, 0.72);
    border: 1px solid rgba(255, 255, 255, 0.14);
    font-size: 11.5px;
    color: {theme['secondary']};
    backdrop-filter: blur(8px);
  }}
  .coin-tag .dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: {theme['accent']};
    box-shadow: 0 0 10px {theme['accent']};
  }}
  .center-cta-pill {{
    display: inline-flex;
    align-items: center;
    gap: 12px;
    padding: 9px 22px;
    border-radius: 999px;
    background: rgba(7, 9, 16, 0.78);
    border: 1px solid rgba(255, 255, 255, 0.28);
    backdrop-filter: blur(12px);
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.50);
    margin: 0 auto;
  }}
  .price-big {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 20px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    color: #FFFFFF;
  }}
  .delta-pill {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 12.5px;
    font-weight: 600;
    color: {delta_color};
  }}
  .coin-desc {{
    font-size: 12px;
    color: #A7B2CC;
    background: rgba(7, 9, 16, 0.65);
    padding: 6px 12px;
    border-radius: 999px;
    border: 1px solid rgba(148, 163, 184, 0.14);
    backdrop-filter: blur(8px);
  }}
  .hud-pill {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 11.5px;
    padding: 5px 12px;
    border-radius: 999px;
    background: rgba(9, 12, 22, 0.74);
    border: 1px solid rgba(255, 255, 255, 0.14);
    backdrop-filter: blur(8px);
  }}
  .telemetry-readout {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    color: #A7B2CC;
    background: rgba(7, 9, 16, 0.70);
    padding: 6px 12px;
    border-radius: 999px;
    border: 1px solid rgba(148, 163, 184, 0.14);
    backdrop-filter: blur(8px);
  }}
  /* Mobile-only hero adjustments inside iframe (<=640px); desktop stays identical */
  @media (max-width: 640px) {{
    .hero-wrap {{
      height: 228px;
      border-radius: 16px;
    }}
    .hud-grid {{
      padding: 10px 12px;
    }}
    .giant-word {{
      padding-top: 38px;
      font-size: clamp(32px, 11vw, 52px);
      letter-spacing: 0.03em;
    }}
    .top-row, .bottom-row {{
      gap: 6px;
    }}
    .coin-tag, .hud-pill, .coin-desc, .telemetry-readout {{
      font-size: 9.8px;
      padding: 3px 8px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 49%;
    }}
    .center-cta-pill {{
      padding: 6px 14px;
      gap: 8px;
    }}
    .price-big {{
      font-size: 16px;
    }}
    .delta-pill {{
      font-size: 11px;
    }}
  }}
</style>
</head>
<body>
  <div class="hero-wrap" id="heroWrap">
    <div class="giant-word">{html.escape(coin_meta['name'])}</div>
    <canvas id="coinCanvas"></canvas>
    <div class="hud-grid">
      <div class="top-row">
        <div class="coin-tag">
          <span class="dot"></span>
          <span>{html.escape(coin_meta['symbol'])} · {html.escape(theme['anim_label'])}</span>
        </div>
        <div class="hud-pill" id="liveBadge" style="color:{src_color}; border-color:{src_color}55;">
          ● {html.escape(coin_meta['source'])}
        </div>
      </div>

      <div class="center-cta-pill">
        <div class="price-big" id="livePrice">{html.escape(price_formatted)}</div>
        <span style="color:rgba(255,255,255,0.28);">|</span>
        <div class="delta-pill" id="liveDelta">{change_24h:+.2f}% (24h)</div>
      </div>

      <div class="bottom-row">
        <div class="coin-desc">{html.escape(theme['tagline'])}</div>
        <div class="telemetry-readout">
          <b style="color:{mom_color};">{html.escape(stats['momentum'])}</b> · Peak {stats['recent_peak_anomaly_score']:.0f}/100 · RSI {stats['rsi']:.1f}
        </div>
      </div>
    </div>
  </div>

  <script>
    const cfg = {payload};
    const canvas = document.getElementById('coinCanvas');
    const ctx = canvas.getContext('2d');
    const livePriceEl = document.getElementById('livePrice');
    const liveDeltaEl = document.getElementById('liveDelta');
    const liveBadgeEl = document.getElementById('liveBadge');
    let lastLivePrice = null;

    function formatLiveUsd(v) {{
      if (!v || Number.isNaN(v)) return '$0.00';
      if (v >= 100) return '$' + v.toLocaleString('en-US', {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
      if (v >= 1) return '$' + v.toLocaleString('en-US', {{ minimumFractionDigits: 3, maximumFractionDigits: 3 }});
      if (v >= 0.01) return '$' + v.toLocaleString('en-US', {{ minimumFractionDigits: 4, maximumFractionDigits: 4 }});
      if (v >= 0.0001) return '$' + v.toLocaleString('en-US', {{ minimumFractionDigits: 6, maximumFractionDigits: 6 }});
      if (v >= 0.000001) return '$' + v.toLocaleString('en-US', {{ minimumFractionDigits: 8, maximumFractionDigits: 8 }});
      return '$' + v.toLocaleString('en-US', {{ minimumFractionDigits: 10, maximumFractionDigits: 10 }});
    }}

    // Real-time public Binance WebSocket ticker (updates price live every ~1s with zero API key)
    (function connectLiveTicker() {{
      if (!cfg.binancePair) return;
      try {{
        const ws = new WebSocket(`wss://data-stream.binance.vision/ws/${{cfg.binancePair.toLowerCase()}}@miniTicker`);
        ws.onmessage = (evt) => {{
          const msg = JSON.parse(evt.data);
          const price = parseFloat(msg.c);
          const open24 = parseFloat(msg.o);
          if (!price || Number.isNaN(price)) return;

          livePriceEl.textContent = formatLiveUsd(price);
          if (lastLivePrice !== null && price !== lastLivePrice) {{
            livePriceEl.style.transition = 'color 0.25s ease';
            livePriceEl.style.color = price > lastLivePrice ? '#2DD4BF' : '#FB7185';
            setTimeout(() => {{ livePriceEl.style.color = '#FFFFFF'; }}, 420);
          }}
          lastLivePrice = price;

          if (open24 > 0) {{
            const pct = ((price - open24) / open24) * 100;
            liveDeltaEl.textContent = `${{pct >= 0 ? '+' : ''}}${{pct.toFixed(2)}}% (24h)`;
            liveDeltaEl.style.color = pct >= 0 ? '#2DD4BF' : '#FB7185';
          }}

          liveBadgeEl.innerHTML = '● Live Real-Time Stream';
          liveBadgeEl.style.color = '#2DD4BF';
          liveBadgeEl.style.borderColor = 'rgba(45, 212, 191, 0.45)';
        }};
      }} catch (_) {{
        // Silently keep REST fallback if WebSocket is blocked
      }}
    }})();
    let w = 0, h = 0, dpr = window.devicePixelRatio || 1;
    let mouse = {{ x: 0.72, y: 0.5, active: false }};
    let transitionBurst = 1.0;
    let t = 0;

    function resize() {{
      const rect = canvas.getBoundingClientRect();
      w = rect.width;
      h = rect.height;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }}
    resize();
    window.addEventListener('resize', resize);

    const wrap = document.getElementById('heroWrap');
    wrap.addEventListener('mousemove', (e) => {{
      const r = wrap.getBoundingClientRect();
      mouse.x = (e.clientX - r.left) / r.width;
      mouse.y = (e.clientY - r.top) / r.height;
      mouse.active = true;
    }});
    wrap.addEventListener('mouseleave', () => {{ mouse.active = false; }});

    function hexToRgba(hex, alpha) {{
      const c = hex.replace('#', '');
      const num = parseInt(c, 16);
      const r = (num >> 16) & 255, g = (num >> 8) & 255, b = num & 255;
      return `rgba(${{r}}, ${{g}}, ${{b}}, ${{alpha}})`;
    }}

    const particles = Array.from({{ length: 64 }}, (_, i) => ({{
      a: (i / 64) * Math.PI * 2,
      r: 30 + (i % 9) * 14,
      speed: 0.004 + (i % 5) * 0.0025,
      size: 1.2 + (i % 4) * 0.7,
      offset: Math.random() * 100
    }}));

    function drawTransitionShockwave(cx, cy) {{
      if (transitionBurst <= 0.01) return;
      const radius = (1 - transitionBurst) * Math.max(w, h) * 0.55;
      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx.strokeStyle = hexToRgba(cfg.secondary, transitionBurst * 0.55);
      ctx.lineWidth = 2.5 * transitionBurst;
      ctx.stroke();
      transitionBurst *= 0.93;
    }}

    function renderFrame() {{
      const speedMul = cfg.isAlert ? 1.55 : 1.0 + (cfg.anomalyScore / 220);
      t += 0.016 * speedMul;

      ctx.clearRect(0, 0, w, h);

      const cx = (mouse.active ? mouse.x * 0.22 + 0.39 : 0.50) * w;
      const cy = (mouse.active ? mouse.y * 0.18 + 0.46 : 0.56) * h;

      // Subtle foreground mountain silhouette overlapping the bottom of the giant floating coin name
      ctx.beginPath();
      ctx.moveTo(0, h);
      ctx.lineTo(0, h * 0.78);
      ctx.quadraticCurveTo(w * 0.24, h * 0.66, w * 0.38, h * 0.56);
      ctx.lineTo(w * 0.50, h * 0.33);
      ctx.lineTo(w * 0.63, h * 0.58);
      ctx.quadraticCurveTo(w * 0.79, h * 0.68, w, h * 0.79);
      ctx.lineTo(w, h);
      ctx.closePath();
      const ridgeGrad = ctx.createLinearGradient(0, h * 0.33, 0, h);
      ridgeGrad.addColorStop(0, 'rgba(20, 26, 44, 0.88)');
      ridgeGrad.addColorStop(0.45, 'rgba(10, 13, 24, 0.94)');
      ridgeGrad.addColorStop(1, 'rgba(5, 6, 10, 0.98)');
      ctx.fillStyle = ridgeGrad;
      ctx.fill();

      // Subtle telemetry grid hairlines (Image 4 inspiration)
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.045)';
      ctx.lineWidth = 1;
      for (let gx = 40; gx < w; gx += 56) {{
        ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, h); ctx.stroke();
      }}
      for (let gy = 28; gy < h; gy += 44) {{
        ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(w, gy); ctx.stroke();
      }}

      drawTransitionShockwave(cx, cy);

      if (cfg.anim === 'orbital_genesis') {{
        // Bitcoin: rotating golden orbital rings & luminous core
        for (let i = 0; i < 4; i++) {{
          ctx.save();
          ctx.translate(cx, cy);
          ctx.rotate(t * (0.28 + i * 0.12) * (i % 2 === 0 ? 1 : -1));
          ctx.beginPath();
          ctx.ellipse(0, 0, 54 + i * 24, 24 + i * 14, i * 0.4, 0, Math.PI * 2);
          ctx.strokeStyle = hexToRgba(i % 2 === 0 ? cfg.accent : cfg.secondary, 0.36 - i * 0.05);
          ctx.lineWidth = 1.6;
          ctx.stroke();
          const px = Math.cos(t * (1.2 + i * 0.3)) * (54 + i * 24);
          const py = Math.sin(t * (1.2 + i * 0.3)) * (24 + i * 14);
          ctx.beginPath();
          ctx.arc(px, py, 3.2, 0, Math.PI * 2);
          ctx.fillStyle = cfg.secondary;
          ctx.fill();
          ctx.restore();
        }}
      }} else if (cfg.anim === 'prism_lattice') {{
        // Ethereum: breathing isometric diamond prism + orbiting nodes
        ctx.save();
        ctx.translate(cx, cy);
        const pulse = 1 + Math.sin(t * 1.6) * 0.08;
        for (let layer = 0; layer < 3; layer++) {{
          const s = (44 + layer * 24) * pulse;
          ctx.save();
          ctx.rotate(Math.sin(t * 0.5 + layer) * 0.18);
          ctx.beginPath();
          ctx.moveTo(0, -s);
          ctx.lineTo(s * 0.68, 0);
          ctx.lineTo(0, s);
          ctx.lineTo(-s * 0.68, 0);
          ctx.closePath();
          ctx.strokeStyle = hexToRgba(layer === 0 ? cfg.secondary : cfg.accent, 0.55 - layer * 0.14);
          ctx.lineWidth = 1.8;
          ctx.stroke();
          ctx.restore();
        }}
        ctx.restore();
      }} else if (cfg.anim === 'aurora_ribbon') {{
        // Solana: luminous flowing smoke/aurora waves (Image 2 inspiration)
        for (let k = 0; k < 5; k++) {{
          ctx.beginPath();
          for (let x = w * 0.28; x <= w; x += 6) {{
            const norm = (x - w * 0.28) / (w * 0.72);
            const amp = (22 + k * 9) * Math.sin(norm * Math.PI);
            const y = cy + Math.sin(x * 0.014 + t * (1.1 + k * 0.18) + k) * amp;
            if (x === w * 0.28) ctx.moveTo(x, y); else ctx.lineTo(x, y);
          }}
          ctx.strokeStyle = hexToRgba(k % 2 === 0 ? cfg.accent : cfg.secondary, 0.45 - k * 0.06);
          ctx.lineWidth = 2.2 - k * 0.25;
          ctx.stroke();
        }}
      }} else if (cfg.anim === 'crystal_wave') {{
        // Toncoin: iconic inverted faceted TON crystal diamond + high-speed shard streaks
        const levitate = Math.sin(t * 1.9) * 6;
        const tilt = Math.sin(t * 1.1) * 0.12;
        const scaleX = 0.88 + Math.abs(Math.cos(t * 0.7)) * 0.14;
        ctx.save();
        ctx.translate(cx, cy + levitate);
        ctx.rotate(tilt);
        ctx.scale(scaleX, 1);

        // Soft outer crystal aura
        const glowG = ctx.createRadialGradient(0, 0, 8, 0, 0, 86);
        glowG.addColorStop(0, hexToRgba(cfg.accent, 0.34));
        glowG.addColorStop(1, 'rgba(34, 211, 238, 0)');
        ctx.fillStyle = glowG;
        ctx.beginPath();
        ctx.arc(0, 0, 86, 0, Math.PI * 2);
        ctx.fill();

        // Outer inverted TON diamond triangle
        ctx.beginPath();
        ctx.moveTo(-48, -28);
        ctx.quadraticCurveTo(0, -38, 48, -28);
        ctx.lineTo(0, 56);
        ctx.closePath();
        ctx.strokeStyle = cfg.secondary;
        ctx.lineWidth = 3.2;
        ctx.stroke();

        // Central vertical spine & diagonal geometric facets
        ctx.beginPath();
        ctx.moveTo(0, -33);
        ctx.lineTo(0, 56);
        ctx.moveTo(-48, -28);
        ctx.lineTo(0, 8);
        ctx.lineTo(48, -28);
        ctx.strokeStyle = hexToRgba(cfg.accent, 0.80);
        ctx.lineWidth = 1.8;
        ctx.stroke();
        ctx.restore();

        // Fast Telegram/TON sharded packet streaks
        for (let s = 0; s < 5; s++) {{
          const prog = (t * 0.75 + s * 0.2) % 1;
          const sx = w * 0.18 + prog * w * 0.64;
          const sy = cy - 42 + s * 22 + Math.sin(prog * 6) * 4;
          ctx.beginPath();
          ctx.moveTo(sx - 24, sy);
          ctx.lineTo(sx, sy);
          ctx.strokeStyle = hexToRgba(cfg.secondary, Math.sin(prog * Math.PI) * 0.65);
          ctx.lineWidth = 2;
          ctx.stroke();
        }}
      }} else if (cfg.anim === 'particle_ridge') {{
        // Avalanche: iconic crimson AVAX mountain triangle with diagonal cutaway + cascading snow particles
        ctx.save();
        ctx.translate(cx, cy + 4);
        const pulse = 1 + Math.sin(t * 1.8) * 0.03;
        ctx.scale(pulse, pulse);

        // Glowing crimson outer peak triangle
        ctx.beginPath();
        ctx.moveTo(0, -64);
        ctx.lineTo(74, 48);
        ctx.lineTo(-74, 48);
        ctx.closePath();
        const avaxGrad = ctx.createLinearGradient(0, -64, 0, 48);
        avaxGrad.addColorStop(0, hexToRgba(cfg.secondary, 0.34));
        avaxGrad.addColorStop(1, hexToRgba(cfg.accent, 0.14));
        ctx.fillStyle = avaxGrad;
        ctx.fill();
        ctx.strokeStyle = cfg.accent;
        ctx.lineWidth = 2.8;
        ctx.stroke();

        // Signature diagonal avalanche slash separating peak & lower ridge
        ctx.beginPath();
        ctx.moveTo(-26, 48);
        ctx.lineTo(28, -22);
        ctx.strokeStyle = '#090D18';
        ctx.lineWidth = 9;
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(-26, 48);
        ctx.lineTo(28, -22);
        ctx.strokeStyle = hexToRgba(cfg.secondary, 0.75);
        ctx.lineWidth = 1.6;
        ctx.stroke();
        ctx.restore();

        // Cascading avalanche snow & ruby particles rushing down both slopes
        for (let i = 0; i < 28; i++) {{
          const flow = (t * 0.62 + (i % 14) / 14) % 1;
          const side = i % 2 === 0 ? 1 : -1;
          const px = cx + side * (flow * 110 + (i % 5) * 6);
          const py = (cy - 56) + flow * 116 + Math.sin(t * 4 + i) * 4;
          ctx.beginPath();
          ctx.arc(px, py, 1.5 + (i % 3) * 0.7, 0, Math.PI * 2);
          ctx.fillStyle = hexToRgba(i % 3 === 0 ? '#FFFFFF' : cfg.secondary, (1 - flow) * 0.85);
          ctx.fill();
        }}
      }} else if (cfg.anim === 'liquid_ripple') {{
        // XRP: expanding liquidity ripples + signature sweeping X-bridge wings
        for (let i = 0; i < 4; i++) {{
          const phase = ((t * 0.42 + i / 4) % 1);
          const rad = 18 + phase * 130;
          ctx.beginPath();
          ctx.arc(cx, cy, rad, 0, Math.PI * 2);
          ctx.strokeStyle = hexToRgba(cfg.accent, (1 - phase) * 0.36);
          ctx.lineWidth = 1.6;
          ctx.stroke();
        }}
        ctx.save();
        ctx.translate(cx, cy);
        const wingStretch = 1 + Math.sin(t * 2.0) * 0.05;
        ctx.scale(wingStretch, 1);
        // Upper sweeping XRP arc wing
        ctx.beginPath();
        ctx.moveTo(-66, -42);
        ctx.quadraticCurveTo(0, 6, 66, -42);
        ctx.strokeStyle = cfg.secondary;
        ctx.lineWidth = 4.2;
        ctx.lineCap = 'round';
        ctx.stroke();
        // Lower sweeping XRP arc wing
        ctx.beginPath();
        ctx.moveTo(-66, 42);
        ctx.quadraticCurveTo(0, -6, 66, 42);
        ctx.strokeStyle = cfg.accent;
        ctx.lineWidth = 4.2;
        ctx.lineCap = 'round';
        ctx.stroke();
        // Flowing cross-border liquidity packets streaking along the X-bridge
        for (let p = 0; p < 4; p++) {{
          const u = ((t * 0.8 + p * 0.25) % 1) * 2 - 1;
          const lx = u * 66;
          const ly = (p % 2 === 0 ? -1 : 1) * (1 - (1 - u * u) * 0.86) * 42;
          ctx.beginPath();
          ctx.arc(lx, ly, 3.6, 0, Math.PI * 2);
          ctx.fillStyle = '#FFFFFF';
          ctx.fill();
        }}
        ctx.restore();
      }} else if (cfg.anim === 'parachain_ring') {{
        // Polkadot: signature 6 glowing magenta orbs arranged around a 3D relay ellipse
        const dotCount = 6;
        const pts = [];
        for (let i = 0; i < dotCount; i++) {{
          const ang = (i / dotCount) * Math.PI * 2 + t * 0.52;
          const rx = 68, ry = 46;
          const px = cx + Math.cos(ang) * rx;
          const py = cy + Math.sin(ang) * ry;
          const depth = (Math.sin(ang) + 1) * 0.5;
          pts.push({{ px, py, depth, ang }});
        }}
        // Subtle parachain ring track
        ctx.beginPath();
        ctx.ellipse(cx, cy, 68, 46, 0, 0, Math.PI * 2);
        ctx.strokeStyle = hexToRgba(cfg.accent, 0.28);
        ctx.lineWidth = 1.5;
        ctx.stroke();
        // Center pulsing relay hub
        ctx.beginPath();
        ctx.arc(cx, cy, 10 + Math.sin(t * 2.4) * 2.2, 0, Math.PI * 2);
        ctx.fillStyle = hexToRgba(cfg.secondary, 0.55);
        ctx.fill();

        pts.sort((a, b) => a.depth - b.depth);
        for (const pt of pts) {{
          ctx.beginPath();
          ctx.moveTo(cx, cy);
          ctx.lineTo(pt.px, pt.py);
          ctx.strokeStyle = hexToRgba(cfg.accent, 0.16 + pt.depth * 0.22);
          ctx.lineWidth = 1.2;
          ctx.stroke();

          const orbR = 9 + pt.depth * 6;
          ctx.beginPath();
          ctx.arc(pt.px, pt.py, orbR, 0, Math.PI * 2);
          ctx.fillStyle = pt.depth > 0.5 ? cfg.accent : hexToRgba(cfg.secondary, 0.82);
          ctx.fill();
          ctx.strokeStyle = '#FFFFFF';
          ctx.lineWidth = 1.1;
          ctx.stroke();
        }}
      }} else if (cfg.anim === 'hex_beacon') {{
        // BNB: rotating geometric hexagon matrix
        ctx.save();
        ctx.translate(cx, cy);
        for (let ring = 0; ring < 3; ring++) {{
          ctx.save();
          ctx.rotate(t * (0.35 - ring * 0.1) * (ring % 2 ? -1 : 1));
          const rad = 34 + ring * 28;
          ctx.beginPath();
          for (let s = 0; s < 6; s++) {{
            const ang = (s / 6) * Math.PI * 2;
            const px = Math.cos(ang) * rad, py = Math.sin(ang) * rad;
            if (s === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
          }}
          ctx.closePath();
          ctx.strokeStyle = hexToRgba(ring === 0 ? cfg.secondary : cfg.accent, 0.55 - ring * 0.12);
          ctx.lineWidth = 1.8;
          ctx.stroke();
          ctx.restore();
        }}
        ctx.restore();
      }} else if (cfg.anim === 'oracle_mesh') {{
        // Chainlink: bold iconic double-walled glowing Hexagon + external oracle data feed packets
        ctx.save();
        ctx.translate(cx, cy);
        const hexRot = Math.sin(t * 0.6) * 0.08;
        ctx.rotate(hexRot);
        for (const [rad, lw, col] of [[48, 4.2, cfg.accent], [30, 2.4, cfg.secondary]]) {{
          ctx.beginPath();
          for (let s = 0; s < 6; s++) {{
            const ang = (s / 6) * Math.PI * 2 - Math.PI / 6;
            const hx = Math.cos(ang) * rad, hy = Math.sin(ang) * rad;
            if (s === 0) ctx.moveTo(hx, hy); else ctx.lineTo(hx, hy);
          }}
          ctx.closePath();
          ctx.strokeStyle = col;
          ctx.lineWidth = lw;
          ctx.stroke();
        }}
        ctx.restore();

        const nodes = 6;
        for (let i = 0; i < nodes; i++) {{
          const ang = (i / nodes) * Math.PI * 2 - t * 0.22;
          const nx = cx + Math.cos(ang) * 108;
          const ny = cy + Math.sin(ang) * 70;
          const tx = cx + Math.cos(ang) * 48;
          const ty = cy + Math.sin(ang) * 48;
          ctx.beginPath();
          ctx.moveTo(nx, ny);
          ctx.lineTo(tx, ty);
          ctx.strokeStyle = hexToRgba(cfg.accent, 0.35);
          ctx.lineWidth = 1.4;
          ctx.stroke();

          const pulsePos = (t * 1.1 + i * 0.18) % 1;
          ctx.beginPath();
          ctx.arc(nx + (tx - nx) * pulsePos, ny + (ty - ny) * pulsePos, 3.2, 0, Math.PI * 2);
          ctx.fillStyle = '#FFFFFF';
          ctx.fill();

          ctx.beginPath();
          ctx.arc(nx, ny, 4.8, 0, Math.PI * 2);
          ctx.fillStyle = cfg.accent;
          ctx.fill();
        }}
      }} else if (cfg.anim === 'constellation') {{
        // Cardano: iconic concentric radial starburst mandala of pulsing orbs
        ctx.beginPath();
        ctx.arc(cx, cy, 8 + Math.sin(t * 2.5) * 2, 0, Math.PI * 2);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();

        const rings = [
          {{ count: 6, r: 28, sz: 4.2, speed: 0.45 }},
          {{ count: 6, r: 54, sz: 3.4, speed: -0.32 }},
          {{ count: 12, r: 82, sz: 2.3, speed: 0.20 }},
        ];
        for (let ri = 0; ri < rings.length; ri++) {{
          const rg = rings[ri];
          for (let i = 0; i < rg.count; i++) {{
            const ang = (i / rg.count) * Math.PI * 2 + t * rg.speed + (ri === 1 ? Math.PI / 6 : 0);
            const px = cx + Math.cos(ang) * rg.r;
            const py = cy + Math.sin(ang) * rg.r * 0.80;
            if (ri === 0) {{
              ctx.beginPath();
              ctx.moveTo(cx, cy);
              ctx.lineTo(px, py);
              ctx.strokeStyle = hexToRgba(cfg.accent, 0.25);
              ctx.lineWidth = 1;
              ctx.stroke();
            }}
            ctx.beginPath();
            ctx.arc(px, py, rg.sz + Math.sin(t * 2 + i) * 0.6, 0, Math.PI * 2);
            ctx.fillStyle = ri === 0 ? cfg.secondary : cfg.accent;
            ctx.fill();
          }}
        }}
      }} else if (cfg.anim === 'radar_sweep') {{
        // Litecoin: brushed silver medallion + iconic tilted Ł crest + rapid confirmation arcs
        ctx.save();
        ctx.translate(cx, cy + 4);
        // Fast orbiting silver confirmation arcs
        for (let a = 0; a < 2; a++) {{
          ctx.beginPath();
          const startA = t * (1.8 + a * 0.8) + a * Math.PI;
          ctx.arc(0, 0, 74 + a * 14, startA, startA + 1.55);
          ctx.strokeStyle = hexToRgba(a === 0 ? '#FFFFFF' : cfg.accent, 0.65);
          ctx.lineWidth = 2.4;
          ctx.stroke();
        }}
        // Central metallic silver medallion
        ctx.beginPath();
        ctx.arc(0, 0, 56, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(203, 213, 225, 0.12)';
        ctx.fill();
        ctx.strokeStyle = cfg.secondary;
        ctx.lineWidth = 2.4;
        ctx.stroke();

        // Signature Litecoin slanted Ł mark
        ctx.strokeStyle = '#FFFFFF';
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.lineWidth = 5.4;
        ctx.beginPath();
        ctx.moveTo(-4, -30);
        ctx.lineTo(-14, 24);
        ctx.lineTo(18, 24);
        ctx.stroke();
        // Diagonal crossbar across the L stem
        ctx.lineWidth = 4.4;
        ctx.beginPath();
        ctx.moveTo(-22, 6);
        ctx.lineTo(8, -6);
        ctx.stroke();
        ctx.restore();
      }} else if (cfg.anim === 'custom_crest') {{
        // Custom user-added coin: holographic gyro rings + glowing live ticker emblem
        ctx.save();
        ctx.translate(cx, cy);
        for (let i = 0; i < 3; i++) {{
          ctx.save();
          ctx.rotate(t * (0.45 - i * 0.12) * (i % 2 === 0 ? 1 : -1));
          ctx.beginPath();
          ctx.ellipse(0, 0, 56 + i * 16, 36 + i * 12, i * 0.55, 0, Math.PI * 2);
          ctx.strokeStyle = hexToRgba(i === 0 ? cfg.secondary : cfg.accent, 0.45 - i * 0.08);
          ctx.lineWidth = 1.8;
          ctx.stroke();
          ctx.restore();
        }}
        ctx.font = '700 22px "Space Grotesk", sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillStyle = hexToRgba(cfg.secondary, 0.90);
        ctx.fillText(String(cfg.symbol || 'COIN').slice(0, 6), 0, 0);
        ctx.restore();
      }} else {{
        // Dogecoin: glowing Crescent Moon + ascending Rocket trail + spinning gold Ð crest
        const moonX = Math.min(w - 90, cx + 128);
        const moonY = Math.max(54, cy - 48);
        ctx.save();
        ctx.beginPath();
        ctx.arc(moonX, moonY, 24, 0, Math.PI * 2);
        ctx.fillStyle = hexToRgba(cfg.secondary, 0.92);
        ctx.fill();
        ctx.beginPath();
        ctx.arc(moonX - 9, moonY - 5, 20, 0, Math.PI * 2);
        ctx.fillStyle = '#0D1224';
        ctx.fill();
        ctx.restore();

        // Smooth looping ascent curve toward the moon
        const prog = (t * 0.34) % 1;
        const rx = (cx - 115) + prog * 215;
        const ry = (cy + 42) - Math.pow(prog, 0.85) * 90;
        const angle = -0.38;

        // Golden rocket exhaust sparks
        for (let k = 1; k <= 10; k++) {{
          const tp = Math.max(0, prog - k * 0.022);
          const sx = (cx - 115) + tp * 215 + Math.sin(t * 14 + k) * 2.5;
          const sy = (cy + 42) - Math.pow(tp, 0.85) * 90 + Math.cos(t * 12 + k) * 2.5;
          ctx.beginPath();
          ctx.arc(sx, sy, (11 - k) * 0.45, 0, Math.PI * 2);
          ctx.fillStyle = hexToRgba(k < 4 ? '#FFFFFF' : cfg.accent, (11 - k) * 0.08);
          ctx.fill();
        }}

        // Rocket fuselage
        ctx.save();
        ctx.translate(rx, ry);
        ctx.rotate(angle);
        ctx.beginPath();
        ctx.moveTo(18, 0);
        ctx.quadraticCurveTo(4, -9, -12, -7);
        ctx.lineTo(-15, 0);
        ctx.lineTo(-12, 7);
        ctx.quadraticCurveTo(4, 9, 18, 0);
        ctx.fillStyle = cfg.secondary;
        ctx.fill();
        ctx.beginPath();
        ctx.arc(3, 0, 3, 0, Math.PI * 2);
        ctx.fillStyle = '#0B0F1C';
        ctx.fill();
        ctx.restore();

        // Embossed spinning gold Dogecoin Ð emblem at center
        ctx.save();
        ctx.translate(cx, cy + 8);
        ctx.scale(0.85 + Math.abs(Math.cos(t * 1.1)) * 0.18, 1);
        ctx.beginPath();
        ctx.arc(0, 0, 32, 0, Math.PI * 2);
        ctx.fillStyle = hexToRgba(cfg.accent, 0.16);
        ctx.fill();
        ctx.strokeStyle = cfg.accent;
        ctx.lineWidth = 2.6;
        ctx.stroke();
        ctx.font = '700 28px "Space Grotesk", sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillStyle = cfg.secondary;
        ctx.fillText('Ð', 0, 1);
        ctx.restore();
      }}

      // Ambient drifting particles across all themes + alert sparks
      for (let i = 0; i < 20; i++) {{
        const p = particles[i];
        const px = cx + Math.cos(p.a + t * 0.25 + p.offset) * (65 + i * 4);
        const py = cy + Math.sin(p.a * 1.4 - t * 0.22) * (35 + (i % 5) * 14);
        ctx.beginPath();
        ctx.arc(px, py, p.size, 0, Math.PI * 2);
        const sparkColor = (cfg.isAlert && i % 4 === 0) ? '#F43F5E' : cfg.secondary;
        ctx.fillStyle = hexToRgba(sparkColor, 0.38);
        ctx.fill();
      }}

      requestAnimationFrame(renderFrame);
    }}
    requestAnimationFrame(renderFrame);
  </script>
</body>
</html>
"""


def build_animated_profile_html(
    user: dict[str, Any],
    anim_styles: dict[str, dict[str, str]],
    compact: bool = False,
) -> str:
    """Render a Free badge or Pro animated halo profile (compact for top bar or full card)."""
    initials = html.escape((user.get("display_name") or "U")[:2].upper())
    name = html.escape(user.get("display_name") or "User")
    tg = html.escape(user.get("telegram_username") or "@not_set")
    bio = html.escape(user.get("profile_bio") or "Crypto Showcase Explorer")
    watched_cnt = len(user.get("watched_coins") or [])
    watch_cap = 12 if user.get("is_pro") else 4
    stats_line = f"{bio} · {tg} · {watched_cnt}/{watch_cap} watched"

    if not user.get("is_pro"):
        if compact:
            return (
                f"<div class='top-profile-pill'>"
                f"  <div class='top-ring-wrap'>"
                f"    <div class='top-ring-inner' style='border:2px solid rgba(148,163,184,0.35);'>{initials}</div>"
                f"  </div>"
                f"  <div class='top-profile-meta'>"
                f"    <div class='top-profile-row1'>{name} <span style='font-size:0.68rem; color:#8C96B0; font-weight:500;'>· Free</span></div>"
                f"    <div class='top-profile-row2'>{tg} · {watched_cnt}/{watch_cap} watched</div>"
                f"  </div>"
                f"</div>"
            )
        return (
            f"<div class='free-profile-card'>"
            f"  <div class='pro-ring-inner' style='border:2px solid rgba(148,163,184,0.3);'>{initials}</div>"
            f"  <div>"
            f"    <div style='font-weight:600; color:#ECEFF7;'>{name} <span style='font-size:0.75rem; color:#8C96B0;'>· Free Plan</span></div>"
            f"    <div style='font-size:0.80rem; color:#8C96B0;'>Telegram: {tg} · {watched_cnt}/{watch_cap} watched</div>"
            f"  </div>"
            f"</div>"
        )

    anim_key = user.get("profile_anim", "aurora_halo")
    style = anim_styles.get(anim_key, next(iter(anim_styles.values())))
    grad = style["colors"]
    glow = style.get("glow", "rgba(45, 212, 191, 0.55)")

    if compact:
        return (
            f"<div class='top-profile-pill'>"
            f"  <div class='top-ring-wrap' style='box-shadow:0 0 12px {glow};'>"
            f"    <div class='pro-ring-spin' style='background:conic-gradient({grad});'></div>"
            f"    <div class='top-ring-inner'>{initials}</div>"
            f"  </div>"
            f"  <div class='top-profile-meta'>"
            f"    <div class='top-profile-row1'>{name}"
            f"      <span style='background:linear-gradient(135deg,{grad}); color:#06070B; font-size:0.64rem; "
            f"      padding:1px 7px; border-radius:999px; font-weight:700;'>PRO · {html.escape(style['name'])}</span>"
            f"    </div>"
            f"    <div class='top-profile-row2'>{stats_line}</div>"
            f"  </div>"
            f"</div>"
        )

    return (
        f"<div class='pro-profile-card' style='border-color:{glow}; box-shadow:0 0 18px {glow}; animation:none;'>"
        f"  <div class='pro-ring-wrap' style='box-shadow:0 0 14px {glow};'>"
        f"    <div class='pro-ring-spin' style='background:conic-gradient({grad});'></div>"
        f"    <div class='pro-ring-inner'>{initials}</div>"
        f"  </div>"
        f"  <div>"
        f"    <div style='font-weight:700; color:#F8FAFC;'>{name} "
        f"      <span style='background:linear-gradient(135deg,{grad}); color:#06070B; font-size:0.70rem; "
        f"      padding:2px 8px; border-radius:999px; font-weight:700; margin-left:6px;'>PRO · {html.escape(style['name'])}</span>"
        f"    </div>"
        f"    <div style='font-size:0.80rem; color:#9AA5C2; margin-top:2px;'>{stats_line}</div>"
        f"  </div>"
        f"</div>"
    )


LOTTIE_LOADER_URL = "https://lottie.host/9efa7844-0039-4a6f-9097-44b0fffc3482/0WaA1VPr1z.lottie"


def build_lottie_loader_html(
    message: str = "Hang tight, we are loading your preferences!",
    compact: bool = False,
) -> str:
    """Render the custom LottieFiles loading animation with a sleek caption underneath."""
    safe_msg = html.escape(message)
    size_px = 96 if compact else 132
    pad = "14px 16px" if compact else "20px 22px"
    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<script type="module" src="https://unpkg.com/@lottiefiles/dotlottie-wc@0.8.11/dist/dotlottie-wc.js"></script>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&display=swap');
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{
    background: transparent;
    overflow: hidden;
    font-family: 'Space Grotesk', -apple-system, BlinkMacSystemFont, sans-serif;
  }}
  .loader-card {{
    width: 100%;
    padding: {pad};
    border-radius: 18px;
    background: radial-gradient(circle at 50% 28%, rgba(129, 140, 248, 0.14), rgba(11, 14, 24, 0.94) 72%);
    border: 1px solid rgba(148, 163, 184, 0.16);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    text-align: center;
  }}
  .anim-stage {{
    position: relative;
    width: {size_px}px;
    height: {size_px}px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .fallback-ring {{
    position: absolute;
    width: {int(size_px * 0.44)}px;
    height: {int(size_px * 0.44)}px;
    border-radius: 50%;
    border: 3px solid rgba(148, 163, 184, 0.18);
    border-top-color: #2DD4BF;
    border-right-color: #818CF8;
    animation: spin 0.9s linear infinite;
    transition: opacity 0.25s ease;
  }}
  @keyframes spin {{
    to {{ transform: rotate(360deg); }}
  }}
  dotlottie-wc {{
    position: relative;
    z-index: 2;
    width: {size_px}px;
    height: {size_px}px;
    display: block;
  }}
  .loader-msg {{
    font-size: {'0.88rem' if compact else '0.96rem'};
    font-weight: 600;
    letter-spacing: -0.01em;
    color: #E2E8F8;
  }}
</style>
</head>
<body>
  <div class="loader-card">
    <div class="anim-stage">
      <div class="fallback-ring" id="fbRing"></div>
      <dotlottie-wc
        id="lottieEl"
        src="{LOTTIE_LOADER_URL}"
        autoplay
        loop
      ></dotlottie-wc>
    </div>
    <div class="loader-msg">{safe_msg}</div>
  </div>
  <script>
    if (window.customElements && window.customElements.whenDefined) {{
      window.customElements.whenDefined('dotlottie-wc').then(() => {{
        const el = document.getElementById('lottieEl');
        const fb = document.getElementById('fbRing');
        if (el && fb) {{
          el.addEventListener('load', () => {{ fb.style.opacity = '0'; }}, {{ once: true }});
          setTimeout(() => {{ fb.style.opacity = '0'; }}, 900);
        }}
      }});
    }}
  </script>
</body>
</html>
"""


def build_sparkle_burst_html() -> str:
    """Render a brief, celebratory sparkle particle burst when opening Sign In / Sign Up."""
    return """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { background: transparent; overflow: hidden; }
  canvas { width: 100%; height: 56px; display: block; }
</style>
</head>
<body>
  <canvas id="sp"></canvas>
  <script>
    const c = document.getElementById('sp');
    const ctx = c.getContext('2d');
    const dpr = window.devicePixelRatio || 1;
    function fit() {
      c.width = c.clientWidth * dpr;
      c.height = c.clientHeight * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    fit();
    const w = c.clientWidth, h = c.clientHeight;
    const colors = ['#FDE68A', '#818CF8', '#2DD4BF', '#FFFFFF', '#F472B6'];
    const sparks = Array.from({ length: 34 }, (_, i) => ({
      x: w * 0.5 + (Math.random() - 0.5) * 90,
      y: h * 0.5,
      vx: (Math.random() - 0.5) * 11,
      vy: (Math.random() - 0.5) * 3.4,
      life: 1.0,
      decay: 0.018 + Math.random() * 0.014,
      size: 2.2 + Math.random() * 3.2,
      color: colors[i % colors.length],
    }));

    function drawStar(x, y, r, alpha, color) {
      ctx.save();
      ctx.globalAlpha = Math.max(0, alpha);
      ctx.fillStyle = color;
      ctx.translate(x, y);
      ctx.beginPath();
      for (let i = 0; i < 4; i++) {
        const ang = (i * Math.PI) / 2;
        ctx.lineTo(Math.cos(ang) * r, Math.sin(ang) * r);
        ctx.lineTo(Math.cos(ang + Math.PI / 4) * (r * 0.35), Math.sin(ang + Math.PI / 4) * (r * 0.35));
      }
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }

    function tick() {
      ctx.clearRect(0, 0, w, h);
      let alive = false;
      for (const s of sparks) {
        if (s.life <= 0) continue;
        alive = true;
        s.x += s.vx;
        s.y += s.vy;
        s.vx *= 0.96;
        s.life -= s.decay;
        drawStar(s.x, s.y, s.size, s.life, s.color);
      }
      if (alive) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  </script>
</body>
</html>
"""
