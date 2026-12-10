# AI Crypto Coin Watcher & Market Analyst
**Class 12 Artificial Intelligence — Project Documentation & Presentation Guide**

---

## Page 1: Project Overview, Problem Statement & AI Domains

### 1. Project Summary
**Crypto Watcher AI** is an end-to-end, beginner-friendly Artificial Intelligence web application built in Python and Streamlit. It monitors live cryptocurrency markets across 12 mainstream assets (plus custom user-added coins), detects abnormal price and trading-volume spikes using unsupervised Machine Learning, translates statistical anomalies into plain-English market drivers (such as whale buy/sell activity), estimates short-horizon directional probabilities, and answers student or visitor questions using Generative AI with a deterministic NLP fallback.

### 2. Problem Statement
Beginner students and everyday observers face three major hurdles when looking at crypto markets:
1. **Raw chart overload:** Candlestick charts and raw indicators do not explain *why* a sudden drop or rally happened.
2. **Unnoticed volatility:** Sudden whale buy/sell waves can happen overnight across multiple coins without clear early alerts.
3. **Expensive or fragile tools:** Many dashboards require paid market APIs or crash when school Wi-Fi fluctuates.

**Our Solution:** A live dashboard powered entirely by **free public market APIs** (CoinGecko, Binance Public CDN + WebSocket, and CryptoCompare) combined with local **Machine Learning**, **Generative AI**, and an automated **Telegram bot (`@WatcherAI_1722_bot`)**.

---

### 3. AI Domains Used in This Project

| AI Domain | Where It Is Used | Libraries / Models |
| :--- | :--- | :--- |
| **1. Data Science (Time-Series Processing)** | Live & 30-day hourly price/volume ingestion, missing-value alignment, rolling volatility, Z-scores, and 14-period RSI calculation. | `pandas`, `numpy` (`data_fetcher.py`, `ai_detector.py`) |
| **2. Unsupervised Machine Learning** | Detecting abnormal price and volume hours without pre-labeled "anomaly" training data; converting raw anomaly depth into a 0–100 score. | `scikit-learn` `IsolationForest`, `StandardScaler` (`ai_detector.py`) |
| **3. Supervised Machine Learning** | Estimating short-horizon (1h, 2h, 6h, 12h) directional trends and confidence intervals. | `scikit-learn` `Ridge` Regression (`ai_detector.py`) |
| **4. Natural Language Processing (NLP) & Generative AI** | Answering open-ended user questions, normalizing casual greetings, translating ML metrics into plain-English explanations, and formatting Telegram alerts. | `google-genai` (`gemini-4-hydrogen` / `gemini-3.5-flash-lite`) + rule-based NLP fallback (`ai_analyst.py`) |

> **Supporting Engineering Stack:** Interactive UI (`streamlit`, `plotly`, HTML5 Canvas + mobile-responsive CSS in `app.py` and `ui_theme.py`), stateful Telegram bot with anti-spam cooldowns (`telegram_bot.py`, `user_store.py`), and optional on-chain Ethereum Mainnet/Sepolia RPC transaction verification (`payment_verifier.py`).

---

### 4. End-to-End AI System Pipeline
```text
Free Public APIs (CoinGecko -> Binance CDN/WS -> CryptoCompare -> Offline Fallback)
        │
        ▼
Feature Engineering (Hourly Return %, 24h Rolling Z-Score, Volume Z-Score, 24h Volatility, RSI)
        │
        ├──► IsolationForest (Unsupervised ML) ──► Red Anomaly Markers + 0–100 Risk Score
        ├──► Ridge Regression (Supervised ML)  ──► 1h / 2h / 6h / 12h Educational Outlooks
        └──► Gemini AI + Rule-Based NLP        ──► Interactive Q&A + Overall Snapshot + Telegram Alerts
```

---

## Page 2: How the AI & Machine Learning Models Work

