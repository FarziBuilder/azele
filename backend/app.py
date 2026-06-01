"""Azéle catalogue backend — Flask app with admin UI + JSON-backed products & categories API."""
import json
import os
import re
import secrets
import time
import uuid
from datetime import timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, jsonify, redirect, render_template, request,
                   send_from_directory, session, url_for)
from flask_cors import CORS
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent  # the azele/ directory (holds the static frontend)
DATA = BASE / "data"
UPLOADS = DATA / "uploads"
DB = DATA / "products.json"
CAT_DB = DATA / "categories.json"

DATA.mkdir(exist_ok=True)
UPLOADS.mkdir(exist_ok=True)

ALLOWED_EXT = {"png", "jpg", "jpeg", "webp", "gif", "avif"}

# Seeded on first run — captions & gradients mirror the original homepage cards.
DEFAULT_CATEGORIES = [
    {"id": "necklaces", "name": "Necklaces",   "caption": "Pendants, chokers & layered chains", "bg": "radial-gradient(circle at 30% 30%, #F7E6C2, #E0C58A 60%, #B68B47)"},
    {"id": "earrings",  "name": "Earrings",    "caption": "Studs, jhumkas & dainty drops",      "bg": "radial-gradient(circle at 70% 30%, #F1DCC7, #D7B989 60%, #A07E3F)"},
    {"id": "bracelets", "name": "Bracelets",   "caption": "Tennis, beaded & cuff styles",       "bg": "radial-gradient(circle at 50% 60%, #F7E6C2, #C9A567 60%, #8B6A30)"},
    {"id": "rings",     "name": "Rings",       "caption": "Statement, stackable & solitaires",  "bg": "radial-gradient(circle at 30% 60%, #F1DCC7, #C9A567 65%, #5C4630)"},
    {"id": "anklets",   "name": "Anklets",     "caption": "Charms, payals & beaded delights",   "bg": "radial-gradient(circle at 60% 40%, #F1DCC7, #DCB984 60%, #A07E3F)"},
    {"id": "sets",      "name": "Bridal Sets", "caption": "Curated for the big day",            "bg": "radial-gradient(circle at 50% 30%, #F1DCC7, #C9A567 60%, #5C4630)"},
]

PRESET_BGS = [
    {"name": "Champagne glow",  "value": "radial-gradient(circle at 30% 30%, #F4EADB, #C9A567)"},
    {"name": "Sunset honey",    "value": "radial-gradient(circle at 70% 30%, #F1DCC7, #A07E3F)"},
    {"name": "Soft amber",      "value": "radial-gradient(circle at 50% 60%, #F4EADB, #A07E3F)"},
    {"name": "Mocha drift",     "value": "radial-gradient(circle at 30% 60%, #F1DCC7, #5C4630)"},
    {"name": "Twilight gold",   "value": "radial-gradient(circle at 50% 30%, #F1DCC7, #5C4630)"},
    {"name": "Ivory shimmer",   "value": "radial-gradient(circle at 50% 50%, #F4EADB, #C9A567)"},
    {"name": "Pearl & espresso","value": "radial-gradient(circle at 40% 30%, #E8D9BE, #5C4630)"},
    {"name": "Linen sand",      "value": "radial-gradient(circle at 50% 50%, #F1DCC7, #A07E3F)"},
]

app = Flask(__name__)
CORS(app)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB cap on uploads

# ---- auth config (override on Render via env vars: AZELE_SECRET, ADMIN_USER, ADMIN_PASS) ----
app.secret_key = os.environ.get("AZELE_SECRET") or secrets.token_hex(32)
ADMIN_USER = os.environ.get("ADMIN_USER", "arisha")
ADMIN_PASS = os.environ.get("ADMIN_PASS", "arishaAzele")

app.config.update(
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # Render sets RENDER=true on its platform — enable secure cookies there
    SESSION_COOKIE_SECURE=os.environ.get("RENDER", "").lower() == "true",
)


@app.after_request
def no_cache_api(resp):
    # Catalogue JSON must always be fresh so admin edits show up immediately.
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store, max-age=0"
    return resp


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


