"""CareerConnect backend: Flask + SQLite + Permitted Job API Sync."""

from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
from datetime import date, datetime
from functools import wraps
from pathlib import Path
from typing import Any

from flask import Flask, g, jsonify, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

from seed_data import GOVERNMENT_SEED, PRIVATE_SEED

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "careerconnect.db"

app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")
app.secret_key = os.environ.get("CAREERCONNECT_SECRET", "careerconnect-dev-secret-change-me")


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_exc: BaseException | None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS government_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            organization TEXT NOT NULL,
            department TEXT DEFAULT '',
            recruitment_category TEXT NOT NULL,
            total_vacancies TEXT DEFAULT 'As per notice',
            post_name TEXT DEFAULT '',
            qualification TEXT DEFAULT 'Graduate',
            age_limit TEXT DEFAULT '',
            start_date TEXT DEFAULT '',
            last_date TEXT DEFAULT '',
            application_fee TEXT DEFAULT '',
            selection_process TEXT DEFAULT '',
            salary_pay_scale TEXT DEFAULT '',
            location TEXT DEFAULT 'All India',
            official_notification_url TEXT NOT NULL,
            official_apply_url TEXT NOT NULL,
            source_website TEXT DEFAULT 'Official Portal',
            last_verified_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Open',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS private_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company_name TEXT NOT NULL,
            company_logo TEXT DEFAULT '',
            description TEXT DEFAULT '',
            skills TEXT DEFAULT '',
            qualification TEXT DEFAULT 'Graduate',
            experience_required TEXT DEFAULT 'Freshers',
            salary_stipend TEXT DEFAULT 'As per company standards',
            job_type TEXT NOT NULL DEFAULT 'Full-Time',
            work_mode TEXT NOT NULL DEFAULT 'On-Site',
            location TEXT DEFAULT 'India',
            category TEXT NOT NULL DEFAULT 'Software Development',
            posted_date TEXT NOT NULL,
            deadline TEXT DEFAULT '',
            source_platform TEXT DEFAULT 'Company Career Page',
            original_posting_url TEXT NOT NULL UNIQUE,
            last_verified_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Open',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS saved_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            job_sector TEXT NOT NULL,
            job_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(user_id, job_sector, job_id),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            job_sector TEXT NOT NULL,
            job_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Applied on Official Portal',
            applied_at TEXT NOT NULL,
            UNIQUE(user_id, job_sector, job_id),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS sync_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            fetched_count INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            message TEXT DEFAULT '',
            synced_at TEXT NOT NULL
        );
        """
    )

    now = datetime.utcnow().isoformat()

    # Seed default admin if no admin exists
    admin = conn.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1").fetchone()
    if not admin:
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'admin', ?)",
            ("Portal Admin", "admin@careerconnect.in", generate_password_hash("admin123"), now),
        )

    gov_count = conn.execute("SELECT COUNT(*) FROM government_jobs").fetchone()[0]
    if gov_count == 0:
        for item in GOVERNMENT_SEED:
            conn.execute(
                """
                INSERT INTO government_jobs (
                    title, organization, department, recruitment_category, total_vacancies,
                    post_name, qualification, age_limit, start_date, last_date, application_fee,
                    selection_process, salary_pay_scale, location, official_notification_url,
                    official_apply_url, source_website, last_verified_date, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["title"], item["organization"], item["department"], item["recruitment_category"],
                    item["total_vacancies"], item["post_name"], item["qualification"], item["age_limit"],
                    item["start_date"], item["last_date"], item["application_fee"], item["selection_process"],
                    item["salary_pay_scale"], item["location"], item["official_notification_url"],
                    item["official_apply_url"], item["source_website"], item["last_verified_date"],
                    item["status"], now,
                ),
            )

    priv_count = conn.execute("SELECT COUNT(*) FROM private_jobs").fetchone()[0]
    if priv_count == 0:
        for item in PRIVATE_SEED:
            conn.execute(
                """
                INSERT OR IGNORE INTO private_jobs (
                    title, company_name, company_logo, description, skills, qualification,
                    experience_required, salary_stipend, job_type, work_mode, location, category,
                    posted_date, deadline, source_platform, original_posting_url,
                    last_verified_date, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["title"], item["company_name"], item["company_logo"], item["description"],
                    item["skills"], item["qualification"], item["experience_required"],
                    item["salary_stipend"], item["job_type"], item["work_mode"], item["location"],
                    item["category"], item["posted_date"], item["deadline"], item["source_platform"],
                    item["original_posting_url"], item["last_verified_date"], item["status"], now,
                ),
            )

    conn.commit()
    conn.close()


def current_user() -> sqlite3.Row | None:
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute("SELECT id, name, email, role FROM users WHERE id = ?", (uid,)).fetchone()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Authentication required."}), 401
        return fn(user, *args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Admin sign-in required."}), 401
        if user["role"] != "admin":
            return jsonify({"error": "Admin privileges required."}), 403
        return fn(user, *args, **kwargs)

    return wrapper


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    return text[:420] + ("..." if len(text) > 420 else "")


def _map_category(raw: str) -> str:
    val = (raw or "").lower()
    if "data" in val and "scien" in val:
        return "Data Science"
    if "data" in val:
        return "Data Analyst"
    if "ai" in val or "machine" in val or "ml" in val:
        return "Artificial Intelligence"
    if "cyber" in val or "secur" in val:
        return "Cybersecurity"
    if "full" in val:
        return "Full Stack Development"
    if "web" in val or "front" in val:
        return "Web Development"
    if "market" in val or "seo" in val:
        return "Digital Marketing"
    if "hr" in val or "human" in val or "recruit" in val:
        return "Human Resources"
    if "finan" in val or "account" in val:
        return "Finance"
    if "business" in val:
        return "Business Analyst"
    if "software" in val or "dev" in val or "eng" in val:
        return "Software Development"
    return "Engineering"


def _fetch_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "CareerConnectPortal/1.0 (+https://localhost)"},
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sync_permitted_private_feeds(db: sqlite3.Connection) -> dict[str, Any]:
    """Sync real listings from permitted public JSON APIs (Remotive & Arbeitnow)."""
    today = date.today().isoformat()
    now = datetime.utcnow().isoformat()
    added_total = 0
    messages: list[str] = []

    # 1. Remotive Public API
    try:
        data = _fetch_json("https://remotive.com/api/remote-jobs?limit=15")
        remotive_added = 0
        for job in data.get("jobs", []):
            url = (job.get("url") or "").strip()
            if not url:
                continue
            job_type_raw = (job.get("job_type") or "full_time").lower()
            job_type = "Internship" if "intern" in job_type_raw else ("Part-Time" if "part" in job_type_raw else "Full-Time")
            tags = ", ".join((job.get("tags") or [])[:6]) or "Remote Collaboration"
            cur = db.execute(
                """
                INSERT OR IGNORE INTO private_jobs (
                    title, company_name, company_logo, description, skills, qualification,
                    experience_required, salary_stipend, job_type, work_mode, location, category,
                    posted_date, deadline, source_platform, original_posting_url,
                    last_verified_date, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Remote', ?, ?, ?, '', 'Remotive Public API', ?, ?, 'Open', ?)
                """,
                (
                    (job.get("title") or "Remote Role").strip(),
                    (job.get("company_name") or "Company").strip(),
                    (job.get("company_logo") or "")[:200] or ((job.get("company_name") or "C")[0].upper()),
                    _strip_html(job.get("description") or ""),
                    tags,
                    "Graduate / Equivalent Skills",
                    "Freshers / Experienced",
                    (job.get("salary") or "Not disclosed").strip() or "Not disclosed",
                    job_type,
                    (job.get("candidate_required_location") or "Remote / Worldwide").strip(),
                    _map_category(job.get("category") or job.get("title") or ""),
                    (job.get("publication_date") or today)[:10],
                    url,
                    today,
                    now,
                ),
            )
            remotive_added += cur.rowcount
        added_total += remotive_added
        db.execute(
            "INSERT INTO sync_logs (source, fetched_count, status, message, synced_at) VALUES (?, ?, 'success', ?, ?)",
            ("Remotive Public API", remotive_added, f"Added {remotive_added} new listings", now),
        )
        messages.append(f"Remotive: +{remotive_added}")
    except Exception as exc:
        db.execute(
            "INSERT INTO sync_logs (source, fetched_count, status, message, synced_at) VALUES (?, 0, 'error', ?, ?)",
            ("Remotive Public API", str(exc)[:180], now),
        )
        messages.append("Remotive: unavailable")

    # 2. Arbeitnow Public API
    try:
        data = _fetch_json("https://www.arbeitnow.com/api/job-board-api")
        arbeit_added = 0
        for job in (data.get("data") or [])[:15]:
            url = (job.get("url") or "").strip()
            if not url:
                continue
            remote = bool(job.get("remote"))
            tags = ", ".join((job.get("tags") or [])[:6]) or "Tech & Operations"
            job_types = " ".join(job.get("job_types") or []).lower()
            job_type = "Internship" if "intern" in job_types else ("Part-Time" if "part" in job_types else "Full-Time")
            cur = db.execute(
                """
                INSERT OR IGNORE INTO private_jobs (
                    title, company_name, company_logo, description, skills, qualification,
                    experience_required, salary_stipend, job_type, work_mode, location, category,
                    posted_date, deadline, source_platform, original_posting_url,
                    last_verified_date, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'As per company', ?, ?, ?, ?, ?, '', 'Arbeitnow Public API', ?, ?, 'Open', ?)
                """,
                (
                    (job.get("title") or "Open Role").strip(),
                    (job.get("company_name") or "Employer").strip(),
                    ((job.get("company_name") or "E")[0].upper()),
                    _strip_html(job.get("description") or ""),
                    tags,
                    "Graduate / Relevant Experience",
                    "Freshers / Experienced",
                    job_type,
                    "Remote" if remote else "On-Site",
                    (job.get("location") or ("Remote" if remote else "Global")).strip(),
                    _map_category(tags + " " + (job.get("title") or "")),
                    today,
                    url,
                    today,
                    now,
                ),
            )
            arbeit_added += cur.rowcount
        added_total += arbeit_added
        db.execute(
            "INSERT INTO sync_logs (source, fetched_count, status, message, synced_at) VALUES (?, ?, 'success', ?, ?)",
            ("Arbeitnow Public API", arbeit_added, f"Added {arbeit_added} new listings", now),
        )
        messages.append(f"Arbeitnow: +{arbeit_added}")
    except Exception as exc:
        db.execute(
            "INSERT INTO sync_logs (source, fetched_count, status, message, synced_at) VALUES (?, 0, 'error', ?, ?)",
            ("Arbeitnow Public API", str(exc)[:180], now),
        )
        messages.append("Arbeitnow: unavailable")

    db.commit()
    return {"added": added_total, "summary": " · ".join(messages)}


# --- Frontend Routes ---

@app.route("/")
def serve_index():
    return send_from_directory(BASE_DIR, "index.html")


# --- Job Query Routes ---

@app.route("/api/jobs/government", methods=["GET"])
def list_government_jobs():
    db = get_db()
    q = (request.args.get("q") or "").strip().lower()
    category = (request.args.get("category") or "").strip()
    qualification = (request.args.get("qualification") or "").strip().lower()
    location = (request.args.get("location") or "").strip().lower()
    status = (request.args.get("status") or "").strip()
    sort = (request.args.get("sort") or "latest").strip()

    rows = [dict(r) for r in db.execute("SELECT * FROM government_jobs ORDER BY id DESC").fetchall()]
    filtered = []
    for r in rows:
        searchable = " ".join(
            [
                r["title"], r["organization"], r["department"], r["recruitment_category"],
                r["post_name"], r["qualification"], r["location"],
            ]
        ).lower()
        if q and q not in searchable:
            continue
        if category and category != "All":
            cat_l = category.lower()
            rec_l = r["recruitment_category"].lower()
            if cat_l == "defence":
                if not any(k in rec_l for k in ("defence", "air force", "navy", "army")):
                    continue
            elif cat_l == "central / state government":
                if not any(k in rec_l for k in ("central", "state", "ssc", "upsc")):
                    continue
            elif cat_l not in rec_l:
                continue
        if qualification and qualification not in r["qualification"].lower():
            continue
        if location and location not in r["location"].lower():
            continue
        if status and r["status"].lower() != status.lower():
            continue
        filtered.append(r)

    if sort == "closing_soon":
        filtered.sort(key=lambda x: (x["status"] != "Closing Soon", x["last_date"] or "9999-12-31"))

    return jsonify({"jobs": filtered, "total": len(filtered)})


@app.route("/api/jobs/private", methods=["GET"])
def list_private_jobs():
    db = get_db()
    q = (request.args.get("q") or "").strip().lower()
    category = (request.args.get("category") or "").strip()
    job_type = (request.args.get("job_type") or "").strip()
    work_mode = (request.args.get("work_mode") or "").strip()
    experience = (request.args.get("experience") or "").strip().lower()
    qualification = (request.args.get("qualification") or "").strip().lower()
    location = (request.args.get("location") or "").strip().lower()
    status = (request.args.get("status") or "").strip()
    sort = (request.args.get("sort") or "latest").strip()

    rows = [dict(r) for r in db.execute("SELECT * FROM private_jobs ORDER BY posted_date DESC, id DESC").fetchall()]
    filtered = []
    for r in rows:
        searchable = " ".join(
            [
                r["title"], r["company_name"], r["skills"], r["category"],
                r["qualification"], r["location"], r["work_mode"], r["job_type"],
            ]
        ).lower()
        if q and q not in searchable:
            continue
        if category and category != "All" and category.lower() not in r["category"].lower():
            continue
        if job_type and r["job_type"].lower() != job_type.lower():
            continue
        if work_mode and r["work_mode"].lower() != work_mode.lower():
            continue
        if experience:
            exp_l = r["experience_required"].lower()
            if experience == "freshers" and not any(k in exp_l for k in ("fresher", "0", "student")):
                continue
            if experience == "experienced" and "fresher" in exp_l and "experienced" not in exp_l and "1" not in exp_l and "2" not in exp_l:
                continue
        if qualification and qualification not in r["qualification"].lower():
            continue
        if location and location not in r["location"].lower() and location not in r["work_mode"].lower():
            continue
        if status and r["status"].lower() != status.lower():
            continue
        filtered.append(r)

    if sort == "closing_soon":
        filtered.sort(key=lambda x: (x["status"] != "Closing Soon", x["deadline"] or "9999-12-31"))

    return jsonify({"jobs": filtered, "total": len(filtered)})


# --- Auth Routes ---

@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    user = current_user()
    return jsonify({"user": dict(user) if user else None})


@app.route("/api/auth/register", methods=["POST"])
def auth_register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if len(name) < 2 or "@" not in email or len(password) < 6:
        return jsonify({"error": "Provide a valid name, email, and password (6+ chars)."}), 400
    db = get_db()
    if db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
        return jsonify({"error": "An account with this email already exists."}), 409
    now = datetime.utcnow().isoformat()
    cur = db.execute(
        "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'user', ?)",
        (name, email, generate_password_hash(password), now),
    )
    db.commit()
    session["user_id"] = cur.lastrowid
    return jsonify({"user": {"id": cur.lastrowid, "name": name, "email": email, "role": "user"}}), 201


@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401
    session["user_id"] = user["id"]
    return jsonify({"user": {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"]}})


@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})


# --- User Activity Routes (Saved & External Applications) ---

@app.route("/api/user/activity", methods=["GET"])
@login_required
def user_activity(user):
    db = get_db()
    saved = [
        dict(r)
        for r in db.execute(
            "SELECT job_sector, job_id, created_at FROM saved_jobs WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    ]
    apps = [
        dict(r)
        for r in db.execute(
            "SELECT job_sector, job_id, status, applied_at FROM applications WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    ]
    return jsonify({"saved": saved, "applications": apps})


@app.route("/api/user/save", methods=["POST"])
@login_required
def toggle_save_job(user):
    data = request.get_json(silent=True) or {}
    sector = data.get("job_sector")
    job_id = data.get("job_id")
    if sector not in ("gov", "private") or not isinstance(job_id, int):
        return jsonify({"error": "Invalid job reference."}), 400
    db = get_db()
    existing = db.execute(
        "SELECT id FROM saved_jobs WHERE user_id = ? AND job_sector = ? AND job_id = ?",
        (user["id"], sector, job_id),
    ).fetchone()
    if existing:
        db.execute("DELETE FROM saved_jobs WHERE id = ?", (existing["id"],))
        db.commit()
        return jsonify({"saved": False})
    db.execute(
        "INSERT INTO saved_jobs (user_id, job_sector, job_id, created_at) VALUES (?, ?, ?, ?)",
        (user["id"], sector, job_id, datetime.utcnow().isoformat()),
    )
    db.commit()
    return jsonify({"saved": True})


@app.route("/api/user/apply", methods=["POST"])
@login_required
def record_application(user):
    data = request.get_json(silent=True) or {}
    sector = data.get("job_sector")
    job_id = data.get("job_id")
    if sector not in ("gov", "private") or not isinstance(job_id, int):
        return jsonify({"error": "Invalid job reference."}), 400
    db = get_db()
    db.execute(
        """
        INSERT OR IGNORE INTO applications (user_id, job_sector, job_id, status, applied_at)
        VALUES (?, ?, ?, 'Redirected to Official Portal', ?)
        """,
        (user["id"], sector, job_id, datetime.utcnow().isoformat()),
    )
    db.commit()
    return jsonify({"ok": True})


# --- Admin Management & Verification Routes ---

def _valid_http_url(url: str) -> bool:
    return url.startswith("https://") or url.startswith("http://")


@app.route("/api/admin/jobs/government", methods=["POST"])
@admin_required
def admin_add_gov_job(_user):
    d = request.get_json(silent=True) or {}
    required = ["title", "organization", "recruitment_category", "official_notification_url", "official_apply_url"]
    if any(not (d.get(k) or "").strip() for k in required):
        return jsonify({"error": "Title, organization, category, notification URL, and apply URL are required."}), 400
    if not (_valid_http_url(d["official_notification_url"].strip()) and _valid_http_url(d["official_apply_url"].strip())):
        return jsonify({"error": "URLs must start with http:// or https://"}), 400

    today = date.today().isoformat()
    db = get_db()
    cur = db.execute(
        """
        INSERT INTO government_jobs (
            title, organization, department, recruitment_category, total_vacancies,
            post_name, qualification, age_limit, start_date, last_date, application_fee,
            selection_process, salary_pay_scale, location, official_notification_url,
            official_apply_url, source_website, last_verified_date, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            d["title"].strip(), d["organization"].strip(), (d.get("department") or "").strip(),
            d["recruitment_category"].strip(), (d.get("total_vacancies") or "As per notice").strip(),
            (d.get("post_name") or d["title"]).strip(), (d.get("qualification") or "Graduate").strip(),
            (d.get("age_limit") or "As per rules").strip(), (d.get("start_date") or today).strip(),
            (d.get("last_date") or "").strip(), (d.get("application_fee") or "Check official notice").strip(),
            (d.get("selection_process") or "As per official notification").strip(),
            (d.get("salary_pay_scale") or "As per Govt. Pay Matrix").strip(),
            (d.get("location") or "All India").strip(),
            d["official_notification_url"].strip(), d["official_apply_url"].strip(),
            (d.get("source_website") or "Official Recruitment Portal").strip(),
            (d.get("last_verified_date") or today).strip(),
            (d.get("status") or "Open").strip(),
            datetime.utcnow().isoformat(),
        ),
    )
    db.commit()
    return jsonify({"id": cur.lastrowid}), 201


@app.route("/api/admin/jobs/private", methods=["POST"])
@admin_required
def admin_add_private_job(_user):
    d = request.get_json(silent=True) or {}
    required = ["title", "company_name", "original_posting_url"]
    if any(not (d.get(k) or "").strip() for k in required):
        return jsonify({"error": "Title, company name, and original job posting URL are required."}), 400
    if not _valid_http_url(d["original_posting_url"].strip()):
        return jsonify({"error": "Original job posting URL must start with http:// or https://"}), 400

    today = date.today().isoformat()
    db = get_db()
    try:
        cur = db.execute(
            """
            INSERT INTO private_jobs (
                title, company_name, company_logo, description, skills, qualification,
                experience_required, salary_stipend, job_type, work_mode, location, category,
                posted_date, deadline, source_platform, original_posting_url,
                last_verified_date, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                d["title"].strip(), d["company_name"].strip(),
                (d.get("company_logo") or d["company_name"].strip()[0].upper()).strip(),
                (d.get("description") or "").strip(), (d.get("skills") or "").strip(),
                (d.get("qualification") or "Graduate").strip(),
                (d.get("experience_required") or "Freshers").strip(),
                (d.get("salary_stipend") or "As per company").strip(),
                (d.get("job_type") or "Full-Time").strip(),
                (d.get("work_mode") or "On-Site").strip(),
                (d.get("location") or "India").strip(),
                (d.get("category") or "Software Development").strip(),
                (d.get("posted_date") or today).strip(),
                (d.get("deadline") or "").strip(),
                (d.get("source_platform") or "Company Career Page").strip(),
                d["original_posting_url"].strip(),
                (d.get("last_verified_date") or today).strip(),
                (d.get("status") or "Open").strip(),
                datetime.utcnow().isoformat(),
            ),
        )
        db.commit()
        return jsonify({"id": cur.lastrowid}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "A job with this original posting URL already exists."}), 409


@app.route("/api/admin/jobs/<sector>/<int:job_id>", methods=["PATCH", "DELETE"])
@admin_required
def admin_modify_job(_user, sector: str, job_id: int):
    if sector not in ("government", "private"):
        return jsonify({"error": "Invalid sector."}), 400
    table = "government_jobs" if sector == "government" else "private_jobs"
    db = get_db()
    if request.method == "DELETE":
        db.execute(f"DELETE FROM {table} WHERE id = ?", (job_id,))
        db.commit()
        return jsonify({"deleted": True})

    d = request.get_json(silent=True) or {}
    status = d.get("status")
    if status not in ("Open", "Closing Soon", "Closed"):
        return jsonify({"error": "Invalid status."}), 400
    db.execute(
        f"UPDATE {table} SET status = ?, last_verified_date = ? WHERE id = ?",
        (status, date.today().isoformat(), job_id),
    )
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/admin/sync-private", methods=["POST"])
@admin_required
def admin_sync_private(_user):
    result = sync_permitted_private_feeds(get_db())
    return jsonify(result)


@app.route("/api/admin/sync-logs", methods=["GET"])
@admin_required
def admin_sync_logs(_user):
    logs = [
        dict(r)
        for r in get_db().execute("SELECT * FROM sync_logs ORDER BY id DESC LIMIT 10").fetchall()
    ]
    return jsonify({"logs": logs})


@app.route("/api/admin/inspect-url", methods=["POST"])
@admin_required
def admin_inspect_url(_user):
    """Safely read public HTML <title> and meta description for admin pre-fill (no auth/CAPTCHA bypass)."""
    d = request.get_json(silent=True) or {}
    url = (d.get("url") or "").strip()
    if not _valid_http_url(url):
        return jsonify({"error": "Enter a valid http/https URL."}), 400
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CareerConnectAdminHelper/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status != 200:
                return jsonify({"error": f"Site returned HTTP {resp.status}. Please enter details manually."}), 422
            raw = resp.read(120000).decode("utf-8", errors="ignore")
        title_match = re.search(r"<title[^>]*>(.*?)</title>", raw, re.IGNORECASE | re.DOTALL)
        desc_match = re.search(
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
            raw,
            re.IGNORECASE | re.DOTALL,
        )
        return jsonify(
            {
                "title": html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip() if title_match else "",
                "description": html.unescape(re.sub(r"\s+", " ", desc_match.group(1))).strip() if desc_match else "",
            }
        )
    except urllib.error.HTTPError as err:
        return jsonify({"error": f"Site restricted automated preview (HTTP {err.code}). Fill fields manually."}), 422
    except Exception:
        return jsonify({"error": "Could not preview URL. Fill fields manually."}), 422


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
