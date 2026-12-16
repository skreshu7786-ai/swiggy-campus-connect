# Production Deployment & Real-World Readiness Guide

## 1. Environment Separation
- **Development**: `ENVIRONMENT=development`, `PAYMENT_SANDBOX_MODE=true`, `COOKIE_SECURE=false`.
- **Testing**: `ENVIRONMENT=testing`, dedicated `TEST_DATABASE_URL` or isolated test DB.
- **Production**: `ENVIRONMENT=production`, `COOKIE_SECURE=true`, strong 64+ char `JWT_SECRET_KEY`, explicit `CORS_ORIGINS` (`https://campus.yourdomain.com`), and `PAYMENT_SANDBOX_MODE=false` with verified Razorpay keys.

## 2. Database Migrations & Backups (PostgreSQL)
- Run migrations prior to starting workers:
  ```bash
  alembic upgrade head
  ```
- Daily automated backup using `pg_dump`:
  ```bash
  pg_dump -Fc -h <host> -U <user> swiggy_campus_connect > backup_$(date +%F).dump
  ```
- Point-in-time recovery (PITR): enable WAL archiving in PostgreSQL or use managed RDS/Cloud SQL automated snapshots.

## 3. HTTPS & Reverse Proxy
- Terminate TLS at Nginx / Cloudflare / AWS ALB using Let's Encrypt or ACM certificates.
- Redirect all HTTP (`80`) traffic to HTTPS (`443`) and enable HSTS (`Strict-Transport-Security`) and `COOKIE_SECURE=true`.

## 4. Operational, Privacy, Food Safety & Payment Launch Checklist
- **Payments**: Complete Razorpay Merchant KYC, set live `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET`, and register `https://<domain>/api/payments/webhook` in Razorpay Dashboard for `payment.captured` and `payment.failed`.
- **Food Safety (Surplus & Partners)**: Verify each restaurant's FSSAI license document in Admin Ops (`Partner Approvals`) and require physical/photo temperature & batch checks before approving surplus listings (`safety_status=approved`).
- **Email/SMS/Push**: Configure `SMTP_*` credentials for real OTP delivery (sandbox OTP preview is automatically disabled when `ENVIRONMENT=production`). Configure MSG91/Twilio for SMS and Firebase Cloud Messaging for push notifications.
- **Monitoring & Scaling**: Collect structured logs (`audit_logs` + stdout JSON), monitor `/api/health`, attach Sentry SDK for exception alerts, and scale FastAPI behind Gunicorn/Uvicorn workers with PgBouncer connection pooling and Redis-backed rate limiting for multi-instance deployments.
