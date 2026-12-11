"""Telegram bot command listener for @WatcherAI_1722_bot (/start, /track, /help).

Can run automatically as a background daemon inside Streamlit or standalone via:
    python telegram_bot.py
"""

from __future__ import annotations

import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

from ai_detector import analyze_market_data, forecast_short_horizon
from data_fetcher import (
    MAINSTREAM_COINS,
    fetch_coin_history,
    fetch_market_overview,
    format_usd as _fmt_price,
    get_active_catalog,
    sync_custom_coins,
)
from user_store import (
    _ALERT_LOCK,
    _load_chat_cache,
    _save_chat_cache,
    build_next_alert_state,
    get_logged_in_users,
    get_user_by_telegram,
    get_user_watch_limit,
    should_send_reversal_alert,
    update_user_preferences,
)

_LOCK = threading.Lock()
_BOT_THREAD: threading.Thread | None = None
STATUS_PATH = Path(__file__).with_name("bot_status.txt")

DRASTIC_BURST_PCT = 2.5    # ±2.5% sudden live jump/drop between ~45s checks
DRASTIC_24H_PCT = 5.0      # ±5.0% major 24h price swing
MAX_SANE_BURST_PCT = 35.0  # Ignore impossible single-tick API-provider glitches
ALERT_COOLDOWN_SEC = 5400  # 1.5-hour cooldown per coin (within 1-2h limit)
PREDICT_COOLDOWN_SEC = 10800  # 3-hour cooldown per user for manual Pro /predict
WATCHLIST_DIGEST_INTERVAL_SEC = 7200  # Scheduled selected-coins update every 2 hours

START_REPLY_TEXT = (
    "Hi, Welcome to my Bot, after signing in you can use /track anytime to get updates!"
)


def _set_status(msg: str) -> None:
    """Write a short diagnostic status line so the app can inspect bot health."""
    try:
        STATUS_PATH.write_text(f"{time.strftime('%H:%M:%S')} - {msg}", encoding="utf-8")
    except Exception:
        pass


def get_bot_status() -> str:
    """Return latest background Telegram bot poller status."""
    if not STATUS_PATH.exists():
        return "Starting..."
    try:
        return STATUS_PATH.read_text(encoding="utf-8").strip()
    except Exception:
        return "Unknown"


def _send_message(bot_token: str, chat_id: int, text: str) -> bool:
    """Send a Telegram message safely (trimmed to Telegram's 4096-char limit)."""
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text[:4000]},
            timeout=15,
        )
        resp.raise_for_status()
        return True
    except Exception as exc:
        _set_status(f"sendMessage error: {type(exc).__name__}: {exc}")
        return False


