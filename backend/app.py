"""Azéle catalogue backend — Flask app with admin upload UI + JSON-backed product API."""
import json
import os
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

DATA.mkdir(exist_ok=True)
UPLOADS.mkdir(exist_ok=True)

CATEGORIES = ["necklaces", "earrings", "bracelets", "rings", "anklets", "sets"]
ALLOWED_EXT = {"png", "jpg", "jpeg", "webp", "gif", "avif"}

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


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def load_db():
    if not DB.exists():
        return []
    try:
        with DB.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def save_db(items):
    with DB.open("w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)


def allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def seed_if_empty():
    if DB.exists():
        return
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


# ---- API routes ----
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
    if not name or cat not in CATEGORIES:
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

    file = request.files.get("image")
    if file and file.filename:
        if not allowed(file.filename):
            return jsonify({"error": "unsupported image type"}), 400
        ext = secure_filename(file.filename).rsplit(".", 1)[-1].lower()
        fname = f"{item['id']}.{ext}"
        file.save(UPLOADS / fname)
        item["image_url"] = f"/uploads/{fname}"

    items = load_db()
    items.insert(0, item)
    save_db(items)
    return jsonify(item), 201


@app.delete("/api/products/<pid>")
@login_required
def api_delete(pid):
    items = load_db()
    target = next((p for p in items if p["id"] == pid), None)
    if not target:
        return jsonify({"error": "not found"}), 404
    if target.get("image_url"):
        img = UPLOADS / Path(target["image_url"]).name
        if img.exists():
            try:
                img.unlink()
            except OSError:
                pass
    items = [p for p in items if p["id"] != pid]
    save_db(items)
    return "", 204


@app.get("/uploads/<path:fname>")
def uploads(fname):
    return send_from_directory(UPLOADS, fname)


# ---- Public shop (serves the static frontend) ----
@app.get("/")
def shop():
    return send_from_directory(ROOT, "index.html")


@app.get("/styles.css")
def shop_css():
    return send_from_directory(ROOT, "styles.css")


# ---- Admin UI ----
@app.get("/admin")
@login_required
def admin():
    return render_template(
        "admin.html",
        categories=CATEGORIES,
        bgs=PRESET_BGS,
    )


# ---- Auth ----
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
        # only allow same-site redirect targets
        if not nxt.startswith("/"):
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
