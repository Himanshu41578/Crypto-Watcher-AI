"""AI Market Analyst powered by Google Gemini (google-genai) with rule-based fallback.

Generates concise, student-friendly explanations of a coin's current trend,
ML anomaly score, Z-score/RSI indicators, and risk level.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any

import requests
from dotenv import load_dotenv

from data_fetcher import format_usd as _format_price

load_dotenv()

GEMINI_MODEL = "gemini-4-hydrogen"
_GEMINI_FALLBACK_MODELS = (GEMINI_MODEL, "gemini-3.5-flash-lite")
_GEMINI_MODEL_LABELS = {
    "gemini-4-hydrogen": "Gemini 4 Hydrogen",
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
    "gemini-2.5-flash": "Gemini 2.5 Flash",
}
_GEMINI_THINKING_LEVELS = {
    "gemini-4-hydrogen": "low",
    "gemini-3.5-flash-lite": "minimal",
}
_AI_CACHE: dict[tuple[Any, ...], tuple[float, str, str]] = {}
_AI_CACHE_TTL = 180
_GEMINI_HTTP_TIMEOUT = (4.0, 9.0)  # (connect_sec, read_sec) fast fail without hanging
_LAST_GEMINI_STATUS = ""


def get_last_gemini_status() -> str:
    """Return the latest sanitized Gemini API diagnostic note for UI visibility."""
    return _LAST_GEMINI_STATUS


def _extract_interaction_text(data: dict[str, Any]) -> str:
    """Extract assistant text from a Gemini Interactions REST payload (steps or outputs)."""
    steps = data.get("steps")
    if isinstance(steps, list):
        parts: list[str] = []
        collecting = False
        for step in reversed(steps):
            if not isinstance(step, dict):
                continue
            stype = step.get("type")
            if stype == "user_input":
                break
            if stype == "thought":
                continue
            if stype != "model_output":
                if collecting:
                    break
                continue
            content = step.get("content")
            if not isinstance(content, list):
                continue
            stop = False
            for item in reversed(content):
                if isinstance(item, dict) and item.get("type") == "text":
                    collecting = True
                    parts.append(str(item.get("text") or ""))
                elif collecting:
                    stop = True
                    break
            if stop:
                break
        txt = "".join(reversed(parts)).strip()
        if txt:
            return txt

    outputs = data.get("outputs")
    if isinstance(outputs, list):
        out_parts = [
            str(item.get("text") or "")
            for item in outputs
            if isinstance(item, dict) and item.get("text")
        ]
        if out_parts:
            return "".join(out_parts).strip()
    return ""


def _extract_generate_content_text(data: dict[str, Any]) -> str:
    """Extract assistant text from a standard generateContent REST payload."""
    for cand in data.get("candidates") or []:
        if not isinstance(cand, dict):
            continue
        content = cand.get("content") or {}
        parts = [
            str(p.get("text") or "")
            for p in (content.get("parts") or [])
            if isinstance(p, dict) and p.get("text")
        ]
        txt = "".join(parts).strip()
        if txt:
            return txt
    return ""


def _extract_http_error(resp: requests.Response) -> str:
    """Return a short human-readable error message from a failed Gemini HTTP response."""
    try:
        err_obj = resp.json().get("error") or {}
        if err_obj.get("message"):
            return str(err_obj["message"])[:160]
    except Exception:
        pass
    return resp.text[:160]


def _build_sdk_client(api_key: str, vertexai: bool = False):
    """Create a google-genai Client with internal retries disabled so errors never stall for 30s."""
    from google import genai

    try:
        from google.genai import types

        http_opts = types.HttpOptions(
            timeout=9000,
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        return genai.Client(api_key=api_key, vertexai=vertexai, http_options=http_opts)
    except Exception:
        return genai.Client(api_key=api_key, vertexai=vertexai)


def _invoke_gemini(
    api_key: str,
    system_instruction: str,
    prompt: str,
    max_output_tokens: int = 520,
) -> tuple[str | None, str]:
    """Call Gemini cleanly across Developer SDK/REST and Vertex AI Express Mode (for AQ. keys)."""
    global _LAST_GEMINI_STATUS
    errors: list[str] = []
    effective_tokens = max(int(max_output_tokens), 520)

    # 1. Official google-genai SDK (Interactions API, retries disabled)
    try:
        client = _build_sdk_client(api_key, vertexai=False)
        if hasattr(client, "interactions"):
            for mdl in _GEMINI_FALLBACK_MODELS:
                try:
                    t_level = _GEMINI_THINKING_LEVELS.get(mdl, "low")
                    interaction = client.interactions.create(
                        model=mdl,
                        system_instruction=system_instruction,
                        input=prompt,
                        generation_config={
                            "max_output_tokens": effective_tokens,
                            "thinking_level": t_level,
                        },
                        store=False,
                        timeout=9.0,
                    )
                    txt = (getattr(interaction, "output_text", None) or "").strip()
                    if txt:
                        _LAST_GEMINI_STATUS = ""
                        return txt, _GEMINI_MODEL_LABELS.get(mdl, mdl)
                    errors.append(f"{mdl} SDK: empty output_text")
                except Exception as exc:
                    err_str = f"{type(exc).__name__}: {exc}"
                    errors.append(f"{mdl} SDK: {err_str}")
                    # Stop retrying same endpoint if auth failed or network timed out
                    if (
                        "401" in err_str
                        or "403" in err_str
                        or "API_KEY" in err_str.upper()
                        or "timeout" in type(exc).__name__.lower()
                    ):
                        break
    except Exception as exc:
        errors.append(f"SDK init: {type(exc).__name__}: {exc}")

    # 2. Official Gemini Interactions REST API
    for mdl in _GEMINI_FALLBACK_MODELS:
        try:
            t_level = _GEMINI_THINKING_LEVELS.get(mdl, "low")
            resp = requests.post(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                headers={
                    "x-goog-api-key": api_key,
                    "Api-Revision": "2026-05-20",
                    "Content-Type": "application/json",
                },
                json={
                    "model": mdl,
                    "system_instruction": system_instruction,
                    "input": prompt,
                    "generation_config": {
                        "max_output_tokens": effective_tokens,
                        "thinking_level": t_level,
                    },
                    "store": False,
                },
                timeout=_GEMINI_HTTP_TIMEOUT,
            )
            if resp.ok:
                txt = _extract_interaction_text(resp.json())
                if txt:
                    _LAST_GEMINI_STATUS = ""
                    return txt, _GEMINI_MODEL_LABELS.get(mdl, mdl)
                errors.append(f"{mdl} REST: empty text")
            else:
                errors.append(f"{mdl} HTTP {resp.status_code}: {_extract_http_error(resp)}")
                if resp.status_code in (401, 403):
                    break
        except Exception as exc:
            errors.append(f"{mdl} REST: {type(exc).__name__}: {exc}")

    # 3. Vertex AI Express Mode fallback (AQ. keys created in Google Cloud / Vertex Express)
    if api_key.startswith("AQ."):
        for mdl in ("gemini-2.5-flash", "gemini-3.5-flash-lite"):
            try:
                resp = requests.post(
                    f"https://aiplatform.googleapis.com/v1/publishers/google/models/{mdl}:generateContent",
                    params={"key": api_key},
                    headers={"Content-Type": "application/json"},
                    json={
                        "systemInstruction": {"parts": [{"text": system_instruction}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {"maxOutputTokens": effective_tokens},
                    },
                    timeout=_GEMINI_HTTP_TIMEOUT,
                )
                if resp.ok:
                    txt = _extract_generate_content_text(resp.json())
                    if txt:
                        _LAST_GEMINI_STATUS = ""
                        return txt, _GEMINI_MODEL_LABELS.get(mdl, mdl)
                else:
                    errors.append(f"Vertex {mdl} HTTP {resp.status_code}: {_extract_http_error(resp)}")
            except Exception as exc:
                errors.append(f"Vertex {mdl}: {type(exc).__name__}: {exc}")

    # 4. Standard Gemini Developer generateContent REST fallback (in case Interactions endpoint is restricted)
    for mdl in ("gemini-3.5-flash-lite", "gemini-2.5-flash"):
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent",
                headers={
                    "x-goog-api-key": api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "system_instruction": {"parts": [{"text": system_instruction}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"maxOutputTokens": effective_tokens},
                },
                timeout=_GEMINI_HTTP_TIMEOUT,
            )
            if resp.ok:
                txt = _extract_generate_content_text(resp.json())
                if txt:
                    _LAST_GEMINI_STATUS = ""
                    return txt, _GEMINI_MODEL_LABELS.get(mdl, mdl)
            else:
                errors.append(f"Dev {mdl} HTTP {resp.status_code}: {_extract_http_error(resp)}")
        except Exception as exc:
            errors.append(f"Dev {mdl}: {type(exc).__name__}: {exc}")

    summary = " | ".join(errors[-2:]) if errors else "No response from Gemini API"
    safe_err = summary.replace(api_key, "***") if api_key else summary
    _LAST_GEMINI_STATUS = safe_err[:240]
    return None, ""

SYSTEM_INSTRUCTION = (
    "You are an approachable, educational AI Crypto Market Analyst built for a school AI showcase. "
    "Explain market data in clear, beginner-friendly English for students and non-technical judges. "
    "Never give financial advice or tell anyone to buy or sell. "
    "Keep responses concise (around 100-140 words), structured with short bullet points covering: "
    "Trend, Anomaly & Indicators, and Risk Level."
)


def _build_snapshot_markdown(
    coin_meta: dict[str, Any],
    stats: dict[str, Any],
    news_items: list[dict[str, str]] | None = None,
) -> str:
    """Build the full overall coin preview (Trend, Anomaly Score, Drivers, and Risk Level)."""
    name = coin_meta["name"]
    symbol = coin_meta["symbol"]
    price_str = _format_price(float(coin_meta["current_price"]))
    change_24h = float(coin_meta["change_24h"])
    rsi = float(stats["rsi"])
    z_score = float(stats["latest_price_zscore"])
    anomaly_score = float(stats["anomaly_score"])
    peak_score = float(stats["recent_peak_anomaly_score"])
    momentum = stats["momentum"]
    risk_level = stats["risk_level"]
    events = stats.get("events", [])

    if rsi >= 70:
        rsi_note = f"RSI is {rsi:.1f} (overbought zone — buyers pushed prices up quickly)."
    elif rsi <= 30:
        rsi_note = f"RSI is {rsi:.1f} (oversold zone — heavy recent selling pressure)."
    elif rsi >= 55:
        rsi_note = f"RSI is {rsi:.1f} (healthy upward buyer momentum)."
    elif rsi <= 45:
        rsi_note = f"RSI is {rsi:.1f} (cautious downward momentum)."
    else:
        rsi_note = f"RSI is {rsi:.1f} (balanced, neutral momentum)."

    if abs(z_score) >= 2.0:
        z_note = f"The rolling Z-score is {z_score:+.2f}σ, meaning recent price movement is far outside its normal 24-hour range."
    else:
        z_note = f"The rolling Z-score is {z_score:+.2f}σ, which sits within normal hourly fluctuations."

    event_note = ""
    if events:
        top_ev = events[0]
        event_note = (
            f"\n- **Why It Moved ({top_ev['time']}):** **{top_ev['title']}** — {top_ev['detail']}"
        )

    news_note = ""
    if news_items:
        headline = news_items[0]
        news_note = f"\n- **Live Catalyst:** *\"{headline['title']}\"* ({headline['source']})"

    return (
        f"**{name} ({symbol}) Snapshot ({price_str}, {change_24h:+.2f}% in 24h)**\n\n"
        f"- **Trend & Momentum:** Classified as **{momentum}**. {rsi_note}\n"
        f"- **Anomaly Score:** Current score is **{anomaly_score:.0f}/100** "
        f"(12h peak: **{peak_score:.0f}/100**, {stats['total_anomalies']} anomalies in 30 days). {z_note}"
        f"{event_note}"
        f"{news_note}\n"
        f"- **Risk Level ({risk_level}):** "
        + (
            "Elevated caution — sudden price or volume spikes are active, so swings can happen fast."
            if risk_level == "High"
            else "Moderate swings — watch volume and RSI before drawing conclusions."
            if risk_level == "Medium"
            else "Calm conditions — price and volume are behaving close to recent averages."
        )
        + "\n\n*Educational demo only — not financial advice.*"
    )


def _format_answer_callout(answer_text: str) -> str:
    """Format a possibly multi-line answer cleanly inside a single Markdown blockquote."""
    lines = [ln.rstrip() for ln in answer_text.strip().splitlines()]
    formatted: list[str] = []
    for idx, ln in enumerate(lines):
        if idx == 0:
            formatted.append(f"> **Answer:** {ln}")
        elif ln == "":
            formatted.append(">")
        else:
            formatted.append(f"> {ln}")
    return "\n".join(formatted) + "\n\n"


def _rule_based_explanation(
    coin_meta: dict[str, Any],
    stats: dict[str, Any],
    user_question: str | None = None,
    news_items: list[dict[str, str]] | None = None,
    overview_df: Any = None,
) -> str:
    """Create a clear answer + overall market preview when running locally."""
    snapshot_md = _build_snapshot_markdown(coin_meta, stats, news_items)
    if user_question and user_question.strip():
        answer_text = _conversational_local_reply(
            coin_meta=coin_meta,
            stats=stats,
            user_message=user_question.strip(),
            news_items=news_items,
            overview_df=overview_df,
        )
        return _format_answer_callout(answer_text) + snapshot_md
    return snapshot_md


def generate_market_explanation(
    coin_meta: dict[str, Any],
    stats: dict[str, Any],
    user_question: str | None = None,
    news_items: list[dict[str, str]] | None = None,
    overview_df: Any = None,
) -> tuple[str, str]:
    """Generate an AI explanation using Gemini if GEMINI_API_KEY is set, else fallback.

    When a question is asked, returns both the direct answer and the full overall preview.

    Returns:
        (explanation_markdown, engine_name)
    """
    load_dotenv(override=True)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    q_norm = (user_question or "").strip()

    if q_norm:
        answer_text, engine_name = chat_with_ai_analyst(
            coin_meta=coin_meta,
            stats=stats,
            chat_history=[],
            user_message=q_norm,
            news_items=news_items,
            overview_df=overview_df,
        )
        if engine_name == "Crypto Watcher Assistant":
            engine_name = (
                "Rule-Based Local Analyst (Fallback)"
                if api_key
                else "Rule-Based Local Analyst"
            )
        combined = _format_answer_callout(answer_text) + _build_snapshot_markdown(
            coin_meta, stats, news_items
        )
        return combined, engine_name

    if not api_key:
        return (
            _rule_based_explanation(coin_meta, stats, None, news_items, overview_df),
            "Rule-Based Local Analyst",
        )

    cache_key = (
        coin_meta["coin_id"],
        _format_price(float(coin_meta["current_price"])),
        stats["momentum"],
        q_norm.lower(),
        api_key[:8],
    )
    cached = _AI_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) <= _AI_CACHE_TTL:
        return cached[1], cached[2]

    events_text = "\n".join(
        f"  * {e['time']}: {e['title']} — {e['detail']}"
        for e in stats.get("events", [])[:3]
    ) or "  * No major whale/volume spikes in recent window."

    news_text = "\n".join(
        f"  * {n['title']} ({n['source']}, {n['published']})"
        for n in (news_items or [])[:3]
    ) or "  * No live news headlines fetched."

    prompt = (
        f"Analyze {coin_meta['name']} ({coin_meta['symbol']}) using these live/computed metrics:\n"
        f"- Current Price: {_format_price(float(coin_meta['current_price']))}\n"
        f"- 24h Change: {float(coin_meta['change_24h']):+.2f}%\n"
        f"- 24h Volume: ${float(coin_meta['volume_24h']):,.0f}\n"
        f"- Momentum Classification: {stats['momentum']}\n"
        f"- Risk Level: {stats['risk_level']}\n"
        f"- 14-period RSI: {stats['rsi']}\n"
        f"- Price Z-Score (24h rolling): {stats['latest_price_zscore']:+.2f}\n"
        f"- Volume Z-Score (24h rolling): {stats['latest_volume_zscore']:+.2f}\n"
        f"- IsolationForest Anomaly Score (0-100): {stats['anomaly_score']} (12h peak: {stats['recent_peak_anomaly_score']})\n"
        f"- Total 30d Anomalies Detected: {stats['total_anomalies']} (Latest: {stats['latest_anomaly_time']})\n"
        f"- Detected Whale/Volume Events:\n{events_text}\n"
        f"- Live News Catalysts:\n{news_text}\n"
        "Explain simply why the coin recently rose or fell (e.g., whale buying/selling, volume spikes, or news)."
    )

    text, model_label = _invoke_gemini(
        api_key=api_key,
        system_instruction=SYSTEM_INSTRUCTION,
        prompt=prompt,
        max_output_tokens=380,
    )
    if text:
        _AI_CACHE[cache_key] = (time.time(), text, model_label)
        return text, model_label

    fallback_text = _rule_based_explanation(coin_meta, stats, None, news_items, overview_df)
    return fallback_text, "Rule-Based Local Analyst (Fallback)"


def _conversational_local_reply(
    coin_meta: dict[str, Any],
    stats: dict[str, Any],
    user_message: str,
    news_items: list[dict[str, str]] | None = None,
    overview_df: Any = None,
) -> str:
    """Respond naturally like a real-time crypto assistant when offline or using local mode."""
    msg = user_message.strip()
    low = msg.lower()
    cleaned_tokens = re.findall(r"[a-z0-9]+", low)
    words = set(cleaned_tokens)
    squashed_words = {re.sub(r"(.)\1+", r"\1", tok) for tok in cleaned_tokens}

    name = coin_meta["name"]
    symbol = coin_meta["symbol"]
    price_str = _format_price(float(coin_meta["current_price"]))
    ch24 = float(coin_meta["change_24h"])
    rsi = float(stats["rsi"])
    risk = stats["risk_level"]
    mom = stats["momentum"]
    anom = float(stats["anomaly_score"])
    peak = float(stats["recent_peak_anomaly_score"])
    events = stats.get("events", [])
    coin_count = len(overview_df) if overview_df is not None and not overview_df.empty else 12

    # 1. Natural greetings & casual check-ins (handles "hi", "hii", "heyyy", "hellooo", "how are you", etc.)
    greeting_tokens = {"hi", "hey", "helo", "hello", "yo", "hola", "namaste", "gm", "sup", "wsg", "hiya"}
    if (
        (words & greeting_tokens)
        or (squashed_words & greeting_tokens)
        or any(
            p in low
            for p in ("good morning", "good evening", "good afternoon", "how are you", "how r u", "what's up", "whats up", "wassup")
        )
    ):
        return (
            f"Hey! 👋 I'm your **Crypto Watcher AI** assistant, always here to help with crypto!\n\n"
            f"Right now we're watching **{name} ({symbol})** at **{price_str}** ({ch24:+.2f}% in 24h, **{mom}** momentum). "
            f"Ask me about live prices, top gainers/drops, whale moves, RSI, risk, or any crypto topic — plus see the full market snapshot below!"
        )
    if any(k in low for k in ("thank", "thx", "awesome", "cool", "nice", "great")):
        return f"Anytime! 😊 Let me know if you want to check **{name}**, compare all {coin_count} tracked coins, or ask about another crypto topic."
    if any(k in low for k in ("who are you", "what can you do", "help me", "how do you work")):
        return (
            "I'm **Crypto Watcher AI**, your live crypto assistant! Here's what I can help with:\n"
            "- **Live coin stats:** Ask *\"What is ETH's price?\"* or *\"Which coin is up the most today?\"*\n"
            "- **Whales & drops:** Ask *\"Why did it move?\"* or *\"Explain the risk level\"*\n"
            "- **Crypto basics:** Ask *\"What is RSI?\"*, *\"What is a crypto whale?\"*, or *\"How does blockchain work?\"*"
        )

    # 2. Cross-coin market questions (gainers, losers, compare)
    if overview_df is not None and not overview_df.empty and any(
        k in low for k in ("top", "best", "gainer", "highest", "loser", "worst", "most", "which coin", "all coins", "market")
    ):
        top_up = overview_df.sort_values("change_24h", ascending=False).head(3)
        top_dn = overview_df.sort_values("change_24h", ascending=True).head(3)
        up_str = ", ".join(f"**{r['symbol']}** ({float(r['change_24h']):+.2f}%)" for _, r in top_up.iterrows())
        dn_str = ", ".join(f"**{r['symbol']}** ({float(r['change_24h']):+.2f}%)" for _, r in top_dn.iterrows())
        return (
            f"Here's the live pulse across all **{coin_count} tracked coins** right now:\n"
            f"- **Top movers up (24h):** {up_str}\n"
            f"- **Biggest dips (24h):** {dn_str}\n\n"
            f"Currently focused on **{name} ({symbol})** at **{price_str}** ({ch24:+.2f}%)."
        )

    # 3. Direct lookup for another coin mentioned by name or symbol
    if overview_df is not None and not overview_df.empty:
        for _, row in overview_df.iterrows():
            r_sym = str(row["symbol"]).lower()
            r_name = str(row["name"]).lower()
            if (r_sym in words or r_name in low) and str(row["coin_id"]) != str(coin_meta["coin_id"]):
                rp = _format_price(float(row["current_price"]))
                rc = float(row["change_24h"])
                rv = float(row["volume_24h"])
                return (
                    f"**{row['name']} ({row['symbol']})** is currently **{rp}** ({rc:+.2f}% over 24h) "
                    f"with **${rv:,.0f}** in 24h trading volume. Select **{row['symbol']}** in the top coin bar to inspect its full AI anomaly chart!"
                )

    # 4. General crypto knowledge
    if "whale" in low and "why" not in low and "move" not in low:
        return (
            "A **crypto whale** is someone (or an institution) holding a huge amount of a coin. "
            "When a whale buys or sells a massive batch at once, it causes sudden volume spikes and sharp price swings—which our `IsolationForest` detector flags in red!"
        )
    if "blockchain" in low:
        return (
            "A **blockchain** is a shared, tamper-resistant digital ledger copied across thousands of computers. "
            "Every block stores verified transactions linked cryptographically to the previous block, so no single company controls it."
        )
    if "halving" in low:
        return (
            "**Bitcoin halving** happens roughly every 4 years, cutting the new BTC reward paid to miners in half. "
            "Because new supply slows down, people often watch halvings closely for long-term supply-and-demand shifts."
        )
    if "bullish" in low or "bearish" in low:
        return (
            "**Bullish** means buyers are pushing prices upward (optimistic momentum), while **Bearish** means sellers are pushing prices downward. "
            f"Right now **{name}** is classified as **{mom}** with RSI **{rsi:.1f}**."
        )
    if "staking" in low or "proof of stake" in low or "mining" in low or "proof of work" in low:
        return (
            "**Proof-of-Work (mining)** uses computer hardware to secure networks like Bitcoin and Litecoin, "
            "whereas **Proof-of-Stake (staking)** lets holders lock coins on networks like Ethereum, Solana, and Cardano to validate transactions and earn rewards."
        )
    if "volume" in low and "why" not in low:
        return (
            f"**24h Trading Volume** shows the total dollar value traded in the last day (**${float(coin_meta['volume_24h']):,.0f}** for {symbol}). "
            f"A high **Volume Z-score ({float(stats['latest_volume_zscore']):+.2f}σ)** warns when sudden buying or selling surges far above normal."
        )
    if "predict" in low or "forecast" in low or "future" in low:
        return (
            f"**{name} ({symbol})** is showing **{mom}** momentum at **{price_str}**. "
            "Educational **1h, 2h, 6h & 12h AI predictions** use rolling trend + Z-score + RSI signals in the Pro Forecasts section above (not financial advice)."
        )
    if "isolation" in low or "z-score" in low or "z score" in low:
        return (
            f"Our AI uses **IsolationForest** (a scikit-learn model that isolates rare price/volume hours) and **24h rolling Z-score** "
            f"(how many standard deviations `{float(stats['latest_price_zscore']):+.2f}σ` a move is from normal). "
            f"Right now {name}'s anomaly score is **{anom:.0f}/100**."
        )
    if "what is rsi" in low or ("rsi" in low and "tell" not in low and "current" not in low):
        return (
            f"**RSI (Relative Strength Index)** measures buying vs. selling momentum from `0` to `100`:\n"
            f"- **Above 70:** Overbought (buyers pushed fast; pullback risk)\n"
            f"- **Below 30:** Oversold (heavy selling; bounce possible)\n"
            f"- **{name} right now:** RSI is **{rsi:.1f}** (**{mom}**)."
        )

    # 5. Specific live coin questions
    if "rsi" in low:
        zone = "overbought" if rsi >= 70 else "oversold" if rsi <= 30 else "bullish" if rsi >= 55 else "bearish" if rsi <= 45 else "neutral"
        return f"**{name}'s 14-period RSI is {rsi:.1f}** ({zone} zone), which matches its **{mom}** momentum classification."

    if "risk" in low or "safe" in low or "danger" in low:
        return (
            f"**{name} ({symbol})** currently has **{risk} Risk**.\n"
            f"- Momentum: **{mom}** | RSI: **{rsi:.1f}** | 12h Peak Anomaly Score: **{peak:.0f}/100**\n"
            f"- Price Z-score: **{float(stats['latest_price_zscore']):+.2f}σ** | Volume Z-score: **{float(stats['latest_volume_zscore']):+.2f}σ**"
        )

    if any(k in low for k in ("buy", "sell", "invest", "hold", "should i")):
        return (
            f"I can't give financial advice (always do your own research!), but here are **{name}'s** live facts:\n"
            f"- Price: **{price_str}** ({ch24:+.2f}% 24h) | Momentum: **{mom}** | RSI: **{rsi:.1f}** | Risk: **{risk}**."
        )

    if any(k in low for k in ("why", "move", "drop", "fell", "fall", "rise", "surge", "spike", "anomal", "red")):
        ev_line = (
            f"The strongest recent signal ({events[0]['time']}) was **{events[0]['title']}**: {events[0]['detail']}"
            if events
            else "No major whale or volume anomaly fired recently—price moved smoothly within its normal range."
        )
        news_line = f"\n\n📰 Latest headline: *\"{news_items[0]['title']}\"* ({news_items[0]['source']})" if news_items else ""
        return (
            f"**{name} ({symbol})** moved **{ch24:+.2f}%** over the last 24h ({stats['total_anomalies']} AI anomalies flagged in 30d).\n\n"
            f"{ev_line}{news_line}"
        )

    if "price" in low or "worth" in low or "how much" in low:
        return f"**{name} ({symbol})** is currently **{price_str}** ({ch24:+.2f}% in the last 24 hours)."

    # 6. Helpful conversational default
    return (
        f"Here's what the live data shows for **{name} ({symbol})**: **{price_str}** ({ch24:+.2f}% 24h), **{mom}** momentum, "
        f"RSI **{rsi:.1f}**, and **{risk}** risk.\n\n"
        f"Try asking me things like *\"Why did {symbol} move?\"*, *\"Which coin is up the most?\"*, *\"How is SOL doing?\"*, or *\"What is a crypto whale?\"*!"
    )


def chat_with_ai_analyst(
    coin_meta: dict[str, Any],
    stats: dict[str, Any],
    chat_history: list[dict[str, str]],
    user_message: str,
    news_items: list[dict[str, str]] | None = None,
    overview_df: Any = None,
) -> tuple[str, str]:
    """Real-time conversational crypto assistant powered by Gemini with conversational fallback."""
    load_dotenv(override=True)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    msg_clean = user_message.strip()
    if not msg_clean:
        return "Ask me anything about live prices, anomalies, or crypto!", "Crypto Assistant"

    if not api_key:
        return (
            _conversational_local_reply(coin_meta, stats, msg_clean, news_items, overview_df),
            "Crypto Watcher Assistant",
        )

    market_brief = ""
    if overview_df is not None and not overview_df.empty:
        market_brief = ", ".join(
            f"{r['symbol']}={_format_price(float(r['current_price']))} ({float(r['change_24h']):+.1f}%)"
            for _, r in overview_df.iterrows()
        )

    history_lines = "\n".join(
        f"{m['role'].capitalize()}: {m['content']}" for m in chat_history[-6:]
    )
    events_text = "; ".join(f"{e['time']} {e['title']} ({e['return_pct']:+.1f}%)" for e in stats.get("events", [])[:3])
    news_text = "; ".join(n["title"] for n in (news_items or [])[:2])

    prompt = (
        f"Live Dashboard Context:\n"
        f"- Selected Coin: {coin_meta['name']} ({coin_meta['symbol']}) at {_format_price(float(coin_meta['current_price']))} "
        f"({float(coin_meta['change_24h']):+.2f}% 24h)\n"
        f"- Momentum: {stats['momentum']} | Risk: {stats['risk_level']} | RSI: {stats['rsi']} | "
        f"Price Z: {stats['latest_price_zscore']:+.2f} | Anomaly Peak: {stats['recent_peak_anomaly_score']}/100\n"
        f"- Recent Events: {events_text or 'Calm'}\n"
        f"- Headlines: {news_text or 'None'}\n"
        f"- All Tracked Coins: {market_brief}\n\n"
        f"Recent Conversation:\n{history_lines}\n\n"
        f"User Question/Message: {msg_clean}\n"
        "Answer naturally and directly! You can help with ANY topic (general questions, greetings, explanations, tech, or crypto). "
        "When the user asks about crypto or the current coin, use the live context above (educational only, never financial advice)."
    )

    text, model_label = _invoke_gemini(
        api_key=api_key,
        system_instruction=(
            "You are a friendly, smart general-purpose AI Assistant embedded inside the Crypto Watcher AI dashboard. "
            "You can answer any question on any topic (greetings, general knowledge, coding, school topics, and live crypto analysis). "
            "Keep replies clear and concise (under 140 words), use the live coin metrics when relevant, and never give financial investment advice."
        ),
        prompt=prompt,
        max_output_tokens=360,
    )
    if text:
        return text, model_label

    return (
        _conversational_local_reply(coin_meta, stats, msg_clean, news_items, overview_df),
        "Crypto Watcher Assistant",
    )


def format_telegram_alert(
    coin_meta: dict[str, Any],
    stats: dict[str, Any],
    force_demo_alert: bool = False,
) -> dict[str, str]:
    """Build a simulated Telegram bot alert payload for the dashboard preview panel."""
    is_alert_active = (
        force_demo_alert
        or stats["momentum"] == "High Volatility Alert"
        or stats["recent_anomalies_6h"] > 0
        or stats["risk_level"] == "High"
    )
    status_emoji = "🚨" if is_alert_active else "✅"
    header = (
        f"{status_emoji} AI CRYPTO WATCHER ALERT"
        if is_alert_active
        else f"{status_emoji} AI CRYPTO WATCHER STATUS"
    )

    body = (
        f"Coin: {coin_meta['name']} ({coin_meta['symbol']})\n"
        f"Price: {_format_price(float(coin_meta['current_price']))} ({float(coin_meta['change_24h']):+.2f}% 24h)\n"
        f"Signal: {stats['momentum']} | Risk: {stats['risk_level']}\n"
        f"Anomaly Score: {stats['recent_peak_anomaly_score']:.0f}/100 (RSI: {stats['rsi']:.1f}, Z: {stats['latest_price_zscore']:+.2f}σ)\n"
        f"Latest Anomaly: {stats['latest_anomaly_time']}\n"
        + (
            "Action: Unusual volume/price movement detected by IsolationForest."
            if is_alert_active
            else "Action: Market moving within normal statistical bounds."
        )
    )
    return {
        "header": header,
        "body": body,
        "is_alert_active": "true" if is_alert_active else "false",
    }
