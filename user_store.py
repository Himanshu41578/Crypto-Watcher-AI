"""Local JSON user store for showcase sign-in, Telegram watchlist alerts, and Pro tier state."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import zlib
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
_CLOUD_CACHE_TTL_SEC = 15.0
_CLOUD_LAST_SYNC_TS = 0.0
_SYS_CHATS_KEY = "__sys_telegram_chats__"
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
        "glow": "rgba(45, 212, 191, 0.58)",
        "desc": "Flowing teal-indigo gradient aura ring",
    },
    "solar_orbit": {
        "name": "Solar Orbit",
        "colors": "#F59E0B, #FDE68A, #F97316, #F59E0B",
        "glow": "rgba(245, 158, 11, 0.65)",
        "desc": "Molten gold orbital halo",
    },
    "crimson_pulse": {
        "name": "Crimson Pulse",
        "colors": "#F43F5E, #A855F7, #EC4899, #F43F5E",
        "glow": "rgba(244, 63, 94, 0.62)",
        "desc": "Neon rose-violet radar pulse",
    },
    "lunar_frost": {
        "name": "Lunar Frost",
        "colors": "#F8FAFC, #38BDF8, #64748B, #F8FAFC",
        "glow": "rgba(56, 189, 248, 0.60)",
        "desc": "Monochrome silver-ice shimmer",
    },
}


def _hash_pin(pin: str) -> str:
    """Hash a user PIN/password cleanly with SHA-256 for local demo storage."""
    return hashlib.sha256(pin.encode("utf-8")).hexdigest()


def _get_signing_key() -> bytes:
    """Derive a stable HMAC signing key that persists across Streamlit Cloud restarts."""
    explicit = os.getenv("SESSION_SECRET", "").strip()
    if explicit:
        return hashlib.sha256(explicit.encode("utf-8")).digest()
    seed = "|".join([
        os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        os.getenv("MERCHANT_ETH_ADDRESS", "").strip(),
        os.getenv("GEMINI_API_KEY", "").strip(),
        "CryptoWatcherAI-Session-v1",
    ])
    return hashlib.sha256(seed.encode("utf-8")).digest()


def _issue_signed_token(prefix: str, payload: dict[str, Any]) -> str:
    """Create a compact HMAC-SHA256 signed token with the given prefix."""
    raw_json = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    compressed = zlib.compress(raw_json, level=9)
    body_b64 = base64.urlsafe_b64encode(compressed).decode("ascii").rstrip("=")
    sig = hmac.new(_get_signing_key(), f"{prefix}{body_b64}".encode("ascii"), hashlib.sha256).digest()[:24]
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{prefix}{body_b64}.{sig_b64}"


def _verify_signed_token(token: str, prefix: str) -> dict[str, Any] | None:
    """Verify and decode a <prefix><payload>.<sig> signed token; returns None if invalid."""
    if not token or not token.startswith(prefix):
        return None
    rest = token[len(prefix) :]
    parts = rest.split(".")
    if len(parts) != 2:
        return None
    body_b64, sig_b64 = parts
    try:
        expected_sig = hmac.new(_get_signing_key(), f"{prefix}{body_b64}".encode("ascii"), hashlib.sha256).digest()[:24]
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = body_b64 + "=" * (-len(body_b64) % 4)
        compressed = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(zlib.decompress(compressed).decode("utf-8"))
        if not isinstance(data, dict) or not data.get("u"):
            return None
        return data
    except Exception:
        return None


def _base_user_claims(user: dict[str, Any]) -> dict[str, Any]:
    """Extract portable profile/Pro/custom-coin claims for signed tokens."""
    return {
        "u": str(user.get("username") or "").strip().lower(),
        "dn": str(user.get("display_name") or user.get("username") or "User"),
        "tg": str(user.get("telegram_username") or ""),
        "cid": user.get("telegram_chat_id"),
        "pro": bool(user.get("is_pro")),
        "wc": list(user.get("watched_coins") or ["bitcoin", "solana"])[:PRO_WATCH_LIMIT],
        "cc": dict(user.get("custom_coins") or {}),
        "th": float(user.get("spike_threshold_pct", 3.0)),
        "ae": bool(user.get("auto_alerts_enabled", True)),
        "pa": str(user.get("profile_anim") or "aurora_halo"),
        "pb": str(user.get("profile_bio") or "Crypto Showcase Explorer")[:120],
        "pm": str(user.get("payment_method") or ""),
        "pr": str(user.get("payment_ref") or ""),
        "lt": float(user.get("last_login_ts") or time.time()),
    }


def issue_signed_session_token(user: dict[str, Any]) -> str:
    """Create a tamper-proof HMAC-signed session token carrying full profile/Pro state."""
    return _issue_signed_token("cw1.", _base_user_claims(user))


def issue_account_vault_token(user: dict[str, Any], existing_vault_token: str = "") -> str:
    """Create a browser-local signed account vault token (survives Sign Out + server wipes)."""
    claims = _base_user_claims(user)
    pin_hash = str(user.get("pin_hash") or "").strip()
    if not pin_hash and existing_vault_token:
        prev = _verify_signed_token(existing_vault_token, "cwv1.")
        if prev and str(prev.get("u") or "").strip().lower() == claims["u"]:
            pin_hash = str(prev.get("ph") or "").strip()
    claims["ph"] = pin_hash
    return _issue_signed_token("cwv1.", claims)


def _verify_signed_session_token(token: str) -> dict[str, Any] | None:
    """Verify and decode a cw1.<payload>.<sig> signed session token."""
    return _verify_signed_token(token, "cw1.")


def restore_user_from_vault(
    username: str,
    pin: str,
    telegram_username: str,
    vault_tokens: dict[str, str] | None,
) -> dict[str, Any] | None:
    """Restore an account + Pro/custom-coin data from a verified browser vault if server DB was wiped."""
    if not vault_tokens or not isinstance(vault_tokens, dict):
        return None
    uname = username.strip().lower()
    raw_tok = str(vault_tokens.get(uname) or "").strip()
    if not raw_tok:
        return None
    claims = _verify_signed_token(raw_tok, "cwv1.")
    if not claims or str(claims.get("u") or "").strip().lower() != uname:
        return None

    pin_hash = _hash_pin(pin.strip())
    saved_ph = str(claims.get("ph") or "")
    tg_handle = normalize_telegram_handle(telegram_username)
    if saved_ph:
        if saved_ph != pin_hash:
            return None
    else:
        if normalize_telegram_handle(str(claims.get("tg") or "")) != tg_handle:
            return None

    with _DB_LOCK:
        db = _load_db()
        if uname in db:
            return dict(db[uname])
        rehydrated: dict[str, Any] = {
            "username": uname,
            "display_name": str(claims.get("dn") or username.strip() or uname),
            "pin_hash": pin_hash,
            "telegram_username": str(claims.get("tg") or tg_handle),
            "telegram_chat_id": claims.get("cid"),
            "session_token": "",
            "last_login_ts": float(claims.get("lt") or time.time()),
            "watched_coins": list(claims.get("wc") or ["bitcoin", "solana"])[:PRO_WATCH_LIMIT],
            "custom_coins": dict(claims.get("cc") or {}),
            "spike_threshold_pct": float(claims.get("th", 3.0)),
            "auto_alerts_enabled": bool(claims.get("ae", True)),
            "is_pro": bool(claims.get("pro", False)),
            "telegram_verified": True,
            "last_alert_ts": {},
            "profile_anim": str(claims.get("pa") or "aurora_halo"),
            "profile_bio": str(claims.get("pb") or "Crypto Showcase Explorer"),
            "payment_method": str(claims.get("pm") or ""),
            "payment_ref": str(claims.get("pr") or ""),
        }
        if rehydrated.get("custom_coins"):
            sync_custom_coins(rehydrated["custom_coins"])
        db[uname] = rehydrated
        _save_db(db, upsert_usernames=[uname])
        return dict(rehydrated)


def _get_supabase_creds() -> tuple[str, str]:
    """Read optional Supabase URL & secret/service_role key from env or Streamlit secrets."""
    url = str(os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    key = str(
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SECRET_KEY")
        or os.getenv("SUPABASE_KEY")
        or ""
    ).strip()
    if not url or not key:
        try:
            import streamlit as _st
            url = url or str(_st.secrets.get("SUPABASE_URL", "")).strip().rstrip("/")
            key = key or str(
                _st.secrets.get("SUPABASE_SERVICE_ROLE_KEY")
                or _st.secrets.get("SUPABASE_SECRET_KEY")
                or _st.secrets.get("SUPABASE_KEY")
                or ""
            ).strip()
        except Exception:
            pass
    return url, key


def _supabase_headers(key: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build headers supporting both modern sb_secret_ keys and legacy service_role JWTs."""
    headers: dict[str, str] = {
        "apikey": key,
        "Content-Type": "application/json",
        "User-Agent": "CryptoWatcherAI-Server/1.0",
    }
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    if extra:
        headers.update(extra)
    return headers