### 1. Feature Engineering (`ai_detector.py`)
Raw dollar prices vary dramatically across coins (from ~\$48,000+ for Bitcoin to fractions of a cent for memecoins like PEPE). To analyze every coin fairly on a single scale, the system computes four scale-free features from hourly market candles:
- **Hourly Return (`return_pct`):** Percentage price change from the previous hour.
- **24-Hour Rolling Price Z-Score (`price_zscore`):** Measures how many standard deviations ($\sigma$) the latest move sits away from its 24-hour average. Values beyond $\pm 2.0\sigma$ indicate statistically rare movement.
- **24-Hour Rolling Volume Z-Score (`volume_zscore`):** Detects sudden bursts in dollar trading volume—often a signal of large "whale" orders entering the market.
- **24-Hour Rolling Volatility (`volatility_24h`):** Rolling standard deviation of hourly returns.
- **14-Period RSI (`compute_rsi`):** Uses Wilder-style exponential moving averages (`ewm`) on a 0–100 scale (`>= 70` overbought, `<= 30` oversold).

### 2. Unsupervised Anomaly Detection — `IsolationForest`
Before feeding features into the ML model, **`StandardScaler`** normalizes all four columns so large numbers (like volume in billions) do not overpower percentage returns.
- **Model:** `IsolationForest(n_estimators=150, contamination=0.04, random_state=42)`
- **Intuition to explain to teachers:** Instead of needing someone to manually label thousands of past market crashes, `IsolationForest` builds 150 random decision trees. Normal market hours cluster tightly together and take many splits to isolate, whereas unusual spikes/drops sit alone and get isolated near the root of the tree (shorter path length).
- **Output:** The top 4% most unusual hours are flagged as anomalies (`preds == -1`), highlighted as red markers on the interactive Plotly chart, and converted into a 0–100 anomaly score (`score_samples` scaled min-to-max).

### 3. Event Attribution & Momentum Classification
- **Market Classification:** Combines anomaly counts, Z-scores, and RSI to classify each coin as **Bullish**, **Bearish**, or **High Volatility Alert**, with Risk Level set to **Low**, **Medium**, or **High**.
- **Human-Readable Explanations (`_extract_market_events`):** Connects hourly return percentage with volume Z-score to label drivers such as *Whale Buying / Breakout Surge*, *Whale Sell-Off / Heavy Liquidation*, or *Profit-Taking / Sharp Pullback*.

### 4. Supervised Short-Horizon Trend Estimation — `Ridge` Regression
For the Pro demonstration tier, `forecast_short_horizon` fits an L2-regularized linear model (`Ridge(alpha=1.5)`) on the most recent 24 hourly prices to measure short-term slope without overfitting noisy ticks. It combines that slope with a gentle RSI mean-reversion nudge and volatility bounds to estimate 1h, 2h, 6h, and 12h directional confidence bands (strictly framed as probabilistic estimates, never financial advice).

### 5. Generative AI + Resilient Rule-Based NLP (`ai_analyst.py`)
- Calls Google's **`google-genai`** Interactions API (`gemini-4-hydrogen`, falling back to `gemini-3.5-flash-lite` or the official REST endpoint if needed) with live coin telemetry, recent whale events, and news headlines injected as context.
- If no API key is configured or the network fails/times out (12s timeout), the app seamlessly switches to a **Rule-Based Local Analyst** (`_conversational_local_reply`) using regular-expression normalization (`re`) and keyword/intent routing so visitors still get a natural answer plus the full coin snapshot.

### 6. Responsible AI & Ethics Practices
- **Transparency & Disclaimers:** Every forecast, Terms clause, dashboard footer, and Telegram report clearly states predictions are probabilistic educational estimates and **not financial advice**.
- **Privacy & Security:** API secrets live in `.env` / Streamlit Cloud Secrets (excluded via `.gitignore`), user PINs are hashed with SHA-256 (`_hash_pin`), and login verification uses one-time 6-digit Telegram OTP codes.
- **Anti-Spam Engineering:** Automated Telegram alerts enforce a 1.5–2 hour per-coin cooldown (`ALERT_COOLDOWN_SEC = 5400`, `ALERT_WINDOW_SEC = 7200`), allow at most 2 alerts per 2 hours only if a sharp opposite reversal (`>= 5%`) occurs, and ignore offline/fallback prices so simulated data never triggers false alerts.

---

## Page 3: Class 12 Presentation Script & Teacher Viva Q&A

