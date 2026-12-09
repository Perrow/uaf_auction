"""Versioned SQLite migrations for the application database."""

from database import database_connection
from post_numbers import (
    create_post_number_sequences, configure_event_number_sequences,
    repair_legacy_fixed_price_counter,
)


_CORE_SCHEMA = (
    """CREATE TABLE sellers (
        seller_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        address TEXT,
        email TEXT,
        phone TEXT,
        aquarium_club TEXT,
        password TEXT,
        isAdmin TEXT,
        time_stamp TEXT,
        accepts_cookies TEXT,
        accepts_database TEXT,
        has_checked_in TEXT,
        is_closed TEXT
    )""",
    """CREATE TABLE posts (
        obj_id INTEGER PRIMARY KEY AUTOINCREMENT,
        seller_id INTEGER,
        scientific_name TEXT,
        plain_name TEXT,
        quantity INTEGER,
        description TEXT,
        type TEXT,
        minimum_price FLOAT,
        fixed_price FLOAT,
        sold_price FLOAT,
        sold_on TEXT,
        sold_by TEXT,
        time_stamp_registration TEXT,
        time_stamp_sold TEXT,
        label_printed TEXT,
        is_checked_in TEXT,
        is_closed TEXT
    )""",
    """CREATE TABLE used_types (
        type_id INTEGER PRIMARY KEY,
        description TEXT,
        sale_type TEXT,
        scientific_name_obligatory TEXT,
        display_scientific_name_input TEXT
    )""",
    """CREATE TABLE all_types (
        type_id INTEGER PRIMARY KEY,
        description TEXT,
        sale_type TEXT,
        scientific_name_obligatory TEXT,
        display_scientific_name_input TEXT
    )""",
    """CREATE TABLE auction_info (
        type_id INTEGER PRIMARY KEY,
        hosting_association TEXT,
        hosting_association_abrv TEXT,
        city TEXT,
        event_name TEXT,
        year TEXT,
        date TEXT,
        commission INT,
        description TEXT,
        registration_open TEXT
    )""",
    """CREATE TABLE printers (
        purpose TEXT,
        cups_name TEXT
    )""",
    """CREATE TABLE notification_email (
        email TEXT
    )""",
    """CREATE TABLE label_type (
        label_type TEXT,
        border TEXT
    )""",
)

_FRESH_CATEGORIES = (
    (1, 'Fisk till auktionen', 'auction', 'yes', 'yes'),
    (2, 'Fisk till fasta bordet', 'fixed_price', 'yes', 'yes'),
    (3, 'Räkor till auktionen', 'auction', 'no', 'yes'),
    (4, 'Räkor till fasta bordet', 'fixed_price', 'no', 'yes'),
    (5, 'Övriga djur till auktionen', 'auction', 'no', 'yes'),
    (6, 'Övriga djur till fasta bordet', 'fixed_price', 'no', 'yes'),
    (7, 'Växter till auktionen', 'auction', 'no', 'yes'),
    (8, 'Växter till fasta bordet', 'fixed_price', 'no', 'yes'),
    (9, 'Tillbehör till auktionen', 'auction', 'no', 'no'),
    (10, 'Tillbehör till fasta bordet', 'fixed_price', 'no', 'no'),
    (11, 'Övrigt till auktionen', 'auction', 'no', 'no'),
    (12, 'Övrigt till fasta bordet', 'fixed_price', 'no', 'no'),
)


def _create_core_tables(conn):
    created_tables = set()
    for statement in _CORE_SCHEMA:
        table = statement.split()[2]
        if not _table_exists(conn, table):
            conn.execute(statement)
            created_tables.add(table)

    if "all_types" in created_tables:
        conn.executemany("INSERT INTO all_types VALUES (?, ?, ?, ?, ?)", _FRESH_CATEGORIES)
    if "used_types" in created_tables:
        conn.execute("INSERT INTO used_types SELECT type_id, description, sale_type, "
                     "scientific_name_obligatory, display_scientific_name_input FROM all_types")
    if "auction_info" in created_tables:
        conn.execute(
            """INSERT INTO auction_info
               (hosting_association, hosting_association_abrv, city, event_name,
                year, date, commission, description, registration_open)
               VALUES ('', '', '', 'Auktionsprogrammet', '', '', 0.20, '', 'no')"""
        )
    if "printers" in created_tables:
        conn.executemany("INSERT INTO printers VALUES (?, '')", [("label",), ("paper",)])

    if "registration_open" not in _table_columns(conn, "auction_info"):
        conn.execute("ALTER TABLE auction_info ADD COLUMN registration_open TEXT DEFAULT 'no'")