def build_track_report(username: str = "", chat_id: int | None = None) -> str:
    """Build an instant /track report of live prices, drops, and spikes."""
    user = get_user_by_telegram(username=username, chat_id=chat_id)
    if user and user.get("custom_coins"):
        sync_custom_coins(user["custom_coins"])
    active_catalog = get_active_catalog()
    overview_df, source = fetch_market_overview(force_refresh=True)

    lines = [f"📊 INSTANT MARKET TRACKER ({source})", ""]

    if user and user.get("watched_coins"):
        max_coins = get_user_watch_limit(user)
        watched = [c for c in user["watched_coins"] if c in active_catalog][:max_coins]
        thresh = float(user.get("spike_threshold_pct", 2.5))
        is_pro = bool(user.get("is_pro"))

        def _watch_row(cid: str) -> str | None:
            try:
                df, meta = fetch_coin_history(cid, days=7)
                an, st_dict = analyze_market_data(df)
                ch24 = float(meta["change_24h"])
                l1h = float(an["return_pct"].iloc[-1])
                peak = float(st_dict["recent_peak_anomaly_score"])
                if abs(ch24) >= thresh or abs(l1h) >= thresh * 0.6 or peak >= 78:
                    tag = "🚀 SPIKE" if (ch24 >= 0 or l1h >= 0) else "🔻 DROP"
                else:
                    tag = "✅ Calm"
                row_txt = f"• {meta['symbol']}: {_fmt_price(float(meta['current_price']))} ({ch24:+.2f}% 24h | {l1h:+.2f}% 1h) {tag}"
                if is_pro:
                    fc2 = forecast_short_horizon(an, st_dict)[1]
                    row_txt += f"\n   🔮 Pro 2h: {fc2['headline']} ({fc2['confidence']}%)"
                return row_txt
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=min(6, len(watched))) as pool:
            w_lines = [r for r in pool.map(_watch_row, watched) if r]

        if w_lines:
            lines.append(f"⭐ Your Watchlist ({user['display_name']}):")
            lines.extend(w_lines)
            lines.append("")

    spikes = overview_df[overview_df["change_24h"] >= 2.0].sort_values("change_24h", ascending=False)
    drops = overview_df[overview_df["change_24h"] <= -2.0].sort_values("change_24h", ascending=True)

    if not spikes.empty:
        lines.append("🚀 Active Spikes (24h >= +2%):")
        for _, r in spikes.head(4).iterrows():
            lines.append(f"• {r['symbol']}: {_fmt_price(float(r['current_price']))} ({float(r['change_24h']):+.2f}%)")
        lines.append("")

    if not drops.empty:
        lines.append("🔻 Active Drops (24h <= -2%):")
        for _, r in drops.head(4).iterrows():
            lines.append(f"• {r['symbol']}: {_fmt_price(float(r['current_price']))} ({float(r['change_24h']):+.2f}%)")
        lines.append("")

    lines.append("🪙 All Mainstream Coins:")
    for _, r in overview_df.iterrows():
        ch = float(r["change_24h"])
        icon = "🟢" if ch > 0 else "🔴" if ch < 0 else "⚪"
        lines.append(f"{icon} {r['symbol']}: {_fmt_price(float(r['current_price']))} ({ch:+.2f}%)")

    lines.append("\nEducational tracker only — not financial advice.")
    return "\n".join(lines)


def _parse_predict_horizon(horizon_arg: str) -> tuple[int | None, str | None]:
    """Parse optional hour argument (1–12) for /predict commands."""
    raw = str(horizon_arg or "").strip()
    if not raw:
        return None, None
    match = re.fullmatch(r"([+-]?\d+)\s*(?:h|hr|hrs|hour|hours)?", raw.lower())
    if not match:
        return None, (
            "Invalid horizon format. Use whole hours from 1 to 12:\n"
            "e.g. /predict 1, /predict 6, /predict 12 (or plain /predict for 1h/2h/6h/12h)."
        )
    hours = int(match.group(1))
    if hours < 1 or hours > 12:
        return None, (
            "Please choose a prediction horizon between 1 and 12 hours "
            "(e.g. /predict 1 up to /predict 12)."
        )
    return hours, None


