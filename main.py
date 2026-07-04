# main.py — KrakenBot (ALL CRYPTO PAIRS)
import logging
import time
import os
from datetime import datetime
import pytz
import config

from agents.risk_manager import RiskManager
from agents.technical_analyst import TechnicalAnalyst
from agents.executor import Executor
from agents.sentiment_agent import SentimentAgent
from agents.watchlist_manager import WatchlistManager
from agents.performance_agent import PerformanceAgent
from utils.db_manager import DBManager
from utils.kraken_client import KrakenClient

# Configurar logging
log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, f"bot_{datetime.now().strftime('%Y%m%d')}.log")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("Kraken2")

ET = pytz.timezone("US/Eastern")

# Rate limiting para la API de Kraken
API_CALL_DELAY = 3  # Segundos entre llamadas a la API (Kraken limita a ~15 calls/min)


def process_pair(pair, tech_analyst, risk_manager, executor, sentiment_agent, db_manager, client):
    """Procesa un par de trading: analiza, evalúa riesgo, ejecuta."""
    try:
        # 1. Análisis Técnico
        tech_result = tech_analyst.analyze(pair)
        current_price = tech_result.get("entry")
        
        # Actualizar simulador (Paper Mode) con el precio actual para Trailing Stops
        if client.paper_mode and current_price:
            client.update_paper_positions({pair: current_price})

        signal = tech_result.get("signal", "NO TRADE")

        if signal != "NO TRADE":
            logger.info("=" * 50)
            logger.info(f"🔔 SIGNAL DETECTED — {pair}")
            logger.info(f"   Operación: {signal}")
            logger.info(f"   Razones: {', '.join(tech_result.get('reasons', []))}")
            logger.info(f"   Precio: ${tech_result.get('entry', 0):.4f}")
            logger.info(f"   RSI: {tech_result.get('rsi', 50):.1f}")
            logger.info("=" * 50)

        if signal == "BUY":
            current_price = tech_result.get("entry")
            atr = tech_result.get("atr", 0)
            adx = tech_result.get("adx", 0)
            if not current_price:
                return

            approved, qty = risk_manager.evaluate_trade(pair, current_price, atr=atr, adx=adx)
            if approved and qty > 0:
                success = executor.execute_trade(pair, "buy", qty)
                if success and db_manager:
                    db_manager.log_trade(
                        pair, "BUY", current_price, qty,
                        tech_result.get('confidence', 0),
                        tech_result.get('reasons', []),
                        tech_result.get('market_state', 'Unknown'),
                        {"rsi": tech_result.get('rsi')}
                    )

        elif signal == "SELL":
            current_price = tech_result.get("entry")
            if not current_price:
                return

            if client.paper_mode:
                positions = client.get_paper_positions()
                if pair in positions and positions[pair]["qty"] > 0:
                    qty = positions[pair]["qty"]
                    success = executor.execute_trade(pair, "sell", qty)
                    if success and db_manager:
                        open_trades = db_manager.get_open_trades()
                        open_trade = next((t for t in open_trades if t['symbol'] == pair), None)
                        if open_trade:
                            realized_pnl = (current_price - open_trade['price']) * qty
                            db_manager.update_trade_pnl(open_trade['id'], realized_pnl)
                            logger.info(f"Closed trade for {pair} in DB. Realized PnL: ${realized_pnl:.2f}")
                        else:
                            db_manager.log_trade(
                                pair, "SELL", current_price, qty,
                                tech_result.get('confidence', 0),
                                tech_result.get('reasons', []),
                                tech_result.get('market_state', 'Unknown'),
                                {"rsi": tech_result.get('rsi')}
                            )

    except Exception as e:
        logger.error(f"Error procesando {pair}: {e}")


