# coding=utf-8

"""Generate high-fidelity PNG previews from the existing label PDF renderer."""


import base64
import math

from database import database_connection

from flask import Response, abort, g, jsonify, request
from flask_login import current_user, login_required

import zlabels


def make_label_preview_png(label_generator, seller, post, dpi=200):
    """Render one auction post as a PNG label preview.

    The preview deliberately uses ``ZLabels.make_pdf`` instead of maintaining a
    second label layout. A temporary one-label PDF is generated with the same
    ReportLab code used for printed labels, after which the first physical label
    rectangle is rasterized to PNG.

    ``seller`` uses the same structure as ZLabels input data:
        [seller_id, seller_name, seller_phone, seller_society, ...]

    ``post`` uses the existing post structure:
        [post_id, pop_name, sci_name, fixed_price, min_price, type,
         quantity, description]

    Args:
        label_generator: Configured ``zlabels.ZLabels`` instance.
        seller: Seller sequence containing at least the first four seller fields.
        post: Post sequence in the format expected by ``ZLabels.make_pdf``.
        dpi: Raster resolution. 200 DPI gives a preview around 500 px wide for
             the current label formats and is a useful compromise for web use.

    Returns:
        PNG image as ``bytes``.

    Raises:
        ValueError: If seller data is incomplete or dpi is invalid.
        RuntimeError: If PyMuPDF is not installed.
    """
    if len(seller) < 4:
        raise ValueError("seller must contain id, name, phone and society")
    if dpi <= 0:
        raise ValueError("dpi must be greater than zero")

    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise RuntimeError(
            "PyMuPDF is required for label previews. Install it with: pip install PyMuPDF"
        ) from exc

    preview_data = [[seller[0], seller[1], seller[2], seller[3], [post]]]
    pdf_bytes = label_generator.make_pdf(preview_data)
    if not pdf_bytes:
        raise RuntimeError("Label renderer did not return a PDF")

    document = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = document.load_page(0)

        # PyMuPDF uses a top-left origin for page rectangles. The first label
        # starts at the configured paper margins and has the exact dimensions
        # used by ZLabels when producing the PDF sheet.
        left = label_generator.paper_left_right_margin
        top = label_generator.paper_top_bottom_margin
        clip = fitz.Rect(
            left,
            top,
            left + label_generator.label_width,
            top + label_generator.label_height,
        )

        scale = float(dpi) / 72.0
        pixmap = page.get_pixmap(
            matrix=fitz.Matrix(scale, scale),
            clip=clip,
            alpha=False,
        )
        return pixmap.tobytes("png")
    finally:
        document.close()


def _overflow_label_generator(app):
    """Create one label renderer per request for overflow calculations."""
    generator = getattr(g, "_label_overflow_generator", None)
    if generator is not None:
        return generator

    with database_connection(app=app) as conn:
        cur = conn.cursor()
        cur.execute("SELECT label_type, border FROM label_type")
        label_setup = cur.fetchone()

    label_type = zlabels.ZLabels.without_margins_24
    border = "no"
    if label_setup is not None:
        label_type = label_setup[0]
        border = label_setup[1]

    generator = zlabels.ZLabels("overflow-check", "", "", label_type, border)
    g._label_overflow_generator = generator
    return generator


