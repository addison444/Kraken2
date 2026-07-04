import logging
from utils.db_manager import DBManager

class PerformanceAgent:
    """Agente de auto-optimización del bot."""

    def __init__(self, db_manager: DBManager, kraken_client=None):
        self.client = kraken_client
        self.db_manager = db_manager
        self.logger = logging.getLogger("PerformanceAgent")

    def analyze_performance(self):
        """Analiza la historia de trades y ajusta los parámetros del bot."""
        self.logger.info("Iniciando análisis de auto-optimización...")
        trades = self.db_manager.get_recent_trades(limit=100)

        if not trades:
            self.logger.info("No hay suficiente historial para optimizar aún.")
            return

        total_trades = len(trades)
        wins = len([t for t in trades if t['pnl'] > 0])
        losses = len([t for t in trades if t['pnl'] < 0])
        total_pnl = sum(t['pnl'] for t in trades)
        win_rate = wins / total_trades if total_trades > 0 else 0

        self.logger.info(f"📊 Análisis: {total_trades} trades | Win Rate: {win_rate*100:.1f}% | PnL Total: ${total_pnl:.2f}")

        # Lógica de Auto-Mejora
        if win_rate < 0.45:
            self.logger.warning("Win Rate bajo. Incrementando exigencia de señales.")
            self.db_manager.set_config("min_confluences", 5)
            self.db_manager.set_config("risk_multiplier", 0.7)
        elif win_rate > 0.60:
            self.logger.info("Desempeño excelente. Capturando más oportunidades.")
            self.db_manager.set_config("min_confluences", 4)
            self.db_manager.set_config("risk_multiplier", 1.2)
        else:
            self.db_manager.set_config("min_confluences", 4)
            self.db_manager.set_config("risk_multiplier", 1.0)

        self.logger.info("Parámetros de auto-mejora actualizados.")