def is_supabase_active() -> bool:
    """Return True when Supabase credentials are configured."""
    url, key = _get_supabase_creds()
    return bool(url and key)


def _supabase_fetch_all() -> tuple[dict[str, dict[str, Any]], dict[str, int]] | None:
    """Fetch all persisted user records (and Telegram chat cache) from Supabase PostgREST."""
    url, key = _get_supabase_creds()
    if not url or not key:
        return None
    try:
        resp = requests.get(
            f"{url}/rest/v1/cw_users",
            params={"select": "username,data"},
            headers=_supabase_headers(key),
            timeout=8,
        )
        if resp.status_code != 200:
            return None
        rows = resp.json()
        if not isinstance(rows, list):
            return None
        users: dict[str, dict[str, Any]] = {}
        chats: dict[str, int] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            uname = str(row.get("username") or "").strip().lower()
            payload = row.get("data")
            if not uname or not isinstance(payload, dict):
                continue
            if uname == _SYS_CHATS_KEY:
                raw_chats = payload.get("chats")
                if isinstance(raw_chats, dict):
                    for k, v in raw_chats.items():
                        try:
                            chats[str(k).lower()] = int(v)
                        except Exception:
                            pass
            elif not uname.startswith("__"):
                users[uname] = payload
        return users, chats
    except Exception:
        return None


