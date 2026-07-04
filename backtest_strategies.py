"""
KrakenBot — Backtest de Estrategias Avanzadas
Compara 4 estrategias diferentes para encontrar la más rentable.
"""
import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import krakenex
from pykrakenapi import KrakenAPI
import pandas as pd
import numpy as np
import time
import logging

logging.basicConfig(level=logging.WARNING)

# ============================================================
# CONFIG
# ============================================================
INITIAL_CAPITAL = 100000.0
RISK_PER_TRADE = 0.05
MAX_SIMULTANEOUS = 5

BACKTEST_PAIRS = [
    "XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "ADAUSD",
    "XXRPZUSD", "DOTUSD", "AVAXUSD", "LINKUSD", "SHIBUSD",
    "UNIUSD", "NEARUSD", "SUIUSD", "PEPEUSD", "XLTCZUSD",
    "ATOMUSD", "HBARUSD", "INJUSD", "OPUSD", "STXUSD",
    "RENDERUSD", "TAOUSD", "FLOKIUSD", "BONKUSD", "JUPUSD",
]

# ============================================================
# INDICADORES
# ============================================================

def calc_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calc_ema(series, span):
    return series.ewm(span=span, adjust=False).mean()

def calc_bollinger(series, period=20, std_dev=2):
    sma = series.rolling(window=period).mean()
    std = series.rolling(window=period).std()
    upper = sma + (std * std_dev)
    lower = sma - (std * std_dev)
    return upper, sma, lower

def calc_atr(high, low, close, period=14):
    h_l = high - low
    h_c = np.abs(high - close.shift())
    l_c = np.abs(low - close.shift())
    ranges = pd.concat([h_l, h_c, l_c], axis=1)
    tr = ranges.max(axis=1)
    return tr.rolling(period).mean()

def apply_all_indicators(df):
    if df is None or df.empty or len(df) < 60:
        return None
    df = df.copy()
    
    # RSI
    df['RSI_14'] = calc_rsi(df['close'])
    
    # EMAs
    df['EMA_9'] = calc_ema(df['close'], 9)
    df['EMA_21'] = calc_ema(df['close'], 21)
    df['EMA_50'] = calc_ema(df['close'], 50)
    df['EMA_200'] = calc_ema(df['close'], 200)
    
    # MACD
    ema12 = df['close'].ewm(span=12, adjust=False).mean()
    ema26 = df['close'].ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_Signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['MACD_Hist'] = df['MACD'] - df['MACD_Signal']
    
    # Bollinger Bands
    df['BB_Upper'], df['BB_Mid'], df['BB_Lower'] = calc_bollinger(df['close'])
    df['BB_Width'] = (df['BB_Upper'] - df['BB_Lower']) / df['BB_Mid']
    
    # ATR
    df['ATR'] = calc_atr(df['high'], df['low'], df['close'])
    
    # Volume
    df['Vol_SMA'] = df['volume'].rolling(20).mean()
    df['Vol_Ratio'] = df['volume'] / df['Vol_SMA']
    
    # Momentum
    df['ROC_10'] = df['close'].pct_change(10) * 100  # Rate of change 10 períodos
    df['High_20'] = df['high'].rolling(20).max()     # Máximo 20 períodos
    df['Low_20'] = df['low'].rolling(20).min()        # Mínimo 20 períodos
    
    # Stochastic RSI
    rsi = df['RSI_14']
    rsi_min = rsi.rolling(14).min()
    rsi_max = rsi.rolling(14).max()
    df['StochRSI'] = (rsi - rsi_min) / (rsi_max - rsi_min + 1e-10)
    
    df.dropna(inplace=True)
    return df

# ============================================================
# ESTRATEGIAS
# ============================================================

def strategy_original(row, prev_row=None):
    """ORIGINAL: RSI Oversold + EMA50 (la actual)"""
    rsi = row['RSI_14']
    price = row['close']
    ema50 = row['EMA_50']
    
    if rsi <= 35 and price > ema50:
        return "BUY"
    elif rsi >= 70 and price < ema50:
        return "SELL"
    return "HOLD"

def strategy_momentum_breakout(row, prev_row=None):
    """
    ESTRATEGIA 1: MOMENTUM BREAKOUT
    - Compra cuando el precio rompe el máximo de 20 períodos
    - Con confirmación de volumen (1.5x promedio)
    - Tendencia alineada (EMA9 > EMA21 > EMA50)
    - Vende cuando EMA9 cruza debajo de EMA21
    """
    price = row['close']
    high_20 = row['High_20']
    vol_ratio = row['Vol_Ratio']
    ema9 = row['EMA_9']
    ema21 = row['EMA_21']
    ema50 = row['EMA_50']
    
    # BUY: Breakout + Volumen + Tendencia
    if price >= high_20 and vol_ratio > 1.3 and ema9 > ema21 > ema50:
        return "BUY"
    
    # SELL: EMA crossover bajista
    if prev_row is not None:
        if ema9 < ema21 and prev_row.get('EMA_9', 0) >= prev_row.get('EMA_21', 0):
            return "SELL"
    
    return "HOLD"

