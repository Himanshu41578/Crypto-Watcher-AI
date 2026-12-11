"""Real-time market data fetcher for mainstream cryptocurrencies.

Uses a zero-key public API cascade so the app stays LIVE even if one provider rate-limits:
1. CoinGecko Public API (with proper browser User-Agent headers)
2. Binance Public Market Data CDN (data-api.binance.vision — real OHLC + 24h ticker)
3. CryptoCompare Public API (min-api.cryptocompare.com)
4. Deterministic offline demo fallback (only if all live APIs are unreachable)
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
import requests

COINGECKO_BASE_URL = "https://api.coingecko.com/api/v3"
BINANCE_VISION_URL = "https://data-api.binance.vision/api/v3"
CRYPTOCOMPARE_URL = "https://min-api.cryptocompare.com/data"

OVERVIEW_CACHE_TTL = 20   # 20s cache for near-real-time prices
HISTORY_CACHE_TTL = 180   # 3m cache for 30-day hourly candles
REQUEST_TIMEOUT_SECONDS = 8

HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CryptoWatcherAI/1.0",
    "Accept": "application/json",
}

# Mainstream cryptocurrencies supported out of the box.
MAINSTREAM_COINS: dict[str, dict[str, Any]] = {
    "bitcoin": {
        "name": "Bitcoin",
        "symbol": "BTC",
        "binance_pair": "BTCUSDT",
        "base_price": 92500.0,
        "base_volume": 38_500_000_000.0,
        "volatility": 0.0085,
        "seed": 101,
    },
    "ethereum": {
        "name": "Ethereum",
        "symbol": "ETH",
        "binance_pair": "ETHUSDT",
        "base_price": 3350.0,
        "base_volume": 19_200_000_000.0,
        "volatility": 0.0110,
        "seed": 102,
    },
    "solana": {
        "name": "Solana",
        "symbol": "SOL",
        "binance_pair": "SOLUSDT",
        "base_price": 195.0,
        "base_volume": 4_800_000_000.0,
        "volatility": 0.0165,
        "seed": 103,
    },
    "dogecoin": {
        "name": "Dogecoin",
        "symbol": "DOGE",
        "binance_pair": "DOGEUSDT",
        "base_price": 0.36,
        "base_volume": 3_100_000_000.0,
        "volatility": 0.0210,
        "seed": 104,
    },
    "ripple": {
        "name": "XRP",
        "symbol": "XRP",
        "binance_pair": "XRPUSDT",
        "base_price": 2.15,
        "base_volume": 5_400_000_000.0,
        "volatility": 0.0155,
        "seed": 105,
    },
    "avalanche-2": {
        "name": "Avalanche",
        "symbol": "AVAX",
        "binance_pair": "AVAXUSDT",
        "base_price": 42.5,
        "base_volume": 780_000_000.0,
        "volatility": 0.0175,
        "seed": 108,
    },
    "binancecoin": {
        "name": "BNB",
        "symbol": "BNB",
        "binance_pair": "BNBUSDT",
        "base_price": 665.0,
        "base_volume": 1_950_000_000.0,
        "volatility": 0.0105,
        "seed": 106,
    },
    "cardano": {
        "name": "Cardano",
        "symbol": "ADA",
        "binance_pair": "ADAUSDT",
        "base_price": 0.98,
        "base_volume": 1_350_000_000.0,
        "volatility": 0.0170,
        "seed": 107,
    },
    "chainlink": {
        "name": "Chainlink",
        "symbol": "LINK",
        "binance_pair": "LINKUSDT",
        "base_price": 21.8,
        "base_volume": 860_000_000.0,
        "volatility": 0.0160,
        "seed": 109,
    },
    "polkadot": {
        "name": "Polkadot",
        "symbol": "DOT",
        "binance_pair": "DOTUSDT",
        "base_price": 8.4,
        "base_volume": 420_000_000.0,
        "volatility": 0.0150,
        "seed": 110,
    },
    "litecoin": {
        "name": "Litecoin",
        "symbol": "LTC",
        "binance_pair": "LTCUSDT",
        "base_price": 108.0,
        "base_volume": 710_000_000.0,
        "volatility": 0.0125,
        "seed": 111,
    },
    "the-open-network": {
        "name": "Toncoin",
        "symbol": "TON",
        "cc_symbol": "TONCOIN",
        "binance_pair": "TONUSDT",
        "base_price": 5.9,
        "base_volume": 390_000_000.0,
        "volatility": 0.0145,
        "seed": 112,
    },
}

_CACHE: dict[tuple[Any, ...], tuple[float, Any]] = {}
_REGISTRY_LOCK = threading.RLock()
CUSTOM_COINS_REGISTRY: dict[str, dict[str, Any]] = {}

# Curated popular currencies beyond the core 12 (works even offline; live search finds thousands more)
POPULAR_EXTRA_COINS: dict[str, dict[str, Any]] = {
    "sui": {"name": "Sui", "symbol": "SUI", "binance_pair": "SUIUSDT", "base_price": 3.8, "base_volume": 1_200_000_000.0, "volatility": 0.022, "seed": 201},
    "pepe": {"name": "Pepe", "symbol": "PEPE", "binance_pair": "PEPEUSDT", "base_price": 0.000021, "base_volume": 1_900_000_000.0, "volatility": 0.032, "seed": 202},
    "shiba-inu": {"name": "Shiba Inu", "symbol": "SHIB", "binance_pair": "SHIBUSDT", "base_price": 0.000025, "base_volume": 950_000_000.0, "volatility": 0.024, "seed": 203},
    "tron": {"name": "TRON", "symbol": "TRX", "binance_pair": "TRXUSDT", "base_price": 0.28, "base_volume": 850_000_000.0, "volatility": 0.013, "seed": 204},
    "stellar": {"name": "Stellar", "symbol": "XLM", "binance_pair": "XLMUSDT", "base_price": 0.42, "base_volume": 720_000_000.0, "volatility": 0.019, "seed": 205},
    "uniswap": {"name": "Uniswap", "symbol": "UNI", "binance_pair": "UNIUSDT", "base_price": 14.5, "base_volume": 480_000_000.0, "volatility": 0.018, "seed": 206},
    "near": {"name": "NEAR Protocol", "symbol": "NEAR", "binance_pair": "NEARUSDT", "base_price": 6.4, "base_volume": 560_000_000.0, "volatility": 0.020, "seed": 207},
    "cosmos": {"name": "Cosmos Hub", "symbol": "ATOM", "binance_pair": "ATOMUSDT", "base_price": 8.9, "base_volume": 310_000_000.0, "volatility": 0.017, "seed": 208},
    "aptos": {"name": "Aptos", "symbol": "APT", "binance_pair": "APTUSDT", "base_price": 12.2, "base_volume": 410_000_000.0, "volatility": 0.021, "seed": 209},
    "arbitrum": {"name": "Arbitrum", "symbol": "ARB", "binance_pair": "ARBUSDT", "base_price": 1.05, "base_volume": 490_000_000.0, "volatility": 0.020, "seed": 210},
    "hedera-hashgraph": {"name": "Hedera", "symbol": "HBAR", "binance_pair": "HBARUSDT", "base_price": 0.29, "base_volume": 640_000_000.0, "volatility": 0.021, "seed": 211},
    "kaspa": {"name": "Kaspa", "symbol": "KAS", "binance_pair": "", "base_price": 0.15, "base_volume": 140_000_000.0, "volatility": 0.022, "seed": 212},
}


def _normalize_custom_coin(coin_id: str, name: str, symbol: str) -> dict[str, Any]:
    """Build complete metadata for any user-added custom cryptocurrency."""
    if coin_id in POPULAR_EXTRA_COINS:
        return dict(POPULAR_EXTRA_COINS[coin_id])
    sym_upper = symbol.strip().upper()
    seed = sum(ord(c) for c in coin_id) % 900 + 300
    return {
        "name": name.strip(),
        "symbol": sym_upper,
        "cc_symbol": sym_upper,
        "binance_pair": f"{sym_upper}USDT",
        "base_price": 1.0,
        "base_volume": 150_000_000.0,
        "volatility": 0.019,
        "seed": seed,
    }


def sync_custom_coins(custom_coins: dict[str, dict[str, str]] | None, replace: bool = False) -> None:
    """Thread-safely register custom currencies into the catalog without wiping concurrent users' coins."""
    with _REGISTRY_LOCK:
        if replace:
            CUSTOM_COINS_REGISTRY.clear()
        if not custom_coins:
            return
        for cid, meta in custom_coins.items():
            clean_cid = str(cid or "").strip()
            if not clean_cid or clean_cid in MAINSTREAM_COINS:
                continue
            CUSTOM_COINS_REGISTRY[clean_cid] = _normalize_custom_coin(
                clean_cid,
                str(meta.get("name", clean_cid.title())),
                str(meta.get("symbol", clean_cid[:4].upper())),
            )