def _supabase_upsert_rows(rows: list[tuple[str, dict[str, Any]]]) -> bool:
    """Upsert one or more user rows cleanly into public.cw_users."""
    if not rows:
        return True
    url, key = _get_supabase_creds()
    if not url or not key:
        return False
    try:
        body = [{"username": str(u).strip().lower(), "data": d} for u, d in rows if u]
        resp = requests.post(
            f"{url}/rest/v1/cw_users",
            params={"on_conflict": "username"},
            headers=_supabase_headers(key, {"Prefer": "resolution=merge-duplicates,return=minimal"}),
            json=body,
            timeout=8,
        )
        return 200 <= resp.status_code < 300
    except Exception:
        return False


def _read_local_db_only() -> dict[str, dict[str, Any]]:
    """Read local JSON users file without triggering cloud network requests."""
    if not DB_PATH.exists():
        return {}
    try:
        data = json.loads(DB_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return {
            str(k).lower(): v
            for k, v in data.items()
            if isinstance(v, dict) and not str(k).startswith("__")
        }
    except Exception:
        return {}


def _write_local_db_only(db: dict[str, dict[str, Any]]) -> None:
    """Atomically write local JSON users file."""
    clean_db = {
        str(k).lower(): v
        for k, v in db.items()
        if isinstance(v, dict) and not str(k).startswith("__")
    }
    tmp_path = DB_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(clean_db, indent=2), encoding="utf-8")
    os.replace(tmp_path, DB_PATH)


def _load_db(force_cloud: bool = False) -> dict[str, dict[str, Any]]:
    """Load users dictionary from Supabase (if configured) with fast local JSON caching."""
    global _CLOUD_LAST_SYNC_TS
    with _DB_LOCK:
        local_db = _read_local_db_only()
        now = time.time()
        should_sync = is_supabase_active() and (
            force_cloud or not local_db or (now - _CLOUD_LAST_SYNC_TS) >= _CLOUD_CACHE_TTL_SEC
        )
        if should_sync:
            fetched = _supabase_fetch_all()
            if fetched is not None:
                remote_users, remote_chats = fetched
                merged = dict(local_db)
                merged.update(remote_users)
                if merged != local_db:
                    try:
                        _write_local_db_only(merged)
                    except Exception:
                        pass
                if remote_chats:
                    local_chats = _read_local_chat_cache_only()
                    merged_chats = dict(local_chats)
                    merged_chats.update(remote_chats)
                    if merged_chats != local_chats:
                        try:
                            CHATS_CACHE_PATH.write_text(json.dumps(merged_chats, indent=2), encoding="utf-8")
                        except Exception:
                            pass
                _CLOUD_LAST_SYNC_TS = now
                return merged
        return local_db


