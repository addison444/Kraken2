"""
KrakenBot — Backtest ALPHA ENGINE
"""
import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import krakenex
from pykrakenapi import KrakenAPI
import pandas as pd
import numpy as np
import time

CAPITAL = 100000.0
PAIRS = ["XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "LINKUSD", "SUIUSD", "PEPEUSD"]

def apply_alpha_indicators(df):
    df = df.copy()
    df['EMA_50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['EMA_200'] = df['close'].ewm(span=200, adjust=False).mean()
    tr = pd.concat([df['high'] - df['low'], abs(df['high'] - df['close'].shift()), abs(df['low'] - df['close'].shift())], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    df['ATR'] = atr
    plus_dm = df['high'].diff().clip(lower=0)
    minus_dm = df['low'].diff().clip(upper=0).abs()
    pdi = 100 * (plus_dm.rolling(14).mean() / (atr + 1e-10))
    mdi = 100 * (minus_dm.rolling(14).mean() / (atr + 1e-10))
    adx = 100 * abs(pdi - mdi) / (pdi + mdi + 1e-10)
    df['ADX'] = adx.rolling(14).mean()
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    df['RSI'] = 100 - (100 / (1 + (gain / (loss + 1e-10))))
    df['Swing_Low'] = df['low'].rolling(5, center=True).min()
    df.dropna(inplace=True)
    return df

class AlphaTester:
    def __init__(self):
        self.reset()
    def reset(self):
        self.capital = CAPITAL
        self.positions = {}
        self.trades = []
    def run(self, data, label):
        self.reset()
        ts_list = sorted(set([ts for df in data.values() for ts in df.index]))
        for ts in ts_list:
            for p, df in data.items():
                if ts not in df.index: continue
                row = df.loc[ts]
                if p not in self.positions:
                    # LÓGICA ALPHA
                    is_trending = row['ADX'] > 25
                    buy = False
                    if is_trending:
                        if row['close'] > row['EMA_50'] > row['EMA_200'] and row['RSI'] < 45: buy = True
                    else:
                        if row['close'] <= row['Swing_Low'] * 1.01 and row['RSI'] < 30: buy = True
                    
                    if buy:
                        sl_dist = row['ATR'] * 2
                        sl_pct = sl_dist / row['close']
                        sl_pct = min(sl_pct, 0.12)
                        risk_usd = self.capital * 0.02
                        qty = risk_usd / (row['close'] * sl_pct)
                        qty = min(qty, (self.capital * 10) / row['close'])
                        self.capital -= (qty * row['close'] / 10) # Simular margen X10
                        self.positions[p] = {'qty': qty, 'entry': row['close'], 'sl': row['close'] - sl_dist, 'highest': row['close']}
                else:
                    pos = self.positions[p]
                    if row['close'] > pos['highest']: 
                        pos['highest'] = row['close']
                        pos['sl'] = max(pos['sl'], row['close'] - (row['ATR'] * 2))
                    if row['close'] <= pos['sl'] or row['RSI'] > 75:
                        pnl = (row['close'] - pos['entry']) * pos['qty']
                        self.capital += (pos['qty'] * pos['entry'] / 10) + pnl
                        self.trades.append(pnl)
                        del self.positions[p]
        roi = (self.capital / CAPITAL - 1) * 100
        print(f"🚀 {label} -> ROI: {roi:+.2f}% | Trades: {len(self.trades)}")

def main():
    api = krakenex.API()
    k = KrakenAPI(api)
    tester = AlphaTester()
    print("⏳ Descargando datos Alpha (7 días)...")
    data = {}
    for p in PAIRS:
        try:
            df, _ = k.get_ohlc_data(p, interval=15, ascending=True)
            data[p] = apply_alpha_indicators(df)
            time.sleep(2)
        except: pass
    tester.run(data, "ALPHA 7 DÍAS")

if __name__ == "__main__":
    main()
