# dashboard/server.py — KrakenBot
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from utils.kraken_client import KrakenClient

app = Flask(__name__)
CORS(app)

client = KrakenClient()

@app.route('/')
def index():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), 'index.html')

@app.route('/10.4')
def index_10_4():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), 'krakenbot_10_4.html')

@app.route('/10.5')
def index_10_5():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), 'krakenbot_10_5.html')

@app.route('/10.9')
def index_10_9():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), 'krakenbot_10_9.html')

@app.route('/api/status')
def get_status():
    try:
        balance = client.get_balance()
        equity = client.get_total_equity_usd()
        usd = balance.get("ZUSD", balance.get("USD", 0))

        # Posiciones
        pos_list = []
        if client.paper_mode:
            positions = client.get_paper_positions()
            for pair, pos in positions.items():
                ticker = client.get_ticker(pair)
                current = ticker['last'] if ticker else 0
                pnl = (current - pos['avg_price']) * pos['qty']
                pnl_pct = ((current / pos['avg_price']) - 1) if pos['avg_price'] > 0 else 0
                pos_list.append({
                    'symbol': pair,
                    'qty': pos['qty'],
                    'avg_price': pos['avg_price'],
                    'current_price': current,
                    'unrealized_pl': round(pnl, 2),
                    'unrealized_plpc': round(pnl_pct, 4),
                    'market_value': round(current * pos['qty'], 2)
                })

        return jsonify({
            'equity': round(equity, 2),
            'balance': round(usd, 2),
            'buying_power': round(usd, 2),
            'pnl_today': 0,
            'positions': pos_list,
            'mode': 'PAPER' if config.PAPER_MODE else 'LIVE'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders')
def get_orders():
    try:
        order_list = []
        if client.paper_mode:
            orders = client.get_paper_orders(limit=20)
            for o in orders:
                order_list.append({
                    'id': o.get('txid', 'N/A'),
                    'symbol': o.get('pair', 'N/A'),
                    'qty': o.get('volume', 0),
                    'side': o.get('side', 'N/A'),
                    'type': o.get('type', 'market'),
                    'status': o.get('status', 'N/A'),
                    'price': o.get('price', 0),
                })
        return jsonify(order_list)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/prices')
def get_prices():
    try:
        prices = {}
        # Usar TOP_LIQUID_PAIRS de config
        for pair in getattr(config, 'TOP_LIQUID_PAIRS', []):
            ticker = client.get_ticker(pair)
            if ticker:
                prices[pair] = {
                    'last': ticker['last'],
                    'high': ticker['high'],
                    'low': ticker['low'],
                    'volume': ticker['volume']
                }
        return jsonify(prices)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("🐙 KrakenBot Executive Dashboard: http://localhost:5004/10.5")
    app.run(host='0.0.0.0', port=5004)