def main():
    mode_label = "📝 PAPER TRADING" if config.PAPER_MODE else "🔴 LIVE TRADING"

    logger.info("=" * 60)
    logger.info(f"  🐙 KRAKEN2 v5.30 — {mode_label}")
    logger.info(f"  Estrategia: MACD 15m Scalper + EMA 200")
    logger.info(f"  Estado: Operando 24/7")
    logger.info(f"  Riesgo por trade: {config.MAX_RISK_PER_TRADE*100:.0f}%")
    logger.info(f"  Apalancamiento: x{config.LEVERAGE_FACTOR}")
    logger.info(f"  Intervalo de escaneo: {config.SCAN_INTERVAL}s")
    logger.info("=" * 60)

    # Iniciar cliente de Kraken
    client = KrakenClient()

    # Test de conexión
    if not client.test_connection():
        logger.error("No se pudo conectar a Kraken. Abortando.")
        return

    # Balance inicial
    balance = client.get_balance()
    equity = client.get_total_equity_usd()
    logger.info(f"💰 Balance USD: ${balance.get('ZUSD', balance.get('USD', 0)):.2f}")
    logger.info(f"💰 Equity Total: ${equity:.2f}")

    # Iniciar módulos
    db_manager = DBManager()
    tech_analyst = TechnicalAnalyst(client, db_manager=db_manager)
    risk_manager = RiskManager(client, db_manager=db_manager)
    executor = Executor(client)
    sentiment_agent = SentimentAgent(None)
    performance_agent = PerformanceAgent(db_manager, kraken_client=client)
    watchlist_manager = WatchlistManager(client)

    # Cargar watchlist inicial
    watchlist = watchlist_manager.get_watchlist()
    logger.info(f"🐙 {len(watchlist)} pares crypto cargados para operar")

    scan_interval = config.SCAN_INTERVAL
    reconnect_attempts = 0
    max_reconnect = 5
    cycle_count = 0

    try:
        while True:
            cycle_count += 1
            now_et = datetime.now(ET)

            # Refrescar watchlist (cada hora automáticamente)
            watchlist = watchlist_manager.get_watchlist()

            logger.info(f"\n{'═' * 60}")
            logger.info(f"🔄 Ciclo #{cycle_count} — {now_et.strftime('%Y-%m-%d %H:%M:%S ET')}")
            logger.info(f"   Escaneando {len(watchlist)} pares crypto...")
            logger.info(f"{'═' * 60}")

            signals_found = 0
            pairs_scanned = 0

            for pair in watchlist:
                try:
                    process_pair(pair, tech_analyst, risk_manager, executor, sentiment_agent, db_manager, client)
                    pairs_scanned += 1

                    # Rate limiting — Kraken tiene límites estrictos
                    time.sleep(API_CALL_DELAY)

                except Exception as e:
                    logger.error(f"Error en {pair}: {e}")
                    time.sleep(API_CALL_DELAY)

            # Auto-optimización
            performance_agent.analyze_performance()

            # Resumen de portafolio
            try:
                equity = client.get_total_equity_usd()
                balance = client.get_balance()
                usd = balance.get("ZUSD", balance.get("USD", 0))

                if client.paper_mode:
                    positions = client.get_paper_positions()
                    logger.info(f"\n📊 [PAPER] Equity: ${equity:.2f} | USD: ${usd:.2f} | Posiciones: {len(positions)}")
                    if positions:
                        batch_prices = client.get_tickers_batch(list(positions.keys()))
                        for pair, pos in positions.items():
                            current_price = batch_prices.get(pair, {}).get('last')
                            if current_price is None:
                                ticker = client.get_ticker(pair)
                                current_price = ticker['last'] if ticker else 0
                            pnl = (current_price - pos['avg_price']) * pos['qty']
                            logger.info(f"   📈 {pair}: {pos['qty']:.6f} @ ${pos['avg_price']:.2f} → ${current_price:.2f} (PnL: ${pnl:.2f})")
                else:
                    logger.info(f"\n📊 Equity: ${equity:.2f} | USD: ${usd:.2f}")
            except:
                pass

            estimated_time = len(watchlist) * API_CALL_DELAY
            logger.info(f"\n✅ Ciclo #{cycle_count} completado ({pairs_scanned} pares escaneados)")
            logger.info(f"⏳ Próximo ciclo en {scan_interval}s (cada ciclo dura ~{estimated_time//60}min)...")
            reconnect_attempts = 0
            time.sleep(scan_interval)

    except KeyboardInterrupt:
        logger.info("🛑 Bot detenido manualmente por el usuario.")
    except Exception as e:
        logger.error(f"Error crítico: {e}")
        reconnect_attempts += 1
        if reconnect_attempts < max_reconnect:
            logger.info(f"Reintentando en 30s... (Intento {reconnect_attempts}/{max_reconnect})")
            time.sleep(30)
            main()
        else:
            logger.error("Se alcanzó el máximo de reintentos. Bot detenido.")


if __name__ == "__main__":
    main()