def strategy_bollinger_reversal(row, prev_row=None):
    """
    ESTRATEGIA 2: BOLLINGER BOUNCE + RSI + VOLUMEN
    - Compra cuando precio toca Bollinger inferior
    - RSI < 40 (oversold pero no extremo)
    - Con spike de volumen (confirmación)
    - EMA200 como filtro de tendencia macro
    - Vende cuando toca Bollinger superior o RSI > 65
    """
    price = row['close']
    bb_lower = row['BB_Lower']
    bb_upper = row['BB_Upper']
    rsi = row['RSI_14']
    vol_ratio = row['Vol_Ratio']
    ema200 = row['EMA_200']
    
    # BUY: Precio en Bollinger inferior + RSI bajo + Volumen + Tendencia macro alcista
    if price <= bb_lower * 1.01 and rsi < 40 and vol_ratio > 1.2 and price > ema200:
        return "BUY"
    
    # SELL: Precio en Bollinger superior O RSI sobrecomprado
    if price >= bb_upper * 0.99 or rsi > 75:
        return "SELL"
    
    return "HOLD"

def strategy_macd_triple(row, prev_row=None):
    """
    ESTRATEGIA 3: MACD CROSSOVER + TRIPLE EMA + ATR TRAILING
    - Compra cuando MACD cruza signal hacia arriba (desde negativo)
    - Triple EMA alineada (9 > 21 > 50)
    - RSI entre 40-65 (zona de momentum, no sobrecomprado)
    - Vende cuando MACD cruza hacia abajo O RSI > 75
    """
    macd = row['MACD']
    macd_signal = row['MACD_Signal']
    macd_hist = row['MACD_Hist']
    ema9 = row['EMA_9']
    ema21 = row['EMA_21']
    ema50 = row['EMA_50']
    rsi = row['RSI_14']
    
    if prev_row is None:
        return "HOLD"
    
    prev_macd = prev_row.get('MACD', 0)
    prev_signal = prev_row.get('MACD_Signal', 0)
    
    # BUY: MACD cruza signal hacia arriba + EMAs alineadas + RSI en zona óptima
    macd_cross_up = macd > macd_signal and prev_macd <= prev_signal
    emas_aligned = ema9 > ema21 and ema21 > ema50
    rsi_ok = 35 < rsi < 65
    
    if macd_cross_up and emas_aligned and rsi_ok:
        return "BUY"
    
    # SELL: MACD cruza hacia abajo O RSI extremo
    macd_cross_down = macd < macd_signal and prev_macd >= prev_signal
    if macd_cross_down or rsi > 78:
        return "SELL"
    
    return "HOLD"

# ============================================================
# MOTOR DE BACKTEST
# ============================================================

