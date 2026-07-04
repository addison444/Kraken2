"""
KrakenBot — Backtest Final (Estrategia Momentum + Trailing SL)
Períodos: 7 días y 30 días.
"""
import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import krakenex
from pykrakenapi import KrakenAPI
import pandas as pd
import numpy as np
import time

# --- CONFIGURACIÓN DEL TEST ---
CAPITAL = 100000.0
RISK = 0.05
SL_PCT = 0.08
MAX_POS = 5

# Pares representativos para el test
PAIRS = ["XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "ADAUSD", "XRPUSD", "DOTUSD", "AVAXUSD", "LINKUSD", "SHIBUSD", "NEARUSD", "SUIUSD", "PEPEUSD", "RENDERUSD", "TAOUSD"]

def apply_momentum_strategy(df):
    df = df.copy()
    df['EMA_9'] = df['close'].ewm(span=9, adjust=False).mean()
    df['EMA_21'] = df['close'].ewm(span=21, adjust=False).mean()
    df['EMA_50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['High_20'] = df['high'].rolling(window=20).max()
    df['Vol_SMA_20'] = df['volume'].rolling(window=20).mean()
    df['Vol_Ratio'] = df['volume'] / (df['Vol_SMA_20'] + 1e-10)
    df.dropna(inplace=True)
    return df

class FinalBacktester:
    def __init__(self):
        self.reset()

    def reset(self):
        self.capital = CAPITAL
        self.positions = {}
        self.trades = []
        self.equity_curve = []

    def run(self, all_data, label):
        self.reset()
        ts_list = sorted(set([ts for df in all_data.values() for ts in df.index]))
        
        for ts in ts_list:
            prices = {p: df.loc[ts, 'close'] for p, df in all_data.items() if ts in df.index}
            
            for pair, df in all_data.items():
                if ts not in df.index: continue
                row = df.loc[ts]
                
                # Señal de Compra
                if pair not in self.positions and len(self.positions) < MAX_POS:
                    if row['close'] >= row['High_20'] and row['Vol_Ratio'] > 1.2 and row['EMA_9'] > row['EMA_21'] > row['EMA_50']:
                        qty = (self.capital * RISK) / row['close']
                        self.capital -= qty * row['close']
                        self.positions[pair] = {'qty': qty, 'entry': row['close'], 'highest': row['close'], 'sl': row['close'] * (1 - SL_PCT)}

                # Señal de Venta o Trailing Stop
                elif pair in self.positions:
                    pos = self.positions[pair]
                    curr = row['close']
                    
                    # Actualizar Trailing
                    if curr > pos['highest']:
                        pos['highest'] = curr
                        pos['sl'] = max(pos['sl'], curr * (1 - SL_PCT))
                    
                    # Salida por SL o Cruce
                    if curr <= pos['sl'] or row['EMA_9'] < row['EMA_21']:
                        rev = pos['qty'] * curr
                        pnl = rev - (pos['qty'] * pos['entry'])
                        self.capital += rev
                        self.trades.append({'pair': pair, 'pnl': pnl, 'pnl_pct': (curr/pos['entry']-1)*100})
                        del self.positions[pair]

            eq = self.capital + sum(p['qty'] * prices.get(pair, p['entry']) for pair, p in self.positions.items())
            self.equity_curve.append(eq)

        return self.report(label)

    def report(self, label):
        roi = (self.capital / CAPITAL - 1) * 100
        wins = [t for t in self.trades if t['pnl'] > 0]
        wr = len(wins)/len(self.trades)*100 if self.trades else 0
        print(f"\n🚀 RESULTADOS {label}:")
        print(f"   ROI: {roi:+.2f}% | Win Rate: {wr:.1f}% | Trades: {len(self.trades)}")
        if self.trades:
            best = max(self.trades, key=lambda x: x['pnl_pct'])
            print(f"   Mejor Trade: {best['pair']} ({best['pnl_pct']:+.1f}%)")

def main():
    api = krakenex.API()
    k = KrakenAPI(api)
    tester = FinalBacktester()
    
    # Período 1: 7 días (15m interval)
    print("⏳ Descargando datos de 7 días...")
    data_7d = {}
    for p in PAIRS[:10]:
        try:
            df, _ = k.get_ohlc_data(p, interval=15, ascending=True)
            data_7d[p] = apply_momentum_strategy(df)
            time.sleep(2)
        except: pass
    tester.run(data_7d, "7 DÍAS")

    # Período 2: 30 días (60m interval)
    print("\n⏳ Descargando datos de 30 días...")
    data_30d = {}
    for p in PAIRS[:10]:
        try:
            df, _ = k.get_ohlc_data(p, interval=60, ascending=True)
            data_30d[p] = apply_momentum_strategy(df)
            time.sleep(2)
        except: pass
    tester.run(data_30d, "30 DÍAS")

if __name__ == "__main__":
    main()
