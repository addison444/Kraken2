"""
KrakenBot — Backtest ALPHA V2
"""
import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import krakenex
from pykrakenapi import KrakenAPI
import pandas as pd
import numpy as np
import time

CAPITAL = 100000.0
PAIRS = ["XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "LINKUSD"]

def apply_alpha_v2_indicators(df):
    df = df.copy()
    df['EMA_50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['EMA_200'] = df['close'].ewm(span=200, adjust=False).mean()
    tr = pd.concat([df['high'] - df['low'], abs(df['high'] - df['close'].shift()), abs(df['low'] - df['close'].shift())], axis=1).max(axis=1)
    df['ATR'] = tr.rolling(14).mean()
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    df['RSI'] = 100 - (100 / (1 + (gain / (loss + 1e-10))))
    df.dropna(inplace=True)
    return df

class AlphaV2Tester:
    def __init__(self): self.reset()
    def reset(self):
        self.capital = CAPITAL
        self.trades = []
    def run(self, data, label):
        self.reset()
        ts_list = sorted(set([ts for df in data.values() for ts in df.index]))
        pos = {}
        for ts in ts_list:
            for p, df in data.items():
                if ts not in df.index: continue
                row = df.loc[ts]
                if p not in pos:
                    if row['RSI'] < 30 and row['close'] > row['EMA_50']:
                        risk_usd = self.capital * 0.05
                        qty = risk_usd / (row['close'] * 0.04) # 4% SL
                        qty = min(qty, (self.capital * 3) / row['close'])
                        self.capital -= (qty * row['close'] / 3)
                        pos[p] = {'qty': qty, 'entry': row['close'], 'sl': row['close']*0.96, 'high': row['close']}
                else:
                    curr = row['close']
                    if curr > pos[p]['high']:
                        pos[p]['high'] = curr
                        pos[p]['sl'] = max(pos[p]['sl'], curr * 0.96)
                    if curr <= pos[p]['sl'] or row['RSI'] > 70:
                        pnl = (curr - pos[p]['entry']) * pos[p]['qty']
                        self.capital += (pos[p]['entry'] * pos[p]['qty'] / 3) + pnl
                        self.trades.append(pnl)
                        del pos[p]
        roi = (self.capital / CAPITAL - 1) * 100
        print(f"💎 ALPHA V2 {label} -> ROI: {roi:+.2f}% | Trades: {len(self.trades)}")

def main():
    api = krakenex.API()
    k = KrakenAPI(api)
    tester = AlphaV2Tester()
    print("⏳ Descargando datos Alpha V2...")
    data = {}
    for p in PAIRS:
        try:
            df, _ = k.get_ohlc_data(p, interval=15, ascending=True)
            data[p] = apply_alpha_v2_indicators(df)
            time.sleep(2)
        except: pass
    tester.run(data, "7 DÍAS")

if __name__ == "__main__": main()
