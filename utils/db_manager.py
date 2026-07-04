import sqlite3
import os
from datetime import datetime

class DBManager:
    def __init__(self, db_path="kraken_trading_history.db"):
        self.db_path = db_path
        self._init_db()

    def conn_factory(self):
        """Devuelve una conexión nueva para ser usada con 'with'."""
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    timestamp DATETIME,
                    side TEXT,
                    price REAL,
                    qty REAL,
                    confidence REAL,
                    reasons TEXT,
                    market_state TEXT,
                    indicators JSON,
                    pnl REAL DEFAULT 0,
                    status TEXT DEFAULT 'OPEN',
                    order_id TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS bot_config (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    updated_at DATETIME
                )
            ''')
            conn.commit()

    def log_trade(self, symbol, side, price, qty, confidence, reasons, market_state, indicators, order_id=None):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO trades (symbol, timestamp, side, price, qty, confidence, reasons, market_state, indicators, order_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (symbol, datetime.now(), side, price, qty, confidence,
                  ",".join(reasons) if isinstance(reasons, list) else str(reasons),
                  market_state, str(indicators), order_id))
            conn.commit()
            return cursor.lastrowid

    def update_trade_pnl(self, trade_id, pnl):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE trades SET pnl = ?, status = "CLOSED" WHERE id = ?', (pnl, trade_id))
            conn.commit()

    def get_recent_trades(self, limit=50):
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM trades WHERE status = "CLOSED" ORDER BY timestamp DESC LIMIT ?', (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_open_trades(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM trades WHERE status = "OPEN" ORDER BY timestamp DESC')
            return [dict(row) for row in cursor.fetchall()]

    def set_config(self, key, value):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO bot_config (key, value, updated_at)
                VALUES (?, ?, ?)
            ''', (key, str(value), datetime.now()))
            conn.commit()

    def get_config(self, key, default=None):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT value FROM bot_config WHERE key = ?', (key,))
            row = cursor.fetchone()
            return row[0] if row else default
