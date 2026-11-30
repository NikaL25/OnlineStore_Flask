"""
Safe, idempotent data migration script: SQLite (instance/database.sqlite3) -> Neon PostgreSQL.
Preserves original IDs, Foreign Key relationships, password hashes, booleans, datetimes, and floats,
synchronizes PostgreSQL sequences, and verifies data integrity and sequence auto-increment.
"""
import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.config import normalize_database_url  # noqa: E402

load_dotenv(BASE_DIR / '.env.local')
load_dotenv(BASE_DIR / '.env', override=True)

SQLITE_PATH = BASE_DIR / 'instance' / 'database.sqlite3'
REPORT_PATH = BASE_DIR / 'scripts' / 'neon_migration_report.json'


def parse_datetime(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    for fmt in ('%Y-%m-%d %H:%M:%S.%f', '%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S.%f', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(str(val), fmt)
        except ValueError:
            continue
    raise ValueError(f'Unable to parse datetime: {val!r}')


def parse_bool(val):
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    return bool(int(val))


def fetch_sqlite_data(sqlite_file: Path) -> dict:
    if not sqlite_file.exists():
        raise FileNotFoundError(f'SQLite database not found at {sqlite_file}')

    uri = f"file:{sqlite_file.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    data = {}
    for table in ('customer', 'product', 'cart', 'order'):
        cur.execute(f'SELECT * FROM "{table}" ORDER BY id ASC')
        data[table] = [dict(row) for row in cur.fetchall()]

    conn.close()
    return data


def migrate_data():
    raw_pg_url = os.environ.get('DATABASE_URL_UNPOOLED') or os.environ.get('DATABASE_URL')
    pg_url = normalize_database_url(raw_pg_url)
    if not pg_url or not pg_url.startswith('postgresql'):
        raise RuntimeError(
            'DATABASE_URL / DATABASE_URL_UNPOOLED must be set to a valid PostgreSQL connection string.'
        )

    print(f'[1/5] Reading source data from SQLite (read-only): {SQLITE_PATH}')
    sqlite_data = fetch_sqlite_data(SQLITE_PATH)
    source_counts = {t: len(rows) for t, rows in sqlite_data.items()}
    print(f'      Source row counts: {source_counts}')

    engine = create_engine(pg_url, pool_pre_ping=True)

    print('[2/5] Migrating rows to Neon PostgreSQL in FK topological order (customer -> product -> cart -> order)...')
    with engine.begin() as conn:
        # 1. customer
        for row in sqlite_data['customer']:
            conn.execute(
                text("""
                    INSERT INTO customer (id, email, username, password_hash, date_joined)
                    VALUES (:id, :email, :username, :password_hash, :date_joined)
                    ON CONFLICT (id) DO UPDATE SET
                        email = EXCLUDED.email,
                        username = EXCLUDED.username,
                        password_hash = EXCLUDED.password_hash,
                        date_joined = EXCLUDED.date_joined
                """),
                {
                    'id': int(row['id']),
                    'email': row['email'],
                    'username': row['username'],
                    'password_hash': row['password_hash'],
                    'date_joined': parse_datetime(row['date_joined']),
                },
            )

        # 2. product
        for row in sqlite_data['product']:
            conn.execute(
                text("""
                    INSERT INTO product (
                        id, product_name, current_price, previous_price,
                        in_stock, product_picture, flash_sale, date_added
                    )
                    VALUES (
                        :id, :product_name, :current_price, :previous_price,
                        :in_stock, :product_picture, :flash_sale, :date_added
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        product_name = EXCLUDED.product_name,
                        current_price = EXCLUDED.current_price,
                        previous_price = EXCLUDED.previous_price,
                        in_stock = EXCLUDED.in_stock,
                        product_picture = EXCLUDED.product_picture,
                        flash_sale = EXCLUDED.flash_sale,
                        date_added = EXCLUDED.date_added
                """),
                {
                    'id': int(row['id']),
                    'product_name': row['product_name'],
                    'current_price': float(row['current_price']),
                    'previous_price': float(row['previous_price']),
                    'in_stock': int(row['in_stock']),
                    'product_picture': row['product_picture'],
                    'flash_sale': parse_bool(row['flash_sale']),
                    'date_added': parse_datetime(row['date_added']),
                },
            )

        # 3. cart
        for row in sqlite_data['cart']:
            conn.execute(
                text("""
                    INSERT INTO cart (id, quantity, customer_link, product_link)
                    VALUES (:id, :quantity, :customer_link, :product_link)
                    ON CONFLICT (id) DO UPDATE SET
                        quantity = EXCLUDED.quantity,
                        customer_link = EXCLUDED.customer_link,
                        product_link = EXCLUDED.product_link
                """),
                {
                    'id': int(row['id']),
                    'quantity': int(row['quantity']),
                    'customer_link': int(row['customer_link']),
                    'product_link': int(row['product_link']),
                },
            )

        # 4. order
        for row in sqlite_data['order']:
            conn.execute(
                text("""
                    INSERT INTO "order" (id, quantity, price, status, payment_id, customer_link, product_link)
                    VALUES (:id, :quantity, :price, :status, :payment_id, :customer_link, :product_link)
                    ON CONFLICT (id) DO UPDATE SET
                        quantity = EXCLUDED.quantity,
                        price = EXCLUDED.price,
                        status = EXCLUDED.status,
                        payment_id = EXCLUDED.payment_id,
                        customer_link = EXCLUDED.customer_link,
                        product_link = EXCLUDED.product_link
                """),
                {
                    'id': int(row['id']),
                    'quantity': int(row['quantity']),
                    'price': float(row['price']),
                    'status': row['status'],
                    'payment_id': row['payment_id'],
                    'customer_link': int(row['customer_link']),
                    'product_link': int(row['product_link']),
                },
            )

        print('[3/5] Synchronizing PostgreSQL auto-increment sequences...')
        sequence_states = {}
        for table in ('customer', 'product', 'cart', 'order'):
            quoted_table = f'"{table}"'
            seq_val = conn.execute(
                text(f"""
                    SELECT setval(
                        pg_get_serial_sequence('{quoted_table}', 'id'),
                        COALESCE((SELECT MAX(id) FROM {quoted_table}), 1),
                        (SELECT COUNT(*) > 0 FROM {quoted_table})
                    )
                """)
            ).scalar()
            sequence_states[table] = seq_val
            print(f'      Sequence for {quoted_table}.id synchronized to {seq_val}')

    print('[4/5] Verifying data counts, IDs, password hashes, and Foreign Key integrity...')
    verification = {
        'source_counts': source_counts,
        'target_counts': {},
        'id_preserved': {},
        'password_hashes_preserved': True,
        'foreign_keys_valid': True,
        'sequence_values': sequence_states,
        'auto_increment_test_passed': False,
    }

    with engine.connect() as conn:
        for table in ('customer', 'product', 'cart', 'order'):
            quoted_table = f'"{table}"'
            target_rows = conn.execute(text(f'SELECT * FROM {quoted_table} ORDER BY id ASC')).mappings().all()
            verification['target_counts'][table] = len(target_rows)

            src_ids = [int(r['id']) for r in sqlite_data[table]]
            tgt_ids = [int(r['id']) for r in target_rows]
            verification['id_preserved'][table] = (src_ids == tgt_ids)
            if src_ids != tgt_ids:
                raise AssertionError(f'ID mismatch in {table}: source={src_ids} vs target={tgt_ids}')

            if table == 'customer':
                for src_r, tgt_r in zip(sqlite_data['customer'], target_rows):
                    if src_r['password_hash'] != tgt_r['password_hash'] or src_r['email'] != tgt_r['email']:
                        verification['password_hashes_preserved'] = False
                        raise AssertionError(f"Customer data mismatch for ID {src_r['id']}")

        # Verify FK integrity (zero orphan orders or carts)
        orphan_orders = conn.execute(
            text("""
                SELECT COUNT(*) FROM "order" o
                LEFT JOIN customer c ON o.customer_link = c.id
                LEFT JOIN product p ON o.product_link = p.id
                WHERE c.id IS NULL OR p.id IS NULL
            """)
        ).scalar()
        orphan_carts = conn.execute(
            text("""
                SELECT COUNT(*) FROM cart ct
                LEFT JOIN customer c ON ct.customer_link = c.id
                LEFT JOIN product p ON ct.product_link = p.id
                WHERE c.id IS NULL OR p.id IS NULL
            """)
        ).scalar()
        if orphan_orders != 0 or orphan_carts != 0:
            verification['foreign_keys_valid'] = False
            raise AssertionError(f'Orphan FK records found: orders={orphan_orders}, carts={orphan_carts}')

    # Test creating a new record inside a rolled-back transaction to confirm sequence auto-increment works
    print('[5/5] Testing sequence auto-increment for new record insertion (rolled back safely)...')
    with engine.connect() as conn:
        trans = conn.begin()
        try:
            new_cust_id = conn.execute(
                text("""
                    INSERT INTO customer (email, username, password_hash, date_joined)
                    VALUES ('__migration_check__@example.com', 'migration_check', 'hash', NOW())
                    RETURNING id
                """)
            ).scalar()
            assert new_cust_id == 4, f'Expected next customer ID to be 4, got {new_cust_id}'
            verification['auto_increment_test_passed'] = True
            print(f'      Auto-increment test passed (next customer ID = {new_cust_id}, rolled back).')
        finally:
            trans.rollback()
        # Reset customer sequence back to MAX(id) after the rolled-back sequence test
        with conn.begin():
            conn.execute(
                text("""
                    SELECT setval(
                        pg_get_serial_sequence('"customer"', 'id'),
                        COALESCE((SELECT MAX(id) FROM "customer"), 1),
                        (SELECT COUNT(*) > 0 FROM "customer")
                    )
                """)
            )

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(verification, indent=2), encoding='utf-8')
    print(f'\nMigration completed and verified successfully! Report saved to {REPORT_PATH}')


if __name__ == '__main__':
    migrate_data()
