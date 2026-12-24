import yfinance as yf
import pandas as pd
import numpy as np

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

RAW_DIR = BASE_DIR / "data"/ "raw"
PROCESSED_DIR = BASE_DIR /"data"/"processed"

TICKER = "SPY"
PERIOD = "5y"
INTERVAL = "1d"

def fetch_market_data(
        ticker: str,
        period: str,
        interval: str,   
) -> pd.DataFrame:
    stock = yf.Ticker(ticker)

    df = stock.history(period=period, interval=interval, auto_adjust=False)

    if df.empty:
        raise ValueError("No market data received")

    return df

def main():

    df = fetch_market_data(TICKER,PERIOD,INTERVAL)

    print(df.tail())
    print(df.shape)

if __name__ == "__main__":
    main()