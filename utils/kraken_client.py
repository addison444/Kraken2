"""
KrakenClient — Wrapper unificado para la API de Kraken.
Proporciona una interfaz limpia para los agentes del bot.
"""
import krakenex
from pykrakenapi import KrakenAPI
import logging
import time
import config

logger = logging.getLogger("KrakenClient")


class KrakenClient:
    """Cliente unificado para interactuar con la API REST de Kraken."""

    def __init__(self):
        self.api = krakenex.API(
            key=config.KRAKEN_API_KEY,
            secret=config.KRAKEN_API_SECRET
        )
        self.k = KrakenAPI(self.api)
        self.paper_mode = config.PAPER_MODE
        self._pair_cache = {}
        self._balance_cache = None
        self._balance_cache_time = 0
        # Paper trading state
        self._paper_balance = {"ZUSD": getattr(config, 'INITIAL_CAPITAL', 10000.0)}
        self._paper_positions = {}
        self._paper_orders = []

    # ==========================================================
    # CONEXIÓN Y CUENTA
    # ==========================================================

    def test_connection(self):
        """Verifica que la conexión a Kraken funciona."""
        try:
            server_time = self.k.get_server_time()
            logger.info(f"Conexión a Kraken OK. Server time: {server_time}")
            return True
        except Exception as e:
            logger.error(f"Error al conectar con Kraken: {e}")
            return False

    def get_balance(self):
        """Obtiene el balance de la cuenta."""
        try:
            if self.paper_mode:
                return dict(self._paper_balance)

            now = time.time()
            if self._balance_cache and (now - self._balance_cache_time) < 10:
                return self._balance_cache

            balance = self.k.get_account_balance()
            result = {}
            for asset in balance.index:
                val = float(balance.loc[asset, 'vol']) if 'vol' in balance.columns else float(balance.loc[asset])
                if val > 0:
                    result[asset] = val
            self._balance_cache = result
            self._balance_cache_time = now
            return result
        except Exception as e:
            logger.error(f"Error al obtener balance: {e}")
            return {}

    def get_total_equity_usd(self):
        """Calcula el valor total de la cuenta en USD using batch requests."""
        try:
            if self.paper_mode:
                total = self._paper_balance.get("ZUSD", 0.0)
                if self._paper_positions:
                    tickers = self.get_tickers_batch(list(self._paper_positions.keys()))
                    for pair, pos in self._paper_positions.items():
                        price = tickers.get(pair, {}).get("last")
                        if price is None:
                            ticker = self.get_ticker(pair)
                            price = ticker["last"] if ticker else pos["avg_price"]
                        total += pos["qty"] * price
                return total

            balance = self.get_balance()
            total_usd = balance.get("ZUSD", 0.0) + balance.get("USD", 0.0)
            
            # Resolver pares para hacer batch request
            assets_to_fetch = {}
            for asset, amount in balance.items():
                if asset in ("ZUSD", "USD") or amount <= 0:
                    continue
                pair = self._resolve_pair(asset)
                if pair:
                    assets_to_fetch[pair] = amount
                    
            if assets_to_fetch:
                tickers = self.get_tickers_batch(list(assets_to_fetch.keys()))
                for pair, amount in assets_to_fetch.items():
                    price = tickers.get(pair, {}).get("last")
                    if price is None:
                        ticker = self.get_ticker(pair)
                        price = ticker["last"] if ticker else 0.0
                    total_usd += amount * price
            return total_usd
        except Exception as e:
            logger.error(f"Error calculando equity total: {e}")
            return 0.0

    # ==========================================================
    # DATOS DE MERCADO (siempre reales, incluso en paper mode)
    # ==========================================================

    def get_ticker(self, pair):
        """Obtiene datos del ticker para un par con manejo de rate limit."""
        try:
            ticker = self.k.get_ticker_information(pair)
            if ticker is not None and not ticker.empty:
                row = ticker.iloc[0]
                return {
                    "ask": float(row['a'][0]) if isinstance(row['a'], list) else float(str(row['a']).split(',')[0]),
                    "bid": float(row['b'][0]) if isinstance(row['b'], list) else float(str(row['b']).split(',')[0]),
                    "last": float(row['c'][0]) if isinstance(row['c'], list) else float(str(row['c']).split(',')[0]),
                    "volume": float(row['v'][1]) if isinstance(row['v'], list) else float(str(row['v']).split(',')[1]) if ',' in str(row['v']) else float(row['v']),
                    "high": float(row['h'][1]) if isinstance(row['h'], list) else float(str(row['h']).split(',')[1]) if ',' in str(row['h']) else float(row['h']),
                    "low": float(row['l'][1]) if isinstance(row['l'], list) else float(str(row['l']).split(',')[1]) if ',' in str(row['l']) else float(row['l']),
                }
            return None
        except Exception as e:
            if "Too many requests" in str(e):
                logger.warning(f"⚠️ Rate limit alcanzado en ticker {pair}. Pausando 30s...")
                time.sleep(30)
                return self.get_ticker(pair) # Reintento
            logger.error(f"Error obteniendo ticker para {pair}: {e}")
            return None

    def get_ohlc(self, pair, interval=1):
        """
        Obtiene datos OHLC (velas) con manejo de rate limit.
        interval: 1, 5, 15, 30, 60, 240, 1440, 10080, 21600 (minutos)
        """
        import pandas as pd
        try:
            res = self.api.query_public('OHLC', {'pair': pair, 'interval': interval})
            if res.get('error'):
                err_msg = str(res['error'])
                if "Too many requests" in err_msg or "Rate limit exceeded" in err_msg:
                    logger.warning(f"⚠️ Rate limit alcanzado en OHLC {pair}. Pausando 60s...")
                    time.sleep(60)
                    return self.get_ohlc(pair, interval)
                logger.error(f"Error Kraken API en OHLC para {pair}: {res['error']}")
                return None
            
            result = res.get('result', {})
            pair_key = None
            for k in result.keys():
                if k != 'last':
                    pair_key = k
                    break
            if not pair_key:
                logger.error(f"No pair key found in OHLC result for {pair}")
                return None
                
            raw_data = result[pair_key]
            df = pd.DataFrame(raw_data, columns=['time', 'open', 'high', 'low', 'close', 'vwap', 'volume', 'count'])
            df['time'] = pd.to_datetime(df['time'].astype(int), unit='s')
            for col in ['open', 'high', 'low', 'close', 'vwap', 'volume']:
                df[col] = df[col].astype(float)
            df['count'] = df['count'].astype(int)
            df.set_index('time', inplace=True)
            return df
        except Exception as e:
            if "Too many requests" in str(e):
                logger.warning(f"⚠️ Rate limit alcanzado en OHLC {pair}. Pausando 60s...")
                time.sleep(60)
                return self.get_ohlc(pair, interval) # Reintento
            logger.error(f"Error obteniendo OHLC para {pair} (interval={interval}): {e}")
            return None

    def get_tickers_batch(self, pairs):
        """Obtiene datos de tickers para múltiples pares en una sola llamada."""
        try:
            pair_str = ",".join(pairs)
            tickers = self.k.get_ticker_information(pair_str)
            if tickers is not None and not tickers.empty:
                results = {}
                for pair, row in tickers.iterrows():
                    results[pair] = {
                        "ask": float(row['a'][0]) if isinstance(row['a'], list) else float(str(row['a']).split(',')[0]),
                        "bid": float(row['b'][0]) if isinstance(row['b'], list) else float(str(row['b']).split(',')[0]),
                        "last": float(row['c'][0]) if isinstance(row['c'], list) else float(str(row['c']).split(',')[0]),
                    }
                return results
            return {}
        except Exception as e:
            if "Too many requests" in str(e):
                logger.warning("⚠️ Rate limit en batch. Pausando 30s...")
                time.sleep(30)
                return self.get_tickers_batch(pairs)
            logger.error(f"Error en batch tickers: {e}")
            return {}

    def get_tradable_pairs(self):
        """Obtiene todos los pares disponibles para trading."""
        try:
            pairs = self.k.get_tradable_asset_pairs()
            return pairs
        except Exception as e:
            logger.error(f"Error obteniendo pares disponibles: {e}")
            return None

    # ==========================================================
    # ÓRDENES
    # ==========================================================

    def place_order(self, pair, side, volume, order_type="market", price=None, leverage=None):
        """
        Coloca una orden en Kraken.
        pair: 'XXBTZUSD', 'XETHZUSD', etc.
        side: 'buy' o 'sell'
        volume: Cantidad
        order_type: 'market', 'limit', 'stop-loss', 'take-profit'
        """
        if self.paper_mode:
            ticker = self.get_ticker(pair)
            exec_price = ticker["last"] if ticker else (price or 0)
            order_id = f"PAPER-{int(time.time() * 1000)}"

            if side == "buy":
                total_value = float(volume) * exec_price
                margin_required = total_value / config.LEVERAGE_FACTOR
                
                if margin_required <= self._paper_balance.get("ZUSD", 0):
                    self._paper_balance["ZUSD"] -= margin_required
                    if pair in self._paper_positions:
                        self._paper_positions[pair]["qty"] += float(volume)
                    else:
                        sl_pct = getattr(config, 'TRAILING_STOP_PCT', 0.08)
                        self._paper_positions[pair] = {
                            "qty": float(volume), 
                            "avg_price": exec_price,
                            "highest_price": exec_price,
                            "stop_loss": exec_price * (1 - sl_pct),
                            "margin_used": margin_required,
                            "entry_time": time.time(),
                            "entry_price": exec_price
                        }
                    logger.info(f"[PAPER] BUY {volume} {pair} @ ${exec_price:.4f} (Margen: ${margin_required:.2f}, Valor: ${total_value:.2f})")
                else:
                    logger.warning(f"[PAPER] Fondos insuficientes para margen de BUY {volume} {pair}")
                    return None
            elif side == "sell":
                if pair in self._paper_positions and self._paper_positions[pair]["qty"] >= float(volume):
                    pos = self._paper_positions[pair]
                    entry_value = float(volume) * pos["avg_price"]
                    exit_value = float(volume) * exec_price
                    pnl = exit_value - entry_value
                    
                    # Devolver el margen inicial + el PnL ganado/perdido
                    self._paper_balance["ZUSD"] += pos["margin_used"] + pnl
                    
                    self._paper_positions[pair]["qty"] -= float(volume)
                    if self._paper_positions[pair]["qty"] <= 0:
                        del self._paper_positions[pair]
                    
                    logger.info(f"[PAPER] SELL {volume} {pair} @ ${exec_price:.4f} (PnL: ${pnl:.2f})")
                else:
                    logger.warning(f"[PAPER] No hay posición suficiente para SELL {volume} {pair}")
                    return None

            self._paper_orders.append({
                "txid": order_id, "pair": pair, "side": side,
                "volume": volume, "price": exec_price, "type": order_type,
                "time": time.time(), "status": "filled"
            })
            return {"txid": [order_id], "descr": {"order": f"{side} {volume} {pair} @ {order_type}"}, "paper": True}

        # === MODO LIVE ===
        try:
            params = {
                'pair': pair,
                'type': side,
                'ordertype': order_type,
                'volume': str(volume),
            }
            if price and order_type != 'market':
                params['price'] = str(price)
            if leverage:
                params['leverage'] = str(leverage)

            result = self.api.query_private('AddOrder', params)
            if result.get('error'):
                logger.error(f"Error Kraken: {result['error']}")
                return None

            order_result = result.get('result', {})
            txids = order_result.get('txid', [])
            logger.info(f"Orden enviada: {txids} — {order_result.get('descr', {}).get('order', '')}")
            return order_result
        except Exception as e:
            logger.error(f"Error al enviar orden: {e}")
            return None

    def cancel_order(self, txid):
        """Cancela una orden abierta."""
        if self.paper_mode:
            logger.info(f"[PAPER] Orden cancelada: {txid}")
            return True
        try:
            result = self.api.query_private('CancelOrder', {'txid': txid})
            if result.get('error'):
                logger.error(f"Error cancelando orden: {result['error']}")
                return False
            return True
        except Exception as e:
            logger.error(f"Error cancelando orden {txid}: {e}")
            return False

    def cancel_all_orders(self):
        """Cancela todas las órdenes abiertas."""
        if self.paper_mode:
            logger.info("[PAPER] Todas las órdenes canceladas.")
            return True
        try:
            result = self.api.query_private('CancelAll')
            if result.get('error'):
                return False
            return True
        except Exception as e:
            logger.error(f"Error cancelando órdenes: {e}")
            return False

    def get_open_orders(self):
        """Obtiene las órdenes abiertas."""
        if self.paper_mode:
            return {}
        try:
            result = self.api.query_private('OpenOrders')
            return result.get('result', {}).get('open', {})
        except Exception as e:
            logger.error(f"Error obteniendo órdenes abiertas: {e}")
            return {}

    def get_paper_positions(self):
        """Devuelve las posiciones del paper trading."""
        return dict(self._paper_positions)

    def get_open_positions(self):
        """Obtiene las posiciones abiertas (soporta paper y live)."""
        if self.paper_mode:
            return dict(self._paper_positions)
        try:
            result = self.api.query_private('OpenPositions')
            if result.get('error'):
                logger.error(f"Error Kraken OpenPositions: {result['error']}")
                return {}
            return result.get('result', {})
        except Exception as e:
            logger.error(f"Error obteniendo posiciones abiertas en live: {e}")
            return {}



    def get_paper_orders(self, limit=20):
        """Devuelve las últimas órdenes del paper trading."""
        return self._paper_orders[-limit:]

    def update_paper_positions(self, prices):
        """Actualiza el estado de las posiciones simuladas (Trailing Stop Loss)."""
        if not self.paper_mode:
            return
            
        to_close = []
        sl_pct = getattr(config, 'TRAILING_STOP_PCT', 0.08)
        use_trailing = getattr(config, 'USE_TRAILING_STOP', True)

        for pair, pos in self._paper_positions.items():
            if pair in prices:
                current_price = prices[pair]
                
                # Actualizar Trailing Stop
                if use_trailing and current_price > pos.get('highest_price', 0):
                    pos['highest_price'] = current_price
                    new_sl = current_price * (1 - sl_pct)
                    if new_sl > pos['stop_loss']:
                        pos['stop_loss'] = new_sl
                        logger.info(f"🛡️ [PAPER] {pair} SL sube a ${new_sl:.2f}")
                
                # Verificar Stop Loss
                if current_price <= pos['stop_loss']:
                    to_close.append(pair)
        
        for pair in to_close:
            logger.info(f"🚨 [PAPER] Stop Loss activado para {pair} en ${prices[pair]:.2f}")
            self.place_order(pair, 'sell', self._paper_positions[pair]['qty'], 'market')

    # ==========================================================
    # UTILIDADES
    # ==========================================================

    def _resolve_pair(self, asset):
        """Intenta resolver un nombre de activo a un par USD válido."""
        if asset in self._pair_cache:
            return self._pair_cache[asset]

        common_maps = {
            "XXBT": "XXBTZUSD", "XBT": "XXBTZUSD",
            "XETH": "XETHZUSD", "ETH": "XETHZUSD",
            "SOL": "SOLUSD", "XDOGE": "XDGUSD", "DOGE": "XDGUSD",
            "ADA": "ADAUSD", "DOT": "DOTUSD", "SHIB": "SHIBUSD",
            "XRP": "XRPUSD", "AVAX": "AVAXUSD", "MATIC": "MATICUSD",
        }
        pair = common_maps.get(asset)
        if pair:
            self._pair_cache[asset] = pair
            return pair
        return None

    def get_min_order_size(self, pair):
        """Tamaños mínimos de orden conocidos de Kraken."""
        minimums = {
            "XXBTZUSD": 0.0001, "XETHZUSD": 0.004,
            "SOLUSD": 0.1, "XDGUSD": 50, "SHIBUSD": 500000,
            "ADAUSD": 5, "XRPUSD": 5, "DOTUSD": 0.5,
            "AVAXUSD": 0.2, "MATICUSD": 5,
        }
        return minimums.get(pair, 0.01)
