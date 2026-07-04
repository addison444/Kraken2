"""
Cierra todas las posiciones abiertas y cancela órdenes pendientes en Kraken.
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import config
from utils.kraken_client import KrakenClient

def close_all():
    print("=" * 50)
    print("🐙 KRAKEN2 — Liquidación Total")
    print(f"Modo: {'PAPER' if config.PAPER_MODE else 'LIVE'}")
    print("=" * 50)

    client = KrakenClient()

    # 1. Cancelar órdenes
    print("\n[1] Cancelando todas las órdenes pendientes...")
    client.cancel_all_orders()
    print("   Órdenes canceladas.")

    # 2. Cerrar posiciones
    if client.paper_mode:
        positions = client.get_paper_positions()
        if not positions:
            print("\n[2] No hay posiciones abiertas.")
        else:
            print(f"\n[2] Cerrando {len(positions)} posiciones...")
            for pair, pos in list(positions.items()):
                qty = pos['qty']
                print(f"   Vendiendo {qty} {pair}...")
                client.place_order(pair, 'sell', qty, order_type='market')
                print(f"   ✅ {pair} liquidado.")
    else:
        positions = client.get_open_positions()
        if not positions:
            print("\n[2] No hay posiciones abiertas.")
        else:
            print(f"\n[2] Cerrando {len(positions)} posiciones...")
            for txid, pos in positions.items():
                pair = pos.get('pair', '')
                vol = float(pos.get('vol', 0))
                pos_type = pos.get('type', 'buy')
                close_side = 'sell' if pos_type == 'buy' else 'buy'
                print(f"   Cerrando {vol} {pair}...")
                client.place_order(pair, close_side, vol, order_type='market')

    print("\n✅ Liquidación completada.")
    
    # Mostrar balance final
    balance = client.get_balance()
    equity = client.get_total_equity_usd()
    print(f"\nBalance final:")
    for asset, amount in balance.items():
        print(f"   {asset}: {amount}")
    print(f"   Equity Total: ${equity:,.2f}")

if __name__ == "__main__":
    close_all()