class BacktestEngine:
    def __init__(self, initial_capital, stop_loss_pct, use_trailing=False):
        self.initial_capital = initial_capital
        self.stop_loss_pct = stop_loss_pct
        self.use_trailing = use_trailing
        self.reset()
    
    def reset(self):
        self.capital = self.initial_capital
        self.positions = {}
        self.trades = []
        self.equity_curve = []
    
    def run(self, all_data, strategy_fn, label=""):
        self.reset()
        
        all_timestamps = set()
        for pair, df in all_data.items():
            if df is not None and not df.empty:
                all_timestamps.update(df.index.tolist())
        
        if not all_timestamps:
            return None
        
        sorted_ts = sorted(all_timestamps)
        prev_rows = {}
        
        for ts in sorted_ts:
            current_prices = {}
            
            for pair, df in all_data.items():
                if df is None or df.empty or ts not in df.index:
                    continue
                
                row = df.loc[ts]
                current_prices[pair] = row['close']
                prev_row = prev_rows.get(pair)
                
                signal = strategy_fn(row, prev_row)
                prev_rows[pair] = row.to_dict()
                
                if signal == "BUY" and pair not in self.positions:
                    self._open(pair, row['close'], ts, row.get('ATR', 0))
                elif signal == "SELL" and pair in self.positions:
                    self._close(pair, row['close'], "SIGNAL")
            
            # Check stops
            self._check_stops(current_prices)
            
            # Trailing stop update
            if self.use_trailing:
                self._update_trailing(current_prices)
            
            # Equity
            eq = self.capital
            for pair, pos in self.positions.items():
                p = current_prices.get(pair, pos['entry_price'])
                eq += pos['qty'] * p
            self.equity_curve.append({'time': ts, 'equity': eq})
        
        # Cerrar todo
        for pair in list(self.positions.keys()):
            p = current_prices.get(pair, self.positions[pair]['entry_price'])
            self._close(pair, p, "END")
        
        return self._report(label)
    
    def _open(self, pair, price, ts, atr=0):
        if len(self.positions) >= MAX_SIMULTANEOUS:
            return
        trade_cap = self.capital * RISK_PER_TRADE
        if trade_cap < 10:
            return
        qty = trade_cap / price
        if qty * price > self.capital:
            return
        
        self.capital -= qty * price
        
        # Stop loss basado en ATR si está disponible, sino porcentaje fijo
        if atr > 0 and self.use_trailing:
            sl = price - (atr * 2)  # 2x ATR como stop
        else:
            sl = price * (1 - self.stop_loss_pct)
        
        self.positions[pair] = {
            'qty': qty, 'entry_price': price,
            'stop_loss': sl, 'highest': price, 'entry_time': ts
        }
    
    def _close(self, pair, price, reason):
        if pair not in self.positions:
            return
        pos = self.positions[pair]
        revenue = pos['qty'] * price
        pnl = revenue - (pos['qty'] * pos['entry_price'])
        pnl_pct = ((price / pos['entry_price']) - 1) * 100
        self.capital += revenue
        self.trades.append({
            'pair': pair, 'entry': pos['entry_price'], 'exit': price,
            'pnl': pnl, 'pnl_pct': pnl_pct, 'reason': reason
        })
        del self.positions[pair]
    
    def _check_stops(self, prices):
        to_close = []
        for pair, pos in self.positions.items():
            if pair in prices and prices[pair] <= pos['stop_loss']:
                to_close.append((pair, prices[pair]))
        for pair, price in to_close:
            self._close(pair, price, "STOP")
    
    def _update_trailing(self, prices):
        """Actualiza trailing stop — sube el SL cuando el precio sube."""
        for pair, pos in self.positions.items():
            if pair in prices:
                current = prices[pair]
                if current > pos['highest']:
                    pos['highest'] = current
                    # Mover SL al 10% debajo del máximo alcanzado
                    new_sl = current * (1 - self.stop_loss_pct)
                    if new_sl > pos['stop_loss']:
                        pos['stop_loss'] = new_sl
    
    def _report(self, label):
        if not self.trades:
            return {'label': label, 'trades': 0, 'roi': 0, 'win_rate': 0,
                    'pnl': 0, 'max_dd': 0, 'pf': 0, 'avg_win': 0, 'avg_loss': 0,
                    'final': self.initial_capital, 'stops': 0, 'trade_list': []}
        
        wins = [t for t in self.trades if t['pnl'] > 0]
        losses = [t for t in self.trades if t['pnl'] <= 0]
        total_pnl = sum(t['pnl'] for t in self.trades)
        final = self.capital
        roi = ((final - self.initial_capital) / self.initial_capital) * 100
        wr = len(wins) / len(self.trades) * 100
        
        gp = sum(t['pnl'] for t in wins) if wins else 0
        gl = abs(sum(t['pnl'] for t in losses)) if losses else 1
        pf = gp / gl if gl > 0 else 999
        
        peak = self.initial_capital
        max_dd = 0
        for p in self.equity_curve:
            if p['equity'] > peak:
                peak = p['equity']
            dd = (peak - p['equity']) / peak * 100
            if dd > max_dd:
                max_dd = dd
        
        stops = len([t for t in self.trades if t['reason'] == 'STOP'])
        
        return {
            'label': label,
            'trades': len(self.trades),
            'wins': len(wins),
            'losses': len(losses),
            'roi': roi,
            'win_rate': wr,
            'pnl': total_pnl,
            'max_dd': max_dd,
            'pf': pf,
            'avg_win': np.mean([t['pnl'] for t in wins]) if wins else 0,
            'avg_loss': np.mean([t['pnl'] for t in losses]) if losses else 0,
            'final': final,
            'stops': stops,
            'trade_list': self.trades
        }

# ============================================================
# DESCARGA DE DATOS
# ============================================================

def fetch_ohlc(k_api, pair, interval, retries=3):
    for attempt in range(retries):
        try:
            ohlc, _ = k_api.get_ohlc_data(pair, interval=interval, ascending=True)
            if ohlc is not None and not ohlc.empty:
                return ohlc
        except:
            time.sleep(5)
        time.sleep(3)
    return None

def download_data(k_api, pairs, interval, label):
    print(f"\n📥 Descargando datos para {label} (interval={interval}min)...")
    data = {}
    for i, pair in enumerate(pairs):
        print(f"   [{i+1}/{len(pairs)}] {pair}...", end=" ", flush=True)
        df = fetch_ohlc(k_api, pair, interval)
        if df is not None:
            result = apply_all_indicators(df)
            if result is not None and len(result) > 0:
                data[pair] = result
                print(f"✅ {len(result)} velas")
            else:
                print("⚠️ insuficiente")
        else:
            print("❌")
        time.sleep(3)
    print(f"   Total: {len(data)} pares")
    return data

