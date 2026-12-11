"""AI anomaly detection and momentum classification for crypto market data.

Combines:
1. scikit-learn IsolationForest (unsupervised ML anomaly detection on price + volume features)
2. Rolling 24-hour Z-scores (statistical spike detection)
3. 14-period RSI (Relative Strength Index for momentum)
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


def compute_rsi(prices: pd.Series, period: int = 14) -> pd.Series:
    """Compute the 14-period Relative Strength Index (RSI) on a 0-100 scale."""
    delta = prices.diff()
    gains = delta.clip(lower=0.0)
    losses = -delta.clip(upper=0.0)

    avg_gain = gains.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.where(avg_loss != 0.0, np.where(avg_gain > 0.0, 100.0, 50.0))
    return rsi.fillna(50.0).clip(0.0, 100.0)


def compute_rolling_zscore(series: pd.Series, window: int = 24) -> pd.Series:
    """Compute rolling Z-score: how many standard deviations a point is from its recent mean."""
    rolling_mean = series.rolling(window=window, min_periods=6).mean()
    rolling_std = series.rolling(window=window, min_periods=6).std(ddof=0)
    zscore = (series - rolling_mean) / rolling_std.replace(0.0, np.nan)
    return zscore.fillna(0.0).clip(-10.0, 10.0)


def _describe_anomaly(row: pd.Series) -> str:
    """Generate a short hover label explaining why a point was flagged."""
    if not bool(row["is_anomaly"]):
        return "Normal activity"

    reasons: list[str] = []
    pz = float(row["price_zscore"])
    vz = float(row["volume_zscore"])
    if abs(pz) >= 1.8:
        direction = "surge" if pz > 0 else "drop"
        reasons.append(f"Price {direction} ({pz:+.1f}σ)")
    if vz >= 1.8:
        reasons.append(f"Volume spike ({vz:+.1f}σ)")
    if not reasons:
        reasons.append(f"Unusual pattern (score {row['anomaly_score']:.0f}/100)")
    return " & ".join(reasons)


def analyze_market_data(df: pd.DataFrame, contamination: float = 0.04) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run IsolationForest, rolling Z-score, and RSI analysis on hourly market data.

    Returns:
        (enriched_df, summary_dict)
    """
    if df is None or df.empty:
        raise ValueError("Need at least 12 data points to run anomaly detection.")

    out = df.copy()
    out["price"] = pd.to_numeric(out["price"], errors="coerce")
    out["volume"] = pd.to_numeric(out.get("volume", 0.0), errors="coerce").fillna(0.0)
    out = out.dropna(subset=["price"])
    out = out[out["price"] > 0].sort_values("timestamp").reset_index(drop=True)
    if len(out) < 12:
        raise ValueError("Need at least 12 data points to run anomaly detection.")

    # 1. Statistical & technical features
    out["return_pct"] = out["price"].pct_change().fillna(0.0) * 100.0
    out["price_zscore"] = compute_rolling_zscore(out["return_pct"], window=24)
    out["volume_zscore"] = compute_rolling_zscore(out["volume"], window=24)
    out["volatility_24h"] = (
        out["return_pct"].rolling(window=24, min_periods=6).std(ddof=0).fillna(0.0)
    )
    out["rsi"] = compute_rsi(out["price"], period=14)

    # 2. Unsupervised ML anomaly detection with IsolationForest
    feature_cols = ["return_pct", "price_zscore", "volume_zscore", "volatility_24h"]
    features = out[feature_cols].replace([np.inf, -np.inf], 0.0).fillna(0.0)

    scaler = StandardScaler()
    scaled_features = scaler.fit_transform(features)

    model = IsolationForest(
        n_estimators=150,
        contamination=contamination,
        random_state=42,
    )
    preds = model.fit_predict(scaled_features)
    raw_unusualness = -model.score_samples(scaled_features)

    min_u = float(np.min(raw_unusualness))
    max_u = float(np.max(raw_unusualness))
    span = max(max_u - min_u, 1e-9)

    out["is_anomaly"] = preds == -1
    out["anomaly_score"] = ((raw_unusualness - min_u) / span * 100.0).round(1)
    out["anomaly_reason"] = out.apply(_describe_anomaly, axis=1)

    # 3. Current state metrics & momentum classification
    latest_rsi = float(out["rsi"].iloc[-1])
    latest_price_z = float(out["price_zscore"].iloc[-1])
    latest_vol_z = float(out["volume_zscore"].iloc[-1])
    latest_anomaly_score = float(out["anomaly_score"].iloc[-1])
    recent_peak_score = float(out["anomaly_score"].tail(12).max())
    recent_anomalies = int(out["is_anomaly"].tail(6).sum())

    prev_24h_idx = -25 if len(out) >= 25 else 0
    change_24h_calc = (
        (float(out["price"].iloc[-1]) - float(out["price"].iloc[prev_24h_idx]))
        / max(float(out["price"].iloc[prev_24h_idx]), 1e-9)
    ) * 100.0

    is_high_volatility = (
        recent_anomalies > 0
        or abs(latest_price_z) >= 2.3
        or latest_vol_z >= 2.5
        or recent_peak_score >= 82.0
    )

    if is_high_volatility:
        momentum = "High Volatility Alert"
    elif latest_rsi >= 55.0 or (change_24h_calc >= 1.5 and latest_rsi >= 48.0):
        momentum = "Bullish"
    elif latest_rsi <= 45.0 or (change_24h_calc <= -1.5 and latest_rsi <= 52.0):
        momentum = "Bearish"
    else:
        momentum = "Bullish" if change_24h_calc >= 0 else "Bearish"

    if momentum == "High Volatility Alert" or latest_rsi >= 75.0 or latest_rsi <= 25.0:
        risk_level = "High"
    elif recent_peak_score >= 60.0 or abs(latest_price_z) >= 1.5 or latest_rsi >= 65.0 or latest_rsi <= 35.0:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    anomaly_rows = out[out["is_anomaly"]]
    latest_anomaly_time = (
        anomaly_rows["timestamp"].iloc[-1].strftime("%Y-%m-%d %H:%M UTC")
        if not anomaly_rows.empty
        else "None detected"
    )

    events = _extract_market_events(out)

    summary = {
        "momentum": momentum,
        "risk_level": risk_level,
        "rsi": round(latest_rsi, 1),
        "latest_price_zscore": round(latest_price_z, 2),
        "latest_volume_zscore": round(latest_vol_z, 2),
        "anomaly_score": round(latest_anomaly_score, 1),
        "recent_peak_anomaly_score": round(recent_peak_score, 1),
        "total_anomalies": int(out["is_anomaly"].sum()),
        "recent_anomalies_6h": recent_anomalies,
        "latest_anomaly_time": latest_anomaly_time,
        "volatility_24h": round(float(out["volatility_24h"].iloc[-1]), 2),
        "events": events,
    }
    return out, summary


