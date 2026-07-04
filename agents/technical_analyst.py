# agents/technical_analyst.py — KrakenBot (ALPHA ENGINE)
import pandas as pd
import numpy as np
import logging

class TechnicalAnalyst:
    def __init__(self, kraken_client, db_manager=None):
        self.client = kraken_client
        self.db = db_manager
        self.logger = logging.getLogger("TechnicalAnalyst")

    def _calc_indicators(self, df):
        df = df.copy()
        
        # 1. ATR (14)
        high_low = df['high'] - df['low']
        high_close = np.abs(df['high'] - df['close'].shift())
        low_close = np.abs(df['low'] - df['close'].shift())
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        tr = ranges.max(axis=1)
        df['ATR'] = tr.rolling(14).mean()
        
        # 2. Keltner Channels (Center=EMA 20, Bands = EMA 20 +/- 2*ATR)
        df['kc_mid'] = df['close'].ewm(span=20, adjust=False).mean()
        df['kc_u'] = df['kc_mid'] + (2 * df['ATR'])
        df['kc_l'] = df['kc_mid'] - (2 * df['ATR'])
        
        # 3. ADX (14) for Trend Strength
        plus_dm = df['high'].diff()
        minus_dm = df['low'].diff()
        plus_dm = plus_dm.clip(lower=0)
        minus_dm = (-minus_dm).clip(lower=0)
        
        atr_14 = df['ATR']
        plus_di = 100 * (plus_dm.rolling(14).mean() / (atr_14 + 1e-10))
        minus_di = 100 * (minus_dm.rolling(14).mean() / (atr_14 + 1e-10))
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
        df['ADX'] = dx.rolling(14).mean()
        
        return df

    def analyze(self, pair):
        try:
            # Temporalidad de Operación (15 Minutos)
            interval = 15 
            df = self.client.get_ohlc(pair, interval=interval)
            if df is None or len(df) < 50:
                return {"signal": "NO TRADE"}

            df = self._calc_indicators(df)
            current = df.iloc[-1]
            prev = df.iloc[-2]
            
            signal = "NO TRADE"
            reasons = []
            
            # --- ESTRATEGIA RUPTURAS DE VOLATILIDAD (KELTNER + ADX) ---
            
            # Condición de COMPRA: Cierre rompe por encima del canal superior con tendencia fuerte (ADX > 20)
            kc_breakout_buy = (current['close'] > current['kc_u']) and (current['ADX'] > 20)
            
            # Condición de VENTA: Cierre cae por debajo del canal medio (EMA 20)
            kc_breakout_sell = (current['close'] < current['kc_mid'])
            
            if kc_breakout_buy:
                signal = "BUY"
                reasons = [
                    "Price breakout above Upper Keltner Channel",
                    f"Close: ${current['close']:.4f} (KC Upper: ${current['kc_u']:.4f})",
                    f"ADX Trend Strength: {current['ADX']:.1f} (> 25)"
                ]
            elif kc_breakout_sell:
                signal = "SELL"
                reasons = [
                    "Price crossed below Keltner Channel Midline (EMA 20)",
                    f"Close: ${current['close']:.4f} (KC Mid: ${current['kc_mid']:.4f})"
                ]

            return {
                "pair": pair,
                "signal": signal,
                "entry": current['close'],
                "atr": current['ATR'],
                "adx": current['ADX'],
                "reasons": reasons,
                "confidence": 0.85 if signal != "NO TRADE" else 0
            }

        except Exception as e:
            self.logger.error(f"Error en Alpha Engine: {e}")
            return {"signal": "NO TRADE"}