def _save_db(db: dict[str, dict[str, Any]], upsert_usernames: list[str] | None = None) -> None:
    """Atomically persist users dictionary locally and upsert changed rows to Supabase."""
    global _CLOUD_LAST_SYNC_TS
    with _DB_LOCK:
        _write_local_db_only(db)
        if is_supabase_active():
            targets = upsert_usernames if upsert_usernames is not None else list(db.keys())
            rows = [
                (str(u).strip().lower(), dict(db[u]))
                for u in targets
                if u in db and not str(u).startswith("__")
            ]
            if _supabase_upsert_rows(rows):
                _CLOUD_LAST_SYNC_TS = time.time()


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
    vault_tokens: dict[str, str] | None = None,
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

    db = _load_db(force_cloud=True)
    if uname not in db and vault_tokens:
        restored = restore_user_from_vault(username, pin, telegram_username, vault_tokens)
        if restored:
            db = _load_db()
    pin_hash = _hash_pin(pin.strip())

    if uname in db:
        existing_hash = str(db[uname].get("pin_hash") or "")
        if not existing_hash:
            # Rehydrated after container restart: verify ownership via matching Telegram handle for OTP
            if normalize_telegram_handle(db[uname].get("telegram_username", "")) != tg_handle:
                return False, "Username exists under a different Telegram handle."
        elif existing_hash != pin_hash:
            if is_signup:
                return False, "Username already exists with a different PIN. Switch to 'Sign In' or pick another username."
            return False, "Incorrect PIN/password for this username."
    elif not is_signup:
        return False, "Account not found. Switch to 'Create Account (Sign Up)' to register."

    return True, tg_handle