# ---------- JSON storage helpers ----------
def _load(path):
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def _save(path, items):
    with path.open("w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)


def load_db():
    return _load(DB)


def save_db(items):
    _save(DB, items)


def load_cats():
    return _load(CAT_DB)


def save_cats(items):
    _save(CAT_DB, items)


# ---------- image + slug helpers ----------
def allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def store_image(file, prefix):
    """Save an upload as <prefix>.<ext>, clearing any previous <prefix>.* first.

    Returns a cache-busted /uploads URL, or None if no file was provided.
    Raises ValueError on an unsupported file type.
    """
    if not (file and file.filename):
        return None
    if not allowed(file.filename):
        raise ValueError("unsupported image type")
    ext = secure_filename(file.filename).rsplit(".", 1)[-1].lower()
    remove_images(prefix)
    fname = f"{prefix}.{ext}"
    file.save(UPLOADS / fname)
    return f"/uploads/{fname}?v={int(time.time())}"


def remove_images(prefix):
    """Delete every uploaded file matching <prefix>.*"""
    for old in UPLOADS.glob(prefix + ".*"):
        try:
            old.unlink()
        except OSError:
            pass


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s or "category"


def unique_slug(base: str, taken) -> str:
    slug, i = base, 2
    while slug in taken:
        slug = f"{base}-{i}"
        i += 1
    return slug


# ---------- seeding ----------
def seed_if_empty():
    if not CAT_DB.exists():
        cats = []
        for i, c in enumerate(DEFAULT_CATEGORIES):
            cats.append({**c, "image_url": None, "order": i})
        save_cats(cats)

    if not DB.exists():
        seed = [
            {"cat": "necklaces", "name": "Layla Pendant",  "subtitle": "Pearl drop on rose chain", "price": "1249", "description": "A delicate pearl drop suspended on a rose-gold tone chain — perfect for daily wear.", "bg": PRESET_BGS[0]["value"]},
            {"cat": "earrings",  "name": "Saanvi Jhumka",  "subtitle": "Traditional bell drop",    "price": "899",  "description": "Hand-finished jhumkas inspired by classic temple jewellery.",            "bg": PRESET_BGS[1]["value"]},
            {"cat": "bracelets", "name": "Mira Tennis",    "subtitle": "Cubic zirconia line",      "price": "1599", "description": "A timeless tennis bracelet with cushion-cut zirconia.",                  "bg": PRESET_BGS[2]["value"]},
            {"cat": "rings",     "name": "Diya Solitaire", "subtitle": "Princess-cut sparkle",     "price": "999",  "description": "A single, brilliant princess-cut stone set on a slim band.",            "bg": PRESET_BGS[3]["value"]},
            {"cat": "anklets",   "name": "Riya Payal",     "subtitle": "Beaded with charms",       "price": "799",  "description": "Soft chiming payal with tiny gold-toned charms.",                       "bg": PRESET_BGS[5]["value"]},
            {"cat": "sets",      "name": "Anaya Bridal",   "subtitle": "Choker + earrings",        "price": "4499", "description": "A coordinated bridal set — choker with matching jhumkas.",              "bg": PRESET_BGS[4]["value"]},
        ]
        for s in seed:
            s["id"] = uuid.uuid4().hex
            s["image_url"] = None
            s["created_at"] = int(time.time())
        save_db(seed)


# ================= PRODUCTS API =================
@app.get("/api/products")
def api_list():
    items = load_db()
    cat = request.args.get("cat")
    if cat and cat != "all":
        items = [p for p in items if p.get("cat") == cat]
    return jsonify(items)


@app.post("/api/products")
@login_required
def api_create():
    f = request.form
    name = (f.get("name") or "").strip()
    cat = (f.get("cat") or "").strip().lower()
    valid_cats = {c["id"] for c in load_cats()}
    if not name or cat not in valid_cats:
        return jsonify({"error": "name and a valid category are required"}), 400

    item = {
        "id": uuid.uuid4().hex,
        "cat": cat,
        "name": name,
        "subtitle": (f.get("subtitle") or "").strip(),
        "price": (f.get("price") or "0").strip(),
        "description": (f.get("description") or "").strip(),
        "bg": (f.get("bg") or PRESET_BGS[0]["value"]).strip(),
        "image_url": None,
        "created_at": int(time.time()),
    }
    try:
        item["image_url"] = store_image(request.files.get("image"), item["id"])
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    items = load_db()
    items.insert(0, item)
    save_db(items)
    return jsonify(item), 201


@app.delete("/api/products/<pid>")
@login_required
def api_delete(pid):
    items = load_db()
    if not any(p["id"] == pid for p in items):
        return jsonify({"error": "not found"}), 404
    remove_images(pid)
    save_db([p for p in items if p["id"] != pid])
    return "", 204


# ================= CATEGORIES API =================
@app.get("/api/categories")
def cat_list():
    cats = sorted(load_cats(), key=lambda c: c.get("order", 0))
    return jsonify(cats)


@app.post("/api/categories")
@login_required
def cat_create():
    f = request.form
    name = (f.get("name") or "").strip()
    if not name:
        return jsonify({"error": "a category name is required"}), 400

    cats = load_cats()
    cid = unique_slug(slugify(name), {c["id"] for c in cats})
    item = {
        "id": cid,
        "name": name,
        "caption": (f.get("caption") or "").strip(),
        "bg": (f.get("bg") or PRESET_BGS[0]["value"]).strip(),
        "image_url": None,
        "order": len(cats),
    }
    try:
        item["image_url"] = store_image(request.files.get("image"), f"cat_{cid}")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    cats.append(item)
    save_cats(cats)
    return jsonify(item), 201


@app.patch("/api/categories/<cid>")
@login_required
def cat_update(cid):
    cats = load_cats()
    cat = next((c for c in cats if c["id"] == cid), None)
    if not cat:
        return jsonify({"error": "not found"}), 404

    f = request.form
    if "name" in f and f.get("name", "").strip():
        cat["name"] = f["name"].strip()
    if "caption" in f:
        cat["caption"] = f["caption"].strip()
    if "bg" in f and f.get("bg", "").strip():
        cat["bg"] = f["bg"].strip()
    try:
        new_url = store_image(request.files.get("image"), f"cat_{cid}")
        if new_url:
            cat["image_url"] = new_url
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    save_cats(cats)
    return jsonify(cat)


@app.delete("/api/categories/<cid>")
@login_required
def cat_delete(cid):
    in_use = sum(1 for p in load_db() if p.get("cat") == cid)
    if in_use:
        return jsonify({
            "error": f"{in_use} piece(s) still use this category. Move or remove them first."
        }), 409

    cats = load_cats()
    if not any(c["id"] == cid for c in cats):
        return jsonify({"error": "not found"}), 404
    remove_images(f"cat_{cid}")
    save_cats([c for c in cats if c["id"] != cid])
    return "", 204


# ================= static + uploads =================
@app.get("/uploads/<path:fname>")
def uploads(fname):
    return send_from_directory(UPLOADS, fname)


@app.get("/")
def shop():
    return send_from_directory(ROOT, "index.html")


@app.get("/styles.css")
def shop_css():
    return send_from_directory(ROOT, "styles.css")


# ================= admin + auth =================
@app.get("/admin")
@login_required
def admin():
    return render_template("admin.html", bgs=PRESET_BGS)


@app.get("/admin/login")
def login():
    if session.get("admin"):
        return redirect(url_for("admin"))
    return render_template("login.html", error=None)


@app.post("/admin/login")
def login_post():
    u = (request.form.get("username") or "").strip()
    p = request.form.get("password") or ""
    if u == ADMIN_USER and p == ADMIN_PASS:
        session.clear()
        session["admin"] = True
        session.permanent = True
        nxt = request.args.get("next") or url_for("admin")
        if not nxt.startswith("/"):  # only allow same-site redirect targets
            nxt = url_for("admin")
        return redirect(nxt)
    return render_template("login.html", error="Wrong username or password."), 401


@app.post("/admin/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# Seed on import so it works under gunicorn (which never runs __main__)
seed_if_empty()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    print("\n  Azele server running")
    print("  --------------------")
    print(f"  Shop:   http://localhost:{port}/")
    print(f"  Admin:  http://localhost:{port}/admin")
    print(f"  API:    http://localhost:{port}/api/products\n")
    app.run(host="0.0.0.0", port=port, debug=True)
