# 📊 Futures News Bias Bot

Discord bot that outputs dense scanner-style embed cards for **NQ / ES / GC** futures traders.  
**No paid APIs. No trade execution. Macro context only.**

---

## Files

| File | Purpose |
|------|---------|
| `bot.py` | Discord bot entry point, slash commands, scheduler |
| `bias_engine.py` | Full checklist logic + scoring rules |
| `embed_builder.py` | Scanner-card embed formatter |
| `news_fetcher.py` | RSS feed puller + Investing.com calendar scraper |
| `requirements.txt` | Python dependencies |

---

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Create Discord Bot
1. Go to https://discord.com/developers/applications
2. New Application → Bot → Enable "Bot" scope
3. Permissions needed: `Send Messages`, `Use Slash Commands`, `Embed Links`
4. Copy token

### 3. Set environment variables
```bash
export DISCORD_TOKEN="your_bot_token_here"
export BIAS_CHANNEL_ID="123456789012345678"   # channel ID for daily auto-post
```

Or create a `.env` file and use `python-dotenv`.

### 4. Run
```bash
python bot.py
```

---

## Commands

| Command | Output |
|---------|--------|
| `/bias` | Compact scanner card (main embed) |
| `/why` | Full checklist breakdown (2 embeds) |
| `/events` | Raw calendar events + filtered headlines |

Auto-posts daily at **7:00 AM ET** to the configured channel.

---

## Checklist Logic

### 🔴 TIER 1 — MACRO (counts ×2)
| Event | Rule | EQ | Gold |
|-------|------|----|------|
| CPI/PCE — Actual < Forecast | Cool inflation | ↑ | ↓ |
| CPI/PCE — Actual > Forecast | Hot inflation | ↓ | ↑ |
| Fed — Dovish | Rate cuts expected | ↑ | ↓ |
| Fed — Hawkish | Tightening | ↓ | ↑ |

### 📐 Scoring
- Tier 1 events: **±2** each
- Secondary events: **±1** each (only active if no Tier 1 found)
- Risk sentiment: **confirmation only** (never creates bias)

### Bias Labels
| Score | Label |
|-------|-------|
| ≥ +4 | Bullish High |
| +3 | Bullish Med |
| +1/+2 | Bullish Low |
| 0 | Neutral |
| -1/-2 | Bearish Low |
| -3 | Bearish Med |
| ≤ -4 | Bearish High |

---

## Example Output

```
📊  FUTURES NEWS BIAS
────────────────────────────
🟢 NQ: Bullish (High)  +4
🟢 ES: Bullish (High)  +4
🔴 GC: Bearish (Med)  -3

🔴 TIER 1 — MACRO
🔴 CPI  | A<F → EQ↑ Gold↓
⚫ PCE  | Not found
🔴 FED  | 🟢 Dovish | kw:cut | EQ↑ Gold↓

📉 RATES  •  🌍 RISK
📈 Cuts: ↑ | Inflation cool / Dovish Fed → cuts more likely
🌍 Risk: 🟢 ON | Vol: Falling | Bias: confirm ✅

🟡 SECONDARY
⚠️ Tier 1 active — secondary suppressed

⚠️ Macro context only — not a trade signal
```

---

## Data Sources (Free / Public)
- Reuters, MarketWatch, CNBC, Yahoo Finance, WSJ — RSS
- Federal Reserve press releases — RSS
- BLS (Bureau of Labor Statistics) — RSS
- Investing.com economic calendar — scraped HTML

---

## Notes
- NQ and ES share the same macro score (same equity macro driver)
- Calendar scraping may break if Investing.com changes HTML structure
- Add more RSS feeds in `news_fetcher.py → RSS_FEEDS` list
- All rules are explicit in `bias_engine.py` — no ML, no AI opinions