def price_decimals(value: float) -> int:
    """Return adaptive decimal precision so micro-cap coins (e.g., PEPE/SHIB) never show $0.00000."""
    v = abs(float(value or 0.0))
    if v <= 0:
        return 2
    if v >= 100:
        return 2
    if v >= 1:
        return 3
    if v >= 0.01:
        return 4
    if v >= 0.0001:
        return 6
    if v >= 0.000001:
        return 8
    return 10


def format_usd(value: float) -> str:
    """Format USD prices across BTC-scale and sub-cent micro-cap tokens."""
    val = float(value or 0.0)
    if val == 0:
        return "$0.00"
    dec = price_decimals(val)
    return f"${val:,.{dec}f}"


def get_active_catalog(custom_coins: dict[str, dict[str, str]] | None = None) -> dict[str, dict[str, Any]]:
    """Return the combined dictionary of mainstream coins + custom coins (scoped cleanly if provided)."""
    with _REGISTRY_LOCK:
        if custom_coins is not None:
            sync_custom_coins(custom_coins)
            scoped: dict[str, dict[str, Any]] = dict(MAINSTREAM_COINS)
            for cid, meta in custom_coins.items():
                clean_cid = str(cid or "").strip()
                if not clean_cid or clean_cid in MAINSTREAM_COINS:
                    continue
                scoped[clean_cid] = dict(
                    CUSTOM_COINS_REGISTRY.get(clean_cid)
                    or _normalize_custom_coin(
                        clean_cid,
                        str(meta.get("name", clean_cid.title())),
                        str(meta.get("symbol", clean_cid[:4].upper())),
                    )
                )
            return scoped
        return {**MAINSTREAM_COINS, **CUSTOM_COINS_REGISTRY}


