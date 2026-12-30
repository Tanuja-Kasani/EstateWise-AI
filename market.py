"""Seller accounts, listing authoring, public catalogue and moderation routes."""
from functools import wraps
from decimal import Decimal
from io import BytesIO
import json
import secrets
import time
from urllib.parse import urlencode
from uuid import uuid4

import click
from flask import (Blueprint, abort, current_app, g, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from api import service
from market_store import database
from market_validation import EMAIL, UNITS, amount, default_unit, listing
from services.prediction_service import BASES, BUILT, CATEGORIES, DETACHED, HOMES, SQFT

market = Blueprint("market", __name__)
STATUSES = dict(draft="Draft", pending="Pending approval", published="Published",
                rejected="Rejected", sold="Sold", withdrawn="Withdrawn")
IMAGE_LIMIT = 5
IMAGE_BYTES = 6 * 1024 * 1024
MARKET_ERRORS = {403: "You do not have access to this action.", 404: "This listing is unavailable.",
                 409: "The listing changed. Reload and try again.",
                 413: "The upload is too large.", 429: "Too many attempts. Try again later."}


def actor():
    if "market_actor" not in g:
        token = session.get("market_session")
        g.market_actor = database().execute("""
            SELECT a.id, a.role FROM market_accounts a JOIN market_sessions s ON s.account_id=a.id
            WHERE s.token=? AND s.expires_at>? AND a.revoked=0
        """, (token, int(time.time()))).fetchone() if token else None
    return g.market_actor


def page(screen, **values):
    values.setdefault("fields", values.get("criteria", {}))
    labels = current_app.extensions["estate_translations"] if session.get("lang") == "te" else {}
    translations = lambda key: labels.get(key, key)
    return render_template("market.html", screen=screen, page="market", lang=session.get("lang", "en"),
                           t=translations, labels=labels, csrf=session["csrf"], user=actor(),
                           categories=CATEGORIES, units=UNITS, statuses=STATUSES,
                           category_sets={"built": list(BUILT), "homes": list(HOMES), "detached": list(DETACHED)},
                           **values)


@market.errorhandler(403)
@market.errorhandler(404)
@market.errorhandler(409)
@market.errorhandler(413)
@market.errorhandler(429)
def market_error(error):
    session.setdefault("csrf", secrets.token_urlsafe(32))
    session.setdefault("owner", secrets.token_urlsafe(24))
    return page("error", error=MARKET_ERRORS[error.code]), error.code


@market.before_request
def setup():
    if request.method == "GET" and request.args.get("lang") in ("en", "te"):
        session["lang"] = request.args["lang"]
        query = request.args.to_dict()
        del query["lang"]
        return redirect(request.path + ("?" + urlencode(query) if query else ""), 303)
    if request.method == "GET":
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        if "owner" not in session:
            session["owner"] = secrets.token_urlsafe(24)
    if request.method == "POST":
        if request.endpoint == "market.upload":
            if not actor():
                abort(403)
            request.max_content_length = IMAGE_BYTES + 8192
            request.max_form_parts = 4
        token = request.form.get("csrf", "")
        expected = session.get("csrf")
        if not expected or not token.isascii() or not secrets.compare_digest(token, expected):
            abort(403)


def require(admin=False):
    def decorate(view):
        @wraps(view)
        def checked(*args, **kwargs):
            user = actor()
            if not user:
                if request.method != "GET" or admin:
                    abort(403)
                session["return_to_sell"] = request.path == "/sell"
                return redirect(url_for("market.login"))
            if admin and user["role"] != "admin":
                abort(403)
            return view(*args, **kwargs)
        return checked
    return decorate


def throttle(scope, limit, seconds):
    now = int(time.time())
    bucket = now // seconds
    db = database()
    with db:
        db.execute("DELETE FROM market_limits WHERE scope LIKE ? AND bucket < ?", (scope.split(":")[0] + ":%", bucket - 2))
        count = db.execute("""
            INSERT INTO market_limits VALUES (?, ?, 1)
            ON CONFLICT(scope, bucket) DO UPDATE SET attempts = CASE WHEN market_limits.attempts < ? THEN market_limits.attempts + 1 ELSE market_limits.attempts END
            RETURNING attempts
        """, (scope, bucket, limit + 1)).fetchone()["attempts"]
    if count > limit:
        abort(429)


def credentials():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if len(email) > 254 or not EMAIL.fullmatch(email) or not 12 <= len(password) <= 128:
        raise ValueError("Enter an email and a password of 12 to 128 characters.")
    return email, password


@market.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return page("register")
    throttle("register:" + (request.remote_addr or "unknown"), 8, 3600)
    try:
        email, password = credentials()
    except ValueError as error:
        return page("register", error=str(error)), 400
    db = database()
    with db:
        db.execute("INSERT INTO market_accounts(email,password_hash) VALUES (?,?) ON CONFLICT(email) DO NOTHING",
                   (email, generate_password_hash(password)))
    return redirect(url_for("market.login"), 303)


@market.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return page("login")
    throttle("login:" + (request.remote_addr or "unknown"), 15, 900)
    try:
        email, password = credentials()
    except ValueError:
        return page("login", error="Email or password is incorrect."), 400
    db = database()
    row = db.execute("SELECT * FROM market_accounts WHERE email=? AND revoked=0", (email,)).fetchone()
    if not check_password_hash(row["password_hash"] if row else current_app.config["MARKET_DUMMY_HASH"], password) or not row:
        return page("login", error="Email or password is incorrect."), 400
    token = secrets.token_urlsafe(32)
    with db:
        db.execute("DELETE FROM market_sessions WHERE expires_at<=? OR token=?", (int(time.time()), session.get("market_session")))
        db.execute("INSERT INTO market_sessions VALUES (?,?,?)", (token, row["id"], int(time.time()) + 43200))
    session["market_session"] = token
    session["csrf"] = secrets.token_urlsafe(32)
    return redirect(url_for("market.edit" if session.pop("return_to_sell", False) else "market.dashboard"), 303)


@market.post("/logout")
def logout():
    db = database()
    with db:
        db.execute("DELETE FROM market_sessions WHERE token=?", (session.pop("market_session", None),))
    session["csrf"] = secrets.token_urlsafe(32)
    return redirect(url_for("home"), 303)


@market.cli.command("create-admin")
@click.argument("email")
@click.password_option()
def create_admin(email, password):
    """Create the first moderator from a trusted terminal."""
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email) or not 12 <= len(password) <= 128:
        raise click.ClickException("Use a valid email and a password of 12 to 128 characters.")
    db = database()
    with db:
        cursor = db.execute("INSERT INTO market_accounts(email,password_hash,role) VALUES (?,?, 'admin') ON CONFLICT(email) DO NOTHING",
                            (email, generate_password_hash(password)))
        if not cursor.rowcount:
            raise click.ClickException("That account already exists.")
    click.echo("Moderator account created.")