def _read_local_chat_cache_only() -> dict[str, int]:
    """Read local Telegram username -> chat_id JSON cache without cloud side-effects."""
    if not CHATS_CACHE_PATH.exists():
        return {}
    try:
        data = json.loads(CHATS_CACHE_PATH.read_text(encoding="utf-8"))
        return {str(k).lower(): int(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except Exception:
        return {}


def _load_chat_cache() -> dict[str, int]:
    """Load saved Telegram username -> chat_id mappings (with Supabase warm-up if needed)."""
    local_chats = _read_local_chat_cache_only()
    if not local_chats and is_supabase_active():
        _load_db(force_cloud=True)
        local_chats = _read_local_chat_cache_only()
    return local_chats


def _save_chat_cache(cache: dict[str, int]) -> None:
    """Persist discovered Telegram chat_ids locally and to Supabase so logins survive restarts."""
    try:
        CHATS_CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    except Exception:
        pass
    if is_supabase_active() and cache:
        _supabase_upsert_rows([(_SYS_CHATS_KEY, {"chats": cache})])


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
    vault_tokens: dict[str, str] | None = None,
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

    if is_supabase_active():
        _load_db(force_cloud=True)

    if vault_tokens:
        restore_user_from_vault(username, pin, telegram_username, vault_tokens)

    with _DB_LOCK:
        db = _load_db()
        pin_hash = _hash_pin(pin.strip())

        if uname in db:
            user = db[uname]
            existing_hash = str(user.get("pin_hash") or "")
            if not existing_hash:
                if normalize_telegram_handle(user.get("telegram_username", "")) != tg_handle:
                    return False, "Incorrect Telegram handle for this account.", None
                user["pin_hash"] = pin_hash
            elif existing_hash != pin_hash:
                return False, "Incorrect PIN/password for this username.", None
            if tg_handle and tg_handle != user.get("telegram_username"):
                user["telegram_username"] = tg_handle
            if chat_id is not None and chat_id != user.get("telegram_chat_id"):
                user["telegram_chat_id"] = chat_id
            user["last_login_ts"] = time.time()
            user["session_token"] = issue_signed_session_token(user)
            db[uname] = user
            _save_db(db, upsert_usernames=[uname])
            return True, f"Welcome back, {user['display_name']}!", dict(user)

        new_user = {
            "username": uname,
            "display_name": username.strip(),
            "pin_hash": pin_hash,
            "telegram_username": tg_handle,
            "telegram_chat_id": chat_id,
            "session_token": "",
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
        new_user["session_token"] = issue_signed_session_token(new_user)
        db[uname] = new_user
        _save_db(db, upsert_usernames=[uname])
        return True, f"Account created for {new_user['display_name']} ({tg_handle})!", dict(new_user)


def get_user_by_session_token(token: str) -> dict[str, Any] | None:
    """Restore a signed-in user from a URL/cookie token, checking Supabase & restarts."""
    cleaned = str(token or "").strip()
    if not cleaned:
        return None
    with _DB_LOCK:
        db = _load_db()
        for user in db.values():
            if user.get("session_token") == cleaned:
                return dict(user)

        # Fallback: verify HMAC-signed token & sync from Supabase so cross-device logins/restarts work
        claims = _verify_signed_session_token(cleaned)
        if not claims:
            return None
        uname = str(claims.get("u") or "").strip().lower()
        if not uname:
            return None
        if uname not in db and is_supabase_active():
            db = _load_db(force_cloud=True)
        if uname in db:
            # Respect explicit Sign Out (empty session_token in active DB)
            if not str(db[uname].get("session_token") or "").strip():
                return None
            return dict(db[uname])

        rehydrated: dict[str, Any] = {
            "username": uname,
            "display_name": str(claims.get("dn") or uname),
            "pin_hash": "",
            "telegram_username": str(claims.get("tg") or ""),
            "telegram_chat_id": claims.get("cid"),
            "session_token": cleaned,
            "last_login_ts": float(claims.get("lt") or time.time()),
            "watched_coins": list(claims.get("wc") or ["bitcoin", "solana"])[:PRO_WATCH_LIMIT],
            "custom_coins": dict(claims.get("cc") or {}),
            "spike_threshold_pct": float(claims.get("th", 3.0)),
            "auto_alerts_enabled": bool(claims.get("ae", True)),
            "is_pro": bool(claims.get("pro", False)),
            "telegram_verified": True,
            "last_alert_ts": {},
            "profile_anim": str(claims.get("pa") or "aurora_halo"),
            "profile_bio": str(claims.get("pb") or "Crypto Showcase Explorer"),
            "payment_method": str(claims.get("pm") or ""),
            "payment_ref": str(claims.get("pr") or ""),
        }
        if rehydrated.get("custom_coins"):
            sync_custom_coins(rehydrated["custom_coins"])
        db[uname] = rehydrated
        _save_db(db, upsert_usernames=[uname])
        return dict(rehydrated)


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


_TOKEN_SYNC_KEYS = frozenset({
    "is_pro",
    "watched_coins",
    "custom_coins",
    "spike_threshold_pct",
    "auto_alerts_enabled",
    "profile_anim",
    "profile_bio",
    "telegram_chat_id",
    "telegram_username",
    "payment_method",
    "payment_ref",
})


def update_user_preferences(username: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Update a signed-in user's watchlist, alert threshold, or Pro profile settings."""
    uname = username.strip().lower()
    if not uname:
        return None
    with _DB_LOCK:
        db = _load_db()
        if uname not in db and is_supabase_active():
            db = _load_db(force_cloud=True)
        if uname not in db:
            return None
        db[uname].update(updates)
        if "session_token" not in updates and str(db[uname].get("session_token") or "").strip():
            if any(k in _TOKEN_SYNC_KEYS for k in updates):
                db[uname]["session_token"] = issue_signed_session_token(db[uname])
        _save_db(db, upsert_usernames=[uname])
        return dict(db[uname])


def add_custom_coin_to_user(
    username: str,
    coin_id: str,
    name: str,
    symbol: str,
) -> dict[str, Any] | None:
    """Save a custom cryptocurrency beyond the 12 mainstream coins to the user's profile."""
    uname = username.strip().lower()
    clean_cid = str(coin_id or "").strip()
    clean_sym = str(symbol or "").strip().upper()
    clean_name = str(name or clean_cid).strip()
    if not clean_cid or not clean_sym:
        return None
    with _DB_LOCK:
        db = _load_db()
        if uname not in db and is_supabase_active():
            db = _load_db(force_cloud=True)
        if uname not in db:
            return None
        custom = dict(db[uname].get("custom_coins") or {})
        if clean_cid not in MAINSTREAM_COINS:
            custom[clean_cid] = {"name": clean_name, "symbol": clean_sym}
        db[uname]["custom_coins"] = custom
        if str(db[uname].get("session_token") or "").strip():
            db[uname]["session_token"] = issue_signed_session_token(db[uname])
        _save_db(db, upsert_usernames=[uname])
        sync_custom_coins(custom)
        return dict(db[uname])


def remove_custom_coin_from_user(username: str, coin_id: str) -> dict[str, Any] | None:
    """Remove a saved custom cryptocurrency from the user's profile."""
    uname = username.strip().lower()
    with _DB_LOCK:
        db = _load_db()
        if uname not in db and is_supabase_active():
            db = _load_db(force_cloud=True)
        if uname not in db:
            return None
        custom = dict(db[uname].get("custom_coins") or {})
        custom.pop(coin_id, None)
        db[uname]["custom_coins"] = custom
        watched = [c for c in db[uname].get("watched_coins", []) if c != coin_id]
        db[uname]["watched_coins"] = watched or ["bitcoin"]
        if str(db[uname].get("session_token") or "").strip():
            db[uname]["session_token"] = issue_signed_session_token(db[uname])
        _save_db(db, upsert_usernames=[uname])
        return dict(db[uname])


def is_payment_ref_used(payment_ref: str) -> bool:
    """Prevent the same Ethereum tx hash or PayPal order ID from unlocking multiple accounts."""
    target = payment_ref.strip().lower()
    if not target:
        return False
    db = _load_db(force_cloud=True)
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
