# coding=utf-8

"""Shared state for the post currently shown on the auction display."""

from database import database_connection

import time

from flask import abort, jsonify, request
from flask_login import current_user

from sales_permissions import sales_required


def _set_current_post(post_id):
    with database_connection() as conn:
        conn.execute(
            """
            INSERT INTO display_state (id, post_id, updated_at)
            VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                post_id = excluded.post_id,
                updated_at = excluded.updated_at
            """,
            [post_id, time.strftime("%Y-%m-%d %H:%M:%S")],
        )


def _get_current_post():
    with database_connection() as conn:
        row = conn.execute(
            "SELECT post_id, updated_at FROM display_state WHERE id = 1"
        ).fetchone()

    if row is None:
        return None, None
    return row[0], row[1]


def register_routes(app):
    if "display_state_api" not in app.view_functions:
        @app.route("/json_display_state", methods=["GET", "POST"])
        @sales_required
        def display_state_api():
            if request.method == "POST":
                if not current_user.is_admin:
                    abort(403)
                payload = request.get_json(silent=True) or {}
                post_id = payload.get("post_id")

                if post_id in ("", None):
                    _set_current_post(None)
                    return jsonify({"post_id": None})

                try:
                    post_id = int(post_id)
                except (TypeError, ValueError):
                    _set_current_post(None)
                    return jsonify({"post_id": None}), 400

                with database_connection() as conn:
                    exists = conn.execute(
                        "SELECT 1 FROM posts WHERE obj_id = ?",
                        [post_id],
                    ).fetchone()

                if exists is None:
                    _set_current_post(None)
                    return jsonify({"post_id": None}), 404

                _set_current_post(post_id)
                return jsonify({"post_id": post_id})

            post_id, updated_at = _get_current_post()
            return jsonify({
                "post_id": post_id,
                "updated_at": updated_at,
            })