def owned(reference):
    row = database().execute("SELECT * FROM market_listings WHERE id=? AND owner=?", (reference, actor()["id"])).fetchone()
    if not row:
        abort(404)
    return row


def public_row(reference):
    return database().execute("SELECT * FROM market_listings WHERE id=? AND status='published'", (reference,)).fetchone()


def latest_listings():
    rows = database().execute("""
        SELECT * FROM market_listings WHERE status='published'
        ORDER BY published_at DESC, id LIMIT 3
    """)
    return [display(row) for row in rows]


def public_summary(row):
    item = display(row)
    fields = item["fields"]
    return {
        "property_id": row["id"], "data_type": "seller_listed", "price_type": "seller_asking_price",
        "title": fields["title"], "property_category": row["category"], "location": item["path"],
        "asking_price_inr": row["price"], "area_sqft": row["area_sqft"], "area_basis": None,
        "area": fields["area"], "area_unit": fields["area_unit"], "estimate": None,
        "bhk": fields.get("bhk"), "bathrooms": fields.get("bathrooms"), "amenities": fields.get("amenities"),
        "building_age_years": fields.get("building_age"), "road_access": fields.get("road_access"),
        "property_subtype": fields.get("subtype"), "irrigation": fields.get("irrigation"),
        "water_source": fields.get("water_source"), "land_use": fields.get("land_use"),
        "photo_url": url_for("market.photo", image_id=item["photos"][0]) if item["photos"] else None,
    }