def _extract_market_events(out: pd.DataFrame, max_events: int = 4) -> list[dict[str, Any]]:
    """Translate top detected price/volume anomalies into plain-English whale & market events."""
    candidates = out[out["is_anomaly"]].sort_values("timestamp", ascending=False)
    if candidates.empty:
        candidates = out.reindex(out["return_pct"].abs().sort_values(ascending=False).index)

    events: list[dict[str, Any]] = []
    last_ts: pd.Timestamp | None = None

    for _, row in candidates.iterrows():
        ts = row["timestamp"]
        if last_ts is not None and abs((last_ts - ts).total_seconds()) < 4 * 3600:
            continue

        ret = float(row["return_pct"])
        vol_z = float(row["volume_zscore"])
        score = float(row["anomaly_score"])

        if ret <= -1.2 and vol_z >= 1.5:
            title = "Whale Sell-Off / Heavy Liquidation"
            detail = (
                f"A large sell wave hit the market (volume jumped {vol_z:+.1f}σ above average), "
                f"dropping the price {ret:+.2f}% in one hour."
            )
            kind = "drop"
        elif ret <= -1.2:
            title = "Profit-Taking / Sharp Pullback"
            detail = (
                f"Sellers overwhelmed thin buy orders, pulling the price down {ret:+.2f}% "
                f"faster than normal hourly swings."
            )
            kind = "drop"
        elif ret >= 1.2 and vol_z >= 1.5:
            title = "Whale Buying / Breakout Surge"
            detail = (
                f"Heavy buying volume ({vol_z:+.1f}σ above average) poured in all at once, "
                f"pushing the price up {ret:+.2f}%."
            )
            kind = "surge"
        elif ret >= 1.2:
            title = "Rapid Momentum Rally"
            detail = f"Strong buyer demand lifted the price {ret:+.2f}% above its 24h trend."
            kind = "surge"
        elif vol_z >= 1.5:
            title = "Whale Tug-of-War (High Volume)"
            detail = (
                f"Unusually high trading volume ({vol_z:+.1f}σ) hit the order book as big buyers "
                f"and sellers battled around this price."
            )
            kind = "neutral"
        else:
            title = "Unusual Volatility Spike"
            detail = f"Combined price and volume behavior stood out from the 30-day pattern ({score:.0f}/100)."
            kind = "neutral"

        events.append(
            {
                "time": ts.strftime("%b %d, %H:%M UTC"),
                "title": title,
                "detail": detail,
                "return_pct": round(ret, 2),
                "volume_zscore": round(vol_z, 2),
                "kind": kind,
            }
        )
        last_ts = ts
        if len(events) >= max_events:
            break

    return events