def _create_display_state(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS display_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            post_id INTEGER,
            updated_at TEXT
        )
        """
    )


def _create_email_confirmation(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS seller_email_confirmation (
            seller_id INTEGER PRIMARY KEY,
            email TEXT NOT NULL,
            confirmed_at INTEGER
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS email_confirmation_tokens (
            token_hash TEXT PRIMARY KEY,
            seller_id INTEGER NOT NULL,
            email TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_email_confirmation_tokens_seller
        ON email_confirmation_tokens (seller_id)
        """
    )


def _upgrade_extra_labels(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS extra_labels (
            post_id INTEGER PRIMARY KEY,
            text TEXT NOT NULL,
            fee REAL NOT NULL DEFAULT 0,
            fee_locked INTEGER NOT NULL DEFAULT 1
        )
        """
    )

    extra_label_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(extra_labels)")
    }
    had_fee = "fee" in extra_label_columns
    if not had_fee:
        conn.execute(
            "ALTER TABLE extra_labels ADD COLUMN fee REAL NOT NULL DEFAULT 0"
        )

    auction_info_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(auction_info)")
    }
    if auction_info_columns and "extra_label_fee" not in auction_info_columns:
        conn.execute(
            "ALTER TABLE auction_info ADD COLUMN extra_label_fee REAL NOT NULL DEFAULT 0"
        )

    if "fee_locked" not in extra_label_columns:
        conn.execute(
            "ALTER TABLE extra_labels ADD COLUMN fee_locked INTEGER NOT NULL DEFAULT 0"
        )
        if not had_fee:
            row = conn.execute("SELECT extra_label_fee FROM auction_info LIMIT 1").fetchone()
            fee = float(row[0] or 0) if row else 0
            conn.execute("UPDATE extra_labels SET fee = ?", [fee])
        conn.execute("UPDATE extra_labels SET fee_locked = 1")



def _upgrade_payments(conn):
    """Create the payment schema and migrate an existing posts table."""
    cur = conn.cursor()
    cur.execute(
        '''
        CREATE TABLE IF NOT EXISTS payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference TEXT NOT NULL UNIQUE,
            amount NUMERIC NOT NULL,
            created_at TEXT NOT NULL,
            confirmed_at TEXT
        )
        '''
    )

    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'posts'"
    )
    if cur.fetchone() is not None:
        if 'payment_id' not in _table_columns(cur, 'posts'):
            cur.execute('ALTER TABLE posts ADD COLUMN payment_id INTEGER')
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_posts_payment_id ON posts(payment_id)'
        )


def _create_password_reset(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            token_hash TEXT PRIMARY KEY,
            seller_id INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_password_reset_tokens_seller
        ON password_reset_tokens (seller_id)
        """
    )


def _table_exists(conn, table_name):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone() is not None


def _table_columns(conn, table_name):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table_name})")}


def _ensure_auction_type_flags(cur):
    """Add/backfill is_auction on the category tables when needed."""
    if _table_exists(cur, 'all_types'):
        all_type_columns = _table_columns(cur, 'all_types')
        if 'is_auction' not in all_type_columns:
            cur.execute(
                'ALTER TABLE all_types ADD COLUMN is_auction INTEGER NOT NULL DEFAULT 0'
            )
            cur.execute(
                '''
                UPDATE all_types
                SET is_auction = CASE
                    WHEN LOWER(COALESCE(description, '')) LIKE '%auktionen%' THEN 1
                    ELSE 0
                END
                '''
            )

    if _table_exists(cur, 'used_types'):
        used_type_columns = _table_columns(cur, 'used_types')
        if 'is_auction' not in used_type_columns:
            cur.execute(
                'ALTER TABLE used_types ADD COLUMN is_auction INTEGER NOT NULL DEFAULT 0'
            )

        if _table_exists(cur, 'all_types') and 'is_auction' in _table_columns(cur, 'all_types'):
            cur.execute(
                '''
                UPDATE used_types
                SET is_auction = COALESCE(
                    (SELECT all_types.is_auction
                     FROM all_types
                     WHERE all_types.type_id = used_types.type_id),
                    0
                )
                '''
            )


