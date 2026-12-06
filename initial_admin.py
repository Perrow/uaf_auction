"""Interactive creation of the first administrator for a new database."""

import bcrypt
import click

from database import database_connection


def register_admin_command(app):
    @app.cli.command("create-admin")
    @click.option("--name", prompt="Namn")
    @click.option("--email", prompt="E-postadress")
    @click.password_option(prompt="Lösenord", confirmation_prompt="Upprepa lösenordet")
    def create_admin(name, email, password):
        """Skapa det första administratörskontot."""
        name = name.strip()
        email = email.strip().lower()
        if not name or not email or not password or len(password.encode()) > 72:
            raise click.ClickException("Ange namn, e-post och ett lösenord på högst 72 byte.")

        password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
        with database_connection(app, immediate=True) as conn:
            if conn.execute("SELECT 1 FROM sellers WHERE isAdmin = 'yes'").fetchone():
                raise click.ClickException("Det finns redan en administratör.")
            if conn.execute("SELECT 1 FROM sellers WHERE lower(email) = ?", [email]).fetchone():
                raise click.ClickException("E-postadressen används redan.")
            conn.execute(
                """INSERT INTO sellers
                   (name, email, password, isAdmin, accepts_cookies, accepts_database,
                    has_checked_in, is_closed)
                   VALUES (?, ?, ?, 'yes', 'no', 'no', 'no', 'no')""",
                [name, email, password_hash],
            )
        click.echo("Administratören har skapats.")
