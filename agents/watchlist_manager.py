"""
WatchlistManager — Descubre y gestiona TODOS los pares crypto/USD de Kraken dinámicamente.
"""
import logging
import time
import config

class WatchlistManager:
    """Gestiona la lista de pares crypto para operar en Kraken."""

    def __init__(self, kraken_client):
        self.client = kraken_client
        self.logger = logging.getLogger("WatchlistManager")
        self.crypto_watchlist = []
        self.last_update = 0
        self.update_interval = 3600  # Actualizar cada 1 hora

        # Pares a EXCLUIR (stablecoins, wrapped, pares fiat, etc.)
        self.excluded_keywords = [
            "USDT", "USDC", "DAI", "BUSD", "TUSD", "GUSD", "PAXG",  # Stablecoins
            "PYUSD", "EURC", "EURQ", "EURR", "TGBP", "ZGBP", "ZEUR",  # Fiat-backed
            "USDQ", "USDR", "USDS", "USDD", "USDE", "USDG", "USD1",  # More stables
            "USDU", "RLSD", "RLUSD", "USAT",  # More stables
            "WBTC", "TBTC", "LSETH", "LSSOL", "CMETH", "MSOL",  # Wrapped/Liquid staking
            "XBTA", "XBTPY", "ETHPY",  # Exotic pairs
            "MXNB", "QCAD", "BRL1",  # Fiat
        ]

    def _is_valid_pair(self, pair):
        """Filtra pares no deseados (stablecoins, wrapped, fiat, etc.)."""
        pair_upper = pair.upper()
        for kw in self.excluded_keywords:
            if kw in pair_upper:
                return False
        return True

    def fetch_all_crypto_pairs(self):
        """Descarga TODOS los pares crypto/USD disponibles en Kraken."""
        self.logger.info("🔍 Descubriendo todos los pares crypto/USD en Kraken...")
        try:
            pairs_df = self.client.get_tradable_pairs()
            if pairs_df is None or pairs_df.empty:
                self.logger.error("No se pudieron obtener pares de Kraken.")
                return []

            # Filtrar solo pares que terminan en USD (no USDT, USDC, etc.)
            all_pairs = list(pairs_df.index)
            usd_pairs = []
            for p in all_pairs:
                if p.endswith("USD") and "USDT" not in p and "USDC" not in p:
                    if self._is_valid_pair(p):
                        usd_pairs.append(p)

            self.logger.info(f"✅ {len(usd_pairs)} pares crypto/USD encontrados en Kraken")
            return sorted(usd_pairs)

        except Exception as e:
            self.logger.error(f"Error descubriendo pares: {e}")
            return []

    def update_watchlist(self):
        """Actualiza la watchlist con todos los pares crypto disponibles."""
        pairs = self.fetch_all_crypto_pairs()
        if pairs:
            self.crypto_watchlist = pairs
            self.last_update = time.time()
            self.logger.info(f"📋 Watchlist actualizada: {len(self.crypto_watchlist)} pares activos")
            # Mostrar los primeros 20 como referencia
            self.logger.info(f"   Ejemplo: {self.crypto_watchlist[:20]}...")
        else:
            self.logger.warning("No se pudo actualizar. Usando lista de emergencia.")
            self.crypto_watchlist = [
                "XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "SHIBUSD",
                "ADAUSD", "XRPUSD", "DOTUSD", "AVAXUSD", "MATICUSD",
                "LINKUSD", "UNIUSD", "NEARUSD", "SUIUSD", "PEPEUSD",
            ]

    def get_watchlist(self):
        """Devuelve la watchlist optimizada con el TOP de pares líquidos para evitar rate limits."""
        return getattr(config, 'TOP_LIQUID_PAIRS', [
            "XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "SHIBUSD",
            "ADAUSD", "XRPUSD", "DOTUSD", "AVAXUSD", "MATICUSD",
            "LINKUSD", "UNIUSD", "NEARUSD", "SUIUSD", "PEPEUSD",
        ])

    def get_watchlist_count(self):
        """Devuelve el número de pares en la watchlist."""
        return len(self.crypto_watchlist)


if __name__ == "__main__":
    import sys, os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    logging.basicConfig(level=logging.INFO)

    from utils.kraken_client import KrakenClient
    client = KrakenClient()
    wm = WatchlistManager(client)
    pairs = wm.get_watchlist()
    print(f"\nTotal pares: {len(pairs)}")
    for i, p in enumerate(pairs):
        print(f"  {i+1}. {p}")