def display(row, private=False):
    result = dict(row)
    unit = default_unit(row["category"])
    result["area_parts"] = []
    for key in (("acre", "cent") if unit == "acre" else (unit,)):
        value = round(row["area_sqft"] / SQFT[key], 6)
        singular = {"acre": "Acre", "cent": "Cent", "sq ft": "Square foot", "sq yd": "Square yard"}
        result["area_parts"].append((f"{value:,.6f}".rstrip("0").rstrip("."), singular[key] if value == 1 else UNITS[key]))
    fields = json.loads(result.pop("form"))
    if not private and not fields.get("publish_phone"):
        fields.pop("phone", None)
        fields.pop("whatsapp", None)
    result["fields"] = fields
    result["path"] = service("locations").path(row["location_id"]) if row["location_id"] else []
    if fields.get("latitude"):
        result["map_url"] = "https://www.google.com/maps/search/?" + urlencode(
            {"api": 1, "query": fields["latitude"] + "," + fields["longitude"]})
    elif fields.get("maps"):
        result["map_url"] = fields["maps"]
    elif result["path"]:
        result["general_map"] = True
        result["map_url"] = "https://www.google.com/maps/search/?" + urlencode(
            {"api": 1, "query": ", ".join(item["name"] for item in reversed(result["path"]))})
    result["photos"] = [item["id"] for item in database().execute(
        "SELECT id FROM market_images WHERE listing_id=? ORDER BY rowid", (row["id"],))]
    result["price_label"] = indian(row["price"])
    if row["price"] >= 100000:
        factor, unit = (10000000, "crore") if row["price"] >= 10000000 else (100000, "lakh")
        result["price_compact"] = "₹" + format(Decimal(row["price"]) / factor, "f")
        result["compact_unit"] = unit
    return result


def indian(price):
    digits = str(price)
    tail = digits[-3:]
    head = digits[:-3]
    pairs = []
    while head:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join([*pairs, tail])


@market.get("/my-properties")
@require()
def dashboard():
    rows = database().execute("SELECT * FROM market_listings WHERE owner=? ORDER BY updated_at DESC LIMIT 100", (actor()["id"],))
    return page("dashboard", listings=[display(row, private=True) for row in rows])


def form_page(reference=None, fields=None, error=None, status=200):
    row = owned(reference) if reference else None
    item = display(row, private=True) if row else None
    if fields is None:
        fields = item["fields"] if item else {}
    path = []
    if fields.get("location_id"):
        try:
            path = service("locations").path(fields["location_id"])
        except ValueError:
            pass
    return page("edit", item=item, fields=fields, location_path=path, error=error), status


@market.route("/sell", methods=["GET", "POST"])
@market.route("/my-properties/<reference>/edit", methods=["GET", "POST"])
@require()
def edit(reference=None):
    if request.method == "GET":
        return form_page(reference)
    row = owned(reference) if reference else None
    if row and row["status"] in ("sold", "withdrawn"):
        abort(409)
    try:
        data, price, area = listing(request.form, service("locations"))
    except ValueError as error:
        fields = {name: request.form.get(name, "") for name in request.form if name != "csrf"}
        return form_page(reference, fields, str(error), 400)
    db = database()
    reference = reference or "EW-" + uuid4().hex
    with db:
        if row is None:
            count = db.execute("SELECT COUNT(*) AS total FROM market_listings WHERE owner=?", (actor()["id"],)).fetchone()["total"]
            if count >= 100:
                abort(409)
            db.execute("INSERT INTO market_listings(id,owner) VALUES (?,?)", (reference, actor()["id"]))
        result = db.execute("""
            UPDATE market_listings SET status='draft', reason='', category=?,location_id=?,price=?,area_sqft=?,
                form=?,updated_at=CURRENT_TIMESTAMP
            WHERE id=? AND owner=? AND status NOT IN ('sold','withdrawn')
        """, (data["category"], data["location_id"], price, area, json.dumps(data), reference, actor()["id"]))
        if not result.rowcount:
            abort(409)
        if row and row["status"] in ("published", "pending"):
            audit(db, reference, "edited", "")
    return redirect(url_for("market.preview" if request.form.get("intent") == "preview" else "market.edit",
                            reference=reference), 303)


@market.get("/my-properties/<reference>/preview")
@require()
def preview(reference):
    return page("preview", item=display(owned(reference), private=True))


