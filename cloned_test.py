"""
KrakenBot — Backtest Agresivo (CLON TRADINGBOT)
Estrategia: RSI(5m) + EMA50(15m) | Riesgo: 20% | Apalancamiento: X10
"""
import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import krakenex
from pykrakenapi import KrakenAPI
import pandas as pd
import numpy as np
import time

# --- PARÁMETROS CLONADOS ---
CAPITAL = 100000.0
RISK = 0.20        # 20%
LEVERAGE = 10      # X10
SL_PCT = 0.10      # 10% Trailing
PAIRS = ["XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "ADAUSD", "XRPUSD", "DOTUSD", "AVAXUSD", "LINKUSD", "SHIBUSD"]

def apply_cloned_indicators(df):
    df = df.copy()
    df['EMA_50'] = df['close'].ewm(span=50, adjust=False).mean()
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / (loss + 1e-10)
    df['RSI_14'] = 100 - (100 / (1 + rs))
    return df

class ClonedTester:
    def __init__(self):
        self.reset()

    def reset(self):
        self.capital = CAPITAL
        self.positions = {}
        self.trades = []

    def run(self, data_5m, data_15m, label):
        self.reset()
        # Sincronizar timestamps
        ts_list = sorted(set(data_5m[next(iter(data_5m))].index))
        
        for ts in ts_list:
            for pair in data_5m:
                if ts not in data_5m[pair].index or ts not in data_15m[pair].index: continue
                
                row_5m = data_5m[pair].loc[ts]
                row_15m = data_15m[pair].loc[ts]
                curr = row_5m['close']
                
                # LÓGICA CLONADA
                if pair not in self.positions:
                    # COMPRA: RSI(5m) <= 35 y Precio > EMA50(15m)
                    if row_5m['RSI_14'] <= 35 and curr > row_15m['EMA_50']:
                        qty = (self.capital * RISK * LEVERAGE) / curr
                        self.capital -= (self.capital * RISK) # Margen usado
                        self.positions[pair] = {
                            'qty': qty, 'entry': curr, 'highest': curr, 
                            'sl': curr * (1 - SL_PCT), 'margin': self.capital * RISK
                        }
                
                elif pair in self.positions:
                    pos = self.positions[pair]
                    if curr > pos['highest']:
                        pos['highest'] = curr
                        pos['sl'] = max(pos['sl'], curr * (1 - SL_PCT))
                    
                    # Salida por SL o RSI sobrecompra
                    if curr <= pos['sl'] or row_5m['RSI_14'] >= 70:
                        # Calcular PnL con apalancamiento
                        pnl = (curr - pos['entry']) * pos['qty']
                        self.capital += (self.capital * RISK) + pnl # Devolver margen + PnL
                        self.trades.append({'pnl_pct': (pnl / (pos['entry'] * pos['qty'] / LEVERAGE)) * 100})
                        del self.positions[pair]

        roi = (self.capital / CAPITAL - 1) * 100
        print(f"\n🔥 RESULTADO {label}:")
        print(f"   ROI: {roi:+.2f}% | Trades: {len(self.trades)}")
        if self.trades:
            win_rate = len([t for t in self.trades if t['pnl_pct'] > 0]) / len(self.trades) * 100
            print(f"   Win Rate: {win_rate:.1f}%")

def main():
    api = krakenex.API()
    k = KrakenAPI(api)
    tester = ClonedTester()
    
    # 7 DÍAS
    print("⏳ Descargando datos 7 días (5m y 15m)...")
    d5_7 = {}
    d15_7 = {}
    for p in PAIRS[:5]:
        d5_7[p] = apply_cloned_indicators(k.get_ohlc_data(p, interval=5, ascending=True)[0])
        d15_7[p] = apply_cloned_indicators(k.get_ohlc_data(p, interval=15, ascending=True)[0])
        time.sleep(2)
    tester.run(d5_7, d15_7, "AGRESIVO 7 DÍAS")

    # 30 DÍAS
    print("\n⏳ Descargando datos 30 días (15m y 60m para simular 5m largo)...")
    d5_30 = {} # Usamos 15m como "corto" y 60m como "largo" para el test de 30 días (por límites de datos)
    d15_30 = {}
    for p in PAIRS[:5]:
        d5_30[p] = apply_cloned_indicators(k.get_ohlc_data(p, interval=15, ascending=True)[0])
        d15_30[p] = apply_cloned_indicators(k.get_ohlc_data(p, interval=60, ascending=True)[0])
        time.sleep(2)
    tester.run(d5_30, d15_30, "AGRESIVO 30 DÍAS")

if __name__ == "__main__":
    main()