def build_predict_report(
    username: str = "",
    chat_id: int | None = None,
    horizon_arg: str = "",
) -> str:
    """Build an on-demand Pro-only /predict [1-12] rise/fall forecast across watched coins (3h cooldown)."""
    with _ALERT_LOCK:
        user = get_user_by_telegram(username=username, chat_id=chat_id)
        if not user:
            return (
                "🔒 Please sign in at the Crypto Watcher AI website and link your Telegram account "
                "before using /predict."
            )

        if not user.get("is_pro"):
            return (
                "🔒 /predict is a Pro-only feature ($9.99/mo).\n"
                "Free accounts include /track and spike/drop alerts only — upgrade via Ethereum checkout "
                "in the app to unlock on-demand AI rise/fall predictions!"
            )

        target_hours, parse_err = _parse_predict_horizon(horizon_arg)
        if parse_err:
            return parse_err

        now_ts = time.time()
        last_pred_ts = float(user.get("last_predict_ts") or 0.0)
        elapsed = now_ts - last_pred_ts
        if elapsed < PREDICT_COOLDOWN_SEC:
            rem = int(PREDICT_COOLDOWN_SEC - elapsed)
            hrs = rem // 3600
            mins = (rem % 3600) // 60
            return (
                f"⏳ 3-Hour Cooldown Active for /predict.\n"
                f"Please wait {hrs}h {mins}m before requesting your next Pro prediction.\n"
                f"(You can still use /track anytime for live prices!)"
            )

        if user.get("custom_coins"):
            sync_custom_coins(user["custom_coins"])
        active_catalog = get_active_catalog()
        max_coins = get_user_watch_limit(user)
        watched = [c for c in user.get("watched_coins", []) if c in active_catalog][:max_coins]
        if not watched:
            return (
                f"You haven't selected any watched coins yet! Pick 1–{max_coins} coins in your Crypto Watcher AI profile first."
            )

        # Pre-warm market overview once so parallel coin workers share cached prices cleanly
        try:
            fetch_market_overview()
        except Exception:
            pass

        horizons = (target_hours,) if target_hours is not None else (1, 2, 6, 12)
        compact_mode = len(watched) > 5 and target_hours is None

        def _predict_one(cid: str) -> str | None:
            try:
                df, meta = fetch_coin_history(cid, days=7)
                an, st_dict = analyze_market_data(df)
                forecasts = forecast_short_horizon(an, st_dict, horizons=horizons)
                price = float(meta["current_price"])
                ch24 = float(meta["change_24h"])

                block = [
                    f"🪙 {meta['name']} ({meta['symbol']}) — {_fmt_price(price)} ({ch24:+.2f}% 24h)"
                ]
                if compact_mode:
                    # Keep 6–12 Pro coins comfortably inside Telegram's 4096-char message limit
                    def _short(fc: dict[str, Any]) -> str:
                        tag = "Rise" if fc["direction"] == "up" else "Dip" if fc["direction"] == "down" else "Swing" if fc["direction"] == "volatile" else "Steady"
                        return f"{fc['horizon'].replace('Next ', '')}: {tag} ({fc['confidence']}% | {_fmt_price(float(fc['mid_target']))})"

                    block.append(f"  {_short(forecasts[0])} · {_short(forecasts[1])}")
                    block.append(f"  {_short(forecasts[2])} · {_short(forecasts[3])}")
                else:
                    for fc in forecasts:
                        arrow = (
                            "📈"
                            if fc["direction"] == "up"
                            else "📉"
                            if fc["direction"] == "down"
                            else "⚡"
                            if fc["direction"] == "volatile"
                            else "➖"
                        )
                        est_lo = _fmt_price(float(fc["low_target"]))
                        est_hi = _fmt_price(float(fc["high_target"]))
                        block.append(
                            f"  {arrow} {fc['horizon']}: {fc['headline']} ({fc['confidence']}% | {est_lo}–{est_hi})"
                        )
                return "\n".join(block)
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=min(12, len(watched))) as pool:
            coin_blocks = [res for res in pool.map(_predict_one, watched) if res]

        if not coin_blocks:
            return "Could not compute predictions right now. Please try again in a moment."

        if user.get("username"):
            update_user_preferences(str(user["username"]), {"last_predict_ts": now_ts})

        horizon_label = f"NEXT {target_hours}H" if target_hours is not None else "1H / 2H / 6H / 12H"
        header = (
            f"🔮 PRO AI PRICE PREDICTIONS — {horizon_label} ({user['display_name']})\n"
            f"Selected Watchlist ({len(coin_blocks)} coin{'s' if len(coin_blocks) != 1 else ''}) · Next /predict in 3 hours\n"
        )
        footer = (
            "\n⚠️ Disclaimer: All forecasts are statistical ML probabilities for educational purposes only — "
            "NOT financial, investment, or trading advice."
        )
        return header + "\n" + "\n\n".join(coin_blocks) + "\n" + footer


