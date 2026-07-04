import logging
from datetime import datetime

class SentimentAgent:
    """Agente de análisis de sentimiento."""

    def __init__(self, search_tool=None):
        self.search_tool = search_tool
        self.logger = logging.getLogger("SentimentAgent")

        self.high_impact_events_hours = [
            14,  # 2:00 PM ET (Ej. FOMC)
            8    # 8:30 AM ET (Ej. CPI / NFP)
        ]

    def check_macro_calendar(self):
        """Verifica si estamos en la ventana de un evento macro."""
        now = datetime.now()
        if now.hour in self.high_impact_events_hours and now.minute <= 15:
            self.logger.warning("⚠️ ALERTA MACRO: Evento de alto impacto detectado cerca de esta hora.")
            return True
        return False

    def analyze_sentiment(self, symbol):
        self.logger.info(f"Escaneando sentimiento para {symbol}...")
        try:
            macro_risk = self.check_macro_calendar()
            sentiment_score = 0.8  # Placeholder — en producción conectar a API de noticias
            return {
                "sentiment_score": sentiment_score,
                "macro_risk": macro_risk,
                "sentiment_label": "Bullish" if sentiment_score > 0.6 else "Bearish" if sentiment_score < 0.4 else "Neutral"
            }
        except Exception as e:
            self.logger.error(f"Error analizando sentimiento: {e}")
            return {"sentiment_score": 0.5, "macro_risk": False, "sentiment_label": "Neutral"}