def _upgrade_post_limit(conn):
    cur = conn.cursor()

    if _table_exists(cur, 'auction_info'):
        auction_info_columns = _table_columns(cur, 'auction_info')
        if 'max_registered_posts' not in auction_info_columns:
            cur.execute('ALTER TABLE auction_info ADD COLUMN max_registered_posts INTEGER')

    _ensure_auction_type_flags(cur)

    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'trigger' AND name = ?",
        ['enforce_max_registered_posts'],
    )
    if cur.fetchone() is not None:
        cur.execute('DROP TRIGGER enforce_max_registered_posts')

    if (_table_exists(cur, 'posts') and _table_exists(cur, 'used_types')
            and _table_exists(cur, 'auction_info')):
        cur.execute(
            '''
            CREATE TRIGGER IF NOT EXISTS enforce_max_registered_auction_posts
            BEFORE INSERT ON posts
            WHEN (SELECT max_registered_posts FROM auction_info LIMIT 1) IS NOT NULL
             AND EXISTS (
                 SELECT 1
                 FROM used_types
                 WHERE used_types.type_id = NEW.type
                   AND used_types.is_auction = 1
             )
             AND (
                 SELECT COUNT(*)
                 FROM posts
                 INNER JOIN used_types ON used_types.type_id = posts.type
                 WHERE used_types.is_auction = 1
             ) >= (SELECT max_registered_posts FROM auction_info LIMIT 1)
            BEGIN
                SELECT RAISE(ABORT, 'MAX_REGISTERED_POSTS_REACHED');
            END
            '''
        )


def _upgrade_extensions(conn):
    _create_display_state(conn)
    _create_email_confirmation(conn)
    _upgrade_extra_labels(conn)
    _upgrade_payments(conn)
    _create_password_reset(conn)
    _upgrade_post_limit(conn)


def _add_cashier_role(conn):
    if "is_cashier" not in _table_columns(conn.cursor(), "sellers"):
        conn.execute("ALTER TABLE sellers ADD COLUMN is_cashier INTEGER NOT NULL DEFAULT 0")


def _add_registration_deadline(conn):
    if "registration_deadline_utc" not in _table_columns(conn.cursor(), "auction_info"):
        conn.execute("ALTER TABLE auction_info ADD COLUMN registration_deadline_utc TEXT")

def _add_separate_post_numbers(conn):
    create_post_number_sequences(conn)
    conn.execute(
        """
        CREATE TABLE label_downloads (
            token TEXT PRIMARY KEY,
            seller_id TEXT NOT NULL,
            post_ids TEXT NOT NULL,
            expires_at INTEGER NOT NULL
        )
        """
    )