def forecast_short_horizon(
    df: pd.DataFrame,
    stats: dict[str, Any],
    horizons: tuple[int, ...] | list[int] = (1, 2, 6, 12),
) -> list[dict[str, Any]]:
    """Estimate directional probabilities over the requested 1–12h horizons using ML trend + RSI."""
    from sklearn.linear_model import Ridge

    recent = df["price"].tail(24).astype(float).to_numpy()
    current_price = float(recent[-1])
    x_train = np.arange(len(recent)).reshape(-1, 1)

    model = Ridge(alpha=1.5)
    model.fit(x_train, recent)
    hourly_slope_pct = (float(model.coef_[0]) / max(current_price, 1e-9)) * 100.0

    rsi = float(stats["rsi"])
    vol_1h = max(float(stats.get("volatility_24h", 0.8)), 0.25)
    is_alert = stats["momentum"] == "High Volatility Alert"

    # RSI mean-reversion nudge when overbought/oversold
    rsi_bias = 0.0
    if rsi >= 72:
        rsi_bias = -0.18
    elif rsi <= 28:
        rsi_bias = 0.18
    elif rsi >= 56:
        rsi_bias = 0.08
    elif rsi <= 44:
        rsi_bias = -0.08

    target_hours = [max(1, min(12, int(h))) for h in horizons] or [1, 2, 6, 12]
    forecasts: list[dict[str, Any]] = []
    for hours in target_hours:
        # Dampened trend projection + RSI bias
        damp = np.sqrt(hours)
        expected_pct = (hourly_slope_pct * hours * 0.55) + (rsi_bias * damp)
        band_pct = vol_1h * damp * 0.85

        raw_conf = 52 + min(abs(expected_pct) / max(band_pct, 0.4) * 28, 34)
        if is_alert:
            raw_conf = max(55, raw_conf - 6)
        confidence = int(round(min(max(raw_conf, 51), 88)))

        if is_alert and abs(expected_pct) < band_pct * 0.45:
            headline = f"Highly likely chance to swing sharply (±{band_pct:.1f}%)"
            direction = "volatile"
        elif expected_pct >= 0.25:
            strength = "Highly likely" if confidence >= 68 else "Likely"
            headline = f"{strength} chance to rise ({expected_pct:+.2f}%)"
            direction = "up"
        elif expected_pct <= -0.25:
            strength = "Highly likely" if confidence >= 68 else "Likely"
            headline = f"{strength} chance to dip ({expected_pct:+.2f}%)"
            direction = "down"
        else:
            headline = f"Likely chance to stay steady ({expected_pct:+.2f}%)"
            direction = "flat"

        low_target = current_price * (1.0 + (expected_pct - band_pct * 0.6) / 100.0)
        high_target = current_price * (1.0 + (expected_pct + band_pct * 0.6) / 100.0)
        mid_target = current_price * (1.0 + expected_pct / 100.0)

        forecasts.append(
            {
                "horizon": f"Next {hours}h",
                "hours": hours,
                "headline": headline,
                "confidence": confidence,
                "expected_pct": round(expected_pct, 2),
                "mid_target": mid_target,
                "low_target": low_target,
                "high_target": high_target,
                "direction": direction,
            }
        )

    return forecasts


if __name__ == "__main__":
    from data_fetcher import fetch_coin_history

    for cid in ["bitcoin", "ethereum", "solana", "dogecoin"]:
        raw_df, meta = fetch_coin_history(cid, days=30)
        analyzed_df, stats = analyze_market_data(raw_df)
        print(
            f"{meta['name']} ({meta['symbol']}): "
            f"Momentum={stats['momentum']} | Risk={stats['risk_level']} | "
            f"RSI={stats['rsi']} | Z={stats['latest_price_zscore']:+.2f} | "
            f"AnomalyScore={stats['anomaly_score']}/100 | TotalAnomalies={stats['total_anomalies']}"
        )
