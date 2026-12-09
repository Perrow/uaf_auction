"""Shared startup for the development server and the WSGI entry point."""

from functools import cache


@cache
def get_application():
    """Initialize the legacy Flask application once per Python process."""
    from uaf import app
    import account_settings
    import display_state
    import email_confirmation
    import event_prefill
    import extra_labels
    import label_preview
    import latest_sale
    import payment_records
    import payment_report_pdf
    import password_reset
    import post_limit
    import receipt_routes
    import result_email
    import swish_qr
    from initial_admin import register_admin_command
    from migrations import migrate_database
    from species_catalog import initialize_catalog

    migrate_database(app)

    with app.app_context():
        initialize_catalog()
    register_admin_command(app)

    # Some extensions wrap routes registered by earlier extensions.
    # Preserve the order used by the original development and WSGI scripts.
    account_settings.register_routes(app)
    display_state.register_routes(app)
    email_confirmation.register_routes(app)
    label_preview.register_routes(app)
    latest_sale.register_routes(app)
    post_limit.register_routes(app)
    result_email.register_routes(app)
    extra_labels.register_routes(app)
    payment_records.register_routes(app)
    receipt_routes.register_routes(app)
    payment_report_pdf.register_routes(app)
    password_reset.register_routes(app)
    event_prefill.register_routes(app)
    swish_qr.register_routes(app)
    return app
