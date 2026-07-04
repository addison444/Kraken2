"""
Reporte de estado del KrakenBot — Muestra posiciones, balance y órdenes.
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import config
from utils.kraken_client import KrakenClient

def generate_report():
    print("=" * 50)
    print("🐙 KRAKENBOT — REPORTE DE ESTADO")
    print("=" * 50)

    client = KrakenClient()

    # 1. Balance
    print(f"\n[1] BALANCE DE LA CUENTA")
    balance = client.get_balance()
    equity = client.get_total_equity_usd()
    for asset, amount in balance.items():
        print(f"   {asset}: {amount}")
    print(f"   Equity Total (USD): ${equity:,.2f}")

    # 2. Precios actuales
    print(f"\n[2] PRECIOS ACTUALES")
    for pair in config.TOP_LIQUID_PAIRS:
        ticker = client.get_ticker(pair)
        if ticker:
            print(f"   {pair}: ${ticker['last']:,.4f} (24h Vol: {ticker['volume']:,.0f})")

    # 3. Posiciones
    if client.paper_mode:
        print(f"\n[3] POSICIONES ABIERTAS (Paper)")
        positions = client.get_paper_positions()
        if not positions:
            print("   No hay posiciones abiertas.")
        else:
            for pair, pos in positions.items():
                ticker = client.get_ticker(pair)
                current = ticker['last'] if ticker else 0
                pnl = (current - pos['avg_price']) * pos['qty']
                pnl_pct = ((current / pos['avg_price']) - 1) * 100 if pos['avg_price'] > 0 else 0
                print(f"   {pair}: {pos['qty']:.6f} | Entry: ${pos['avg_price']:.2f} | Now: ${current:.2f} | PnL: ${pnl:.2f} ({pnl_pct:+.2f}%)")
    else:
        print(f"\n[3] POSICIONES ABIERTAS")
        positions = client.get_open_positions()
        if not positions:
            print("   No hay posiciones abiertas.")
        else:
            for txid, pos in positions.items():
                print(f"   {pos.get('pair', 'N/A')}: Vol={pos.get('vol', 0)} | Cost={pos.get('cost', 0)} | PnL={pos.get('net', 0)}")

    # 4. Órdenes recientes (Paper)
    if client.paper_mode:
        print(f"\n[4] ÚLTIMAS ÓRDENES (Paper)")
        orders = client.get_paper_orders(limit=10)
        if not orders:
            print("   No hay órdenes registradas.")
        else:
            for o in orders:
                print(f"   {o['side'].upper()} {o['volume']} {o['pair']} @ ${o['price']:.2f} ({o['status']})")

    print("\n" + "=" * 50)

if __name__ == "__main__":
    generate_report()
