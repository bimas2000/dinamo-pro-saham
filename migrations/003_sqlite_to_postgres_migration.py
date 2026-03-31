"""
One-time migration script: SQLite saham.db -> PostgreSQL.
Run once before decommissioning saham.db.
Usage: DATABASE_URL=postgresql://... python migrations/003_sqlite_to_postgres_migration.py
"""
import sqlite3
import os
import sys


def migrate():
    try:
        import psycopg2
    except ImportError:
        print("ERROR: psycopg2 not installed. Run: pip install psycopg2-binary")
        sys.exit(1)

    sqlite_path = os.path.join(os.path.dirname(__file__), '..', 'saham.db')
    pg_url = os.environ.get('DATABASE_URL')
    if not pg_url:
        print("ERROR: DATABASE_URL environment variable not set")
        sys.exit(1)

    print(f"Connecting to SQLite: {sqlite_path}")
    sq = sqlite3.connect(sqlite_path)
    pg = psycopg2.connect(pg_url)
    pg_cur = pg.cursor()

    # Migrate favorit
    favorit = sq.execute('SELECT ticker FROM favorit').fetchall()
    for (ticker,) in favorit:
        pg_cur.execute(
            'INSERT INTO favorit (ticker) VALUES (%s) ON CONFLICT DO NOTHING', (ticker,)
        )
    print(f"Migrated {len(favorit)} favorit rows")

    # Migrate portofolio
    porto = sq.execute('SELECT ticker, avg_price, lot FROM portofolio').fetchall()
    for row in porto:
        pg_cur.execute(
            '''INSERT INTO portofolio (ticker, avg_price, lot)
               VALUES (%s, %s, %s) ON CONFLICT (ticker) DO UPDATE
               SET avg_price=EXCLUDED.avg_price, lot=EXCLUDED.lot''',
            row
        )
    print(f"Migrated {len(porto)} portofolio rows")

    # Migrate riwayat
    riwayat = sq.execute('SELECT ticker, jenis, harga, lot, waktu FROM riwayat ORDER BY id').fetchall()
    for row in riwayat:
        pg_cur.execute(
            'INSERT INTO riwayat (ticker, jenis, harga, lot, waktu) VALUES (%s, %s, %s, %s, %s)',
            row
        )
    print(f"Migrated {len(riwayat)} riwayat rows")

    pg.commit()
    pg_cur.close()
    sq.close()
    pg.close()
    print("Migration complete.")


if __name__ == '__main__':
    migrate()