def _handle_command(
    bot_token: str,
    chat_id: int,
    uname: str,
    cmd: str,
    arg_text: str = "",
) -> None:
    """Process one Telegram bot command safely in its own try/except."""
    try:
        if cmd == "/start":
            _send_message(bot_token, chat_id, START_REPLY_TEXT)
        elif cmd == "/track":
            report = build_track_report(username=uname, chat_id=chat_id)
            _send_message(bot_token, chat_id, report)
        elif cmd == "/predict":
            report = build_predict_report(username=uname, chat_id=chat_id, horizon_arg=arg_text)
            _send_message(bot_token, chat_id, report)
        elif cmd == "/help":
            _send_message(
                bot_token,
                chat_id,
                "Available commands:\n"
                "/start — Link your Telegram account\n"
                "/track — Show all live prices, drops & spikes right now\n"
                "/predict [1-12] — Pro AI rise/fall predictions for 1–12h (e.g. /predict 1, /predict 12; 3h cooldown)",
            )
    except Exception as exc:
        _send_message(bot_token, chat_id, f"Could not fetch live prices right now ({type(exc).__name__}).")


def _check_drastic_moves_and_broadcast(
    bot_token: str,
    prev_prices: dict[str, float],
    cooldowns: dict[str, float],
) -> None:
    """Check all mainstream coins for live drastic moves & enforce a 1.5-2h cooldown (max 2 on huge reversal)."""
    try:
        overview_df, source = fetch_market_overview(force_refresh=True)
        # Never broadcast alerts from simulated/offline fallback prices
        if not str(source).startswith("Live"):
            return

        now_ts = time.time()
        candidates: list[dict[str, Any]] = []

        for _, row in overview_df.iterrows():
            if row.get("is_live") is False:
                continue
            cid = str(row["coin_id"])
            sym = str(row["symbol"])
            name = str(row["name"])
            price = float(row["current_price"])
            ch24 = float(row["change_24h"])
            if price <= 0:
                continue

            prev = prev_prices.get(cid)
            burst_pct = ((price - prev) / prev * 100.0) if (prev and prev > 0) else 0.0
            prev_prices[cid] = price

            # Ignore impossible single-poll API-provider mismatches (e.g., >35% in 45s)
            if abs(burst_pct) >= MAX_SANE_BURST_PCT:
                continue

            is_burst = abs(burst_pct) >= DRASTIC_BURST_PCT
            is_major_24h = abs(ch24) >= DRASTIC_24H_PCT

            if is_burst or is_major_24h:
                direction = "SPIKE" if (burst_pct > 0 or (not is_burst and ch24 >= 0)) else "DROP"
                verb = "SURGED" if direction == "SPIKE" else "DROPPED"
                emoji = "🚀" if direction == "SPIKE" else "🚨"
                burst_note = f" | Sudden move: {burst_pct:+.2f}%" if is_burst else ""
                candidates.append(
                    {
                        "coin_id": cid,
                        "direction": direction,
                        "price": price,
                        "burst_pct": burst_pct,
                        "text": (
                            f"{emoji} DRASTIC PRICE ALERT — {name} ({sym})\n"
                            f"{name} just {verb}!\n"
                            f"Live Price: {_fmt_price(price)}\n"
                            f"24h Change: {ch24:+.2f}%{burst_note}\n"
                            f"Send /track for full market breakdown."
                        ),
                    }
                )

        if not candidates:
            return

        with _ALERT_LOCK:
            logged_in = get_logged_in_users()
            sent_count = 0
            for user in logged_in:
                if not user.get("auto_alerts_enabled", True):
                    continue
                chat_id = user.get("telegram_chat_id")
                uname = str(user.get("username") or "").strip().lower()
                if chat_id is None:
                    continue

                thresh = float(user.get("spike_threshold_pct", 3.0))
                user_states = dict(user.get("last_alert_state") or {})
                user_changed = False

                for cand in candidates:
                    cid = cand["coin_id"]
                    if not should_send_reversal_alert(
                        user_states.get(cid),
                        direction=cand["direction"],
                        price=cand["price"],
                        last_1h=cand["burst_pct"],
                        threshold=thresh,
                        now_ts=now_ts,
                    ):
                        continue
                    if _send_message(bot_token, int(chat_id), cand["text"]):
                        user_states[cid] = build_next_alert_state(
                            user_states.get(cid),
                            direction=cand["direction"],
                            price=cand["price"],
                            now_ts=now_ts,
                        )
                        user_changed = True
                        sent_count += 1

                if user_changed and uname:
                    update_user_preferences(uname, {"last_alert_state": user_states})

        if sent_count:
            _set_status(f"Sent {sent_count} drastic reversal alert(s) to logged-in users")
    except Exception:
        pass


