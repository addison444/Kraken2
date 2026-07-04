"""
KrakenBot — Backtester Multi-Período
Simula la estrategia del bot con datos históricos reales de Kraken.
Períodos: 7 días, 1 mes, 6 meses
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import krakenex
from pykrakenapi import KrakenAPI
import pandas as pd
import numpy as np
import time
import logging
from datetime import datetime

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("Backtester")

# ============================================================
# CONFIGURACIÓN DEL BACKTEST
# ============================================================
INITIAL_CAPITAL = 100000.0
RISK_PER_TRADE = 0.10       # 10% por operación (BALANCEADO)
STOP_LOSS_PCT = 0.10        # 10% Stop Loss
MAX_SIMULTANEOUS = 3        # Máx posiciones abiertas
RSI_OVERSOLD = 35
RSI_OVERBOUGHT = 70

# Top pares para el backtest (los más líquidos)
BACKTEST_PAIRS = [
    "XXBTZUSD", "XETHZUSD", "SOLUSD", "XXRPZUSD", "ADAUSD",
    "SHIBUSD", "DOTUSD", "AVAXUSD", "LINKUSD", "PEPEUSD"
]

# ============================================================
# FUNCIONES DE INDICADORES TÉCNICOS
# ============================================================

def calc_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calc_ema(series, span):
    return series.ewm(span=span, adjust=False).mean()

def calc_macd(series):
    ema12 = series.ewm(span=12, adjust=False).mean()
    ema26 = series.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    return macd, signal

def apply_indicators(df):
    """Aplica indicadores para la estrategia MACD Scalping."""
    if df is None or df.empty or len(df) < 50:
        return None
    
    df = df.copy()
    # MACD (12, 26, 9)
    df['EMA_12'] = df['close'].ewm(span=12, adjust=False).mean()
    df['EMA_26'] = df['close'].ewm(span=26, adjust=False).mean()
    df['MACD'] = df['EMA_12'] - df['EMA_26']
    df['MACD_Signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
    
    # RSI para filtro
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    df['RSI'] = 100 - (100 / (1 + (gain / (loss + 1e-10))))
    
    # Limpiar NaN
    df.dropna(inplace=True)
    return df

# ============================================================
# MOTOR DE BACKTEST
# ============================================================

class BacktestEngine:
    def __init__(self, initial_capital=INITIAL_CAPITAL):
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.positions = {}  # {pair: {qty, entry_price, stop_loss}}
        self.trades = []     # Historial de trades
        self.equity_curve = []
        
    def _get_signal(self, row, prev_row):
        """Genera señal basada en MACD Crossover."""
        if prev_row is None:
            return "HOLD"
            
        macd = row['MACD']
        signal = row['MACD_Signal']
        prev_macd = prev_row['MACD']
        prev_signal = prev_row['MACD_Signal']
        rsi = row['RSI']
        
        # BUY: Cruce hacia arriba
        if macd > signal and prev_macd <= prev_signal:
            if rsi < 75: # Filtro de sobrecompra
                return "BUY"
        # SELL: Cruce hacia abajo
        elif macd < signal and prev_macd >= prev_signal:
            return "SELL"
            
        return "HOLD"
    
    def _check_stop_losses(self, current_prices):
        """Verifica y ejecuta stop losses."""
        to_close = []
        for pair, pos in self.positions.items():
            if pair in current_prices:
                current = current_prices[pair]
                if current <= pos['stop_loss']:
                    to_close.append((pair, current, "STOP_LOSS"))
        
        for pair, price, reason in to_close:
            self._close_position(pair, price, reason)
    
    def _open_position(self, pair, price, timestamp):
        """Abre una posición nueva."""
        if len(self.positions) >= MAX_SIMULTANEOUS:
            return
        if pair in self.positions:
            return
            
        trade_capital = self.capital * RISK_PER_TRADE
        if trade_capital < 10:  # Mínimo $10
            return
            
        qty = trade_capital / price
        cost = qty * price
        
        if cost > self.capital:
            return
            
        self.capital -= cost
        stop_loss = price * (1 - STOP_LOSS_PCT)
        
        self.positions[pair] = {
            'qty': qty,
            'entry_price': price,
            'stop_loss': stop_loss,
            'entry_time': timestamp
        }
        
    def _close_position(self, pair, price, reason="SIGNAL"):
        """Cierra una posición."""
        if pair not in self.positions:
            return
            
        pos = self.positions[pair]
        revenue = pos['qty'] * price
        pnl = revenue - (pos['qty'] * pos['entry_price'])
        pnl_pct = ((price / pos['entry_price']) - 1) * 100
        
        self.capital += revenue
        
        self.trades.append({
            'pair': pair,
            'side': 'BUY→SELL',
            'entry_price': pos['entry_price'],
            'exit_price': price,
            'qty': pos['qty'],
            'pnl': pnl,
            'pnl_pct': pnl_pct,
            'reason': reason,
            'entry_time': pos.get('entry_time', ''),
        })
        
        del self.positions[pair]
    
    def run(self, all_data, period_label=""):
        """Ejecuta el backtest con datos multi-par."""
        self.capital = self.initial_capital
        self.positions = {}
        self.trades = []
        self.equity_curve = []
        
        # Unificar timestamps de todos los pares
        all_timestamps = set()
        for pair, df in all_data.items():
            if df is not None and not df.empty:
                all_timestamps.update(df.index.tolist())
        
        if not all_timestamps:
            return None
            
        sorted_timestamps = sorted(all_timestamps)
        
        prev_rows = {} # {pair: row}
        
        for ts in sorted_timestamps:
            current_prices = {}
            
            for pair, df in all_data.items():
                if df is not None and not df.empty and ts in df.index:
                    row = df.loc[ts]
                    current_prices[pair] = row['close']
                    
                    prev_row = prev_rows.get(pair)
                    signal = self._get_signal(row, prev_row)
                    prev_rows[pair] = row
                    
                    if signal == "BUY" and pair not in self.positions:
                        self._open_position(pair, row['close'], ts)
                    elif signal == "SELL" and pair in self.positions:
                        self._close_position(pair, row['close'], "SIGNAL_SELL")
            
            # Check stop losses
            self._check_stop_losses(current_prices)
            
            # Calcular equity total
            total_equity = self.capital
            for pair, pos in self.positions.items():
                if pair in current_prices:
                    total_equity += pos['qty'] * current_prices[pair]
                else:
                    total_equity += pos['qty'] * pos['entry_price']
            
            self.equity_curve.append({'time': ts, 'equity': total_equity})
        
        # Cerrar posiciones abiertas al final
        for pair in list(self.positions.keys()):
            if pair in current_prices:
                self._close_position(pair, current_prices[pair], "END_OF_TEST")
        
        return self._generate_report(period_label)
    
    def _generate_report(self, period_label):
        """Genera el reporte del backtest."""
        if not self.trades:
            return {
                'period': period_label,
                'total_trades': 0,
                'message': 'Sin trades ejecutados en este período'
            }
        
        total_trades = len(self.trades)
        winning = [t for t in self.trades if t['pnl'] > 0]
        losing = [t for t in self.trades if t['pnl'] <= 0]
        
        total_pnl = sum(t['pnl'] for t in self.trades)
        win_rate = len(winning) / total_trades * 100 if total_trades > 0 else 0
        
        avg_win = np.mean([t['pnl'] for t in winning]) if winning else 0
        avg_loss = np.mean([t['pnl'] for t in losing]) if losing else 0
        
        max_win = max([t['pnl'] for t in self.trades]) if self.trades else 0
        max_loss = min([t['pnl'] for t in self.trades]) if self.trades else 0
        
        final_equity = self.capital
        for pos in self.positions.values():
            final_equity += pos['qty'] * pos['entry_price']
        
        roi = ((final_equity - self.initial_capital) / self.initial_capital) * 100
        
        # Max drawdown
        peak = self.initial_capital
        max_dd = 0
        for point in self.equity_curve:
            if point['equity'] > peak:
                peak = point['equity']
            dd = (peak - point['equity']) / peak * 100
            if dd > max_dd:
                max_dd = dd
        
        # Profit factor
        gross_profit = sum(t['pnl'] for t in winning) if winning else 0
        gross_loss = abs(sum(t['pnl'] for t in losing)) if losing else 1
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0
        
        # Stops hit
        stops_hit = len([t for t in self.trades if t['reason'] == 'STOP_LOSS'])
        
        return {
            'period': period_label,
            'initial_capital': self.initial_capital,
            'final_equity': final_equity,
            'total_pnl': total_pnl,
            'roi': roi,
            'total_trades': total_trades,
            'winning_trades': len(winning),
            'losing_trades': len(losing),
            'win_rate': win_rate,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'max_win': max_win,
            'max_loss': max_loss,
            'max_drawdown': max_dd,
            'profit_factor': profit_factor,
            'stops_hit': stops_hit,
            'trades': self.trades,
            'equity_curve': self.equity_curve,
        }

# ============================================================
# DESCARGA DE DATOS
# ============================================================

def fetch_ohlc_data(k_api, pair, interval, retries=3):
    """Descarga datos OHLC de Kraken con reintentos."""
    for attempt in range(retries):
        try:
            ohlc, last = k_api.get_ohlc_data(pair, interval=interval, ascending=True)
            if ohlc is not None and not ohlc.empty:
                return ohlc
        except Exception as e:
            if "frequency" in str(e).lower() or "sleeping" in str(e).lower():
                time.sleep(5)
            else:
                if attempt == retries - 1:
                    pass
        time.sleep(3)
    return None

def download_data_for_period(k_api, pairs, interval, period_label):
    """Descarga datos para todos los pares."""
    print(f"\n📥 Descargando datos para {period_label} (interval={interval}min)...")
    all_data = {}
    
    for i, pair in enumerate(pairs):
        print(f"   [{i+1}/{len(pairs)}] {pair}...", end=" ", flush=True)
        df = fetch_ohlc_data(k_api, pair, interval)
        
        if df is not None and not df.empty:
            df_indicators = apply_indicators(df)
            if df_indicators is not None and len(df_indicators) > 0:
                all_data[pair] = df_indicators
                print(f"✅ {len(df_indicators)} velas")
            else:
                print(f"⚠️ datos insuficientes")
        else:
            print(f"❌ sin datos")
        
        time.sleep(3)  # Rate limiting
    
    print(f"   Total: {len(all_data)} pares con datos válidos")
    return all_data

# ============================================================
# IMPRESIÓN DE REPORTES
# ============================================================

def print_report(report):
    """Imprime un reporte formateado."""
    if report.get('total_trades', 0) == 0:
        print(f"\n{'═'*55}")
        print(f"  📊 {report['period']} — SIN TRADES")
        print(f"  No hubo señales de trading en este período.")
        print(f"{'═'*55}")
        return
    
    r = report
    emoji_roi = "🟢" if r['roi'] > 0 else "🔴"
    
    print(f"\n{'═'*55}")
    print(f"  📊 BACKTEST: {r['period']}")
    print(f"{'═'*55}")
    print(f"  Capital Inicial:   ${r['initial_capital']:>12,.2f}")
    print(f"  Capital Final:     ${r['final_equity']:>12,.2f}")
    print(f"  {emoji_roi} PnL Total:        ${r['total_pnl']:>12,.2f}")
    print(f"  {emoji_roi} ROI:              {r['roi']:>11.2f}%")
    print(f"{'─'*55}")
    print(f"  Total Trades:      {r['total_trades']:>12}")
    print(f"  Ganadores:         {r['winning_trades']:>12} ({r['win_rate']:.1f}%)")
    print(f"  Perdedores:        {r['losing_trades']:>12}")
    print(f"  Stop Loss Hit:     {r['stops_hit']:>12}")
    print(f"{'─'*55}")
    print(f"  Ganancia Promedio: ${r['avg_win']:>12,.2f}")
    print(f"  Pérdida Promedio:  ${r['avg_loss']:>12,.2f}")
    print(f"  Mejor Trade:       ${r['max_win']:>12,.2f}")
    print(f"  Peor Trade:        ${r['max_loss']:>12,.2f}")
    print(f"{'─'*55}")
    print(f"  Max Drawdown:      {r['max_drawdown']:>11.2f}%")
    print(f"  Profit Factor:     {r['profit_factor']:>11.2f}")
    print(f"{'═'*55}")
    
    # Top 5 mejores y peores trades
    if r['trades']:
        sorted_trades = sorted(r['trades'], key=lambda x: x['pnl'], reverse=True)
        
        print(f"\n  🏆 Top 5 Mejores Trades:")
        for t in sorted_trades[:5]:
            emoji = "🟢" if t['pnl'] > 0 else "🔴"
            print(f"     {emoji} {t['pair']}: ${t['pnl']:+,.2f} ({t['pnl_pct']:+.2f}%) [{t['reason']}]")
        
        print(f"\n  💀 Top 5 Peores Trades:")
        for t in sorted_trades[-5:]:
            emoji = "🟢" if t['pnl'] > 0 else "🔴"
            print(f"     {emoji} {t['pair']}: ${t['pnl']:+,.2f} ({t['pnl_pct']:+.2f}%) [{t['reason']}]")

# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 60)
    print("  🐙 KRAKENBOT — BACKTEST SCALPING MACD")
    print("  Estrategia: MACD Crossover (12, 26, 9) + RSI Filter")
    print(f"  Capital: ${INITIAL_CAPITAL:,.0f} | SL: {STOP_LOSS_PCT*100:.0f}% | Riesgo: {RISK_PER_TRADE*100:.0f}%")
    print(f"  Pares: {len(BACKTEST_PAIRS)}")
    print("=" * 60)
    
    api = krakenex.API()
    k = KrakenAPI(api)
    
    engine = BacktestEngine(INITIAL_CAPITAL)
    all_reports = []
    
    # Pruebas de Temporalidad (Swing & Trend)
    test_intervals = [
        ("15 MINUTOS", 15),
        ("30 MINUTOS", 30),
        ("1 HORA", 60),
        ("4 HORAS", 240)
    ]
    
    for label, interval in test_intervals:
        print("\n" + "▓" * 60)
        print(f"  📅 PROBANDO TEMPORALIDAD: {label}")
        print("▓" * 60)
        
        data = download_data_for_period(k, BACKTEST_PAIRS, interval=interval, period_label=label)
        if data:
            report = engine.run(data, f"Scalp {interval}m")
            if report:
                all_reports.append(report)
                print_report(report)
        
        time.sleep(5)

    # ── RESUMEN FINAL ──
    if all_reports:
        print("\n" + "█" * 60)
        print("  🐙 RESUMEN COMPARATIVO DE SCALPING")
        print("█" * 60)
        print(f"\n  {'Intervalo':<20} {'ROI':>8} {'Trades':>8} {'Win%':>8} {'PnL':>14} {'MaxDD':>8}")
        print(f"  {'─'*20} {'─'*8} {'─'*8} {'─'*8} {'─'*14} {'─'*8}")
        
        for r in all_reports:
            if r.get('total_trades', 0) > 0:
                emoji = "🟢" if r['roi'] > 0 else "🔴"
                print(f"  {emoji} {r['period']:<18} {r['roi']:>7.2f}% {r['total_trades']:>7} {r['win_rate']:>7.1f}% ${r['total_pnl']:>12,.2f} {r['max_drawdown']:>7.2f}%")
        
        print(f"\n  {'─'*70}")
        print(f"  Config: MACD(12,26,9) | SL:{STOP_LOSS_PCT*100:.0f}% | Risk:{RISK_PER_TRADE*100:.0f}%")
        print("█" * 60)

if __name__ == "__main__":
    main()
