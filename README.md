# FlaskShopper — Full-Stack E-Commerce Platform

A modern, production-ready e-commerce web application built with **Flask 3.1**, **SQLAlchemy 2.0**, **Neon Serverless PostgreSQL**, and **Cloudinary** cloud media storage, featuring a responsive storefront, dynamic AJAX shopping cart, order tracking, and an administrative management dashboard.

---

## Live Demo

- **Production Live Demo (Render)**: [https://your-render-demo-url.onrender.com](https://your-render-demo-url.onrender.com) *(Replace with your actual Render link)*
- **Health Check Endpoint**: `https://your-render-demo-url.onrender.com/health`

---

## Key Features

- **Storefront & Product Catalog**: Responsive product grid, Flash Sale promotional badges, automatic discount calculation, product detail views (`/product/<id>`), and instant catalog search (`/search`).
- **Dynamic Shopping Cart**: Real-time quantity updates (`+` / `-`) and item removal via AJAX (`/pluscart`, `/minuscart`, `/removecart`) with live order subtotal and shipping calculation.
- **Customer Authentication & Profiles**: Secure user registration and login powered by `Flask-Login`, `Flask-WTF` CSRF protection, and `Werkzeug` `scrypt` password hashing, plus profile management and password updates.
- **Order Placement & Fulfillment Tracking**: Seamless checkout workflow (`/place-order`) with automatic stock deduction, optional IntaSend M-Pesa STK Push integration, and visual delivery progress bars (`Pending`, `Accepted`, `Out for delivery`, `Delivered`, `Canceled`).
- **Admin Dashboard**: Role-protected backoffice (`/shop-items`, `/add-shop-items`, `/update-item/<id>`, `/view-orders`, `/update-order/<id>`) for full product CRUD, direct Cloudinary image uploads, and customer order status updates.
- **Cloud-Native Infrastructure**:
  - **Database**: **Neon PostgreSQL** with `Flask-Migrate` (Alembic) schema migrations and connection pooling.
  - **Media Storage**: **Cloudinary Python SDK** for cloud image hosting without relying on local server storage.
  - **WSGI Server**: Production-ready **Gunicorn** configuration (`gunicorn.conf.py`, `wsgi.py`).

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.11+, Flask 3.1, Gunicorn (WSGI) |
| **Database & ORM** | Neon PostgreSQL, SQLAlchemy 2.0, Flask-SQLAlchemy, Flask-Migrate (Alembic), `psycopg2-binary` |
| **Authentication & Forms** | Flask-Login, Flask-WTF, WTForms, Werkzeug Security (`scrypt`) |
| **Cloud Media Storage** | Cloudinary (`cloudinary` Python SDK) |
| **Payments** | IntaSend Python SDK (`intasend-python`) with automatic fallback checkout |
| **Frontend** | HTML5 (Jinja2 Templates), CSS3 (Bootstrap 5.3 + Custom Design System), Vanilla JS & jQuery AJAX |

---

## Project Structure

```text
FlaskShopper/
├── app.py                              # Application & Gunicorn entrypoint (app:app)
├── wsgi.py                             # WSGI entrypoint (wsgi:app)
├── gunicorn.conf.py                    # Production Gunicorn configuration
├── render.yaml                         # Render specification
├── requirements.txt                    # Pinned Python dependencies
├── .env.example                        # Environment variables template
├── .gitignore                          # Git ignore rules
├── migrations/                         # Alembic / Flask-Migrate schema migrations
│   ├── env.py
│   └── versions/
│       └── 0001_initial_schema.py      # Initial PostgreSQL schema
├── scripts/
│   ├── migrate_sqlite_to_neon.py       # Idempotent data migration (SQLite -> Neon PostgreSQL)
│   ├── migrate_images_to_cloudinary.py # Idempotent media migration (media/ -> Cloudinary)
│   └── verify_production_readiness.py  # Automated end-to-end test suite
└── src/
    ├── __init__.py                     # Application Factory (create_app), /health, error handlers
    ├── config.py                       # DevelopmentConfig & ProductionConfig
    ├── models/models.py                # SQLAlchemy models: Customer, Product, Cart, Order
    ├── forms/forms.py                  # Flask-WTF form definitions
    ├── auth/auth.py                    # Authentication & user profile routes
    ├── views/views.py                  # Storefront, product detail, search, cart & order routes
    ├── admin/admin.py                  # Admin inventory & order management routes
    ├── utils/cloudinary_helper.py      # Direct Cloudinary upload & image URL resolver
    ├── static/                         # Custom CSS (style.css, forms.css) & JS (myScript.js)
    └── templates/                      # Responsive Jinja2 HTML templates
```

---

## Local Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/NikaL25/OnlineStore_Flask.git
cd FlaskShopper
```

### 2. Create and Activate a Virtual Environment

- **Windows (PowerShell)**:
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  ```
- **Linux / macOS**:
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

### 3. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure Environment Variables (`.env`)

Copy `.env.example` to `.env` and fill in your credentials:

```bash
cp .env.example .env
```

```env
FLASK_APP=app.py
FLASK_ENV=development
SECRET_KEY=your_64_char_random_hex_secret_key

DATABASE_URL=postgresql://user:password@ep-example-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require
DATABASE_URL_UNPOOLED=postgresql://user:password@ep-example.eu-central-1.aws.neon.tech/neondb?sslmode=require

CLOUDINARY_CLOUD_NAME=your_cloud_name
CLOUDINARY_API_KEY=your_api_key
CLOUDINARY_API_SECRET=your_api_secret

PORT=10000
```

---

## Database Migrations & Data Sync

### Apply Schema Migrations to Neon PostgreSQL

```bash
flask db upgrade
```

### Migrate Existing Data from SQLite to Neon PostgreSQL

```bash
python scripts/migrate_sqlite_to_neon.py
```

### Migrate Existing Local Product Images to Cloudinary

```bash
python scripts/migrate_images_to_cloudinary.py
```

---

## Running the Application

### Development Server

```bash
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

### Production Server (Gunicorn)

```bash
gunicorn app:app --config gunicorn.conf.py
```

### Run Automated Verification Suite

```bash
python scripts/verify_production_readiness.py
```
