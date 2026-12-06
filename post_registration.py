"""Shared rules for the two post registration entry points."""

import time

from extra_labels import save_post_extra_label


def should_register_post(scientific_name, plain_name, allow_unnamed):
    return allow_unnamed or bool(scientific_name or plain_name)


def register_posts(conn, seller_id, items, *, allow_unnamed, extra_label_indexes=()):
    count = 0
    for index, item in enumerate(items):
        scientific_name, plain_name, description, post_type, minimum_price, fixed_price = item
        if not should_register_post(scientific_name, plain_name, allow_unnamed):
            continue

        cursor = conn.execute(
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
        if index in extra_label_indexes:
            save_post_extra_label(
                conn, cursor.lastrowid, scientific_name, plain_name, description, selected=True,
            )
        count += 1
    return count
