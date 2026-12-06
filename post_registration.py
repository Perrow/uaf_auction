"""Shared rules for the two post registration entry points."""

import time


def should_register_post(scientific_name, plain_name, allow_unnamed):
    return allow_unnamed or bool(scientific_name or plain_name)


def register_posts(conn, seller_id, items, *, allow_unnamed):
    count = 0
    for scientific_name, plain_name, description, post_type, minimum_price, fixed_price in items:
        if not should_register_post(scientific_name, plain_name, allow_unnamed):
            continue

        conn.execute(
            """
            INSERT INTO posts (
                seller_id, scientific_name, plain_name, description, type,
                minimum_price, fixed_price, time_stamp_registration,
                label_printed, is_checked_in, is_closed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'no', 'no', 'no')
            """,
            (
                seller_id, scientific_name, plain_name, description, post_type,
                minimum_price, fixed_price, time.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        count += 1
    return count
