# Weekly Stage Analysis — Automated Pipeline

Replaces manual TradingView screenshot review with computed indicators from raw NSE OHLC data.

## What this does
- Pulls daily OHLC for each ticker via yfinance (`TICKER.NS`)
- Resamples to weekly bars
- Computes: weekly close, 52-week high/low, % off 52W high, RSI-14, ADX-14, a Chandelier
  Exit (ATR-based trailing-stop proxy for VSTOP), Weinstein stage (1-4), and CRS vs Nifty 50
- Ranks into Tier 1/2/3 the same way your existing SOIC-style tiered output does
- Writes `ranking.csv`

## Before you rely on this
1. **Replace `tickers.txt`** with your actual 35-stock watchlist. It currently has only the
   8 names confirmed from past sessions.
2. **VSTOP is approximated**, not reproduced exactly — see the docstring in `analyze.py`.
   If your SOIC panel's VSTOP diverges meaningfully from the Chandelier Exit here, don't
   treat the stop level as identical, only directionally similar.
3. **Test network access before scheduling.** This sandbox couldn't reach Yahoo Finance's
   domain to test live (network here is allowlisted to package registries only), so the
   first real test needs to happen inside the actual routine's cloud environment. Run the
   routine once manually ("Run Now") before trusting the weekly schedule.

## Setting this up as a Claude Code Routine (runs without your Mac)
1. Push this folder to a GitHub repo (a small dedicated repo, not an existing large one —
   routines clone the whole repo on every run).
2. Go to claude.ai/code/routines (or Desktop app → Routines → New routine → Remote).
3. Point it at the repo. Set a setup script:
   ```
   pip install -r requirements.txt
   ```
4. Prompt for the routine:
   ```
   Run: python analyze.py --tickers tickers.txt --out ranking.csv
   Then read ranking.csv and give me a tiered summary (Tier 1 first) in the same
   format as my usual weekly Stage Analysis ranking. Flag any ticker that moved
   from Stage 2 to Stage 3/4 since flagged.
   ```
5. Add a weekly schedule trigger (day/time of your choice, minimum interval is 1 hour so
   weekly is no problem).
6. Click "Run Now" to test before you leave it on autopilot.
7. Connect a delivery channel (Slack/email/Drive via connector) in the routine config if
   you want the output pushed somewhere — routines have no local filesystem to save to
   on your Mac.

## Running locally instead (if you'd rather not use GitHub + routines)
```
pip install -r requirements.txt
python analyze.py --tickers tickers.txt --out ranking.csv
```
This works fine as a Cowork local scheduled task too — the only difference is it
requires your Mac to be on and Claude Desktop open at run time.
