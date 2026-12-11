"""Local JSON user store for showcase sign-in, Telegram watchlist alerts, and Pro tier state."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import requests

from ai_detector import analyze_market_data, forecast_short_horizon
from data_fetcher import (
    MAINSTREAM_COINS,
    fetch_coin_history,
    fetch_market_overview,
    format_usd,
    get_active_catalog,
    sync_custom_coins,
)

DB_PATH = Path(__file__).with_name("users_db.json")
CHATS_CACHE_PATH = Path(__file__).with_name("telegram_chats.json")
ACTIVE_SESSION_PATH = Path(__file__).with_name(".active_session.json")
TELEGRAM_BOT_USERNAME = "@WatcherAI_1722_bot"
TELEGRAM_BOT_URL = "https://t.me/WatcherAI_1722_bot"
_DB_LOCK = threading.RLock()
_ALERT_LOCK = threading.Lock()
_UI_EVAL_CACHE: dict[tuple[Any, ...], tuple[float, list[dict[str, Any]]]] = {}
_UI_EVAL_TTL_SEC = 60.0
ALERT_COOLDOWN_SEC = 5400  # 1.5-hour cooldown window per coin (within 1-2h limit)
ALERT_WINDOW_SEC = 7200    # 2-hour max window per coin
MAX_ALERTS_PER_WINDOW = 2  # Never exceed 2 alerts per coin in 2 hours
MIN_REVERSAL_MARGIN_PCT = 5.0  # Must swing >=5% in opposite direction for 2nd alert
MAX_SANE_SINGLE_MOVE_PCT = 35.0  # Reject impossible single-poll API-provider glitches
FREE_WATCH_LIMIT = 4       # Standard / free user watchlist max
PRO_WATCH_LIMIT = 12       # Pro user watchlist max


def get_user_watch_limit(user: dict[str, Any] | None) -> int:
    """Return the maximum watchlist coins allowed (4 for Standard, 12 for Pro)."""
    return PRO_WATCH_LIMIT if (user and user.get("is_pro")) else FREE_WATCH_LIMIT

PROFILE_ANIMATIONS: dict[str, dict[str, str]] = {
    "aurora_halo": {
        "name": "Aurora Halo",
        "colors": "#2DD4BF, #818CF8, #2DD4BF",
        "desc": "Flowing teal-indigo gradient aura ring",
    },
    "solar_orbit": {
        "name": "Solar Orbit",
        "colors": "#F59E0B, #FDE68A, #F97316",
        "desc": "Molten gold orbital halo",
    },
    "crimson_pulse": {
        "name": "Crimson Pulse",
        "colors": "#F43F5E, #A855F7, #F43F5E",
        "desc": "Neon rose-violet radar pulse",
    },
    "lunar_frost": {
        "name": "Lunar Frost",
        "colors": "#E2E8F0, #38BDF8, #94A3B8",
        "desc": "Monochrome silver-ice shimmer",
    },
}


def _hash_pin(pin: str) -> str:
    """Hash a user PIN/password cleanly with SHA-256 for local demo storage."""
    return hashlib.sha256(pin.encode("utf-8")).hexdigest()


def _load_db() -> dict[str, dict[str, Any]]:
    """Load users dictionary safely from local JSON file."""
    with _DB_LOCK:
        if not DB_PATH.exists():
            return {}
        try:
            data = json.loads(DB_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


def _save_db(db: dict[str, dict[str, Any]]) -> None:
    """Atomically persist users dictionary to local JSON file."""
    with _DB_LOCK:
        tmp_path = DB_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(db, indent=2), encoding="utf-8")
        os.replace(tmp_path, DB_PATH)


def normalize_telegram_handle(handle: str) -> str:
    """Ensure Telegram username starts with @ and has no spaces."""
    cleaned = handle.strip().replace(" ", "")
    if not cleaned:
        return ""
    return cleaned if cleaned.startswith("@") else f"@{cleaned}"


def validate_credentials_before_otp(
    username: str,
    pin: str,
    telegram_username: str,
    is_signup: bool,
) -> tuple[bool, str]:
    """Validate username, PIN, and Telegram handle before sending a login OTP code."""
    uname = username.strip().lower()
    if len(uname) < 2:
        return False, "Please enter a username (at least 2 characters)."
    if len(pin.strip()) < 3:
        return False, "Please enter a PIN/password (at least 3 characters)."

    tg_handle = normalize_telegram_handle(telegram_username)
    if len(tg_handle) < 3:
        return False, "Please enter your Telegram username (e.g., @alex_crypto)."

    db = _load_db()
    pin_hash = _hash_pin(pin.strip())

    if uname in db:
        if is_signup:
            # Allow existing user to sign in if PIN matches, else tell them it's taken
            if db[uname].get("pin_hash") != pin_hash:
                return False, "Username already exists with a different PIN. Switch to 'Sign In' or pick another username."
        else:
            if db[uname].get("pin_hash") != pin_hash:
                return False, "Incorrect PIN/password for this username."
    elif not is_signup:
        return False, "Account not found. Switch to 'Create Account (Sign Up)' to register."

    return True, tg_handle


def _load_chat_cache() -> dict[str, int]:
    """Load saved Telegram username -> chat_id mappings."""
    if not CHATS_CACHE_PATH.exists():
        return {}
    try:
        data = json.loads(CHATS_CACHE_PATH.read_text(encoding="utf-8"))
        return {str(k).lower(): int(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_chat_cache(cache: dict[str, int]) -> None:
    """Persist discovered Telegram chat_ids so logins keep working after 24h getUpdates expiry."""
    try:
        CHATS_CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    except Exception:
        pass


def generate_and_send_telegram_code(telegram_username: str) -> dict[str, Any]:
    """Generate a 6-digit Telegram OTP code and send via Bot API if configured, else simulate."""
    raw_input = telegram_username.strip()
    tg_handle = normalize_telegram_handle(raw_input)
    code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = time.time() + 300  # 5 minutes

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    delivered_real = False
    resolved_chat_id = None
    delivery_note = (
        f"Showcase Telegram Bot Preview ({TELEGRAM_BOT_USERNAME}) — "
        "add TELEGRAM_BOT_TOKEN in .env for real DM delivery."
    )

    if bot_token:
        target_uname = tg_handle.lstrip("@").lower()
        chat_cache = _load_chat_cache()

        # Allow direct numeric Telegram Chat ID too
        if raw_input.lstrip("-").isdigit():
            resolved_chat_id = int(raw_input)
        elif target_uname in chat_cache:
            resolved_chat_id = chat_cache[target_uname]

        try:
            if resolved_chat_id is None:
                upd = requests.get(
                    f"https://api.telegram.org/bot{bot_token}/getUpdates",
                    params={"offset": -100, "limit": 100},
                    timeout=12,
                )
                upd.raise_for_status()
                updates = upd.json().get("result", [])

                seen_usernames: list[str] = []
                for item in reversed(updates):
                    msg = (
                        item.get("message")
                        or item.get("edited_message")
                        or (item.get("callback_query") or {}).get("message")
                        or item.get("my_chat_member")
                        or {}
                    )
                    chat = msg.get("chat") or {}
                    sender = msg.get("from") or {}
                    uname = str(chat.get("username") or sender.get("username") or "").lower()
                    cid = chat.get("id")
                    if uname and cid:
                        chat_cache[uname] = int(cid)
                        if uname not in seen_usernames:
                            seen_usernames.append(uname)
                        if uname == target_uname and resolved_chat_id is None:
                            resolved_chat_id = int(cid)

                if chat_cache:
                    _save_chat_cache(chat_cache)

            if resolved_chat_id is not None:
                send_resp = requests.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMessage",
                    json={
                        "chat_id": resolved_chat_id,
                        "text": (
                            f"🔐 Crypto Watcher AI Login Code: {code}\n\n"
                            "Enter this 6-digit code in the app to verify your Telegram account. "
                            "Expires in 5 minutes."
                        ),
                    },
                    timeout=12,
                )
                send_resp.raise_for_status()
                delivered_real = True
                delivery_note = f"Real 6-digit login code sent from {TELEGRAM_BOT_USERNAME} to {tg_handle}!"
            else:
                if not updates:
                    delivery_note = (
                        f"No messages received by {TELEGRAM_BOT_USERNAME} yet. "
                        f"Open {TELEGRAM_BOT_USERNAME} in Telegram, send 'hi' or /start, then click Resend Code."
                    )
                else:
                    found_list = ", ".join(f"@{u}" for u in seen_usernames[:5]) or "users without a @username"
                    delivery_note = (
                        f"Could not match {tg_handle} (bot saw: {found_list}). "
                        "Check your Telegram @username in Telegram Settings -> Edit Profile, "
                        f"send 'hi' to {TELEGRAM_BOT_USERNAME}, and click Resend Code."
                    )
        except Exception as exc:
            delivery_note = (
                f"Could not reach Telegram API ({type(exc).__name__}: {exc}). "
                f"Using {TELEGRAM_BOT_USERNAME} preview code below."
            )

    return {
        "code": code,
        "expires_at": expires_at,
        "telegram_username": tg_handle,
        "chat_id": resolved_chat_id,
        "delivered_real": delivered_real,
        "delivery_note": delivery_note,
    }


def save_active_local_session(username: str, session_token: str) -> None:
    """Persist the signed-in session on disk so restarting run_app.bat stays logged in."""
    if not username or not session_token:
        return
    try:
        ACTIVE_SESSION_PATH.write_text(
            json.dumps(
                {
                    "username": username.strip().lower(),
                    "session_token": session_token,
                    "saved_at": time.time(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass


def clear_active_local_session() -> None:
    """Remove the persisted local session ONLY when the user explicitly signs out."""
    try:
        if ACTIVE_SESSION_PATH.exists():
            ACTIVE_SESSION_PATH.unlink()
    except Exception:
        pass


def get_active_local_session() -> dict[str, Any] | None:
    """Restore the active signed-in user on strict localhost desktop runs ONLY."""
    db = _load_db()
    if ACTIVE_SESSION_PATH.exists():
        try:
            payload = json.loads(ACTIVE_SESSION_PATH.read_text(encoding="utf-8"))
            uname = str(payload.get("username") or "").strip().lower()
            token = str(payload.get("session_token") or "").strip()
            user = db.get(uname)
            if user and token and user.get("session_token") == token:
                return user
        except Exception:
            pass
    return None


def sign_out_user(username: str) -> None:
    """Clear both the DB session token and persisted local session file on explicit Sign Out."""
    uname = username.strip().lower()
    if uname:
        update_user_preferences(uname, {"session_token": ""})
    clear_active_local_session()


def sign_in_or_register(
    username: str,
    pin: str,
    telegram_username: str,
    chat_id: Any = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Sign in an existing showcase user or create a new account automatically."""
    uname = username.strip().lower()
    if len(uname) < 2:
        return False, "Please enter a username (at least 2 characters).", None
    if len(pin.strip()) < 3:
        return False, "Please enter a PIN/password (at least 3 characters).", None

    tg_handle = normalize_telegram_handle(telegram_username)
    if len(tg_handle) < 3:
        return False, "Please enter your Telegram username (e.g. @alex_crypto).", None

    with _DB_LOCK:
        db = _load_db()
        pin_hash = _hash_pin(pin.strip())

        if uname in db:
            user = db[uname]
            if user.get("pin_hash") != pin_hash:
                return False, "Incorrect PIN/password for this username.", None
            if tg_handle and tg_handle != user.get("telegram_username"):
                user["telegram_username"] = tg_handle
            if chat_id is not None and chat_id != user.get("telegram_chat_id"):
                user["telegram_chat_id"] = chat_id
            user["session_token"] = secrets.token_urlsafe(24)
            user["last_login_ts"] = time.time()
            db[uname] = user
            _save_db(db)
            return True, f"Welcome back, {user['display_name']}!", user

        new_user = {
            "username": uname,
            "display_name": username.strip(),
            "pin_hash": pin_hash,
            "telegram_username": tg_handle,
            "telegram_chat_id": chat_id,
            "session_token": secrets.token_urlsafe(24),
            "last_login_ts": time.time(),
            "watched_coins": ["bitcoin", "solana"],
            "custom_coins": {},
            "spike_threshold_pct": 3.0,
            "auto_alerts_enabled": True,
            "is_pro": False,
            "telegram_verified": True,
            "last_alert_ts": {},
            "profile_anim": "aurora_halo",
            "profile_bio": "Crypto Showcase Explorer",
        }
        db[uname] = new_user
        _save_db(db)
        return True, f"Account created for {new_user['display_name']} ({tg_handle})!", new_user