def _load_preview_data(app, post_id):
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sellers.seller_id,
                   sellers.name,
                   sellers.phone,
                   sellers.aquarium_club,
                   posts.obj_id,
                   posts.plain_name,
                   posts.scientific_name,
                   posts.fixed_price,
                   posts.minimum_price,
                   all_types.sale_type,
                   posts.quantity,
                   posts.description,
                   extra_labels.text
            FROM posts
            INNER JOIN sellers ON posts.seller_id = sellers.seller_id
            INNER JOIN all_types ON posts.type = all_types.type_id
            LEFT JOIN extra_labels ON extra_labels.post_id = posts.obj_id
            WHERE posts.obj_id = ?
            """,
            [post_id],
        )
        row = cur.fetchone()

        if row is None:
            abort(404)

        owner_id = str(row[0])
        if str(current_user.get_id()) != owner_id and not current_user.is_admin:
            abort(403)

        label_generator = _preview_label_generator(conn)

    seller = [row[0], row[1], row[2], row[3]]
    post = [
        row[4],
        row[5],
        row[6],
        row[7],
        row[8],
        row[9],
        row[10],
        row[11],
    ]
    return label_generator, seller, post, row[12]


def _preview_label_generator(conn):
    auction_info = conn.execute("SELECT event_name, date FROM auction_info").fetchone()
    if auction_info is None:
        abort(500)
    label_setup = conn.execute("SELECT label_type, border FROM label_type").fetchone()
    label_type, border = label_setup or (zlabels.ZLabels.without_margins_24, "no")
    return zlabels.ZLabels("preview", auction_info[0], auction_info[1], label_type, border)


def _draft_price(value):
    if value == "":
        return None
    try:
        price = float(value)
    except ValueError:
        abort(400)
    if not math.isfinite(price):
        abort(400)
    return price


def _draft_warning(app):
    fields = request.get_json(silent=True)
    if not isinstance(fields, dict):
        abort(400)

    names = ("post_id", "seller_id", "type", "sciname", "popname",
             "description", "min_price", "fixed_price")
    if any(not isinstance(fields.get(name), str) for name in names):
        abort(400)
    if fields.get("extra_selected") is True:
        return jsonify(overflow=False)

    with database_connection(app=app) as conn:
        post_id = fields["post_id"]
        seller_id = fields["seller_id"]
        own_id = current_user.get_id()
        if post_id:
            owner = conn.execute("SELECT seller_id FROM posts WHERE obj_id = ?", [post_id]).fetchone()
            if owner is None:
                abort(404)
            seller_id = str(owner[0])
        else:
            seller_id = seller_id or own_id
        if not current_user.is_admin and seller_id != own_id:
            abort(403)

        generator = _preview_label_generator(conn)
        scientific_name = fields["sciname"]
        plain_name = fields["popname"]
        description = fields["description"]
        remainder = generator.description_overflow_text(scientific_name, plain_name, description)
        if not remainder:
            return jsonify(overflow=False)

        seller = conn.execute(
            "SELECT seller_id, name, phone, aquarium_club FROM sellers WHERE seller_id = ?",
            [seller_id],
        ).fetchone()
        sale = conn.execute(
            "SELECT sale_type FROM all_types WHERE type_id = ?", [fields["type"]],
        ).fetchone()
        if seller is None or sale is None:
            abort(400)
        fee = conn.execute("SELECT extra_label_fee FROM auction_info").fetchone()[0]

    post = [
        post_id or 0, plain_name, scientific_name,
        _draft_price(fields["fixed_price"]) if sale[0] == "fixed_price" else None,
        _draft_price(fields["min_price"]) if sale[0] == "auction" else None,
        sale[0], None, description,
    ]
    ordinary = make_label_preview_png(generator, seller, post)
    extra = make_label_preview_png(generator, seller, post + [remainder])
    return jsonify(
        overflow=True,
        ordinary=base64.b64encode(ordinary).decode("ascii"),
        extra=base64.b64encode(extra).decode("ascii"),
        fee=fee,
        provisional_number=not post_id,
    )


def _png_response(png):
    response = Response(png, mimetype="image/png")
    response.headers["Cache-Control"] = "no-store"
    return response


def register_routes(app):
    """Register label-preview helpers and endpoints on an existing application."""
    app.jinja_env.globals["label_description_overflows"] = (
        lambda sci_name, pop_name, description: _overflow_label_generator(app).description_overflows(
            sci_name,
            pop_name,
            description,
        )
    )

    if "draft_label_warning" not in app.view_functions:
        @app.route("/label_preview/draft", methods=["POST"])
        @login_required
        def draft_label_warning():
            response = _draft_warning(app)
            response.headers["Cache-Control"] = "no-store"
            return response

    if "label_preview_image" not in app.view_functions:
        @app.route("/label_preview/<int:post_id>.png", endpoint="label_preview_image")
        @login_required
        def label_preview_image(post_id):
            label_generator, seller, post, _ = _load_preview_data(app, post_id)
            png = make_label_preview_png(label_generator, seller, post)
            return _png_response(png)

    if "extra_label_preview_image" not in app.view_functions:
        @app.route(
            "/label_preview/<int:post_id>/extra.png",
            endpoint="extra_label_preview_image",
        )
        @login_required
        def extra_label_preview_image(post_id):
            label_generator, seller, post, extra_text = _load_preview_data(app, post_id)
            if not extra_text:
                abort(404)

            extra_post = post + [extra_text]
            png = make_label_preview_png(label_generator, seller, extra_post)
            return _png_response(png)
