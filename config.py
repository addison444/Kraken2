# config.py — KrakenBot ALPHA (MAX AGGRESSION)
# ==========================================
# CREDENCIALES
# ==========================================
import os

def load_env_variables():
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    parts = line.split("=", 1)
                    if len(parts) == 2:
                        os.environ[parts[0].strip()] = parts[1].strip().strip('"').strip("'")

load_env_variables()

MAX_GLOBAL_MODE = os.getenv("MAX_GLOBAL_MODE", "paper").lower()
PAPER_MODE = (MAX_GLOBAL_MODE == "paper")

KRAKEN_API_KEY = os.getenv("KRAKEN_API_KEY", "RXzjI0k+uhXLf5ieH8lud9bKBR2C0oeyg81q+lJbgcsde3NerI7Y4Jx+")
KRAKEN_API_SECRET = os.getenv("KRAKEN_API_SECRET", "ifBb/v8pgaiukbJy89Es3pWhyzwNw1CV7elwXLlmNGorszYSwf307adawzu7nSmFeSuLRAdXtt3a9vB6wBxQ1A==")
CMC_API_KEY = os.getenv("CMC_API_KEY", "9f1ced5f76b54dfeacb89fd22031e63d")

INITIAL_CAPITAL = 2000.0  # Reset general
MAX_CAPITAL_PER_DAY = 500.0  # Límite de gasto diario (25% del capital)
# ==========================================
# CONFIGURACIÓN DE RIESGO OPTIMIZADA
# ==========================================
MAX_RISK_PER_TRADE = 0.02   # 2% de la cuenta por trade (Optimizado)
LEVERAGE_FACTOR = 5        # Apalancamiento X5 (MODO AGRESIVO)
TRAILING_STOP_PCT = 0.03    # 3% Stop Loss (PROTECCIÓN)
RSI_OVERSOLD = 35
RSI_OVERBOUGHT = 70

# Activos para máxima volatilidad y ganancia rápida (20 pares líquidos)
TOP_LIQUID_PAIRS = [
    "XXBTZUSD", "XETHZUSD", "SOLUSD", "XDGUSD", "LINKUSD", 
    "SUIUSD", "PEPEUSD", "RENDERUSD", "TAOUSD", "ADAUSD", 
    "XRPUSD", "DOTUSD", "AVAXUSD", "SHIBUSD", "LTCUSD", 
    "NEARUSD", "UNIUSD", "FETUSD", "FILUSD", "APTUSD"
]

# PARÁMETROS DE ESCALPING AVANZADO (PRODUCCIÓN RÁPIDA 60% MENSUAL PROMEDIO)
USE_TAKE_PROFIT = True
TAKE_PROFIT_PCT = 0.015        # 1.5% Objetivo de Ganancia rápida por impulso
USE_TRAILING_STOP = True
TRAILING_STOP_PCT = 0.01       # 1.0% Stop Loss dinámico ajustado
MAX_HOLD_TIME_SECONDS = 1800   # 30 Minutos de tiempo máximo de retención (evita trades atrapados)
SCAN_INTERVAL = 60