def get_user_by_session_token(token: str) -> dict[str, Any] | None:
    """Restore a signed-in user from a saved URL session token across server restarts."""
    cleaned = str(token or "").strip()
    if not cleaned:
        return None
    db = _load_db()
    for user in db.values():
        if user.get("session_token") == cleaned:
            return user
    return None


def get_logged_in_users() -> list[dict[str, Any]]:
    """Return all currently logged-in users with resolved Telegram chat_ids for instant alerts."""
    db = _load_db()
    chat_cache = _load_chat_cache()
    active_users: list[dict[str, Any]] = []
    for user in db.values():
        if not str(user.get("session_token") or "").strip():
            continue
        tg_uname = str(user.get("telegram_username") or "").lstrip("@").lower()
        chat_id = user.get("telegram_chat_id") or chat_cache.get(tg_uname)
        if chat_id is not None:
            copy_u = dict(user)
            copy_u["telegram_chat_id"] = int(chat_id)
            active_users.append(copy_u)
    return active_users


def update_user_preferences(username: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Update a signed-in user's watchlist, alert threshold, or Pro profile settings."""
    db = _load_db()
    uname = username.strip().lower()
    if uname not in db:
        return None
    db[uname].update(updates)
    _save_db(db)
    return db[uname]


def add_custom_coin_to_user(
    username: str,
    coin_id: str,
    name: str,
    symbol: str,
) -> dict[str, Any] | None:
    """Save a custom cryptocurrency beyond the 12 mainstream coins to the user's profile."""
    db = _load_db()
    uname = username.strip().lower()
    if uname not in db:
        return None
    custom = dict(db[uname].get("custom_coins") or {})
    if coin_id not in MAINSTREAM_COINS:
        custom[coin_id] = {"name": name.strip(), "symbol": symbol.strip().upper()}
    db[uname]["custom_coins"] = custom
    _save_db(db)
    sync_custom_coins(custom)
    return db[uname]


def remove_custom_coin_from_user(username: str, coin_id: str) -> dict[str, Any] | None:
    """Remove a saved custom cryptocurrency from the user's profile."""
    db = _load_db()
    uname = username.strip().lower()
    if uname not in db:
        return None
    custom = dict(db[uname].get("custom_coins") or {})
    custom.pop(coin_id, None)
    db[uname]["custom_coins"] = custom
    watched = [c for c in db[uname].get("watched_coins", []) if c != coin_id]
    db[uname]["watched_coins"] = watched or ["bitcoin"]
    _save_db(db)
    sync_custom_coins(custom)
    return db[uname]


def is_payment_ref_used(payment_ref: str) -> bool:
    """Prevent the same Ethereum tx hash or PayPal order ID from unlocking multiple accounts."""
    target = payment_ref.strip().lower()
    if not target:
        return False
    db = _load_db()
    for user in db.values():
        if str(user.get("payment_ref", "")).strip().lower() == target:
            return True
    return False


def build_next_alert_state(
    prev_state: dict[str, Any] | None,
    direction: str,
    price: float,
    now_ts: float | None = None,
) -> dict[str, Any]:
    """Advance per-coin alert state inside its 2-hour cooldown window."""
    ts = now_ts if now_ts is not None else time.time()
    if prev_state and (ts - float(prev_state.get("window_start") or prev_state.get("ts") or 0.0)) < ALERT_WINDOW_SEC:
        w_start = float(prev_state.get("window_start") or prev_state.get("ts") or ts)
        w_count = int(prev_state.get("window_count") or 1) + 1
    else:
        w_start = ts
        w_count = 1
    return {
        "direction": direction,
        "price": float(price),
        "ts": ts,
        "window_start": w_start,
        "window_count": w_count,
    }


def should_send_reversal_alert(
    prev_state: dict[str, Any] | None,
    direction: str,
    price: float,
    last_1h: float,
    threshold: float,
    now_ts: float | None = None,
) -> bool:
    """Enforce a 1.5-2h per-coin cooldown; allow at most a 2nd update on a huge opposite reversal.

    Rules per coin:
    - Once alerted, same-direction alerts are blocked for 2 hours.
    - At most 2 alerts can EVER be sent for that coin within a 2-hour window.
    - A 2nd alert inside that 2-hour window is ONLY allowed if the price flipped cleanly
      (DROP -> SPIKE or SPIKE -> DROP) by a large margin (>= max(5%, 1.5x threshold)).
    """
    ts = now_ts if now_ts is not None else time.time()
    if not prev_state:
        return True

    last_ts = float(prev_state.get("ts") or 0.0)
    w_start = float(prev_state.get("window_start") or last_ts)
    w_count = int(prev_state.get("window_count") or 1)
    prev_dir = str(prev_state.get("direction") or "").upper()
    prev_price = float(prev_state.get("price") or 0.0)

    # Reject impossible single-poll API-switch spikes (e.g. mixed live vs mock $0.75 <-> $1.60)
    if prev_price > 0:
        pct_vs_prev = abs(price - prev_price) / prev_price * 100.0
        if pct_vs_prev >= MAX_SANE_SINGLE_MOVE_PCT and (ts - last_ts) < 600:
            return False

    # Window expired (>= 2 hours since window started and >= 1.5h since last alert): reset allowed
    if (ts - w_start) >= ALERT_WINDOW_SEC and (ts - last_ts) >= ALERT_COOLDOWN_SEC:
        return True

    # Never exceed 2 alerts per coin within the 2-hour window
    if w_count >= MAX_ALERTS_PER_WINDOW:
        return False

    if prev_dir not in {"SPIKE", "DROP"}:
        return True

    # Never send two DROP alerts or two SPIKE alerts within the cooldown window
    if prev_dir == direction:
        return False

    # Only allow the 2nd alert in the 2-hour window on a BIG opposite margin swing
    big_margin_pct = max(MIN_REVERSAL_MARGIN_PCT, float(threshold) * 1.5)
    if prev_price <= 0:
        return False

    if prev_dir == "DROP" and direction == "SPIKE":
        gain_pct = (price - prev_price) / prev_price * 100.0
        return gain_pct >= big_margin_pct

    if prev_dir == "SPIKE" and direction == "DROP":
        drop_pct = (prev_price - price) / prev_price * 100.0
        return drop_pct >= big_margin_pct

    return False


def evaluate_watched_coin_alerts(user: dict[str, Any]) -> list[dict[str, Any]]:
    """Check ONLY the coins the user selected in parallel for major spikes, drops, or AI anomalies."""
    from concurrent.futures import ThreadPoolExecutor

    if not user or not user.get("auto_alerts_enabled", True):
        return []

    sync_custom_coins(user.get("custom_coins"))
    catalog = get_active_catalog()
    max_coins = get_user_watch_limit(user)
    watched = [cid for cid in user.get("watched_coins", []) if cid in catalog][:max_coins]
    if not watched:
        return []

    threshold = float(user.get("spike_threshold_pct", 3.0))
    uname = str(user.get("username") or "").strip().lower()
    cache_key = (uname, tuple(watched), round(threshold, 2), bool(user.get("is_pro")))
    now_wall = time.time()
    cached_eval = _UI_EVAL_CACHE.get(cache_key)
    if cached_eval and (now_wall - cached_eval[0]) < _UI_EVAL_TTL_SEC:
        return cached_eval[1]

    # Pre-warm market overview once so parallel workers share the snapshot instead of hitting rate limits
    try:
        _, ov_src = fetch_market_overview()
        if not str(ov_src).startswith("Live"):
            _UI_EVAL_CACHE[cache_key] = (now_wall, [])
            return []
    except Exception:
        pass

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_uname = str(user.get("telegram_username", "")).lstrip("@").lower()
    chat_id = user.get("telegram_chat_id") or _load_chat_cache().get(tg_uname)

    with _ALERT_LOCK:
        db_fresh = _load_db()
        fresh_user = db_fresh.get(uname, user) if uname else user
        alert_states = dict(fresh_user.get("last_alert_state") or {})
        now_ts = time.time()
        is_pro = bool(fresh_user.get("is_pro"))

        def _is_coin_eligible(cid: str) -> bool:
            st_c = alert_states.get(cid)
            if not st_c:
                return True
            last_ts = float(st_c.get("ts") or 0.0)
            w_start = float(st_c.get("window_start") or last_ts)
            w_count = int(st_c.get("window_count") or 1)
            if (now_ts - w_start) < ALERT_WINDOW_SEC or (now_ts - last_ts) < ALERT_COOLDOWN_SEC:
                if w_count >= MAX_ALERTS_PER_WINDOW:
                    return False
            return True

        eligible_coins = [cid for cid in watched if _is_coin_eligible(cid)]
        if not eligible_coins:
            _UI_EVAL_CACHE[cache_key] = (now_ts, [])
            return []

        def _check_one(cid: str) -> dict[str, Any] | None:
            try:
                df, meta = fetch_coin_history(cid, days=7)
                if not str(meta.get("source", "")).startswith("Live"):
                    return None
                analyzed_df, stats = analyze_market_data(df)
                price = float(meta["current_price"])
                change_24h = float(meta["change_24h"])
                last_1h = float(analyzed_df["return_pct"].iloc[-1])
                peak_score = float(stats["recent_peak_anomaly_score"])

                is_1h_burst = abs(last_1h) >= max(1.5, threshold * 0.7)
                is_major_24h = abs(change_24h) >= threshold
                is_ai_alert = stats["momentum"] == "High Volatility Alert" or peak_score >= 82.0

                if not (is_1h_burst or is_major_24h or is_ai_alert):
                    return None

                if is_1h_burst:
                    direction = "SPIKE" if last_1h >= 0 else "DROP"
                else:
                    direction = "SPIKE" if change_24h >= 0 else "DROP"

                if not should_send_reversal_alert(
                    alert_states.get(cid),
                    direction=direction,
                    price=price,
                    last_1h=last_1h,
                    threshold=threshold,
                    now_ts=now_ts,
                ):
                    return None

                reason = (
                    stats["events"][0]["title"]
                    if stats.get("events")
                    else "Sudden price/volume shift"
                )
                pro_note = ""
                if is_pro:
                    fc2 = forecast_short_horizon(analyzed_df, stats)[1]
                    pro_note = f"\n🔮 Pro 2h Outlook: {fc2['headline']} ({fc2['confidence']}%)"

                return {
                    "coin_id": cid,
                    "name": meta["name"],
                    "symbol": meta["symbol"],
                    "price": price,
                    "change_24h": change_24h,
                    "last_1h": last_1h,
                    "direction": direction,
                    "anomaly_score": peak_score,
                    "reason": reason,
                    "pro_note": pro_note,
                    "telegram_to": user["telegram_username"],
                    "sent_real": False,
                }
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=min(12, len(eligible_coins))) as pool:
            triggered = [res for res in pool.map(_check_one, eligible_coins) if res is not None]

        sent_any = False
        if bot_token and chat_id:
            for al in triggered:
                cid = al["coin_id"]
                try:
                    icon = "🚀" if al["direction"] == "SPIKE" else "🚨"
                    resp = requests.post(
                        f"https://api.telegram.org/bot{bot_token}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": (
                                f"{icon} {al['direction']} ALERT — {al['name']} ({al['symbol']})\n"
                                f"Price: {format_usd(al['price'])} | 24h: {al['change_24h']:+.2f}%\n"
                                f"AI Anomaly Score: {al['anomaly_score']:.0f}/100\n"
                                f"Driver: {al['reason']}{al['pro_note']}"
                            ),
                        },
                        timeout=5,
                    )
                    resp.raise_for_status()
                    alert_states[cid] = build_next_alert_state(
                        alert_states.get(cid),
                        direction=al["direction"],
                        price=al["price"],
                        now_ts=now_ts,
                    )
                    sent_any = True
                    al["sent_real"] = True
                except Exception:
                    pass

        if sent_any:
            user["last_alert_state"] = alert_states
            if uname:
                update_user_preferences(uname, {"last_alert_state": alert_states})

        _UI_EVAL_CACHE[cache_key] = (time.time(), triggered)
        return triggered