def _send_2h_watchlist_digests(bot_token: str) -> None:
    """Notify each logged-in user about ONLY their selected watchlist coins every 2 hours."""
    try:
        now_ts = time.time()
        with _ALERT_LOCK:
            logged_in = get_logged_in_users()
            sent_users = 0

            for user in logged_in:
                if not user.get("auto_alerts_enabled", True):
                    continue
                chat_id = user.get("telegram_chat_id")
                uname = str(user.get("username") or "").strip().lower()
                if chat_id is None or not uname:
                    continue

                # Baseline from last_2h_digest_ts (or last_login_ts so brand-new logins wait 2h after login summary)
                last_digest = float(user.get("last_2h_digest_ts") or user.get("last_login_ts") or 0.0)
                if last_digest == 0.0:
                    update_user_preferences(uname, {"last_2h_digest_ts": now_ts})
                    continue
                if (now_ts - last_digest) < WATCHLIST_DIGEST_INTERVAL_SEC:
                    continue

                if user.get("custom_coins"):
                    sync_custom_coins(user["custom_coins"])
                catalog = get_active_catalog()
                max_coins = get_user_watch_limit(user)
                watched = [c for c in user.get("watched_coins", []) if c in catalog][:max_coins]
                if not watched:
                    continue

                thresh = float(user.get("spike_threshold_pct", 3.0))
                is_pro = bool(user.get("is_pro"))

                def _digest_row(cid: str) -> str | None:
                    try:
                        df, meta = fetch_coin_history(cid, days=7)
                        if not str(meta.get("source", "")).startswith("Live"):
                            return None
                        an, st_dict = analyze_market_data(df)
                        ch24 = float(meta["change_24h"])
                        l1h = float(an["return_pct"].iloc[-1])
                        peak = float(st_dict["recent_peak_anomaly_score"])
                        is_1h = abs(l1h) >= thresh * 0.6
                        if abs(ch24) >= thresh or is_1h or peak >= 78:
                            is_up = (l1h >= 0) if is_1h else (ch24 >= 0)
                            tag = "🚀 SPIKE" if is_up else "🔻 DROP"
                        else:
                            tag = "✅ Calm"
                        row_line = (
                            f"• {meta['symbol']}: {_fmt_price(float(meta['current_price']))} "
                            f"({ch24:+.2f}% 24h | {l1h:+.2f}% 1h) {tag}"
                        )
                        if is_pro:
                            fc2 = forecast_short_horizon(an, st_dict)[1]
                            row_line += f"\n   🔮 2h: {fc2['headline']} ({fc2['confidence']}%)"
                        return row_line
                    except Exception:
                        return None

                with ThreadPoolExecutor(max_workers=min(6, len(watched))) as pool:
                    rows = [r for r in pool.map(_digest_row, watched) if r]

                if not rows:
                    continue

                msg = "\n".join(
                    [
                        f"⏰ 2-HOUR WATCHLIST UPDATE ({user['display_name']})",
                        f"Your selected coins ({len(rows)}/{max_coins} max):",
                        "",
                        *rows,
                        "",
                        "Send /track anytime for instant prices"
                        + (" or /predict for Pro forecasts." if is_pro else "."),
                        "Educational tracker only — not financial advice.",
                    ]
                )
                if _send_message(bot_token, int(chat_id), msg):
                    update_user_preferences(uname, {"last_2h_digest_ts": now_ts})
                    sent_users += 1

        if sent_users:
            _set_status(f"Sent 2-hour scheduled watchlist update to {sent_users} user(s)")
    except Exception:
        pass