@market.post("/my-properties/<reference>/estimate")
@require()
def estimate(reference):
    row = owned(reference)
    item = display(row, private=True)
    fields = item["fields"]
    if not row["category"] or not row["location_id"] or row["area_sqft"] <= 0:
        return page("preview", item=item, error="Add a property type, location and area before estimating."), 400
    try:
        price = listing_prediction(row, fields)
    except ValueError:
        return page("preview", item=item, error="An estimate is unavailable for these details."), 400
    return page("preview", item=item, estimate_label=indian(round(price)))


def listing_prediction(row, fields):
    payload = {"property_category": row["category"], "location_id": row["location_id"],
               "area": float(fields["area"]), "area_unit": fields["area_unit"],
               "area_basis": next(iter(BASES[row["category"]]))}
    for name, key in (("road_access", "road_access"), ("irrigation", "irrigation")):
        if fields.get(key):
            payload[name] = fields[key]
    if row["category"] in HOMES:
        for name in ("bhk", "bathrooms"):
            if fields.get(name) and (name != "bhk" or int(fields[name]) > 0):
                payload[name] = int(fields[name])
    if fields.get("building_age"):
        payload["building_age_years"] = int(fields["building_age"])
    return service("predictions").predict(payload)["estimated_price_inr"]


@market.get("/listing/<reference>/comparison")
def comparison(reference):
    row = public_row(reference)
    if not row:
        abort(404)
    try:
        price = round(listing_prediction(row, json.loads(row["form"])))
    except (ValueError, KeyError, TypeError):
        return {"available": False}, 422
    difference = row["price"] - price
    return {"estimate": indian(price), "gap": indian(abs(difference)),
            "direction": "higher" if difference > 0 else "lower" if difference < 0 else "equal",
            "synthetic": True, "basis": next(iter(BASES[row["category"]]))}


def audit(db, reference, action, reason):
    db.execute("INSERT INTO market_audit(property_reference,actor,action,reason) VALUES (?,?,?,?)",
               (reference, actor()["id"], action, reason))


@market.post("/my-properties/<reference>/transition")
@require()
def transition(reference):
    row = owned(reference)
    action = request.form.get("action")
    allowed = {"submit": ("pending", ("draft", "rejected")), "sold": ("sold", ("published",)),
               "withdraw": ("withdrawn", ("draft", "pending", "published", "rejected")),
               "restore": ("draft", ("withdrawn",))}
    db = database()
    if action == "delete":
        with db:
            cursor = db.execute("DELETE FROM market_listings WHERE id=? AND owner=? AND status IN ('draft','withdrawn','rejected')",
                                (reference, actor()["id"]))
            if not cursor.rowcount:
                abort(409)
            audit(db, reference, "deleted", "")
    else:
        if action not in allowed or row["status"] not in allowed[action][1]:
            abort(409)
        if action == "submit":
            fields = json.loads(row["form"])
            supplied = {key: ("yes" if value else "") if isinstance(value, bool) else value for key, value in fields.items()}
            try:
                listing(supplied, service("locations"), complete=True)
            except ValueError as error:
                return page("preview", item=display(row, private=True), error=str(error)), 400
        with db:
            cursor = db.execute("""UPDATE market_listings SET status=?,updated_at=CURRENT_TIMESTAMP,reason=''
                 WHERE id=? AND owner=? AND status=? AND form=?""",
                                (allowed[action][0], reference, actor()["id"], row["status"], row["form"]))
            if not cursor.rowcount:
                abort(409)
            audit(db, reference, action, "")
    return redirect(url_for("market.dashboard"), 303)


def editable_media(reference):
    row = owned(reference)
    if row["status"] not in ("draft", "rejected"):
        abort(409)
    return row


