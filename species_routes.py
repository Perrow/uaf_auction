"""Administrative views for species and manual auction post matches."""

import math
import secrets
import sqlite3
from hmac import compare_digest

from flask import abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user
from itsdangerous import URLSafeSerializer

from database import database_connection
from species_catalog import catalog_connection, find_species, name_key


def register_routes(app, admin_required):
    app.add_url_rule("/arter", view_func=admin_required(species_list))
    edit = admin_required(species_edit)
    app.add_url_rule("/arter/ny", view_func=edit, methods=["GET", "POST"])
    app.add_url_rule("/arter/<int:species_id>", view_func=edit, methods=["GET", "POST"])
    app.add_url_rule("/poster/<int:post_id>/art", view_func=admin_required(post_species), methods=["GET", "POST"])


def form_token():
    seller_id = current_user.get_id()
    stored = session.get("species_form")
    if not stored or stored[0] != seller_id:
        stored = [seller_id, secrets.token_urlsafe(24)]
        session["species_form"] = stored
    token = stored[1]
    if request.method == "POST" and not compare_digest(request.form.get("csrf_token", "").encode(), token.encode()):
        abort(400)
    return token


def search_species(conn, query):
    term = name_key(query)
    return conn.execute("""
        SELECT * FROM species
        WHERE instr(scientific_name_key, ?) > 0 OR id IN (
            SELECT species_id FROM species_aliases WHERE instr(name_key, ?) > 0
        )
        ORDER BY scientific_name_key LIMIT 50
    """, (term, term)).fetchall()


def species_list():
    query = request.args.get("q", "")
    with catalog_connection() as conn:
        species = search_species(conn, query)
    return render_template("species_list.html", species=species, query=query)


def read_number(field, label, *, minimum, strict=False):
    raw = request.form.get(field, "").strip()
    if not raw:
        return None
    try:
        value = float(raw.replace(",", "."))
    except ValueError:
        raise ValueError(f"{label} måste anges som ett tal.") from None
    if not math.isfinite(value) or value < minimum or (strict and value == minimum):
        raise ValueError(f"Ogiltigt värde för {label.lower()}.")
    return value


def species_edit(species_id=None):
    token = form_token()
    with catalog_connection() as conn:
        values = {}
        if species_id is not None:
            species = conn.execute("SELECT * FROM species WHERE id = ?", (species_id,)).fetchone()
            if species is None:
                abort(404)
            values = dict(species)
            values["aliases"] = "\n".join(row["name"] for row in conn.execute(
                "SELECT name FROM species_aliases WHERE species_id = ? ORDER BY name_key", (species_id,)
            ))

    if request.method == "POST":
        values = request.form
        try:
            save_species(species_id)
        except (ValueError, sqlite3.IntegrityError) as error:
            message = str(error) if isinstance(error, ValueError) else "Det vetenskapliga namnet finns redan."
            flash(message, "danger")
            return render_template("species_edit.html", values=values, species_id=species_id, csrf_token=token), 400
        flash("Artuppgifterna sparades.")
        return redirect(url_for("species_list", q=values["scientific_name"].strip()))
    return render_template("species_edit.html", values=values, species_id=species_id, csrf_token=token)


def save_species(species_id):
    name = request.form.get("scientific_name", "").strip()
    if not name:
        raise ValueError("Ange artens vetenskapliga namn.")
    size = read_number("adult_size_cm", "Vuxenstorlek", minimum=0, strict=True)
    tank = read_number("minimum_tank_l", "Akvarievolym", minimum=0, strict=True)
    low = read_number("temperature_min_c", "Lägsta temperatur", minimum=-273.15)
    high = read_number("temperature_max_c", "Högsta temperatur", minimum=-273.15)
    if low is not None and high is not None and low > high:
        raise ValueError("Lägsta temperatur får inte vara högre än högsta temperatur.")
    values = (name, name_key(name), request.form.get("announcer_notes", "").strip(), size, tank, low,
              high, request.form.get("public_notes", "").strip(), request.form.get("sources", "").strip())
    aliases = {name_key(line): line.strip() for line in request.form.get("aliases", "").splitlines() if name_key(line)}
    aliases.pop(name_key(name), None)
    with catalog_connection() as conn:
        if species_id is None:
            species_id = conn.execute("""
                INSERT INTO species (scientific_name, scientific_name_key, announcer_notes,
                    adult_size_cm, minimum_tank_l, temperature_min_c, temperature_max_c, public_notes, sources)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, values).lastrowid
        else:
            conn.execute("""
                UPDATE species SET scientific_name = ?, scientific_name_key = ?, announcer_notes = ?,
                    adult_size_cm = ?, minimum_tank_l = ?, temperature_min_c = ?, temperature_max_c = ?,
                    public_notes = ?, sources = ? WHERE id = ?
            """, (*values, species_id))
            conn.execute("DELETE FROM species_aliases WHERE species_id = ?", (species_id,))
        conn.executemany("INSERT INTO species_aliases VALUES (?, ?, ?)",
                         [(species_id, key, alias) for key, alias in aliases.items()])


def post_species(post_id):
    token = form_token()
    query = request.args.get("q", "")
    with database_connection(immediate=request.method == "POST") as event:
        post = event.execute("""
            SELECT obj_id, scientific_name, plain_name, species_override_id
            FROM posts JOIN used_types ON posts.type = used_types.type_id
            WHERE obj_id = ? AND sale_type = 'auction' AND posts.deleted_at IS NULL
        """, (post_id,)).fetchone()
        if post is None:
            abort(404)
        generation = event.execute("SELECT generation FROM event_generation WHERE id = 1").fetchone()[0]
        event_token = URLSafeSerializer(current_app.secret_key, salt="post-species").dumps([generation, post_id])
        with catalog_connection() as catalog:
            if request.method == "POST":
                if not compare_digest(request.form.get("event_token", "").encode(), event_token.encode()):
                    abort(409)
                choice = request.form.get("species_id", "")
                if choice == "auto":
                    override = None
                elif choice == "none":
                    override = 0
                else:
                    match = catalog.execute("SELECT id FROM species WHERE id = ?", (choice,)).fetchone()
                    if match is None:
                        abort(400)
                    override = match["id"]
                event.execute("UPDATE posts SET species_override_id = ? WHERE obj_id = ?", (override, post_id))
                flash("Artkopplingen sparades.")
                return redirect(url_for("post_species", post_id=post_id))
            species = search_species(catalog, query)
            matched = find_species(catalog, post[1], post[3])
    return render_template("post_species.html", post=post, species=species, matched=matched, query=query, csrf_token=token, event_token=event_token)
