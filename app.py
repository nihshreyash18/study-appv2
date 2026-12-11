import os, sqlite3, secrets, uuid, smtplib, threading
from email.message import EmailMessage
from datetime import datetime
from functools import wraps
from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, send_from_directory, abort)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.abspath(os.path.dirname(__file__))

# Optional settings file: put KEY=VALUE lines in config.env next to app.py
_cfg = os.path.join(BASE, "config.env")
if os.path.exists(_cfg):
    for _line in open(_cfg, encoding="utf-8"):
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

SUPPORT_EMAIL = os.environ.get("SUPPORT_EMAIL", "nihshreyash18@gmail.com")
SUPPORT_EMAIL_2 = os.environ.get("SUPPORT_EMAIL_2", "nishantkumaryadav155@gmail.com")
SUPPORT_EMAILS = [e for e in (SUPPORT_EMAIL, SUPPORT_EMAIL_2) if e]
FEEDBACK_EMAIL = os.environ.get("FEEDBACK_EMAIL", SUPPORT_EMAIL)
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")          # the Gmail address that sends the mail
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")  # a Gmail "App password"
UPLOADS = os.path.join(BASE, "uploads")
DB = os.path.join(BASE, "studyhub.db")
ALLOWED = {"pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "txt", "zip", "png", "jpg", "jpeg", "mp4", "mp3"}

# (slug, display name, emoji)
SUBJECTS = [("maths", "Maths", "➗"), ("sst", "SST", "🌍"), ("science", "Science", "🔬"),
            ("it", "IT", "💻"), ("hindi", "Hindi", "📖"), ("english", "English", "✍️")]
SUBJECT_NAMES = {s: n for s, n, _ in SUBJECTS}
# Students must leave feedback (once) before they can download. Set to False to disable.
REQUIRE_FEEDBACK = os.environ.get("REQUIRE_FEEDBACK", "1") == "1"

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-me-in-production")
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB
os.makedirs(UPLOADS, exist_ok=True)


# ---------- database ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()


def init_db():
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password TEXT,
        is_admin INTEGER DEFAULT 0, created TEXT);
    CREATE TABLE IF NOT EXISTS resources(
        id INTEGER PRIMARY KEY, title TEXT, description TEXT, subject TEXT,
        filename TEXT, original_name TEXT, link TEXT, created TEXT);
    CREATE TABLE IF NOT EXISTS downloads(
        id INTEGER PRIMARY KEY, user_id INTEGER, resource_id INTEGER, at TEXT,
        UNIQUE(user_id, resource_id));
    CREATE TABLE IF NOT EXISTS feedback(
        id INTEGER PRIMARY KEY, user_id INTEGER, rating INTEGER, message TEXT, created TEXT);
    """)
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@studyhub.com")
    admin_pass = os.environ.get("ADMIN_PASSWORD", "admin123")
    if not con.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
        con.execute("INSERT INTO users(name,email,password,is_admin,created) VALUES(?,?,?,1,?)",
                    ("Admin", admin_email, generate_password_hash(admin_pass), now()))
    con.commit()
    con.close()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------- auth helpers ----------
def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    return db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


@app.context_processor
def inject():
    return {"me": current_user(), "csrf": csrf_token(), "SUBJECTS": SUBJECTS,
            "SN": SUBJECT_NAMES, "require_fb": REQUIRE_FEEDBACK,
            "support_email": SUPPORT_EMAIL, "support_emails": SUPPORT_EMAILS}


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


@app.before_request
def check_csrf():
    if request.method == "POST":
        if request.form.get("csrf") != session.get("csrf"):
            abort(400, "Invalid form token. Reload the page and try again.")


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not current_user():
            flash("Please log in to continue.", "info")
            return redirect(url_for("login", next=request.path))
        return f(*a, **k)
    return w


def admin_required(f):
    @wraps(f)
    def w(*a, **k):
        u = current_user()
        if not u:
            return redirect(url_for("login", next=request.path))
        if not u["is_admin"]:
            abort(403)
        return f(*a, **k)
    return w


def allowed(name):
    return "." in name and name.rsplit(".", 1)[1].lower() in ALLOWED


def save_upload(file):
    if not file or not file.filename:
        return None, None
    if not allowed(file.filename):
        flash("File type not allowed.", "error")
        return None, None
    stored = uuid.uuid4().hex + "_" + secure_filename(file.filename)
    file.save(os.path.join(UPLOADS, stored))
    return stored, file.filename


# ---------- public / student routes ----------
@app.route("/")
def home():
    if not current_user():
        return redirect(url_for("login"))   # site opens on the login screen
    stats = {
        "resources": db().execute("SELECT COUNT(*) c FROM resources").fetchone()["c"],
        "students": db().execute("SELECT COUNT(*) c FROM users WHERE is_admin=0").fetchone()["c"],
        "downloads": db().execute("SELECT COUNT(*) c FROM downloads").fetchone()["c"],
    }
    return render_template("home.html", stats=stats)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        pw = request.form["password"]
        if not name or "@" not in email or len(pw) < 6:
            flash("Enter a name, a valid email and a password of 6+ characters.", "error")
        elif db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            flash("That email is already registered.", "error")
        else:
            db().execute("INSERT INTO users(name,email,password,created) VALUES(?,?,?,?)",
                         (name, email, generate_password_hash(pw), now()))
            db().commit()
            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET" and current_user():
        return redirect(url_for("home"))
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        u = db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if u and check_password_hash(u["password"], request.form["password"]):
            session.clear()
            session["uid"] = u["id"]
            nxt = request.args.get("next", "")
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = url_for("admin" if u["is_admin"] else "home")
            return redirect(nxt)
        flash("Wrong email or password.", "error")
    return render_template("auth.html", mode="login")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


def _send_mail(name, email, rating, msg):
    try:
        m = EmailMessage()
        m["Subject"] = f"StudyHub feedback: {rating}/5 from {name}"
        m["From"] = SMTP_USER
        m["To"] = FEEDBACK_EMAIL
        m["Reply-To"] = email
        m.set_content(f"Student: {name} <{email}>\nRating: {'★' * rating}{'☆' * (5 - rating)} ({rating}/5)\n\n{msg}\n")
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as s:
            s.starttls()
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.send_message(m)
    except Exception as e:  # never break the site because email failed
        print("Feedback email failed:", e)


def email_feedback(name, email, rating, msg):
    """Email new feedback to the owner (runs in the background). Needs SMTP_USER/SMTP_PASSWORD."""
    if SMTP_USER and SMTP_PASSWORD:
        threading.Thread(target=_send_mail, args=(name, email, rating, msg), daemon=True).start()


def has_feedback(uid):
    return db().execute("SELECT 1 FROM feedback WHERE user_id=?", (uid,)).fetchone() is not None


def subject_counts():
    return {r["subject"]: r["c"] for r in db().execute(
        "SELECT subject, COUNT(*) c FROM resources GROUP BY subject")}


def render_library(subject=""):
    q = request.args.get("q", "").strip()
    sql, args = "SELECT * FROM resources WHERE 1=1", []
    if q:
        sql += " AND (title LIKE ? OR description LIKE ?)"
        args += [f"%{q}%"] * 2
    if subject:
        sql += " AND subject=?"
        args.append(subject)
    items = db().execute(sql + " ORDER BY id DESC", args).fetchall()
    got = {r["resource_id"] for r in db().execute(
        "SELECT resource_id FROM downloads WHERE user_id=?", (session["uid"],))}
    need_fb = REQUIRE_FEEDBACK and not current_user()["is_admin"] and not has_feedback(session["uid"])
    return render_template("library.html", items=items, q=q, subject=subject, got=got,
                           counts=subject_counts(), need_fb=need_fb)


@app.route("/library")
@login_required
def library():
    return render_library()


@app.route("/subject/<slug>")
@login_required
def subject_page(slug):
    if slug not in SUBJECT_NAMES:
        abort(404)
    return render_library(slug)


@app.route("/support")
def support():
    return render_template("support.html")


@app.route("/feedback", methods=["GET", "POST"])
@login_required
def feedback():
    nxt = request.args.get("next", "")
    if not nxt.startswith("/") or nxt.startswith("//"):
        nxt = ""
    if request.method == "POST":
        msg = request.form.get("message", "").strip()
        try:
            rating = int(request.form.get("rating", 0))
        except ValueError:
            rating = 0
        if not 1 <= rating <= 5 or len(msg) < 5:
            flash("Please pick a star rating and write at least a few words.", "error")
        else:
            db().execute("INSERT INTO feedback(user_id,rating,message,created) VALUES(?,?,?,?)",
                         (session["uid"], rating, msg[:1000], now()))
            db().commit()
            u = current_user()
            email_feedback(u["name"], u["email"], rating, msg[:1000])
            flash("Thank you for your feedback! Downloads are unlocked.", "success")
            return redirect(nxt or url_for("library"))
    mine = db().execute("SELECT * FROM feedback WHERE user_id=? ORDER BY id DESC",
                        (session["uid"],)).fetchall()
    return render_template("feedback.html", mine=mine, nxt=nxt)


@app.route("/download/<int:rid>")
@login_required
def download(rid):
    r = db().execute("SELECT * FROM resources WHERE id=?", (rid,)).fetchone()
    if not r:
        abort(404)
    if REQUIRE_FEEDBACK and not current_user()["is_admin"] and not has_feedback(session["uid"]):
        flash("Please give us quick feedback first — it unlocks your downloads.", "info")
        return redirect(url_for("feedback", next=request.path))
    db().execute("INSERT INTO downloads(user_id,resource_id,at) VALUES(?,?,?) "
                 "ON CONFLICT(user_id,resource_id) DO UPDATE SET at=excluded.at",
                 (session["uid"], rid, now()))
    db().commit()
    if r["filename"]:
        return send_from_directory(UPLOADS, r["filename"], as_attachment=True,
                                   download_name=r["original_name"])
    if r["link"]:
        return redirect(r["link"])
    abort(404)


@app.route("/my-downloads")
@login_required
def my_downloads():
    rows = db().execute(
        "SELECT r.*, d.at FROM downloads d JOIN resources r ON r.id=d.resource_id "
        "WHERE d.user_id=? ORDER BY d.at DESC", (session["uid"],)).fetchall()
    return render_template("my_downloads.html", items=rows)


# ---------- admin ----------
@app.route("/admin")
@admin_required
def admin():
    d = db()
    return render_template(
        "admin.html",
        resources=d.execute(
            "SELECT r.*, (SELECT COUNT(*) FROM downloads WHERE resource_id=r.id) n "
            "FROM resources r ORDER BY id DESC").fetchall(),
        users=d.execute(
            "SELECT u.*, (SELECT COUNT(*) FROM downloads WHERE user_id=u.id) n "
            "FROM users u ORDER BY id").fetchall(),
        log=d.execute(
            "SELECT u.name, u.email, r.title, dl.at FROM downloads dl "
            "JOIN users u ON u.id=dl.user_id JOIN resources r ON r.id=dl.resource_id "
            "ORDER BY dl.at DESC LIMIT 50").fetchall(),
        feedback=d.execute(
            "SELECT f.*, u.name, u.email FROM feedback f JOIN users u ON u.id=f.user_id "
            "ORDER BY f.id DESC").fetchall())


@app.route("/admin/feedback/<int:fid>/delete", methods=["POST"])
@admin_required
def delete_feedback(fid):
    db().execute("DELETE FROM feedback WHERE id=?", (fid,))
    db().commit()
    flash("Feedback removed.", "success")
    return redirect(url_for("admin") + "#feedback")


@app.route("/admin/resource/new", methods=["GET", "POST"])
@app.route("/admin/resource/<int:rid>", methods=["GET", "POST"])
@admin_required
def edit_resource(rid=None):
    r = db().execute("SELECT * FROM resources WHERE id=?", (rid,)).fetchone() if rid else None
    if rid and not r:
        abort(404)
    if request.method == "POST":
        f = request.form
        if f.get("subject") not in SUBJECT_NAMES:
            flash("Choose a subject.", "error")
            return render_template("edit_resource.html", r=r)
        stored, orig = save_upload(request.files.get("file"))
        link = f.get("link", "").strip()
        if link and not link.startswith(("http://", "https://")):
            flash("Link must start with http:// or https://", "error")
            return render_template("edit_resource.html", r=r)
        if r:
            if stored and r["filename"]:
                try: os.remove(os.path.join(UPLOADS, r["filename"]))
                except OSError: pass
            db().execute(
                "UPDATE resources SET title=?,description=?,subject=?,link=?,"
                "filename=COALESCE(?,filename),original_name=COALESCE(?,original_name) WHERE id=?",
                (f["title"], f["description"], f["subject"].strip(), link, stored, orig, rid))
        else:
            if not stored and not link:
                flash("Upload a file or give a link.", "error")
                return render_template("edit_resource.html", r=None)
            db().execute(
                "INSERT INTO resources(title,description,subject,filename,original_name,link,created) "
                "VALUES(?,?,?,?,?,?,?)",
                (f["title"], f["description"], f["subject"].strip(), stored, orig, link, now()))
        db().commit()
        flash("Resource saved.", "success")
        return redirect(url_for("admin"))
    return render_template("edit_resource.html", r=r)


@app.route("/admin/resource/<int:rid>/delete", methods=["POST"])
@admin_required
def delete_resource(rid):
    r = db().execute("SELECT * FROM resources WHERE id=?", (rid,)).fetchone()
    if r:
        if r["filename"]:
            try: os.remove(os.path.join(UPLOADS, r["filename"]))
            except OSError: pass
        db().execute("DELETE FROM downloads WHERE resource_id=?", (rid,))
        db().execute("DELETE FROM resources WHERE id=?", (rid,))
        db().commit()
        flash("Resource deleted.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/user/<int:uid>/update", methods=["POST"])
@admin_required
def update_user(uid):
    action = request.form["action"]
    d = db()
    if uid == session["uid"] and action in ("delete", "demote"):
        flash("You can't remove your own admin account.", "error")
    elif action == "delete":
        d.execute("DELETE FROM downloads WHERE user_id=?", (uid,))
        d.execute("DELETE FROM users WHERE id=?", (uid,))
        flash("User deleted.", "success")
    elif action == "promote":
        d.execute("UPDATE users SET is_admin=1 WHERE id=?", (uid,)); flash("Promoted to admin.", "success")
    elif action == "demote":
        d.execute("UPDATE users SET is_admin=0 WHERE id=?", (uid,)); flash("Admin rights removed.", "success")
    elif action == "reset":
        pw = request.form.get("new_password", "")
        if len(pw) < 6:
            flash("New password must be 6+ characters.", "error")
        else:
            d.execute("UPDATE users SET password=? WHERE id=?", (generate_password_hash(pw), uid))
            flash("Password reset.", "success")
    d.commit()
    return redirect(url_for("admin") + "#students")


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, msg="Admins only."), 403


@app.errorhandler(404)
def notfound(_):
    return render_template("error.html", code=404, msg="Nothing here."), 404


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host="0.0.0.0", port=port)
  
