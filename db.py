import sqlite3
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class Database:
    def __init__(self):
        self.db_path = os.path.join(os.path.dirname(__file__), 'saham.db')
        self._init_db()

    def _init_db(self):
        with self._conn() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS favorit (ticker TEXT PRIMARY KEY)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS portofolio (
                ticker TEXT PRIMARY KEY, avg_price REAL, lot INTEGER)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS riwayat (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT, jenis TEXT, harga REAL, lot INTEGER, waktu TEXT)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS sinyal_historis (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker      TEXT NOT NULL,
                sinyal      TEXT NOT NULL,
                harga_saat_sinyal  REAL,
                rsi_saat_sinyal    REAL,
                waktu       TEXT NOT NULL
            )''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_sinyal_ticker ON sinyal_historis (ticker)')
            conn.execute('''CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    DEFAULT (datetime('now'))
)''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_users_username ON users (username)')
            conn.execute('''CREATE TABLE IF NOT EXISTS jurnal (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker        TEXT NOT NULL,
                mode          TEXT NOT NULL DEFAULT 'Manual (Custom)',
                harga_entry   REAL NOT NULL,
                target_tp     REAL NOT NULL,
                target_sl     REAL NOT NULL,
                status        TEXT NOT NULL DEFAULT 'Pending⏳',
                waktu         TEXT NOT NULL,
                tenggat_waktu TEXT,
                evaluasi      TEXT DEFAULT '-'
            )''')

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def get_favorit(self) -> list:
        with self._conn() as conn:
            rows = conn.execute('SELECT ticker FROM favorit').fetchall()
            return [r[0] for r in rows]

    def add_favorit(self, ticker: str):
        try:
            with self._conn() as conn:
                conn.execute('INSERT INTO favorit (ticker) VALUES (?)', (ticker,))
        except sqlite3.IntegrityError:
            pass  # already exists

    def remove_favorit(self, ticker: str):
        with self._conn() as conn:
            conn.execute('DELETE FROM favorit WHERE ticker = ?', (ticker,))

    def get_portofolio(self) -> list:
        with self._conn() as conn:
            return conn.execute('SELECT ticker, avg_price, lot FROM portofolio').fetchall()

    def get_porto_by_ticker(self, ticker: str):
        with self._conn() as conn:
            return conn.execute(
                'SELECT ticker, avg_price, lot FROM portofolio WHERE ticker = ?', (ticker,)
            ).fetchone()

    def upsert_porto_beli(self, ticker: str, harga: float, lot: int):
        existing = self.get_porto_by_ticker(ticker)
        with self._conn() as conn:
            if existing:
                old_avg, old_lot = existing[1], existing[2]
                new_lot = old_lot + lot
                new_avg = ((old_avg * old_lot) + (harga * lot)) / new_lot
                conn.execute(
                    'UPDATE portofolio SET avg_price=?, lot=? WHERE ticker=?',
                    (round(new_avg, 2), new_lot, ticker)
                )
            else:
                conn.execute(
                    'INSERT INTO portofolio (ticker, avg_price, lot) VALUES (?,?,?)',
                    (ticker, harga, lot)
                )

    def upsert_porto_jual(self, ticker: str, lot_jual: int):
        existing = self.get_porto_by_ticker(ticker)
        if not existing:
            return
        _, avg, old_lot = existing
        new_lot = old_lot - lot_jual
        with self._conn() as conn:
            if new_lot <= 0:
                conn.execute('DELETE FROM portofolio WHERE ticker = ?', (ticker,))
            else:
                conn.execute(
                    'UPDATE portofolio SET lot=? WHERE ticker=?', (new_lot, ticker)
                )

    def hapus_porto(self, ticker: str):
        with self._conn() as conn:
            conn.execute('DELETE FROM portofolio WHERE ticker = ?', (ticker,))

    def hapus_porto_dan_riwayat(self, ticker: str):
        with self._conn() as conn:
            conn.execute('DELETE FROM portofolio WHERE ticker = ?', (ticker,))
            conn.execute('DELETE FROM riwayat WHERE ticker = ?', (ticker,))

    def get_riwayat(self, limit: int = 50) -> list:
        with self._conn() as conn:
            return conn.execute(
                'SELECT ticker, jenis, harga, lot, waktu FROM riwayat ORDER BY id DESC LIMIT ?',
                (limit,)
            ).fetchall()

    def tambah_riwayat(self, ticker: str, jenis: str, harga: float, lot: int):
        waktu = datetime.now().strftime('%d %b %Y %H:%M WIB')
        with self._conn() as conn:
            conn.execute(
                'INSERT INTO riwayat (ticker, jenis, harga, lot, waktu) VALUES (?,?,?,?,?)',
                (ticker, jenis, harga, lot, waktu)
            )

    def tambah_sinyal(self, ticker: str, sinyal: str, harga: float, rsi: float):
        """Records a signal for backtesting purposes."""
        waktu = datetime.now().strftime('%Y-%m-%d %H:%M')
        with self._conn() as conn:
            conn.execute(
                '''INSERT INTO sinyal_historis (ticker, sinyal, harga_saat_sinyal, rsi_saat_sinyal, waktu)
                   VALUES (?,?,?,?,?)''',
                (ticker, sinyal, harga, rsi, waktu)
            )

    def get_sinyal_historis(self, ticker: str = None, limit: int = 100) -> list:
        """Retrieves signal history for backtesting."""
        with self._conn() as conn:
            if ticker:
                return conn.execute(
                    '''SELECT ticker, sinyal, harga_saat_sinyal, rsi_saat_sinyal, waktu
                       FROM sinyal_historis WHERE ticker = ?
                       ORDER BY id DESC LIMIT ?''',
                    (ticker, limit)
                ).fetchall()
            else:
                return conn.execute(
                    '''SELECT ticker, sinyal, harga_saat_sinyal, rsi_saat_sinyal, waktu
                       FROM sinyal_historis ORDER BY id DESC LIMIT ?''',
                    (limit,)
                ).fetchall()


    def get_user_by_id(self, user_id: int):
        with self._conn() as conn:
            return conn.execute(
                'SELECT id, username, password_hash FROM users WHERE id = ?', (user_id,)
            ).fetchone()

    def get_user_by_username(self, username: str):
        with self._conn() as conn:
            return conn.execute(
                'SELECT id, username, password_hash FROM users WHERE username = ?', (username,)
            ).fetchone()

    def create_user(self, username: str, password_hash: str) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                'INSERT INTO users (username, password_hash) VALUES (?, ?)',
                (username, password_hash)
            )
            return cur.lastrowid


    # ── Jurnal Evaluasi (Paper Trading) ──────────────────────────────────

    def get_jurnal_all(self) -> list:
        with self._conn() as conn:
            return conn.execute(
                '''SELECT id, ticker, mode, harga_entry, target_tp, target_sl,
                          status, waktu, tenggat_waktu, evaluasi
                   FROM jurnal ORDER BY id DESC'''
            ).fetchall()

    def tambah_jurnal(self, ticker: str, mode: str, entry: float, tp: float,
                      sl: float, waktu: str, tenggat: str):
        with self._conn() as conn:
            conn.execute(
                '''INSERT INTO jurnal
                   (ticker, mode, harga_entry, target_tp, target_sl, status, waktu, tenggat_waktu, evaluasi)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (ticker, mode, entry, tp, sl, 'Pending⏳', waktu, tenggat, '-')
            )

    def update_jurnal_status(self, j_id: int, status: str, evaluasi: str):
        with self._conn() as conn:
            conn.execute(
                'UPDATE jurnal SET status = ?, evaluasi = ? WHERE id = ?',
                (status, evaluasi, j_id)
            )

    def hapus_jurnal(self, j_id: int):
        with self._conn() as conn:
            conn.execute('DELETE FROM jurnal WHERE id = ?', (j_id,))


db = Database()
