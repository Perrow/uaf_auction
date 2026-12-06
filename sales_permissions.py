"""Permissions for selling at auction and at the fixed-price table."""

from functools import wraps

from flask import flash, redirect, url_for
from flask_login import current_user, login_required


def has_sales_access(user):
    return user.is_admin or user.is_cashier


def sales_required(view):
    @wraps(view)
    @login_required
    def protected_view(*args, **kwargs):
        if has_sales_access(current_user):
            return view(*args, **kwargs)
        flash("Du behöver vara administratör eller ha rollen Kassa för att komma åt sidan.")
        return redirect(url_for("index"))

    return protected_view