def send_instant_watchlist_summary(user: dict[str, Any]) -> tuple[bool, str]:
    """Send an immediate Telegram watchlist & spike snapshot right after login/selection."""
    from concurrent.futures import ThreadPoolExecutor

    sync_custom_coins(user.get("custom_coins"))
    catalog = get_active_catalog()
    max_coins = get_user_watch_limit(user)
    watched = [cid for cid in user.get("watched_coins", []) if cid in catalog][:max_coins]
    if not watched:
        return False, "No coins selected."

    threshold = float(user.get("spike_threshold_pct", 3.0))
    is_pro = bool(user.get("is_pro"))

    # Pre-warm market overview once before spinning up parallel coin checks
    try:
        fetch_market_overview()
    except Exception:
        pass

    def _analyze_one(cid: str) -> str | None:
        try:
            df, meta = fetch_coin_history(cid, days=7)
            analyzed_df, stats = analyze_market_data(df)
            price = float(meta["current_price"])
            ch24 = float(meta["change_24h"])
            last1h = float(analyzed_df["return_pct"].iloc[-1])
            peak = float(stats["recent_peak_anomaly_score"])
            is_1h_burst = abs(last1h) >= threshold * 0.6
            if abs(ch24) >= threshold or is_1h_burst or peak >= 78:
                is_up = (last1h >= 0) if is_1h_burst else (ch24 >= 0)
                spike_flag = "🚀 SPIKE" if is_up else "🔻 DROP"
            else:
                spike_flag = "✅ Calm"

            p_str = format_usd(price)
            line = f"• {meta['symbol']}: {p_str} ({ch24:+.2f}% 24h | {last1h:+.2f}% 1h) — {spike_flag}"
            if is_pro:
                fc2 = forecast_short_horizon(analyzed_df, stats)[1]
                line += f"\n   🔮 Pro 2h: {fc2['headline']} ({fc2['confidence']}%)"
            return line
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=min(12, len(watched))) as pool:
        coin_lines = [res for res in pool.map(_analyze_one, watched) if res]

    lines = [
        f"📡 Instant Watchlist Check for {user.get('telegram_username', '')}",
        f"Tracking ({len(watched)}/{max_coins} max): " + ", ".join(catalog[c]["symbol"] for c in watched),
        "",
        *coin_lines,
    ]
    summary_text = "\n".join(lines)

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_uname = str(user.get("telegram_username", "")).lstrip("@").lower()
    chat_id = user.get("telegram_chat_id") or _load_chat_cache().get(tg_uname)
    sent_real = False

    if bot_token and chat_id:
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={"chat_id": chat_id, "text": summary_text},
                timeout=8,
            )
            resp.raise_for_status()
            sent_real = True
            if user.get("username"):
                prefs_up: dict[str, Any] = {"last_2h_digest_ts": time.time()}
                if not user.get("telegram_chat_id"):
                    prefs_up["telegram_chat_id"] = chat_id
                update_user_preferences(str(user["username"]), prefs_up)
        except Exception:
            pass

    return sent_real, summary_text


def get_user_by_telegram(username: str = "", chat_id: int | None = None) -> dict[str, Any] | None:
    """Look up a registered app user by Telegram chat_id or @username."""
    db = _load_db()
    target_u = username.lstrip("@").lower()
    for user in db.values():
        if chat_id is not None and user.get("telegram_chat_id") == chat_id:
            return user
        if target_u and str(user.get("telegram_username", "")).lstrip("@").lower() == target_u:
            return user
    return None