def _add_sale_corrections(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sale_corrections (
            correction_id INTEGER PRIMARY KEY,
            post_id INTEGER NOT NULL,
            seller_id INTEGER,
            event_name TEXT,
            event_date TEXT,
            previous_sold_on TEXT NOT NULL,
            previous_sold_price NUMERIC,
            previous_sold_by TEXT,
            previous_sold_at TEXT,
            corrected_by TEXT NOT NULL,
            corrected_by_name TEXT NOT NULL,
            corrected_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_sale_corrections_post ON sale_corrections(post_id)"
    )


def _add_soft_deleted_posts(conn):
    if "deleted_at" not in _table_columns(conn.cursor(), "posts"):
        conn.execute("ALTER TABLE posts ADD COLUMN deleted_at TEXT")


def _add_digital_receipts(conn):
    conn.execute(
        """CREATE TABLE pending_receipts (
            checkout_token TEXT PRIMARY KEY,
            cashier_id TEXT NOT NULL,
            payment_id INTEGER NOT NULL UNIQUE,
            items_signature TEXT NOT NULL,
            receipt_code TEXT NOT NULL UNIQUE,
            qr_ready INTEGER NOT NULL DEFAULT 0
        )"""
    )
    conn.execute(
        """CREATE TABLE digital_receipts (
            receipt_code TEXT PRIMARY KEY,
            event_name TEXT NOT NULL,
            event_date TEXT,
            sold_at TEXT NOT NULL,
            reference TEXT NOT NULL,
            total_cents INTEGER NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE digital_receipt_items (
            receipt_code TEXT NOT NULL,
            post_number INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            price_cents INTEGER NOT NULL,
            PRIMARY KEY (receipt_code, post_number)
        )"""
    )
    conn.execute(
        """CREATE TABLE receipt_lookup_limits (
            client_key TEXT PRIMARY KEY,
            expires_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL
        )"""
    )
    conn.execute("CREATE INDEX idx_receipt_lookup_expiry ON receipt_lookup_limits(expires_at)")


def _add_post_messages(conn):
    conn.execute(
        """CREATE TABLE post_messages (
            submission_id TEXT PRIMARY KEY,
            actor_id INTEGER NOT NULL,
            recipient TEXT NOT NULL,
            attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            sent_at TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE post_message_items (
            submission_id TEXT NOT NULL REFERENCES post_messages(submission_id),
            post_id INTEGER NOT NULL,
            PRIMARY KEY (submission_id, post_id)
        )"""
    )
    conn.execute("CREATE INDEX idx_post_message_items_post ON post_message_items(post_id)")


def _add_account_email_changes(conn):
    conn.execute(
        """CREATE TABLE pending_account_email_changes (
            seller_id INTEGER PRIMARY KEY,
            previous_email TEXT,
            new_email TEXT NOT NULL,
            password_fingerprint TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at INTEGER NOT NULL
        )"""
    )


def _event_scoped_numbering(conn):
    configure_event_number_sequences(conn)
    conn.execute("CREATE TABLE event_generation (id INTEGER PRIMARY KEY CHECK(id = 1), generation INTEGER NOT NULL)")
    conn.execute("INSERT INTO event_generation VALUES (1, 1)")
    for table in ("post_messages", "sale_corrections"):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN event_generation INTEGER NOT NULL DEFAULT 0")


def _add_receipt_number_sequence(conn):
    conn.execute(
        """CREATE TABLE receipt_number_sequence (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            last_number INTEGER NOT NULL CHECK(last_number BETWEEN 0 AND 999)
        )"""
    )
    conn.execute("INSERT INTO receipt_number_sequence VALUES (1, 0)")
    # Previous test codes cannot be confirmed using the new format.
    # Preserve completed sales and payments; invalidate only pending checkout codes.
    conn.execute("DELETE FROM pending_receipts")


def _add_post_species_override(conn):
    conn.execute("ALTER TABLE posts ADD COLUMN species_override_id INTEGER")


_MIGRATIONS = (
    _create_core_tables, _upgrade_extensions, _add_cashier_role,
    _add_registration_deadline, _add_separate_post_numbers, _add_sale_corrections, _add_soft_deleted_posts,
    _add_digital_receipts, _add_post_messages, _add_account_email_changes,
    _event_scoped_numbering, repair_legacy_fixed_price_counter,
    _add_receipt_number_sequence, _add_post_species_override,
)


def migrate_database(app):
    """Apply pending migrations atomically before Flask handles requests."""
    with database_connection(app, timeout=30, immediate=True) as conn:
        current_version = conn.execute("PRAGMA user_version").fetchone()[0]
        if not 0 <= current_version <= len(_MIGRATIONS):
            raise RuntimeError(f"Databasversion {current_version} stöds inte av programmet.")
        for version, migration in enumerate(_MIGRATIONS[current_version:], current_version + 1):
            migration(conn)
            conn.execute(f"PRAGMA user_version = {version}")