def clean_image(upload):
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not upload:
        raise ValueError("Choose a JPEG, PNG or WebP photo.")
    original = upload.stream.read(IMAGE_BYTES + 1)
    if len(original) > IMAGE_BYTES:
        raise ValueError("A photo must be 6 MB or smaller.")
    try:
        with Image.open(BytesIO(original), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 20000000 or min(image.size) < 64 or getattr(image, "is_animated", False):
                raise ValueError("Use a still photo between 64 pixels and 20 megapixels.")
            photo = ImageOps.exif_transpose(image)
            photo.thumbnail((1600, 1600))
            clean = Image.new("RGB", photo.size, "white")
            clean.paste(photo.convert("RGB"))
            encoded = BytesIO()
            clean.save(encoded, "JPEG", quality=84, optimize=True)
            return encoded.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise ValueError("Choose a readable JPEG, PNG or WebP photo.") from None


@market.post("/my-properties/<reference>/photos")
@require()
def upload(reference):
    editable_media(reference)
    throttle(f"upload:{actor()['id']}", 30, 3600)
    try:
        photo = clean_image(request.files.get("photo"))
    except ValueError as error:
        return form_page(reference, error=str(error), status=400)
    db = database()
    with db:
        cursor = db.execute("""
            INSERT INTO market_images(id, listing_id, image)
            SELECT ?, id, ? FROM market_listings WHERE id=? AND owner=? AND status IN ('draft','rejected')
            AND (SELECT COUNT(*) FROM market_images WHERE listing_id=?) < ?
        """, (uuid4().hex, photo, reference, actor()["id"], reference, IMAGE_LIMIT))
        if not cursor.rowcount:
            abort(409)
    return redirect(url_for("market.edit", reference=reference), 303)


@market.post("/my-properties/<reference>/photos/<image_id>/remove")
@require()
def remove_photo(reference, image_id):
    editable_media(reference)
    db = database()
    with db:
        result = db.execute("""DELETE FROM market_images WHERE listing_id=? AND id=? AND EXISTS
            (SELECT 1 FROM market_listings WHERE id=? AND owner=? AND status IN ('draft','rejected'))""",
                            (reference, image_id, reference, actor()["id"]))
        if not result.rowcount:
            abort(404)
    return redirect(url_for("market.edit", reference=reference), 303)


@market.get("/listing-photo/<image_id>")
def photo(image_id):
    user = actor()
    row = database().execute("""
        SELECT i.image FROM market_images i JOIN market_listings l ON l.id=i.listing_id
        WHERE i.id=? AND (l.status='published' OR l.owner=? OR ?='admin')
    """, (image_id, user["id"] if user else None, user["role"] if user else None)).fetchone()
    if not row:
        abort(404)
    return send_file(BytesIO(row["image"]), mimetype="image/jpeg", conditional=False, download_name="property.jpg")


@market.get("/moderation")
@require(admin=True)
def moderation():
    db = database()
    rows = db.execute("SELECT * FROM market_listings WHERE status='pending' ORDER BY updated_at LIMIT 100")
    reports = db.execute("""SELECT r.*,l.status FROM market_reports r JOIN market_listings l ON r.listing_id=l.id
                         ORDER BY r.created_at DESC LIMIT 100""").fetchall()
    return page("moderation", listings=[display(row) for row in rows], reports=reports)


@market.post("/moderation/<reference>")
@require(admin=True)
def moderate(reference):
    action = request.form.get("action")
    reason = request.form.get("reason", "").strip()
    rules = {"approve": ("pending", "published"), "reject": ("pending", "rejected"),
             "unpublish": ("published", "withdrawn")}
    if action not in rules or len(reason) > 500 or (action != "approve" and not reason):
        abort(400)
    previous, state = rules[action]
    db = database()
    with db:
        updated = db.execute("""UPDATE market_listings SET status=?, reason=?, updated_at=CURRENT_TIMESTAMP,
            published_at=CASE WHEN ?='published' THEN CURRENT_TIMESTAMP ELSE published_at END
            WHERE id=? AND status=?""", (state, reason, state, reference, previous))
        if not updated.rowcount:
            abort(409)
        audit(db, reference, action, reason)
    return redirect(url_for("market.moderation"), 303)


@market.get("/listing/<reference>")
def detail(reference):
    row = public_row(reference)
    if not row:
        abort(404)
    return page("detail", item=display(row), saved=bool(database().execute(
        "SELECT 1 FROM saved_properties WHERE owner_id=? AND property_id=?", (session.get("owner"), reference)).fetchone()))


@market.post("/listing/<reference>/report")
def report(reference):
    row = public_row(reference)
    if not row:
        abort(404)
    throttle("report:" + (request.remote_addr or "unknown"), 8, 3600)
    reason = request.form.get("reason", "").strip()
    if not 5 <= len(reason) <= 500:
        return page("detail", item=display(row), error="Enter a report of 5 to 500 characters."), 400
    db = database()
    with db:
        inserted = db.execute("""INSERT INTO market_reports(listing_id,reason)
             SELECT id, ? FROM market_listings WHERE id=? AND status='published'""", (reason, reference))
        if not inserted.rowcount:
            abort(404)
    return page("detail", item=display(row), notice="Report received.")


@market.get("/buy")
def browse():
    locations = service("locations")
    query = request.args
    category = query.get("category", "")
    location_id = query.get("location_id", "")
    sort = query.get("sort", "new")
    try:
        if category and category not in CATEGORIES:
            raise ValueError("Choose a property type.")
        path = locations.path(location_id) if location_id else []
        budget = int(amount(query["budget"], 0, 1000000) * 100000) if query.get("budget") else 1000000000000
        minimum = amount(query.get("min_budget") or "0", 0, 1000000) * 100000
        if minimum > budget:
            raise ValueError("Maximum budget must be at least the minimum.")
        minimum = int(minimum.to_integral_value(rounding="ROUND_CEILING"))
        unit = query.get("area_unit") or default_unit(category)
        if unit not in SQFT:
            raise ValueError("Check the amount and unit.")
        low = float(amount(query["area_min"], 0, 10000000)) * SQFT[unit] if query.get("area_min") else 0
        high = float(amount(query["area_max"], 0, 10000000)) * SQFT[unit] if query.get("area_max") else 435600000000
        if low > high:
            raise ValueError("Maximum area must be at least the minimum.")
        road = query.get("road", "")
        if road not in ("", "paved", "gravel", "unpaved"):
            raise ValueError("Choose a road type.")
        number = int(query.get("page", 1))
        if not 1 <= number <= 10000:
            raise ValueError("Check the page number.")
    except ValueError as error:
        return page("browse", listings=[], alternatives=[], criteria=query, location_path=[],
                    error="Check your search filters." if str(error).startswith(("Unknown location ID", "invalid literal")) else str(error)), 400
    clause = "status='published' AND price BETWEEN ? AND ? AND area_sqft BETWEEN ? AND ?"
    args = [minimum, budget, low, high]
    bedrooms = query.get("bedrooms", "")
    if bedrooms:
        if bedrooms not in {str(i) for i in range(1, 31)}:
            abort(400)
        clause += " AND CAST(json_extract(form, '$.bhk') AS TEXT)=?"
        args.append(bedrooms)
    if road:
        clause += " AND json_extract(form, '$.road_access')=?"
        args.append(road)
    if category:
        clause += " AND category=?"
        args.append(category)
    if location_id:
        ids = locations.descendant_ids(location_id) | {location_id}
        exact = " AND location_id IN (SELECT value FROM json_each(?))"
        parameters = [*args, json.dumps(sorted(ids))]
    else:
        exact, parameters = "", args
    ordering = {"low": "price ASC,id", "high": "price DESC,id", "new": "published_at DESC,id"}.get(sort, "published_at DESC,id")
    db = database()
    rows = db.execute(f"SELECT * FROM market_listings WHERE {clause}{exact} ORDER BY {ordering} LIMIT 13 OFFSET ?",
                      (*parameters, (number - 1) * 12)).fetchall()
    alternatives = []
    if not rows and number == 1 and path:
        excluded = set(ids)
        for ancestor in reversed(path[:-1]):
            group = locations.descendant_ids(ancestor["location_id"]) | {ancestor["location_id"]}
            options = db.execute(f"""SELECT * FROM market_listings WHERE {clause}
                AND location_id IN (SELECT value FROM json_each(?))
                AND location_id NOT IN (SELECT value FROM json_each(?)) ORDER BY {ordering} LIMIT 4""",
                                 (*args, json.dumps(sorted(group)), json.dumps(sorted(excluded)))).fetchall()
            for option in options:
                item = display(option)
                item["explanation"] = {"mandal": "Within budget, another village in this mandal.",
                                       "district": "Within budget, another mandal in this district.",
                                       "state": "Within budget, another district in this state."}[ancestor["kind"]]
                if option["location_id"] == ancestor["location_id"]:
                    item["explanation"] = "Within budget, listed at mandal level."
                alternatives.append(item)
            excluded.update(group)
            if len(alternatives) >= 4:
                break
        if len(alternatives) < 4 and query.get("other_states") == "yes":
            options = db.execute(f"""SELECT * FROM market_listings WHERE {clause}
                AND location_id NOT IN (SELECT value FROM json_each(?)) ORDER BY {ordering} LIMIT ?""",
                                 (*args, json.dumps(sorted(excluded)), 4 - len(alternatives))).fetchall()
            for option in options:
                alternatives.append({**display(option), "explanation": "Within budget, in another supported state."})
    if not rows and len(alternatives) < 4 and number == 1:
        used = json.dumps([item["id"] for item in alternatives])
        scope = (json.dumps(sorted(ids)),) if location_id else ()
        missing = 4 - len(alternatives)
        if query.get("smaller_area") == "yes" and low:
            smaller = db.execute(f"""SELECT * FROM market_listings WHERE {clause}{exact}
                AND id NOT IN (SELECT value FROM json_each(?)) ORDER BY area_sqft DESC,id LIMIT ?""",
                (minimum, budget, 0, low, *args[4:], *scope, used, missing)).fetchall()
            alternatives.extend({**display(option), "explanation": "Within budget, below your minimum area."}
                                for option in smaller if option["area_sqft"] < low)
        if query.get("other_categories") == "yes" and category and len(alternatives) < 4:
            used = json.dumps([item["id"] for item in alternatives])
            different = db.execute(f"""SELECT * FROM market_listings WHERE status='published'
                AND price BETWEEN ? AND ? AND area_sqft BETWEEN ? AND ? AND category<>? {exact}
                AND (?='' OR json_extract(form, '$.road_access')=?)
                AND id NOT IN (SELECT value FROM json_each(?)) ORDER BY {ordering} LIMIT ?""",
                (minimum, budget, low, high, category, *scope, road, road, used, 4 - len(alternatives))).fetchall()
            alternatives.extend({**display(option), "explanation": "Within budget, a different property type."} for option in different)
    return page("browse", listings=[display(row) for row in rows[:12]], alternatives=alternatives[:4],
                criteria=query, fields=dict(query, area_unit=unit), location_path=path,
                next_page=number + 1 if len(rows) > 12 else None)


def distance_km(a, b, x, y):
    """Great-circle distance between two points in degrees."""
    from math import asin, cos, radians, sin, sqrt
    a, b, x, y = map(radians, (a, b, x, y))
    h = sin((x-a)/2)**2 + cos(a)*cos(x)*sin((y-b)/2)**2
    return 12742 * asin(sqrt(min(1, h)))


@market.post("/buy")
def nearby():
    form = request.form
    category = form.get("category", "")
    try:
        lat, lon = float(form["lat"]), float(form["lon"])
        radius = int(form.get("range") or form["radius"])
        number = int(form.get("page", 1))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180 and radius in (5, 10, 20)
                and 1 <= number <= 10000 and (not category or category in CATEGORIES)):
            abort(400)
    except (ValueError, KeyError):
        abort(400)
    bedrooms = form.get("bedrooms", "")
    budget = form.get("budget", "")
    if bedrooms and bedrooms not in {str(i) for i in range(1, 31)}:
        abort(400)
    try:
        ceiling = int(amount(budget, 0, 1000000) * 100000) if budget else None
    except ValueError:
        abort(400)
    matches = []
    rows = database().execute("""SELECT * FROM market_listings
        WHERE status='published' AND (?='' OR category=?) ORDER BY id""", (category, category))
    for row in rows:
        fields = json.loads(row["form"])
        if ceiling is not None and row["price"] > ceiling:
            continue
        if bedrooms and str(fields.get("bhk")) != bedrooms:
            continue
        if fields.get("latitude") and fields.get("longitude"):
            km = distance_km(lat, lon, float(fields["latitude"]), float(fields["longitude"]))
            if km <= radius:
                matches.append((km, row))
    matches.sort(key=lambda pair: pair[0])
    start = (number-1)*12
    listings = [dict(display(row), distance=round(km, 2)) for km, row in matches[start:start+12]]
    return page("browse", listings=listings, criteria={"category": category, "bedrooms": bedrooms, "budget": budget}, alternatives=[],
                location_path=[], radius=radius, number=number, more=len(matches)>start+12,
                lat=lat, lon=lon)
