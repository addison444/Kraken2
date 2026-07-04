import logging
import config
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
try:
    from fleet_telegram import send_telegram_alert
except ImportError:
    send_telegram_alert = lambda b, m, l="INFO": None

class Executor:
    """Ejecutor de órdenes para Kraken."""

    def __init__(self, kraken_client):
        self.client = kraken_client
        self.logger = logging.getLogger("Executor")

    def execute_trade(self, pair, side, qty, price=None):
        """
        Ejecuta una operación en Kraken.
        pair: Par de trading (ej: 'XXBTZUSD')
        side: 'buy', 'sell'
        qty: Cantidad a operar
        price: Precio límite (None = market order)
        """
        try:
            self.logger.info(f"Preparando orden {side.upper()} para {qty} {pair}")

            # Verificar tamaño mínimo de orden
            min_size = self.client.get_min_order_size(pair)
            if float(qty) < min_size:
                self.logger.warning(f"Cantidad {qty} menor al mínimo requerido ({min_size}) para {pair}")
                send_telegram_alert("Kraken2", f"⚠️ <b>ORDER SIZE WARNING</b>\nQty {qty} is less than minimum size {min_size} for {pair}.", "WARNING")
                return False

            if side.lower() == 'buy':
                self.logger.info(f"Enviando Buy Market Order: {qty} {pair}")
                result = self.client.place_order(
                    pair=pair,
                    side='buy',
                    volume=qty,
                    order_type='market'
                )

                if result:
                    txid = result.get('txid', ['N/A'])[0] if isinstance(result.get('txid'), list) else result.get('txid', 'N/A')
                    self.logger.info(f"✅ Orden BUY ejecutada — ID: {txid}")

                    # Colocar Stop Loss automático
                    self._place_stop_loss(pair, qty, side='sell')
                    send_telegram_alert("Kraken2", f"🟢 <b>BUY (SIM/LIVE)</b>\nPair: {pair}\nQty: {qty:.6f}\nTXID: {txid}", "SUCCESS")
                    return True
                else:
                    self.logger.error(f"❌ Orden BUY fallida para {pair}")
                    send_telegram_alert("Kraken2", f"❌ <b>BUY FAILED</b>\nPair: {pair}\nQty: {qty:.6f}", "CRITICAL")
                    return False

            elif side.lower() == 'sell':
                self.logger.info(f"Enviando Sell Market Order: {qty} {pair}")
                result = self.client.place_order(
                    pair=pair,
                    side='sell',
                    volume=qty,
                    order_type='market'
                )

                if result:
                    txid = result.get('txid', ['N/A'])[0] if isinstance(result.get('txid'), list) else result.get('txid', 'N/A')
                    self.logger.info(f"✅ Orden SELL ejecutada — ID: {txid}")
                    send_telegram_alert("Kraken2", f"🔴 <b>SELL (SIM/LIVE)</b>\nPair: {pair}\nQty: {qty:.6f}\nTXID: {txid}", "SUCCESS")
                    return True
                else:
                    self.logger.error(f"❌ Orden SELL fallida para {pair}")
                    send_telegram_alert("Kraken2", f"❌ <b>SELL FAILED</b>\nPair: {pair}\nQty: {qty:.6f}", "CRITICAL")
                    return False

            else:
                self.logger.warning(f"Lado de orden desconocido: {side}")
                return False

        except Exception as e:
            self.logger.error(f"Error al ejecutar orden en Kraken: {e}")
            send_telegram_alert("Kraken2", f"🚨 <b>EXECUTION ERROR</b>\nPair: {pair}\nSide: {side}\nQty: {qty:.6f}\nError: {e}", "CRITICAL")
            return False

    def _place_stop_loss(self, pair, qty, side='sell'):
        """Coloca un Stop Loss automático después de una compra."""
        try:
            ticker = self.client.get_ticker(pair)
            if not ticker:
                return

            current_price = ticker['last']
            sl_price = current_price * (1 - config.TRAILING_STOP_PCT)

            self.logger.info(f"Configurando Stop Loss a ${sl_price:.4f} ({config.TRAILING_STOP_PCT*100:.1f}% desde ${current_price:.4f})")

            if not self.client.paper_mode:
                result = self.client.place_order(
                    pair=pair,
                    side=side,
                    volume=qty,
                    order_type='stop-loss',
                    price=round(sl_price, 2)
                )
                if result:
                    self.logger.info(f"Stop Loss colocado exitosamente para {pair}")
            else:
                self.logger.info(f"[PAPER] Stop Loss simulado a ${sl_price:.4f} para {pair}")

        except Exception as e:
            self.logger.warning(f"No se pudo colocar Stop Loss para {pair}: {e}")

    def close_position(self, pair, qty):
        """Cierra una posición vendiendo toda la cantidad."""
        try:
            self.logger.info(f"Cerrando posición: {qty} {pair}")
            return self.execute_trade(pair, "sell", qty)
        except Exception as e:
            self.logger.error(f"Error cerrando posición {pair}: {e}")
            return False
