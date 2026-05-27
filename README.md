# Azéle

> _Everyday elegance, rooted in tradition._

A handcrafted jewellery boutique webapp — a beautiful public shop, a private Catalogue Studio for adding pieces, and one-tap WhatsApp ordering.

- **Public shop** — gallery of jewellery, filterable by category, every piece has an "Order on WhatsApp" button
- **Catalogue Studio** (`/admin`) — upload new pieces with photo, price, description, backdrop swatch
- **WhatsApp ordering** — all CTAs open `wa.me/918081482055` with a pre-filled, branded message

---

## Stack

- **Frontend** — single-page HTML with Tailwind (CDN), Alpine.js, custom CSS, Google Fonts (Italiana, Cormorant Garamond, Great Vibes, Cormorant Infant, Inter)
- **Backend** — Flask + Flask-Cors, JSON-file storage, multipart image uploads, gunicorn for production
- **Deploy** — Render (one web service serves both the shop and the API)

---

## Run locally

```bash
# 1. Install Python dependencies
pip install -r backend/requirements.txt

# 2. Start the server
python backend/app.py
```

Then visit:
- **Shop** → http://localhost:5050/
- **Catalogue Studio** → http://localhost:5050/admin
- **API** → http://localhost:5050/api/products

The first run seeds 6 demo pieces. Add your own in the Studio (they save to `backend/data/products.json` and `backend/data/uploads/`).

---

## Deploy on Render

1. Push this repo to GitHub.
2. In Render, click **New → Blueprint** and connect this repo.
3. Render reads [`render.yaml`](./render.yaml) and provisions one free web service.
4. After ~2 minutes, your shop is live at `https://azele.onrender.com` (or whatever subdomain Render gives you).

**⚠️ Free-tier caveat:** Render's free disk is *ephemeral* — uploaded photos and `products.json` are wiped on every redeploy. For permanent storage, upgrade and attach a Render Disk mounted at `/opt/render/project/src/backend/data`.

---

## Configuration

Edit [`index.html`](./index.html) → search for `window.AZELE`:

```js
window.AZELE = {
  API_BASE: location.port === '5174' ? 'http://localhost:5050' : '',
  WA_NUMBER: '918081482055',  // ← your WhatsApp number, international format, no '+' or spaces
};
```

---

## Project structure

```
azele/
├── index.html              # Public shop (served by Flask at /)
├── styles.css              # Custom CSS
├── render.yaml             # Render deployment blueprint
└── backend/
    ├── app.py              # Flask app — shop, admin, API, uploads
    ├── requirements.txt    # Flask, flask-cors, gunicorn
    ├── templates/
    │   └── admin.html      # Catalogue Studio UI
    └── data/
        ├── products.json   # auto-created on first run (gitignored)
        └── uploads/        # uploaded jewellery photos (gitignored)
```

---

Handcrafted with love.