def get_coin_options(
    include_custom: bool = True,
    custom_coins: dict[str, dict[str, str]] | None = None,
) -> list[tuple[str, str]]:
    """Return a list of (coin_id, display_label) pairs for UI dropdowns."""
    if not include_custom:
        catalog = MAINSTREAM_COINS
    else:
        catalog = get_active_catalog(custom_coins=custom_coins)
    return [
        (coin_id, f"{info['name']} ({info['symbol']})")
        for coin_id, info in catalog.items()
    ]


def search_public_coins(query: str, limit: int = 8) -> list[dict[str, str]]:
    """Search CoinGecko's free /search endpoint (plus curated list) for any cryptocurrency."""
    q = query.strip().lower()
    if not q:
        return [
            {"coin_id": cid, "name": info["name"], "symbol": info["symbol"]}
            for cid, info in list(POPULAR_EXTRA_COINS.items())[:limit]
        ]

    cache_key = ("cg_search", q)
    cached = _get_cached(cache_key, 600)
    if cached is not None:
        return cached

    results: list[dict[str, str]] = []
    seen: set[str] = set(MAINSTREAM_COINS.keys())

    # Match curated extras first
    for cid, info in POPULAR_EXTRA_COINS.items():
        if cid in seen:
            continue
        if q in cid.lower() or q in info["name"].lower() or q in info["symbol"].lower():
            results.append({"coin_id": cid, "name": info["name"], "symbol": info["symbol"]})
            seen.add(cid)

    try:
        resp = requests.get(
            f"{COINGECKO_BASE_URL}/search",
            headers=HTTP_HEADERS,
            params={"query": q},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        for item in resp.json().get("coins", []):
            cid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            sym = str(item.get("symbol") or "").strip().upper()
            if cid and name and sym and cid not in seen:
                results.append({"coin_id": cid, "name": name, "symbol": sym})
                seen.add(cid)
                if len(results) >= limit:
                    break
    except Exception:
        pass

    final = results[:limit]
    _set_cached(cache_key, final)
    return final


def _get_cached(key: tuple[Any, ...], ttl: int) -> Any | None:
    """Return cached value if present and within TTL, otherwise None."""
    entry = _CACHE.get(key)
    if not entry:
        return None
    saved_at, value = entry
    if time.time() - saved_at <= ttl:
        return value
    return None


def _set_cached(key: tuple[Any, ...], value: Any) -> None:
    """Store a value in the in-memory cache with the current timestamp."""
    _CACHE[key] = (time.time(), value)


def clear_cache() -> None:
    """Clear all cached market data."""
    _CACHE.clear()


def is_history_cached(coin_id: str, days: int = 30) -> bool:
    """Return True if a coin's history is already warm in cache (for flicker-free UI loaders)."""
    return _get_cached(("history", coin_id, int(days)), HISTORY_CACHE_TTL) is not None


def _build_ohlc_from_prices(df: pd.DataFrame, volatility: float, seed: int) -> pd.DataFrame:
    """Derive clean hourly OHLC candles from spot prices when a provider omits OHLC."""
    out = df.copy()
    out["open"] = out["price"].shift(1).fillna(out["price"])
    out["close"] = out["price"]

    rng = np.random.default_rng(seed)
    wick_scale = np.maximum(out["close"] * volatility * 0.45, out["close"] * 0.001)
    upper_wick = rng.uniform(0.2, 1.0, size=len(out)) * wick_scale
    lower_wick = rng.uniform(0.2, 1.0, size=len(out)) * wick_scale

    out["high"] = np.maximum(out["open"], out["close"]) + upper_wick
    out["low"] = np.maximum(np.minimum(out["open"], out["close"]) - lower_wick, 1e-8)
    return out


def generate_mock_history(coin_id: str, days: int = 30) -> pd.DataFrame:
    """Generate deterministic fallback history if all live internet APIs fail."""
    catalog = get_active_catalog()
    info = catalog.get(coin_id, MAINSTREAM_COINS["bitcoin"])
    hours = max(int(days) * 24, 48)
    rng = np.random.default_rng(info["seed"])

    end_time = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    timestamps = [end_time - timedelta(hours=hours - 1 - i) for i in range(hours)]

    vol = float(info["volatility"])
    shocks = rng.normal(loc=0.0002, scale=vol, size=hours)
    wave = 0.002 * np.sin(np.linspace(0, 6 * np.pi, hours))
    returns = shocks + wave

    spike_indices = [int(hours * 0.30), int(hours * 0.62), hours - 8]
    returns[spike_indices[0]] = vol * 5.2
    returns[spike_indices[1]] = -vol * 4.8
    returns[spike_indices[2]] = vol * 4.5

    price_series = float(info["base_price"]) * np.cumprod(1.0 + returns)
    base_vol = float(info["base_volume"])
    volumes = base_vol * rng.lognormal(mean=0.0, sigma=0.28, size=hours)
    for idx in spike_indices:
        volumes[idx] *= 3.4
        if idx + 1 < hours:
            volumes[idx + 1] *= 2.0

    df = pd.DataFrame(
        {"timestamp": pd.to_datetime(timestamps), "price": price_series, "volume": volumes}
    )
    return _build_ohlc_from_prices(df, volatility=vol, seed=info["seed"] + 500)


def generate_mock_overview() -> pd.DataFrame:
    """Build fallback market overview metrics for all active coins."""
    rows: list[dict[str, Any]] = []
    for coin_id, info in get_active_catalog().items():
        hist = generate_mock_history(coin_id, days=7)
        latest_price = float(hist["price"].iloc[-1])
        prev_24h = float(hist["price"].iloc[-25]) if len(hist) >= 25 else float(hist["price"].iloc[0])
        change_24h = ((latest_price - prev_24h) / prev_24h) * 100.0
        rows.append(
            {
                "coin_id": coin_id,
                "name": info["name"],
                "symbol": info["symbol"],
                "current_price": latest_price,
                "change_24h": change_24h,
                "volume_24h": float(hist["volume"].iloc[-1]),
                "is_live": False,
            }
        )
    return pd.DataFrame(rows)


def _fetch_overview_coingecko() -> pd.DataFrame:
    """Fetch live overview from CoinGecko public /coins/markets."""
    catalog = get_active_catalog()
    response = requests.get(
        f"{COINGECKO_BASE_URL}/coins/markets",
        headers=HTTP_HEADERS,
        params={
            "vs_currency": "usd",
            "ids": ",".join(catalog.keys()),
            "order": "market_cap_desc",
            "per_page": len(catalog) + 5,
            "page": 1,
            "sparkline": "false",
            "price_change_percentage": "24h",
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list) or not payload:
        raise ValueError("Empty CoinGecko markets response")

    rows_by_id: dict[str, dict[str, Any]] = {}
    for item in payload:
        cid = item.get("id")
        if cid in catalog:
            rows_by_id[cid] = {
                "coin_id": cid,
                "name": catalog[cid]["name"],
                "symbol": catalog[cid]["symbol"],
                "current_price": float(item.get("current_price") or 0.0),
                "change_24h": float(item.get("price_change_percentage_24h") or 0.0),
                "volume_24h": float(item.get("total_volume") or 0.0),
                "is_live": True,
            }

    if not rows_by_id:
        raise ValueError("No matching coins in CoinGecko payload")

    ordered_rows: list[dict[str, Any]] = []
    for cid in catalog:
        if cid in rows_by_id:
            ordered_rows.append(rows_by_id[cid])
        else:
            mock_hist = generate_mock_history(cid, days=2)
            p_now = float(mock_hist["price"].iloc[-1])
            p_prev = float(mock_hist["price"].iloc[0]) or p_now
            ordered_rows.append(
                {
                    "coin_id": cid,
                    "name": catalog[cid]["name"],
                    "symbol": catalog[cid]["symbol"],
                    "current_price": p_now,
                    "change_24h": ((p_now - p_prev) / p_prev) * 100.0 if p_prev else 0.0,
                    "volume_24h": float(mock_hist["volume"].iloc[-1]),
                    "is_live": False,
                }
            )
    return pd.DataFrame(ordered_rows)


def _fetch_overview_binance() -> pd.DataFrame:
    """Fetch live 24h overview from Binance's global public market-data CDN."""
    catalog = get_active_catalog()
    # Query core mainstream pairs cleanly; custom pairs fall back gracefully if unlisted
    core_pairs = [info["binance_pair"] for info in MAINSTREAM_COINS.values() if info.get("binance_pair")]
    pair_list_json = "[" + ",".join(f'"{p}"' for p in core_pairs) + "]"
    response = requests.get(
        f"{BINANCE_VISION_URL}/ticker/24hr",
        headers=HTTP_HEADERS,
        params={"symbols": pair_list_json},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list) or not payload:
        raise ValueError("Empty Binance ticker response")

    by_pair = {item["symbol"]: item for item in payload if "symbol" in item}
    rows: list[dict[str, Any]] = []
    for cid, info in catalog.items():
        pair = info.get("binance_pair", "")
        tick = by_pair.get(pair)
        if not tick and pair and cid not in MAINSTREAM_COINS:
            try:
                single = requests.get(
                    f"{BINANCE_VISION_URL}/ticker/24hr",
                    headers=HTTP_HEADERS,
                    params={"symbol": pair},
                    timeout=4,
                )
                if single.ok:
                    tick = single.json()
            except Exception:
                tick = None
        if not tick:
            if cid in MAINSTREAM_COINS:
                raise ValueError(f"Missing pair {pair} from Binance response")
            mock_one = generate_mock_history(cid, days=2)
            p_now = float(mock_one["price"].iloc[-1])
            p_prev = float(mock_one["price"].iloc[0]) or p_now
            rows.append(
                {
                    "coin_id": cid,
                    "name": info["name"],
                    "symbol": info["symbol"],
                    "current_price": p_now,
                    "change_24h": ((p_now - p_prev) / p_prev) * 100.0,
                    "volume_24h": float(mock_one["volume"].iloc[-1]),
                    "is_live": False,
                }
            )
            continue
        rows.append(
            {
                "coin_id": cid,
                "name": info["name"],
                "symbol": info["symbol"],
                "current_price": float(tick["lastPrice"]),
                "change_24h": float(tick["priceChangePercent"]),
                "volume_24h": float(tick["quoteVolume"]),
                "is_live": True,
            }
        )
    return pd.DataFrame(rows)


def fetch_market_overview(force_refresh: bool = False) -> tuple[pd.DataFrame, str]:
    """Fetch live snapshot metrics for all mainstream + custom coins."""
    cache_key = ("overview", tuple(sorted(CUSTOM_COINS_REGISTRY.keys())))
    if not force_refresh:
        cached = _get_cached(cache_key, OVERVIEW_CACHE_TTL)
        if cached is not None:
            return cached

    # Try Binance Vision first or CoinGecko first? Try CoinGecko first per spec, then Binance Vision!
    for label, fn in [
        ("Live (CoinGecko)", _fetch_overview_coingecko),
        ("Live (Binance Public)", _fetch_overview_binance),
    ]:
        try:
            df = fn()
            result = (df, label)
            _set_cached(cache_key, result)
            return result
        except Exception:
            continue

    return (generate_mock_overview(), "Offline Demo Data")


def _fetch_history_coingecko(coin_id: str, days: int) -> pd.DataFrame:
    """Fetch hourly price and volume history from CoinGecko."""
    info = get_active_catalog()[coin_id]
    response = requests.get(
        f"{COINGECKO_BASE_URL}/coins/{coin_id}/market_chart",
        headers=HTTP_HEADERS,
        params={"vs_currency": "usd", "days": int(days)},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    prices = [
        [int(p[0]), float(p[1])]
        for p in (data.get("prices") or [])
        if isinstance(p, (list, tuple)) and len(p) >= 2 and p[1] is not None and float(p[1]) > 0
    ]
    volumes = [
        [int(v[0]), float(v[1] or 0.0)]
        for v in (data.get("total_volumes") or [])
        if isinstance(v, (list, tuple)) and len(v) >= 2 and v[0] is not None
    ]
    if len(prices) < 24:
        raise ValueError("Insufficient CoinGecko historical points")

    price_df = pd.DataFrame(prices, columns=["ts_ms", "price"])
    if volumes:
        vol_df = pd.DataFrame(volumes, columns=["ts_ms", "volume"])
        merged = pd.merge_asof(
            price_df.sort_values("ts_ms"),
            vol_df.sort_values("ts_ms"),
            on="ts_ms",
            direction="nearest",
        )
    else:
        merged = price_df.sort_values("ts_ms").copy()
        merged["volume"] = 0.0
    merged["timestamp"] = pd.to_datetime(merged["ts_ms"], unit="ms", utc=True)
    merged["price"] = pd.to_numeric(merged["price"], errors="coerce").dropna()
    merged = merged.dropna(subset=["price"])
    merged = merged[merged["price"] > 0]
    merged["volume"] = pd.to_numeric(merged["volume"], errors="coerce").fillna(0.0)
    merged = merged[["timestamp", "price", "volume"]].drop_duplicates(subset=["timestamp"])
    if len(merged) < 16:
        raise ValueError("Insufficient valid CoinGecko points after cleanup")
    return _build_ohlc_from_prices(
        merged.reset_index(drop=True),
        volatility=float(info["volatility"]),
        seed=int(info["seed"]),
    )


def _fetch_history_binance(coin_id: str, days: int) -> pd.DataFrame:
    """Fetch real hourly OHLC + USD quote volume from Binance Public Market Data CDN."""
    info = get_active_catalog()[coin_id]
    if not info.get("binance_pair"):
        raise ValueError("No Binance pair configured")
    limit = min(max(int(days) * 24, 48), 1000)
    response = requests.get(
        f"{BINANCE_VISION_URL}/klines",
        headers=HTTP_HEADERS,
        params={"symbol": info["binance_pair"], "interval": "1h", "limit": limit},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list) or len(rows) < 24:
        raise ValueError("Insufficient Binance klines")

    df = pd.DataFrame(
        [
            {
                "timestamp": pd.to_datetime(int(r[0]), unit="ms", utc=True),
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "price": float(r[4]),
                "volume": float(r[7]),  # quote asset volume in USDT (~USD)
            }
            for r in rows
        ]
    )
    return df


def _fetch_history_cryptocompare(coin_id: str, days: int) -> pd.DataFrame:
    """Fetch hourly OHLC + volume from CryptoCompare's free public API."""
    info = get_active_catalog()[coin_id]
    limit = min(max(int(days) * 24, 48), 720)
    response = requests.get(
        f"{CRYPTOCOMPARE_URL}/v2/histohour",
        headers=HTTP_HEADERS,
        params={"fsym": info.get("cc_symbol", info["symbol"]), "tsym": "USD", "limit": limit},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    rows = payload.get("Data", {}).get("Data", [])
    if len(rows) < 24:
        raise ValueError("Insufficient CryptoCompare history")

    df = pd.DataFrame(
        [
            {
                "timestamp": pd.to_datetime(int(r["time"]), unit="s", utc=True),
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "price": float(r["close"]),
                "volume": float(r.get("volumeto") or 0.0),
            }
            for r in rows
            if float(r.get("close") or 0.0) > 0
        ]
    )
    if len(df) < 24:
        raise ValueError("Insufficient valid CryptoCompare candles")
    return df


def fetch_coin_history(
    coin_id: str,
    days: int = 30,
    force_refresh: bool = False,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fetch live hourly price & volume history with multi-provider backup and caching."""
    catalog = get_active_catalog()
    if coin_id not in catalog:
        raise ValueError(f"Unsupported coin_id: {coin_id}")

    info = catalog[coin_id]
    overview_df, overview_source = fetch_market_overview(force_refresh=force_refresh)
    matched_ov = overview_df[overview_df["coin_id"] == coin_id]
    overview_row = matched_ov.iloc[0].to_dict() if not matched_ov.empty else {}

    cache_key = ("history", coin_id, int(days))
    cached_history = None if force_refresh else _get_cached(cache_key, HISTORY_CACHE_TTL)

    hist_df: pd.DataFrame | None = None
    hist_source = ""
    errors: list[str] = []

    if cached_history is not None:
        hist_df, hist_source = cached_history
        hist_df = hist_df.copy()
    else:
        for provider_name, fetcher in [
            ("Live (CoinGecko)", _fetch_history_coingecko),
            ("Live (Binance Public)", _fetch_history_binance),
            ("Live (CryptoCompare)", _fetch_history_cryptocompare),
        ]:
            try:
                hist_df = fetcher(coin_id, int(days))
                hist_source = provider_name
                _set_cached(cache_key, (hist_df.copy(), hist_source))
                break
            except Exception as exc:
                errors.append(f"{provider_name}: {type(exc).__name__}")

    if hist_df is not None:
        is_overview_live = overview_source.startswith("Live") and bool(overview_row.get("is_live", False))
        ov_price = float(overview_row.get("current_price") or 0.0)
        ov_vol = float(overview_row.get("volume_24h") or 0.0)
        current_price = (
            ov_price
            if is_overview_live and ov_price > 0
            else float(hist_df["price"].iloc[-1])
        )
        prev_24h = float(hist_df["price"].iloc[-25]) if len(hist_df) >= 25 else float(hist_df["price"].iloc[0])
        computed_change = ((current_price - prev_24h) / prev_24h) * 100.0 if prev_24h else 0.0
        change_24h = float(overview_row.get("change_24h") or 0.0) if is_overview_live else computed_change
        volume_24h = (
            ov_vol
            if is_overview_live and ov_vol > 0
            else float(hist_df["volume"].tail(24).sum())
        )

        # Anchor final point of chart to the freshest live spot price
        hist_df.loc[hist_df.index[-1], "price"] = current_price
        hist_df.loc[hist_df.index[-1], "close"] = current_price

        meta = {
            "coin_id": coin_id,
            "name": info["name"],
            "symbol": info["symbol"],
            "binance_pair": info["binance_pair"],
            "current_price": current_price,
            "change_24h": change_24h,
            "volume_24h": volume_24h,
            "source": hist_source,
            "cached": cached_history is not None,
            "note": "",
        }
        return hist_df, meta

    # Only reached if all 3 live providers fail (e.g., completely offline)
    mock_df = generate_mock_history(coin_id, days=days)
    latest_price = float(mock_df["price"].iloc[-1])
    prev_24h = float(mock_df["price"].iloc[-25]) if len(mock_df) >= 25 else float(mock_df["price"].iloc[0])
    change_24h = ((latest_price - prev_24h) / prev_24h) * 100.0 if prev_24h else 0.0
    meta = {
        "coin_id": coin_id,
        "name": info["name"],
        "symbol": info["symbol"],
        "binance_pair": info["binance_pair"],
        "current_price": latest_price,
        "change_24h": change_24h,
        "volume_24h": float(mock_df["volume"].iloc[-1]),
        "source": "Offline Demo Data",
        "cached": False,
        "note": f"Offline fallback active ({'; '.join(errors) or 'No internet'}).",
    }
    return mock_df, meta


def fetch_coin_news(coin_id: str, limit: int = 4) -> list[dict[str, str]]:
    """Fetch recent public crypto headlines for a coin from CryptoCompare (zero key)."""
    info = get_active_catalog().get(coin_id, MAINSTREAM_COINS["bitcoin"])
    cache_key = ("news", coin_id)
    cached = _get_cached(cache_key, HISTORY_CACHE_TTL)
    if cached is not None:
        return cached

    try:
        response = requests.get(
            f"{CRYPTOCOMPARE_URL}/v2/news/",
            headers=HTTP_HEADERS,
            params={"categories": info["symbol"], "lang": "EN"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        articles = response.json().get("Data", [])[:limit]
        cleaned = [
            {
                "title": str(a.get("title", "")).strip(),
                "source": str(a.get("source_info", {}).get("name") or a.get("source") or "Crypto News"),
                "published": datetime.fromtimestamp(int(a.get("published_on", 0)), tz=timezone.utc).strftime("%b %d, %H:%M UTC"),
                "url": str(a.get("url", "")),
            }
            for a in articles
            if a.get("title")
        ]
        _set_cached(cache_key, cleaned)
        return cleaned
    except Exception:
        return []


def fetch_all_coins_comparison(days: int = 14) -> pd.DataFrame:
    """Fetch aligned, normalized % performance curves for all active coins in parallel."""
    from concurrent.futures import ThreadPoolExecutor

    catalog = get_active_catalog()
    cache_key = ("all_comparison_v2", int(days), tuple(sorted(CUSTOM_COINS_REGISTRY.keys())))
    cached = _get_cached(cache_key, HISTORY_CACHE_TTL)
    if cached is not None:
        return cached.copy()

    def _load_one(cid: str) -> tuple[str, pd.DataFrame] | None:
        df = None
        for fn in (_fetch_history_binance, _fetch_history_cryptocompare, _fetch_history_coingecko):
            try:
                df = fn(cid, int(days))
                break
            except Exception:
                continue
        if df is None or df.empty:
            df = generate_mock_history(cid, days=days)
        return cid, df.sort_values("timestamp").reset_index(drop=True)

    with ThreadPoolExecutor(max_workers=6) as pool:
        raw_results = [res for res in pool.map(_load_one, catalog.keys()) if res is not None]

    if not raw_results:
        return pd.DataFrame()

    # Align all coins onto a single shared hourly timeline so no coin ever drifts horizontally
    target_len = min(len(df) for _, df in raw_results)
    target_len = min(target_len, max(int(days) * 24, 48))

    ref_df = dict(raw_results).get("bitcoin", raw_results[0][1])
    shared_ts = ref_df["timestamp"].tail(target_len).dt.floor("h").reset_index(drop=True)

    frames: list[pd.DataFrame] = []
    for cid, df in raw_results:
        info = catalog[cid]
        tail_prices = df["price"].tail(target_len).astype(float).reset_index(drop=True)
        base_price = float(tail_prices.iloc[0]) or 1.0
        frames.append(
            pd.DataFrame(
                {
                    "timestamp": shared_ts,
                    "coin_id": cid,
                    "name": info["name"],
                    "symbol": info["symbol"],
                    "pct_change": ((tail_prices - base_price) / base_price) * 100.0,
                    "price": tail_prices,
                }
            )
        )

    combined = pd.concat(frames, ignore_index=True)
    _set_cached(cache_key, combined.copy())
    return combined


if __name__ == "__main__":
    print(f"Configured mainstream coins: {len(MAINSTREAM_COINS)}")
    overview, ov_source = fetch_market_overview()
    print(f"Overview source: {ov_source} | rows: {len(overview)}")
    for cid in ["bitcoin", "ethereum", "solana", "dogecoin"]:
        hist_df, coin_meta = fetch_coin_history(cid, days=30)
        print(
            f"- {coin_meta['name']} ({coin_meta['symbol']}): "
            f"${coin_meta['current_price']:,.4f} | 24h={coin_meta['change_24h']:+.2f}% | "
            f"points={len(hist_df)} | source={coin_meta['source']}"
        )