### 1. 60-Second Opening Pitch (What to Say First)
> "Good morning! My project is **Crypto Watcher AI**, an AI-powered market analysis and alerting platform built with Python. Beginners often look at crypto price charts without understanding *why* prices suddenly spike or drop. To solve this, my project combines three AI areas: **Data Science** to calculate statistical indicators like Rolling Z-Score and RSI; **Unsupervised & Supervised Machine Learning** using `scikit-learn`'s `IsolationForest` and `Ridge` regression to flag unusual whale-volume anomalies and estimate short-term trends; and **Generative AI & NLP** powered by Google Gemini with a rule-based fallback so users can ask questions in plain English. It also connects to a live Telegram bot for verified sign-in and automated anti-spam alerts."

### 2. Live 4-Step Demo Flow (2–3 Minutes)
1. **Show the Live Hero & Chart (`Bitcoin` / `Solana`):** Point out the live WebSocket price updates and switch between `Easy 2D Chart`, `Candlestick`, and `All Coins` comparison. Hover over a **red AI Anomaly dot** to show the 0–100 anomaly score.
2. **Explain "Why Did It Move?" & Ask AI:** Show the plain-English whale/volume event cards on the left and type a question (or click `"Why moved?"`) on the right to show both the direct answer and overall market snapshot.
3. **Demonstrate Custom Coins & Mobile View:** Click **`+ Add Currencies`** to show adding any currency (like PEPE with adaptive 8–10 decimal precision) saved to a user profile.
4. **Show Telegram Integration & Ethics:** Explain how `/start` + 6-digit OTP verification protects login, show `/track` or the alert preview panel, and highlight the educational disclaimer & 12-clause Terms.

---

### 3. Likely Teacher / Examiner Viva Questions & Answers

**Q1. Which AI domains are used in your project?**  
**A:** Primarily **Data Science / Statistical ML** (tabular time-series feature engineering, Z-scores, RSI, `Ridge` regression, and `IsolationForest` anomaly detection) and **Natural Language Processing / Generative AI** (Google Gemini Interactions API + rule-based intent matching for conversational Q&A). Computer Vision is not needed because our input is numerical time-series and text data.

**Q2. Why did you choose `IsolationForest` (unsupervised) instead of a supervised classifier like Logistic Regression for anomaly detection?**  
**A:** In real-time financial markets, we do not have a pre-labeled dataset marking every past hour as "normal" or "whale manipulation." `IsolationForest` is unsupervised—it learns what normal price/volume behavior looks like and isolates rare statistical outliers automatically without needing manual labels.

**Q3. Why do you use `StandardScaler` before running `IsolationForest`?**  
**A:** Trading volume is measured in billions of dollars while hourly percentage returns are small decimals like `+1.5%`. Without scaling, huge dollar numbers would dominate the distance splits. `StandardScaler` gives every feature a mean of 0 and unit variance so all four features contribute fairly.

**Q4. What is the difference between `IsolationForest` and `Ridge` regression in your app?**  
**A:** `IsolationForest` is **unsupervised** and looks backward/presently to detect abnormal spikes (red markers), whereas `Ridge` regression is **supervised** (fitting price against time steps with L2 regularization to reduce overfitting on noisy fluctuations) to project 1h–12h directional bands.

**Q5. What happens if the internet drops or the Gemini API key hits a limit during a demo?**  
**A:** Resilience is built into every layer: market data cascades through CoinGecko → Binance Public CDN → CryptoCompare → deterministic NumPy fallback, and the AI Analyst automatically falls back to a local rule-based NLP engine so the application never crashes.

**Q6. What are the limitations and ethical considerations of your AI system?**  
**A:** Financial markets are affected by sudden real-world news and human psychology that past numbers alone cannot predict. Therefore, every prediction includes confidence ranges, avoids deterministic "buy/sell" commands, and clearly states it is strictly for educational demonstration—not financial advice.

**Q7. How do you prevent your Telegram bot from spamming users during volatile swings?**  
**A:** Every coin has a 1.5–2 hour cooldown stored per user in `users_db.json`. Alerts only evaluate live API feeds (never simulated fallback data), reject single-poll provider glitches, block repeat alerts in the same direction, and allow at most a second alert within 2 hours only if price reverses direction by at least 5%.
