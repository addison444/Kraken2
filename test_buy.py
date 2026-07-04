"""
Test de compra — Ejecuta una compra mínima para verificar que todo funciona.
Por defecto usa PAPER MODE (simulación).
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import config
from utils.kraken_client import KrakenClient

def test_buy():
    print("=" * 50)
    print("🐙 KRAKENBOT — Test de Compra")
    print(f"Modo: {'PAPER' if config.PAPER_MODE else 'LIVE'}")
    print("=" * 50)

    client = KrakenClient()

    pair = "XXBTZUSD"
    qty = 0.0001  # Compra mínima de BTC

    # Obtener precio actual
    ticker = client.get_ticker(pair)
    if ticker:
        print(f"\nPrecio actual de BTC: ${ticker['last']:,.2f}")
        cost = qty * ticker['last']
        print(f"Costo estimado: ${cost:.2f}")
    else:
        print("Error obteniendo precio. Abortando.")
        return

    print(f"\nEnviando orden de compra: {qty} BTC ({pair})...")
    result = client.place_order(
        pair=pair,
        side='buy',
        volume=qty,
        order_type='market'
    )

    if result:
        txid = result.get('txid', ['N/A'])
        print(f"✅ Orden ejecutada! ID: {txid}")
        print(f"   Detalles: {result.get('descr', {})}")

        # Mostrar balance actualizado
        print(f"\nBalance actualizado:")
        balance = client.get_balance()
        for asset, amount in balance.items():
            print(f"   {asset}: {amount}")

        if client.paper_mode:
            print(f"\nPosiciones paper:")
            for p, data in client.get_paper_positions().items():
                print(f"   {p}: {data['qty']:.6f} @ ${data['avg_price']:.2f}")
    else:
        print("❌ Error al ejecutar la orden.")

if __name__ == "__main__":
    test_buy()
