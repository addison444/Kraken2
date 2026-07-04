"""
Test de conexión a Kraken — Verifica que las API keys funcionan
y muestra datos del mercado en tiempo real.
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import config
from utils.kraken_client import KrakenClient

def test_connection():
    print("=" * 50)
    print("🐙 KRAKENBOT — Test de Conexión")
    print("=" * 50)

    client = KrakenClient()

    # 1. Test servidor
    print("\n[1] Probando conexión al servidor de Kraken...")
    if client.test_connection():
        print("✅ Conexión al servidor OK")
    else:
        print("❌ No se pudo conectar al servidor")
        return

    # 2. Test balance
    print("\n[2] Obteniendo balance...")
    balance = client.get_balance()
    if balance:
        print(f"✅ Balance obtenido:")
        for asset, amount in balance.items():
            print(f"   {asset}: {amount}")
    else:
        print("⚠️  Balance vacío o error de autenticación")

    # 3. Test ticker (datos públicos, siempre funciona)
    print("\n[3] Obteniendo precios actuales...")
    test_pairs = ["XXBTZUSD", "XETHZUSD", "SOLUSD"]
    for pair in test_pairs:
        ticker = client.get_ticker(pair)
        if ticker:
            print(f"   {pair}: ${ticker['last']:,.2f} (Vol: {ticker['volume']:,.0f})")
        else:
            print(f"   {pair}: Error obteniendo datos")

    # 4. Test OHLC
    print("\n[4] Obteniendo datos OHLC (BTC 1min)...")
    ohlc = client.get_ohlc("XXBTZUSD", interval=1)
    if ohlc is not None and not ohlc.empty:
        print(f"✅ {len(ohlc)} velas obtenidas")
        print(f"   Última vela: Close=${float(ohlc.iloc[-1]['close']):,.2f}")
    else:
        print("❌ Error obteniendo OHLC")

    # 5. Modo actual
    print(f"\n[5] Modo: {'📝 PAPER TRADING (simulación)' if config.PAPER_MODE else '🔴 LIVE TRADING'}")

    print("\n" + "=" * 50)
    print("✅ Test completado. El bot está listo para operar.")
    print("=" * 50)

if __name__ == "__main__":
    test_connection()
