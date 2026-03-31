import os
import json
import threading
import logging

logger = logging.getLogger(__name__)


def _jk_to_twelvedata(ticker: str) -> str:
    """Convert BBCA.JK -> BBCA:IDX"""
    return ticker.replace('.JK', ':IDX')


def _twelvedata_to_jk(symbol: str) -> str:
    """Convert BBCA:IDX -> BBCA.JK"""
    return symbol.replace(':IDX', '.JK')


class TwelveDataWebSocket:
    """
    Background WebSocket client for Twelve Data real-time prices.
    Writes received prices to cache with 120s TTL.
    Runs as a daemon thread — does NOT block Flask.
    """

    def __init__(self, tickers: list, cache_instance):
        self.tickers = tickers
        self.cache = cache_instance
        self.api_key = os.getenv('TWELVE_DATA_API_KEY')
        self._ws = None
        self._thread = None
        self._running = False

    def _on_message(self, ws, message):
        try:
            data = json.loads(message)
            if data.get('event') == 'price':
                symbol = data.get('symbol', '')
                price = data.get('price')
                if symbol and price:
                    ticker_jk = _twelvedata_to_jk(symbol)
                    self.cache.set(f'ws_price:{ticker_jk}', float(price), ttl_seconds=120)
        except Exception as e:
            logger.warning("WS message parse error: %s", e)

    def _on_error(self, ws, error):
        logger.error("TwelveData WS error: %s", error)

    def _on_close(self, ws, code, msg):
        logger.warning("TwelveData WS closed (code=%s). Reconnecting in 10s...", code)
        if self._running:
            threading.Timer(10.0, self.start).start()

    def _on_open(self, ws):
        symbols = [_jk_to_twelvedata(t) for t in self.tickers]
        # Twelve Data free: 8 symbols max. Batch if needed.
        # Subscribe in chunks of 8 for free tier
        chunk_size = int(os.getenv('TWELVE_DATA_WS_CHUNK', '8'))
        for i in range(0, len(symbols), chunk_size):
            chunk = symbols[i:i + chunk_size]
            ws.send(json.dumps({
                'action': 'subscribe',
                'params': {'symbols': ','.join(chunk)}
            }))
        logger.info("TwelveData WS subscribed to %d symbols", len(symbols))

    def start(self):
        if not self.api_key:
            logger.info("TWELVE_DATA_API_KEY not set — WebSocket disabled")
            return
        try:
            import websocket
        except ImportError:
            logger.warning("websocket-client not installed. Run: pip install websocket-client")
            return

        self._running = True
        url = f"wss://ws.twelvedata.com/v1/quotes/price?apikey={self.api_key}"
        self._ws = websocket.WebSocketApp(
            url,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
            on_open=self._on_open
        )
        self._thread = threading.Thread(
            target=self._ws.run_forever,
            kwargs={'ping_interval': 30, 'ping_timeout': 10},
            daemon=True,
            name="TwelveDataWS"
        )
        self._thread.start()
        logger.info("TwelveData WebSocket thread started")

    def stop(self):
        self._running = False
        if self._ws:
            self._ws.close()

    def get_live_price(self, ticker_jk: str):
        """Read live price from cache. Returns None if no WS data yet."""
        return self.cache.get(f'ws_price:{ticker_jk}')