# ============================================================
# MAIN
# ============================================================

def print_comparison(results, period_name):
    print(f"\n{'█'*65}")
    print(f"  📊 COMPARATIVA DE ESTRATEGIAS — {period_name}")
    print(f"{'█'*65}")
    print(f"\n  {'Estrategia':<30} {'ROI':>7} {'Trades':>7} {'Win%':>7} {'PnL':>12} {'MaxDD':>7} {'PF':>6} {'Stops':>6}")
    print(f"  {'─'*30} {'─'*7} {'─'*7} {'─'*7} {'─'*12} {'─'*7} {'─'*6} {'─'*6}")
    
    for r in results:
        emoji = "🟢" if r['roi'] > 0 else "🔴" if r['roi'] < -1 else "🟡"
        pf_str = f"{r['pf']:.1f}" if r['pf'] < 100 else "∞"
        print(f"  {emoji} {r['label']:<28} {r['roi']:>6.1f}% {r['trades']:>6} {r['win_rate']:>6.1f}% ${r['pnl']:>10,.0f} {r['max_dd']:>6.1f}% {pf_str:>5} {r['stops']:>5}")
    
    # Ganadora
    best = max(results, key=lambda x: x['roi'])
    print(f"\n  🏆 GANADORA: {best['label']} (ROI: {best['roi']:+.2f}%)")
    
    if best['trade_list']:
        top = sorted(best['trade_list'], key=lambda x: x['pnl'], reverse=True)[:5]
        print(f"\n  Top trades de la ganadora:")
        for t in top:
            e = "🟢" if t['pnl'] > 0 else "🔴"
            print(f"    {e} {t['pair']}: ${t['pnl']:+,.0f} ({t['pnl_pct']:+.1f}%) [{t['reason']}]")

def main():
    print("=" * 65)
    print("  🐙 KRAKENBOT — BATALLA DE ESTRATEGIAS")
    print("  Buscando la estrategia más rentable para crypto en Kraken")
    print(f"  Capital: ${INITIAL_CAPITAL:,.0f} | {len(BACKTEST_PAIRS)} pares")
    print("=" * 65)
    
    api = krakenex.API()
    k = KrakenAPI(api)
    
    strategies = [
        ("ORIGINAL (RSI+EMA50)", strategy_original, 0.10, False),
        ("MOMENTUM BREAKOUT", strategy_momentum_breakout, 0.08, True),
        ("BOLLINGER BOUNCE", strategy_bollinger_reversal, 0.07, False),
        ("MACD TRIPLE EMA", strategy_macd_triple, 0.08, True),
    ]
    
    periods = [
        ("ÚLTIMOS 7 DÍAS", 15),
        ("ÚLTIMO MES", 60),
        ("ÚLTIMOS 6 MESES", 1440),
    ]
    
    for period_name, interval in periods:
        print(f"\n{'▓'*65}")
        print(f"  📅 {period_name}")
        print(f"{'▓'*65}")
        
        data = download_data(k, BACKTEST_PAIRS, interval, period_name)
        
        if not data:
            print(f"  ❌ Sin datos para {period_name}")
            continue
        
        results = []
        for name, fn, sl, trailing in strategies:
            engine = BacktestEngine(INITIAL_CAPITAL, sl, trailing)
            report = engine.run(data, fn, name)
            if report:
                results.append(report)
                print(f"  ✓ {name}: ROI={report['roi']:+.2f}%")
        
        print_comparison(results, period_name)
        time.sleep(5)
    
    # RESUMEN FINAL
    print(f"\n{'█'*65}")
    print(f"  🐙 RECOMENDACIÓN FINAL")
    print(f"{'█'*65}")
    print(f"""
  Las estrategias se diferencian así:

  1. ORIGINAL (RSI+EMA50)
     → Simple pero atrapa cuchillos cayendo en bear markets
     → SL fijo 10%

  2. MOMENTUM BREAKOUT 🔥
     → Sigue la tendencia, no va contra ella
     → Compra en breakouts con volumen
     → Trailing Stop (el SL sube con el precio)
     → SL: 8%

  3. BOLLINGER BOUNCE
     → Compra en soporte estadístico (Bollinger inferior)
     → Filtro de tendencia macro (EMA200)
     → SL: 7%

  4. MACD TRIPLE EMA
     → Combina momentum (MACD) con tendencia (3 EMAs)
     → Solo compra cuando todo está alineado
     → Trailing Stop
     → SL: 8%

  Los resultados de arriba te dicen cuál funciona mejor.
  La que tenga mayor ROI + menor Max Drawdown = la ganadora.
""")

if __name__ == "__main__":
    main()
