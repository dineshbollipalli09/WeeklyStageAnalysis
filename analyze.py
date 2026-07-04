"""
Weekly Stage Analysis pipeline (Weinstein Stage Analysis + SOIC-style LTI proxy).

Replaces TradingView chart screenshots with computed indicators from raw OHLC data.
Designed to run as a Claude Code cloud routine (no local filesystem dependency)
or locally via cron/Cowork.

NOTE ON VSTOP: There is no public, exact reproduction of the proprietary
"VSTOP" indicator formula. This script uses a Chandelier Exit (ATR-based
trailing stop) as a transparent, well-documented proxy for the same purpose:
a volatility-adjusted trend/stop line. If your SOIC LTI panel's VSTOP behaves
meaningfully differently from this, treat the stop distance as directional,
not identical. [Flagging this rather than silently pretending it's exact.]

Usage:
    python analyze.py --tickers tickers.txt --out ranking.csv
"""

import argparse
import sys
from datetime import datetime

import numpy as np
import pandas as pd
import pandas_ta as ta
import yfinance as yf

NIFTY_TICKER = "^NSEI"


def fetch_daily(ticker: str, period: str = "3y") -> pd.DataFrame:
    df = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=True)
    if df.empty:
        raise ValueError(f"No data returned for {ticker}")
    df.columns = [c if isinstance(c, str) else c[0] for c in df.columns]  # flatten if MultiIndex
    return df


def to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    weekly = daily.resample("W-FRI").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    ).dropna()
    return weekly


def chandelier_exit(weekly: pd.DataFrame, atr_len: int = 22, mult: float = 3.0) -> pd.Series:
    atr = ta.atr(weekly["High"], weekly["Low"], weekly["Close"], length=atr_len)
    highest_high = weekly["High"].rolling(atr_len).max()
    return highest_high - mult * atr


def classify_stage(close: float, ma30: pd.Series) -> str:
    if len(ma30.dropna()) < 5:
        return "Insufficient data"
    ma_now = ma30.iloc[-1]
    ma_prev = ma30.iloc[-5]  # ~4 weeks back
    slope = ma_now - ma_prev
    if close > ma_now and slope > 0:
        return "Stage 2 (Advancing)"
    if close < ma_now and slope < 0:
        return "Stage 4 (Declining)"
    if close > ma_now and slope <= 0:
        return "Stage 3 (Topping)"
    return "Stage 1 (Basing)"


def analyze_ticker(ticker: str, nifty_weekly: pd.DataFrame) -> dict:
    yf_ticker = f"{ticker}.NS"
    daily = fetch_daily(yf_ticker)
    weekly = to_weekly(daily)

    if len(weekly) < 35:
        raise ValueError(f"{ticker}: not enough weekly history yet")

    close = weekly["Close"].iloc[-1]
    high_252 = daily["High"].rolling(252).max().iloc[-1]
    low_252 = daily["Low"].rolling(252).min().iloc[-1]

    rsi14 = ta.rsi(weekly["Close"], length=14).iloc[-1]
    adx_df = ta.adx(weekly["High"], weekly["Low"], weekly["Close"], length=14)
    adx14 = adx_df["ADX_14"].iloc[-1]

    ma30 = weekly["Close"].rolling(30).mean()
    stage = classify_stage(close, ma30)

    cstop = chandelier_exit(weekly).iloc[-1]

    # CRS vs Nifty 50: ratio line, trend over trailing 13 weeks
    common_idx = weekly.index.intersection(nifty_weekly.index)
    ratio = (weekly["Close"].reindex(common_idx) / nifty_weekly["Close"].reindex(common_idx)).dropna()
    crs_trend = "Rising" if len(ratio) > 13 and ratio.iloc[-1] > ratio.iloc[-13] else "Falling/Flat"

    pct_off_52w_high = (close / high_252 - 1) * 100

    return {
        "Ticker": ticker,
        "Close": round(close, 2),
        "52W High": round(high_252, 2),
        "52W Low": round(low_252, 2),
        "% Off 52W High": round(pct_off_52w_high, 1),
        "RSI14": round(rsi14, 1),
        "ADX14": round(adx14, 1),
        "Stage": stage,
        "CRS vs Nifty": crs_trend,
        "Chandelier Stop": round(cstop, 2) if not np.isnan(cstop) else None,
    }


def score_tier(row: dict) -> str:
    """Simple tiering consistent with the existing SOIC workflow's tiered rankings."""
    if row["Stage"] != "Stage 2 (Advancing)":
        return "Tier 3 - Not actionable"
    if row["ADX14"] >= 20 and 45 <= row["RSI14"] <= 70 and row["CRS vs Nifty"] == "Rising":
        return "Tier 1 - Confirmed Stage 2"
    if row["ADX14"] >= 15:
        return "Tier 2 - Watch"
    return "Tier 3 - Not actionable"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers", default="tickers.txt")
    parser.add_argument("--out", default="ranking.csv")
    args = parser.parse_args()

    with open(args.tickers) as f:
        tickers = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    print(f"Fetching Nifty 50 benchmark ({NIFTY_TICKER})...", file=sys.stderr)
    nifty_daily = fetch_daily(NIFTY_TICKER)
    nifty_weekly = to_weekly(nifty_daily)

    rows = []
    for t in tickers:
        try:
            row = analyze_ticker(t, nifty_weekly)
            row["Tier"] = score_tier(row)
            rows.append(row)
            print(f"OK: {t}", file=sys.stderr)
        except Exception as e:
            print(f"SKIP {t}: {e}", file=sys.stderr)

    if not rows:
        print("No tickers processed successfully.", file=sys.stderr)
        sys.exit(1)

    df = pd.DataFrame(rows)
    tier_order = {"Tier 1 - Confirmed Stage 2": 0, "Tier 2 - Watch": 1, "Tier 3 - Not actionable": 2}
    df["_sort"] = df["Tier"].map(tier_order)
    df = df.sort_values(["_sort", "ADX14"], ascending=[True, False]).drop(columns="_sort")

    df.to_csv(args.out, index=False)
    print(f"\nWritten to {args.out} — {datetime.now().isoformat(timespec='seconds')}")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
