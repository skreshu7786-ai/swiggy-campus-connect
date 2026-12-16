# Swiggy Campus Connect

**Tagline:** *Good Food. Better Prices. Together.*

Full-stack, AI-powered campus food ecosystem built with **React 18 + Vite + Tailwind CSS + Recharts** and **Python + FastAPI + PostgreSQL + Alembic + Argon2id + scikit-learn**.

## Key Implemented Capabilities

- **Security & Auth**: Argon2id password hashing, short-lived JWT access tokens + rotating refresh tokens with reuse detection, rate-limited 6-digit OTP college email verification & password reset, brute-force account lockout, strict RBAC, ownership checks, and `audit_logs`.
- **Affordable Food Discovery**: Budget filters (`<= ₹49 / ₹79 / ₹99 / ₹149 / ₹199`), meal slots, categories, rating & distance filters, student specials, combos, and restaurant price comparison.
- **Smart Group Ordering**: Shareable invite codes & links (`/group-order?code=HOSTEL5`), shared cart with edit/remove/leave/lock controls, GST + shared delivery + configurable tier discounts (`5% / 10% / 15%`), and individual split payment verification.
- **Payments (Razorpay Sandbox + Live-Ready)**: Payment order creation, HMAC-SHA256 signature verification, webhook signature verification, failed payment simulation, refund tracking, and restaurant settlement calculations.
- **Order Lifecycle & QR Pickup**: 12+ order statuses with validated transitions and `order_status_history`, replay-protected expiring QR tokens, itemized tax invoices, and support complaints.
- **Surplus Food Intelligence**: Food-safety inspection workflow (`pending_inspection` -> Admin approval -> student visibility), stock reservation, atomic locking, and automatic expiry deactivation.
- **AI Engines**: TF-IDF + time-slot recommender, ₹150 daily/weekly budget meal planner, Scikit-learn Ridge demand forecaster with held-out MAE/RMSE evaluation, and DB-grounded campus chatbot.
- **4 Role Dashboards**: Student, Restaurant Partner, Delivery Partner (with accept/reject, availability toggle, route map links & QR scanner), and Platform Admin.

## Windows Local Setup

### 1. Prerequisites
- **PostgreSQL 14+** running on `localhost:5432` (create DB `swiggy_campus_connect`)
- **Python 3.11+**
- **Node.js 18+**

### 2. Configure Environment
Copy `.env.example` to `.env` in `swiggy-campus-connect/` and set `DATABASE_URL` and `JWT_SECRET_KEY`:
```powershell
Copy-Item .env.example .env
```

### 3. Backend Setup & Alembic Migrations
```powershell
cd swiggy-campus-connect\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
API docs: `http://127.0.0.1:8000/docs`

### 4. Frontend Setup
```powershell
cd swiggy-campus-connect\frontend
npm.cmd install
npm.cmd run dev
```
App URL: `http://127.0.0.1:5173`

### 5. Run Automated Tests
```powershell
cd swiggy-campus-connect\backend
$env:ENVIRONMENT="testing"
python -m pytest -v -s
```

### 6. Docker Compose
```powershell
cd swiggy-campus-connect
docker compose up --build
```

## Demo Credentials (Password: `Campus@123`)

| Role | Email | Dashboard |
| :--- | :--- | :--- |
| **Verified Student** | `aarav@smail.iitm.ac.in` | `/` |
| **Restaurant Partner** | `partner@campusbites.in` | `/partner` |
| **Delivery Partner** | `rider@swiggycampus.in` | `/delivery` |
| **Platform Admin** | `admin@swiggycampus.in` | `/admin` |
