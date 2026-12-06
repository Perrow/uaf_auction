"""Shared rules for the two post registration entry points."""

import time

from extra_labels import save_post_extra_label
from post_numbers import next_post_number


def should_register_post(scientific_name, plain_name, allow_unnamed):
    return allow_unnamed or bool(scientific_name or plain_name)


def register_posts(conn, seller_id, items, *, allow_unnamed, extra_label_indexes=()):
    count = 0
    for index, item in enumerate(items):
        scientific_name, plain_name, description, post_type, minimum_price, fixed_price = item
        if not should_register_post(scientific_name, plain_name, allow_unnamed):
            continue

        sale_type = conn.execute(
            "SELECT sale_type FROM all_types WHERE type_id = ?", (post_type,),
        ).fetchone()
        post_id = next_post_number(conn, sale_type[0] if sale_type is not None else "auction")
        conn.execute(
            """
            INSERT INTO posts (
                obj_id, seller_id, scientific_name, plain_name, description, type,
                minimum_price, fixed_price, time_stamp_registration,
                label_printed, is_checked_in, is_closed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'no', 'no', 'no')
            """,
            (
                post_id, seller_id, scientific_name, plain_name, description, post_type,
                minimum_price, fixed_price, time.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        if index in extra_label_indexes:
            save_post_extra_label(
                conn, post_id, scientific_name, plain_name, description, selected=True,
            )
        count += 1
    return count
