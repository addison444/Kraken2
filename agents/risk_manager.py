# agents/risk_manager.py — KrakenBot (PRO RISK CONTROL)
import logging
import config

class RiskManager:
    def __init__(self, kraken_client, db_manager=None):
        self.client = kraken_client
        self.db = db_manager
        self.logger = logging.getLogger("RiskManager")

    def evaluate_trade(self, pair, current_price, atr=0, adx=0):
        """Gestión de riesgo profesional basada en volatilidad (ATR), ADX dinámico y prevención de duplicados."""
        try:
            # 1. Evitar duplicar posiciones en el mismo activo
            try:
                open_positions = self.client.get_open_positions()
                is_open = pair in open_positions if self.client.paper_mode else any(pos.get('pair') == pair for pos in open_positions.values())
                if is_open:
                    self.logger.warning(f"⚠️ Compra de {pair} omitida: Ya existe una posición abierta para este activo.")
                    return False, 0
            except Exception as e:
                self.logger.error(f"Error comprobando posiciones abiertas: {e}")

            equity = self.client.get_total_equity_usd()
            
            # 2. Calcular Stop Loss basado en ATR (Estándar Pro: 2x ATR)
            # Si no hay ATR, usamos el fallback del config (8%)
            if atr > 0:
                sl_distance = atr * 2
                sl_pct = (sl_distance / current_price)
            else:
                sl_pct = config.TRAILING_STOP_PCT
            
            # 3. Limitamos el SL para no ser suicidas (máximo 12%)
            sl_pct = min(sl_pct, 0.12)
            
            # 4. Cálculo de Tamaño de Posición (Basado en Config)
            # Usamos el porcentaje de asignación definido por el usuario
            qty = (equity * config.MAX_RISK_PER_TRADE) / current_price
            
            # Asset Exposure Cap: max 10% of portfolio value (equity) per asset
            max_qty_by_cap = (equity * 0.10) / current_price
            qty = min(qty, max_qty_by_cap)
            
            # 5. Aplicar Apalancamiento Dinámico según fuerza de tendencia (ADX)
            if adx > 0:
                if adx < 20:
                    current_leverage = 2.0
                elif adx < 30:
                    current_leverage = 3.0
                else:
                    current_leverage = float(config.LEVERAGE_FACTOR)
            else:
                current_leverage = float(config.LEVERAGE_FACTOR)

            self.logger.info(f"⚡ Apalancamiento Dinámico asignado: x{current_leverage} (ADX: {adx:.1f})")
            max_qty = (equity * current_leverage) / current_price
            qty = min(qty, max_qty)

            cost = qty * current_price
            
            # Enforce daily spending limit of 40% (config.MAX_CAPITAL_PER_DAY = 2000.0)
            max_daily_spend = getattr(config, 'MAX_CAPITAL_PER_DAY', 2000.0)
            daily_spent = 0.0
            if self.db:
                try:
                    with self.db.conn_factory() as conn:
                        cursor = conn.cursor()
                        cursor.execute("SELECT SUM(price * qty) FROM trades WHERE side = 'BUY' AND date(timestamp) = date('now')")
                        row = cursor.fetchone()
                        if row and row[0]:
                            daily_spent = float(row[0])
                except Exception as e:
                    self.logger.error(f"Error querying daily spent: {e}")
            
            if daily_spent + cost > max_daily_spend:
                self.logger.warning(f"⚠️ Compra de {pair} omitida: Superaría el límite diario de ${max_daily_spend:.2f} (Gastado hoy: ${daily_spent:.2f}, Costo orden: ${cost:.2f})")
                return False, 0

            # 5. Verificaciones Finales
            min_size = self.client.get_min_order_size(pair)
            if qty < min_size:
                return False, 0

            self.logger.info(f"📊 RISK: {pair} | SL: {sl_pct*100:.1f}% | Qty: {qty:.6f} | Allocation: {config.MAX_RISK_PER_TRADE*100:.0f}%")
            
            return True, qty

        except Exception as e:
            self.logger.error(f"Error en RiskManager Pro: {e}")
            return False, 0
