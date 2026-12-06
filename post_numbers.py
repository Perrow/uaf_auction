"""Allocate numeric post IDs in independent event-local sales series."""

FIXED_PRICE_START = 1000
MAX_POST_NUMBER = 9999
_LEGACY_START = 100_000
_LEGACY_MAX = 9_999_999_999


class PostNumberExhausted(Exception):
    """There are no more numbers in the requested series."""


def create_post_number_sequences(conn):
    # The legacy AUTOINCREMENT record also covers IDs of deleted posts.
    legacy_high_water = conn.execute(
        """
        SELECT MAX(
            COALESCE((SELECT MAX(seq) FROM sqlite_sequence WHERE name = 'posts'), 0),
            COALESCE((SELECT MAX(obj_id) FROM posts), 0)
        )
        """
    ).fetchone()[0]
    fixed_price_start = max(_LEGACY_START, legacy_high_water + 1)
    if fixed_price_start > _LEGACY_START:
        fixed_price_start = (
            (fixed_price_start + _LEGACY_START - 1) // _LEGACY_START
        ) * _LEGACY_START
    conn.execute(
        """
        CREATE TABLE post_number_sequences (
            sale_type TEXT PRIMARY KEY,
            last_id INTEGER NOT NULL,
            max_id INTEGER NOT NULL
        )
        """
    )
    conn.executemany(
        "INSERT INTO post_number_sequences (sale_type, last_id, max_id) VALUES (?, ?, ?)",
        [
            ("auction", legacy_high_water, fixed_price_start - 1),
            ("fixed_price", fixed_price_start - 1, _LEGACY_MAX),
        ],
    )


def configure_event_number_sequences(conn):
    """Preserve existing assignments and high-water marks in overlapping ranges."""
    rows = dict((kind, last) for kind, last in conn.execute(
        "SELECT sale_type, last_id FROM post_number_sequences"
    ))
    old_auction = rows["auction"]
    old_fixed = rows["fixed_price"]
    fixed_floor = max(999, min(old_auction, 9999))
    if old_fixed < 100000:
        fixed_floor = max(fixed_floor, min(old_fixed, 9999))
    conn.executemany(
        "UPDATE post_number_sequences SET last_id = ?, max_id = ? WHERE sale_type = ?",
        [(min(old_auction, 999), 999, "auction"), (fixed_floor, 9999, "fixed_price")],
    )


def reset_event_number_sequences(conn):
    if conn.execute("SELECT 1 FROM posts LIMIT 1").fetchone():
        raise RuntimeError("Cannot reset numbering while posts exist")
    conn.executemany(
        "UPDATE post_number_sequences SET last_id = ?, max_id = ? WHERE sale_type = ?",
        [(0, 999, "auction"), (999, 9999, "fixed_price")],
    )
    conn.execute("DELETE FROM sqlite_sequence WHERE name = 'posts'")


def next_post_number(conn, sale_type):
    series = "fixed_price" if sale_type == "fixed_price" else "auction"
    minimum = FIXED_PRICE_START if series == "fixed_price" else 1
    cursor = conn.execute(
        """
        UPDATE post_number_sequences
        SET last_id = MAX(last_id, COALESCE(
            (SELECT MAX(obj_id) FROM posts WHERE obj_id BETWEEN ? AND post_number_sequences.max_id), 0
        )) + 1
        WHERE sale_type = ?
          AND MAX(last_id, COALESCE(
              (SELECT MAX(obj_id) FROM posts WHERE obj_id BETWEEN ? AND post_number_sequences.max_id), 0
          )) < max_id
        """,
        (minimum, series, minimum),
    )
    if cursor.rowcount != 1:
        raise PostNumberExhausted
    return conn.execute(
        "SELECT last_id FROM post_number_sequences WHERE sale_type = ?", (series,),
    ).fetchone()[0]
