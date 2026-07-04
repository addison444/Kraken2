"""
KrakenBot — Backtest Híbrido (RSI + EMA 200 + Trailing SL)
"""
import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import krakenex
from pykrakenapi import KrakenAPI
import pandas as pd
import numpy as np
import time

CAPITAL = 100000.0
RISK = 0.05
SL_PCT = 0.08
MAX_POS = 5
PAIRS = ["XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "ADAUSD", "XRPUSD", "DOTUSD", "AVAXUSD", "LINKUSD", "SHIBUSD"]

def apply_hybrid_strategy(df):
    df = df.copy()
    df['EMA_200'] = df['close'].ewm(span=200, adjust=False).mean()
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / (loss + 1e-10)
    df['RSI_14'] = 100 - (100 / (1 + rs))
    df.dropna(inplace=True)
    return df

class HybridTester:
    def __init__(self):
        self.reset()

    def reset(self):
        self.capital = CAPITAL
        self.positions = {}
        self.trades = []

    def run(self, all_data, label):
        self.reset()
        ts_list = sorted(set([ts for df in all_data.values() for ts in df.index]))
        
        for ts in ts_list:
            for pair, df in all_data.items():
                if ts not in df.index: continue
                row = df.loc[ts]
                
                if pair not in self.positions and len(self.positions) < MAX_POS:
                    # COMPRA: RSI < 35 y encima de EMA 200
                    if row['RSI_14'] <= 35 and row['close'] > row['EMA_200']:
                        qty = (self.capital * RISK) / row['close']
                        self.capital -= qty * row['close']
                        self.positions[pair] = {'qty': qty, 'entry': row['close'], 'highest': row['close'], 'sl': row['close'] * (1 - SL_PCT)}

                elif pair in self.positions:
                    pos = self.positions[pair]
                    curr = row['close']
                    if curr > pos['highest']:
                        pos['highest'] = curr
                        pos['sl'] = max(pos['sl'], curr * (1 - SL_PCT))
                    
                    if curr <= pos['sl'] or row['RSI_14'] >= 70:
                        rev = pos['qty'] * curr
                        self.capital += rev
                        self.trades.append({'pnl_pct': (curr/pos['entry']-1)*100})
                        del self.positions[pair]

        roi = (self.capital / CAPITAL - 1) * 100
        print(f"🚀 {label} -> ROI: {roi:+.2f}% | Trades: {len(self.trades)}")

def main():
    api = krakenex.API()
    k = KrakenAPI(api)
    tester = HybridTester()
    
    print("⏳ Descargando datos...")
    data_30d = {}
    for p in PAIRS:
        try:
            df, _ = k.get_ohlc_data(p, interval=60, ascending=True)
            data_30d[p] = apply_hybrid_strategy(df)
            time.sleep(2)
        except: pass
    
    tester.run(data_30d, "HÍBRIDO 30 DÍAS")

if __name__ == "__main__":
    main()
