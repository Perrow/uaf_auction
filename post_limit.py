# coding=utf-8

"""Configurable maximum number of registered auction posts."""

from database import database_connection

import sqlite3
from functools import wraps

from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required


TRIGGER_ERROR = 'MAX_REGISTERED_POSTS_REACHED'


def _get_limit_status():
    with database_connection(timeout=30) as conn:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT COUNT(*)
            FROM posts
            INNER JOIN used_types ON used_types.type_id = posts.type
            WHERE used_types.is_auction = 1
            '''
        )
        current_count = cur.fetchone()[0]
        cur.execute('SELECT max_registered_posts FROM auction_info LIMIT 1')
        row = cur.fetchone()
        max_posts = row[0] if row else None
    return current_count, max_posts


def _get_auction_type_ids():
    with database_connection(timeout=30) as conn:
        cur = conn.cursor()
        cur.execute('SELECT type_id FROM used_types WHERE is_auction = 1 ORDER BY type_id')
        return [row[0] for row in cur.fetchall()]


def _admin_required(func):
    @wraps(func)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.is_admin:
            return func(*args, **kwargs)
        flash('Du måste vara administratör för att komma åt sidan.')
        return redirect(url_for('index'))

    return wrapper


@_admin_required
def post_limit_settings():
    with database_connection(timeout=30) as conn:

        if request.method == 'POST':
            raw_value = request.form.get('max_registered_posts', '').strip()
            if raw_value == '':
                max_posts = None
            else:
                try:
                    max_posts = int(raw_value)
                except ValueError:
                    flash('Maxantal auktionsposter måste vara ett heltal.')
                    return redirect(url_for('post_limit_settings'))

                if max_posts <= 0:
                    flash('Maxantal auktionsposter måste vara större än noll, eller lämnas tomt för obegränsat.')
                    return redirect(url_for('post_limit_settings'))

            cur = conn.cursor()
            cur.execute('UPDATE auction_info SET max_registered_posts = ?', [max_posts])
            if max_posts is None:
                flash('Maxgränsen är borttagen. Antalet auktionsposter är obegränsat.')
            else:
                flash('Maxgränsen är satt till {} auktionsposter.'.format(max_posts))
            return redirect(url_for('post_limit_settings'))

    current_count, max_posts = _get_limit_status()
    return render_template(
        'post_limit.html',
        current_count=current_count,
        max_posts=max_posts,
    )


@_admin_required
def auction_post_limit_status():
    current_count, max_posts = _get_limit_status()
    return jsonify({
        'current_count': current_count,
        'max_posts': max_posts,
        'is_full': max_posts is not None and current_count >= max_posts,
        'auction_type_ids': _get_auction_type_ids(),
    })


def _handle_limit_error(error, fallback_endpoint):
    if TRIGGER_ERROR not in str(error):
        raise error

    current_count, max_posts = _get_limit_status()
    if max_posts is None:
        flash('Posten kunde inte registreras på grund av ett databasfel.')
    else:
        flash(
            'Det finns inte plats för alla nya auktionsposter. Auktionen har {} av {} registrerade auktionsposter.'.format(
                current_count,
                max_posts,
            )
        )

    return redirect(request.referrer or url_for(fallback_endpoint))


def _wrap_registration_view(original_view, fallback_endpoint):
    @wraps(original_view)
    def wrapped(*args, **kwargs):
        try:
            return original_view(*args, **kwargs)
        except sqlite3.IntegrityError as error:
            return _handle_limit_error(error, fallback_endpoint)

    return wrapped


def register_routes(app):
    """Register settings route and enforce the auction-post limit."""
    if 'post_limit_settings' not in app.view_functions:
        app.add_url_rule(
            '/post_limit',
            endpoint='post_limit_settings',
            view_func=post_limit_settings,
            methods=['GET', 'POST'],
        )

    if 'auction_post_limit_status' not in app.view_functions:
        app.add_url_rule(
            '/json_auction_post_limit_status',
            endpoint='auction_post_limit_status',
            view_func=auction_post_limit_status,
            methods=['GET'],
        )

    if not app.config.get('_POST_LIMIT_VIEWS_WRAPPED'):
        if 'register_many_posts' in app.view_functions:
            app.view_functions['register_many_posts'] = _wrap_registration_view(
                app.view_functions['register_many_posts'],
                'register_many_posts',
            )
        if 'admin_register_many_posts' in app.view_functions:
            app.view_functions['admin_register_many_posts'] = _wrap_registration_view(
                app.view_functions['admin_register_many_posts'],
                'admin_register_many_posts',
            )
        app.config['_POST_LIMIT_VIEWS_WRAPPED'] = True