def _poll_loop() -> None:
    """Continuously poll Telegram updates for /start, /track, and monitor drastic price moves."""
    offset: int | None = None
    webhook_cleared = False
    prev_prices: dict[str, float] = {}
    cooldowns: dict[str, float] = {}
    last_drastic_check = 0.0
    last_digest_check = 0.0

    while True:
        load_dotenv(override=True)
        bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        if not bot_token:
            _set_status("Waiting for TELEGRAM_BOT_TOKEN in .env")
            time.sleep(8)
            continue

        if not webhook_cleared:
            try:
                requests.get(
                    f"https://api.telegram.org/bot{bot_token}/deleteWebhook",
                    params={"drop_pending_updates": "false"},
                    timeout=8,
                )
                webhook_cleared = True
            except Exception:
                pass

        try:
            params: dict[str, Any] = {"limit": 50, "timeout": 4}
            if offset is not None:
                params["offset"] = offset
            resp = requests.get(
                f"https://api.telegram.org/bot{bot_token}/getUpdates",
                params=params,
                timeout=10,
            )
            if resp.status_code == 409:
                _set_status("409 Conflict (another poller active) — retrying...")
                time.sleep(5)
                continue
            resp.raise_for_status()
            updates = resp.json().get("result", [])
            _set_status(f"Online & polling (@WatcherAI_1722_bot)")

            if updates:
                chat_cache = _load_chat_cache()
                cache_dirty = False
                for item in updates:
                    offset = int(item["update_id"]) + 1
                    msg = item.get("message") or item.get("edited_message") or {}
                    chat = msg.get("chat") or {}
                    sender = msg.get("from") or {}
                    chat_id = chat.get("id")
                    uname = str(chat.get("username") or sender.get("username") or "").lower()
                    text = str(msg.get("text") or "").strip()

                    if uname and chat_id is not None:
                        if chat_cache.get(uname) != int(chat_id):
                            chat_cache[uname] = int(chat_id)
                            cache_dirty = True
                        matched_user = get_user_by_telegram(username=uname)
                        if matched_user and matched_user.get("telegram_chat_id") != int(chat_id):
                            update_user_preferences(
                                str(matched_user["username"]),
                                {"telegram_chat_id": int(chat_id)},
                            )

                    if chat_id is None or not text:
                        continue

                    if text.startswith("/"):
                        parts = text.split(maxsplit=1)
                        cmd = parts[0].split("@")[0].lower()
                        arg_text = parts[1].strip() if len(parts) > 1 else ""
                        shorthand = re.fullmatch(r"/predict([+-]?\d+[a-z]*)", cmd)
                        if shorthand and not arg_text:
                            cmd = "/predict"
                            arg_text = shorthand.group(1)
                        threading.Thread(
                            target=_handle_command,
                            args=(bot_token, int(chat_id), uname, cmd, arg_text),
                            daemon=True,
                        ).start()

                if cache_dirty:
                    _save_chat_cache(chat_cache)
        except Exception as exc:
            _set_status(f"Polling error: {type(exc).__name__}")
            time.sleep(4)
            continue

        if time.time() - last_drastic_check >= 45.0:
            last_drastic_check = time.time()
            threading.Thread(
                target=_check_drastic_moves_and_broadcast,
                args=(bot_token, prev_prices, cooldowns),
                daemon=True,
            ).start()

        if time.time() - last_digest_check >= 60.0:
            last_digest_check = time.time()
            threading.Thread(
                target=_send_2h_watchlist_digests,
                args=(bot_token,),
                daemon=True,
            ).start()

        time.sleep(1.0)


def start_bot_listener() -> None:
    """Start the background Telegram bot command listener once per process."""
    global _BOT_THREAD
    with _LOCK:
        if _BOT_THREAD is not None and _BOT_THREAD.is_alive():
            return
        _BOT_THREAD = threading.Thread(target=_poll_loop, name="telegram_bot_poller", daemon=True)
        _BOT_THREAD.start()


if __name__ == "__main__":
    print("Starting @WatcherAI_1722_bot listener (/start, /track, /help)... Press Ctrl+C to stop.")
    _poll_loop()
