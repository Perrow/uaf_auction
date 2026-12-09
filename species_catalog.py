"""Permanent species information shared by auction events."""

import logging
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from pathlib import Path

from flask import current_app

from database import database_path


logger = logging.getLogger(__name__)
PUBLIC_FIELDS = ("adult_size_cm", "minimum_tank_l", "temperature_min_c",
                 "temperature_max_c", "public_notes", "sources")


def name_key(name):
    return " ".join(unicodedata.normalize("NFC", name or "").casefold().split())


@contextmanager
def catalog_connection():
    event_path = database_path().resolve()
    configured_path = current_app.config.get("SPECIES_DATABASE")
    path = Path(configured_path).resolve() if configured_path else event_path.with_name("species.sqlite3")
    if path == event_path or (path.exists() and event_path.exists() and path.samefile(event_path)):
        raise ValueError("Artdatabasen måste ligga i en separat fil.")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN")
        yield conn


def initialize_catalog():
    with catalog_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS species (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scientific_name TEXT NOT NULL,
                scientific_name_key TEXT NOT NULL UNIQUE,
                announcer_notes TEXT NOT NULL,
                adult_size_cm REAL,
                minimum_tank_l REAL,
                temperature_min_c REAL,
                temperature_max_c REAL,
                public_notes TEXT NOT NULL,
                sources TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS species_aliases (
                species_id INTEGER NOT NULL REFERENCES species(id),
                name_key TEXT NOT NULL,
                name TEXT NOT NULL,
                PRIMARY KEY (species_id, name_key)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS species_alias_name ON species_aliases(name_key)")


def find_species(conn, scientific_name, override):
    if override is not None:
        return conn.execute("SELECT * FROM species WHERE id = ?", (override,)).fetchone()
    key = name_key(scientific_name)
    parts = key.split()
    # Restrict automatic matching to complete, exact names or registered synonyms.
    if len(parts) < 2 or {"sp.", "sp", "cf.", "cf", "aff.", "aff", "spp.", "spp", "x", "×", "var.", "var"}.intersection(parts):
        return None
    matches = conn.execute("""
        SELECT * FROM species WHERE scientific_name_key = ?
        UNION
        SELECT species.* FROM species JOIN species_aliases ON species.id = species_aliases.species_id
        WHERE species_aliases.name_key = ?
        LIMIT 2
    """, (key, key)).fetchall()
    return matches[0] if len(matches) == 1 else None


def species_for_post(scientific_name, override, *, internal=False):
    try:
        with catalog_connection() as conn:
            species = find_species(conn, scientific_name, override)
    except (sqlite3.Error, ValueError):
        logger.exception("Kunde inte läsa artdatabasen")
        return {}
    if species is None:
        return {}
    info = {field: species[field] for field in PUBLIC_FIELDS if species[field] not in (None, "")}
    if internal and species["announcer_notes"]:
        info["announcer_notes"] = species["announcer_notes"]
    return info
