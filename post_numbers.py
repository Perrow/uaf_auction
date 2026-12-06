"""Allocate permanent numeric post IDs in independent sales series."""

FIXED_PRICE_START = 100_000
MAX_POST_NUMBER = 9_999_999_999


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
    fixed_price_start = max(FIXED_PRICE_START, legacy_high_water + 1)
    if fixed_price_start > FIXED_PRICE_START:
        fixed_price_start = (
            (fixed_price_start + FIXED_PRICE_START - 1) // FIXED_PRICE_START
        ) * FIXED_PRICE_START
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
            ("fixed_price", fixed_price_start - 1, MAX_POST_NUMBER),
        ],
    )


def next_post_number(conn, sale_type):
    series = "fixed_price" if sale_type == "fixed_price" else "auction"
    cursor = conn.execute(
        """
        UPDATE post_number_sequences
        SET last_id = MAX(last_id, COALESCE(
            (SELECT MAX(obj_id) FROM posts WHERE obj_id <= post_number_sequences.max_id), 0
        )) + 1
        WHERE sale_type = ?
          AND MAX(last_id, COALESCE(
              (SELECT MAX(obj_id) FROM posts WHERE obj_id <= post_number_sequences.max_id), 0
          )) < max_id
        """,
        (series,),
    )
    if cursor.rowcount != 1:
        raise PostNumberExhausted
    return conn.execute(
        "SELECT last_id FROM post_number_sequences WHERE sale_type = ?", (series,),
    ).fetchone()[0]
