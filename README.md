# 🤖 AI Crypto Coin Watcher & Market Analyst

A beginner-friendly Python + Machine Learning project built for a **school AI showcase**. It monitors mainstream cryptocurrencies using **100% free public CoinGecko APIs** (with automatic offline demo fallback), detects unusual price and volume spikes using **`scikit-learn` `IsolationForest`**, **rolling Z-scores**, and **RSI**, and explains the market in plain English using **Google Gemini** (`google-genai`) or a built-in rule-based fallback.

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    A["CoinGecko Public API\n(Free, Zero Paid Keys)"] -->|"Live Hourly Data\n(30d History + 24h Stats)"| B["data_fetcher.py\n(5-Min Cache + Offline Fallback)"]
    M["Deterministic Mock Data\n(If Wi-Fi Drops)"] -.->|"Seamless Fallback"| B
    B -->|"Timestamp, Price, Volume, OHLC"| C["ai_detector.py\n(IsolationForest + Z-Score + RSI)"]
    C -->|"Anomaly Flags, Score 0-100,\nBullish / Bearish / Alert"| D["ai_analyst.py\n(Gemini 4 Hydrogen / Rule Fallback)"]
    C --> E["app.py\n(Dark-Mode Streamlit + Plotly)"]
    D --> E
    E --> F["Interactive Chart\n+ Ask AI Box\n+ Telegram Alert Preview"]
```

---

## 🧠 How the AI & Math Work (For Non-Technical Judges)

Instead of guessing prices, this project acts like a **smart market smoke detector**:

1. **Isolation Forest (Unsupervised Machine Learning)**
   - Imagine comparing every hour of trading against the last 30 days. `IsolationForest` looks at price changes, volume surges, and volatility together and isolates rare, unusual hours—just like spotting one student sprinting in a hallway where everyone else is walking.
   - Those unusual hours are highlighted as **red diamonds** on the chart.

2. **Rolling 24-Hour Z-Score (Statistics)**
   - A Z-score measures *how far from normal* the current price move or volume is, measured in standard deviations (`σ`).
   - Most normal hours fall between `-2σ` and `+2σ`. Anything beyond `±2.3σ` signals a sharp move.

3. **RSI — Relative Strength Index (Momentum, 0–100)**
   - Tracks whether recent hours had stronger buying or selling pressure:
     - **Above 55**: Bullish (upward momentum)
     - **Below 45**: Bearish (downward momentum)
     - **Above 70 / Below 30**: Overbought / Oversold extremes

4. **AI Market Analyst (Gemini + Rule-Based Fallback)**
   - Takes the raw numbers (`RSI`, `Z-score`, `Anomaly Score`, `24h Change`) and translates them into a concise, student-friendly summary so anyone can understand what the chart is showing.

---

## 🪙 Supported Mainstream Coins

- Bitcoin (`BTC`), Ethereum (`ETH`), Solana (`SOL`), Dogecoin (`DOGE`)
- XRP (`XRP`), BNB (`BNB`), Cardano (`ADA`), Avalanche (`AVAX`)
- Chainlink (`LINK`), Polkadot (`DOT`), Litecoin (`LTC`), Toncoin (`TON`)

---

## 🚀 Step-by-Step Setup & Run Instructions

### Option A: One-Click Launch (Windows)
Double-click **`run_app.bat`** inside `c:\Crypto bot`. It automatically creates `.venv`, installs dependencies on first run, runs quick checks on `data_fetcher.py` and `ai_detector.py`, and launches the Streamlit dashboard.

### Option B: Manual Terminal Setup

#### 1. Create and activate a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. (Optional) Add a free Gemini API key
Copy `.env.example` to `.env` and paste your Google AI Studio key:
```env
GEMINI_API_KEY=your_key_here
```
> **Note:** If you skip this step, the app automatically uses the built-in **Rule-Based Local Analyst** fallback—no crash, no paid keys needed!

### 4. Run quick module checks
```bash
python data_fetcher.py
python ai_detector.py
```

### 5. Launch the Streamlit dashboard
```bash
streamlit run app.py
```

Open the local URL printed in your terminal (usually `http://localhost:8501`).
