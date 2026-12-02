import os, re, secrets, sqlite3, time
from datetime import timedelta
from functools import wraps
from urllib.parse import urlsplit
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, jsonify, abort, send_from_directory
from translations import JS_TRANSLATION_KEYS, LANGUAGES, TRANSLATIONS
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
ON_VERCEL = os.environ.get("VERCEL") == "1"
DATA_DIR = "/tmp" if ON_VERCEL else BASE
DB = os.environ.get("DATABASE_PATH", os.path.join(DATA_DIR, "jrspeed.db"))
UPLOAD_DEFAULT = os.path.join(DATA_DIR, "uploads") if ON_VERCEL else os.path.join(BASE, "static", "uploads")
UP = os.environ.get("UPLOAD_DIR", UPLOAD_DEFAULT)
os.makedirs(UP, exist_ok=True)

app = Flask(__name__, static_folder=os.path.join(BASE, "public", "static"), static_url_path="/static")
secret_key = os.environ.get("SECRET_KEY")
if ON_VERCEL and not secret_key:
    raise RuntimeError("Vercel deploy uchun SECRET_KEY environment variable sozlang.")
app.secret_key = secret_key or "change-me-in-production"
app.config["MAX_CONTENT_LENGTH"] = 24 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = ON_VERCEL
app.permanent_session_lifetime = timedelta(days=30)

# mode: (nomi, birlik, agregatsiya, maksimal ruxsat etilgan qiymat)
MODES = {
    "speed": ("Tezlik", "km/h", "MAX", 45),
    "distance": ("Masofa", "km", "SUM", 100),
    "kick": ("Zarba kuchi", "km/h", "MAX", 150),
}

def tr(text):
    language = session.get("language", "uz")
    return TRANSLATIONS.get(language, {}).get(text, text)

def translated_modes():
    return {
        key: (tr(info[0]), info[1], info[2], info[3])
        for key, info in MODES.items()
    }

ALLOWED_IMG = {"png", "jpg", "jpeg", "webp", "gif"}
MEDIA_EXTENSIONS = {
    "image": ALLOWED_IMG,
    "video": {"mp4", "webm", "mov"},
    "audio": {"mp3", "m4a", "ogg", "wav", "webm"},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY AUTOINCREMENT, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
 phone TEXT UNIQUE NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
 avatar TEXT, bio TEXT DEFAULT '', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS results(
 id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, mode TEXT NOT NULL,
 value REAL NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS posts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, body TEXT NOT NULL,
 media TEXT, media_type TEXT, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS messages(
 id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER NOT NULL, recipient_id INTEGER NOT NULL,
 body TEXT NOT NULL DEFAULT '', media TEXT, media_type TEXT, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_res ON results(mode, user_id);
CREATE INDEX IF NOT EXISTS ix_messages_pair ON messages(sender_id, recipient_id, id);
"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

def q(sql, args=(), one=False):
    cur = db().execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows

def run(sql, args=()):
    cur = db().execute(sql, args)
    db().commit()
    return cur

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def init_db():
    db().executescript(SCHEMA)
    user_columns = {row["name"] for row in q("PRAGMA table_info(users)")}
    if "last_seen" not in user_columns:
        db().execute("ALTER TABLE users ADD COLUMN last_seen INTEGER")
    post_columns = {row["name"] for row in q("PRAGMA table_info(posts)")}
    if "media" not in post_columns:
        db().execute("ALTER TABLE posts ADD COLUMN media TEXT")
    if "media_type" not in post_columns:
        db().execute("ALTER TABLE posts ADD COLUMN media_type TEXT")
    db().commit()

with app.app_context():
    init_db()

@app.before_request
def load_user():
    g.user = q("SELECT * FROM users WHERE id=?", (session["uid"],), one=True) if "uid" in session else None

@app.context_processor
def inject():
    return dict(
        user=g.user,
        MODES=translated_modes(),
        ago=ago,
        tr=tr,
        current_language=session.get("language", "uz"),
        languages=LANGUAGES,
        js_translations={key: tr(key) for key in JS_TRANSLATION_KEYS},
    )

@app.route("/language", methods=["POST"])
def set_language():
    language = request.form.get("language", "")
    if language in LANGUAGES:
        session["language"] = language
        session.permanent = True
    target = request.form.get("next", "/")
    parsed = urlsplit(target)
    if parsed.netloc or not parsed.path.startswith("/") or parsed.path.startswith("//") or "\\" in parsed.path:
        target = url_for("home")
    return redirect(target)

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UP, filename)

def ago(ts):
    d = int(time.time()) - ts
    if d < 60: return tr("hozir")
    if d < 3600: return tr("{n} daqiqa oldin").format(n=d // 60)
    if d < 86400: return tr("{n} soat oldin").format(n=d // 3600)
    return time.strftime("%d.%m.%Y", time.localtime(ts))

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not g.user:
            if request.path.startswith("/api/"):
                return jsonify(error=tr("Avval tizimga kiring")), 401
            return redirect(url_for("login", next=request.path))
        return f(*a, **k)
    return w

def norm_phone(p):
    p = re.sub(r"[^\d+]", "", p or "")
    return p if re.fullmatch(r"\+?\d{9,15}", p) else None

def save_avatar(file):
    if not file or not file.filename: return None
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_IMG: return False
    name = f"{g.user['id']}_{secrets.token_hex(12)}.{ext}"
    file.save(os.path.join(UP, secure_filename(name)))
    return name

def save_media(file, allowed_kinds):
    if not file or not file.filename:
        return None, None
    ext = file.filename.rsplit(".", 1)[-1].lower()
    kind = next((name for name in allowed_kinds if ext in MEDIA_EXTENSIONS[name]), None)
    if not kind:
        raise ValueError("Rasm, video yoki audio formati qo'llab-quvvatlanmaydi.")
    name = f"{g.user['id']}_{secrets.token_hex(12)}.{ext}"
    file.save(os.path.join(UP, secure_filename(name)))
    return name, kind

def leaderboard(mode, limit=None):
    agg = MODES[mode][2]
    sql = f"""SELECT u.id,u.first_name,u.last_name,u.avatar,{agg}(r.value) v,COUNT(*) n
              FROM results r JOIN users u ON u.id=r.user_id WHERE r.mode=?
              GROUP BY u.id ORDER BY v DESC,u.id ASC"""
    args = [mode]
    if limit is not None:
        sql += " LIMIT ?"
        args.append(limit)
    return q(sql, args)

def my_rank(mode, uid):
    board = leaderboard(mode)
    for i, r in enumerate(board, 1):
        if r["id"] == uid: return i, r["v"]
    return None, None

def user_stats(uid):
    out = {}
    for m, (_, _, agg, _) in MODES.items():
        r = q(f"SELECT {agg}(value) v FROM results WHERE mode=? AND user_id=?", (m, uid), one=True)
        out[m] = r["v"] or 0
    return out

# ---------- sahifalar ----------
@app.route("/")
def home():
    totals = q("SELECT (SELECT COUNT(*) FROM users) u,(SELECT COUNT(*) FROM results) r", one=True)
    boards = {m: leaderboard(m, 5) for m in MODES}
    return render_template("home.html", boards=boards, totals=totals)

@app.route("/privacy")
def privacy():
    return render_template("privacy.html", contact_email=os.environ.get("CONTACT_EMAIL", "").strip())

@app.route("/contact")
def contact():
    return render_template("contact.html", contact_email=os.environ.get("CONTACT_EMAIL", "").strip())

@app.route("/blog")
def blog():
    return render_template("blog.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user: return redirect(url_for("home"))
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip() for k in ("first_name", "last_name", "phone", "email")}
        pw = request.form.get("password", "")
        phone = norm_phone(f["phone"])
        err = None
        if not f["first_name"] or not f["last_name"]: err = "Ism va familiyani kiriting."
        elif not phone: err = "Telefon raqam noto'g'ri (masalan +998901234567)."
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]): err = "Email noto'g'ri."
        elif len(pw) < 6: err = "Parol kamida 6 belgi bo'lsin."
        elif q("SELECT 1 FROM users WHERE phone=? OR email=?", (phone, f["email"].lower()), one=True):
            err = "Bu telefon yoki email allaqachon ro'yxatdan o'tgan."
        if err:
            flash(err, "err"); return render_template("auth.html", mode="register", f=f)
        try:
            cur = run("INSERT INTO users(first_name,last_name,phone,email,password,created) VALUES(?,?,?,?,?,?)",
                      (f["first_name"], f["last_name"], phone, f["email"].lower(), generate_password_hash(pw), int(time.time())))
        except sqlite3.IntegrityError:
            flash("Bu telefon yoki email allaqachon ro'yxatdan o'tgan.", "err")
            return render_template("auth.html", mode="register", f=f)
        session["uid"] = cur.lastrowid
        session.permanent = True
        return redirect(url_for("profile"))
    return render_template("auth.html", mode="register", f={})

@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user: return redirect(url_for("home"))
    if request.method == "POST":
        ident = request.form.get("ident", "").strip()
        pw = request.form.get("password", "")
        u = q("SELECT * FROM users WHERE phone=? OR email=?", (norm_phone(ident) or "-", ident.lower()), one=True)
        if u and check_password_hash(u["password"], pw):
            session.clear(); session["uid"] = u["id"]
            session.permanent = True
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("profile"))
        flash("Telefon/email yoki parol noto'g'ri.", "err")
    return render_template("auth.html", mode="login", f={})

@app.route("/logout")
def logout():
    if g.user:
        run("UPDATE users SET last_seen=NULL WHERE id=?", (g.user["id"],))
    session.clear(); return redirect(url_for("home"))

@app.route("/<mode>")
def tracker(mode):
    if mode not in MODES: abort(404)
    rank = mine = None
    if g.user:
        rank, _ = my_rank(mode, g.user["id"])
        mine = q("SELECT * FROM results WHERE user_id=? AND mode=? ORDER BY id DESC LIMIT 8", (g.user["id"], mode))
    info = (tr(MODES[mode][0]), MODES[mode][1], MODES[mode][2], MODES[mode][3])
    return render_template("tracker.html", mode=mode, info=info, board=leaderboard(mode), rank=rank, mine=mine)

@app.route("/api/result", methods=["POST"])
@login_required
def api_result():
    d = request.get_json(silent=True) or {}
    mode = d.get("mode")
    try: val = round(float(d.get("value")), 2)
    except (TypeError, ValueError): return jsonify(error=tr("Noto'g'ri qiymat")), 400
    if mode not in MODES or not (0 < val <= MODES[mode][3]):
        return jsonify(error=tr("Qiymat ruxsat etilgan oraliqdan tashqarida")), 400
    run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (g.user["id"], mode, val, int(time.time())))
    rank, total = my_rank(mode, g.user["id"])
    return jsonify(ok=True, rank=rank, total=total)

def profile_ctx(u):
    ranks = {m: my_rank(m, u["id"])[0] for m in MODES}
    posts = q("SELECT * FROM posts WHERE user_id=? ORDER BY id DESC LIMIT 50", (u["id"],))
    return dict(p=u, stats=user_stats(u["id"]), ranks=ranks, posts=posts,
                now=int(time.time()), online_window=75)

@app.route("/profile")
@login_required
def profile():
    return render_template("profile.html", own=True, **profile_ctx(g.user))

@app.route("/u/<int:uid>")
@login_required
def public_profile(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True) or abort(404)
    return render_template("profile.html", own=bool(g.user and g.user["id"] == uid), **profile_ctx(u))

@app.route("/post", methods=["POST"])
@login_required
def post():
    body = request.form.get("body", "").strip()[:500]
    try:
        media, media_type = save_media(request.files.get("media"), {"image", "video"})
    except ValueError as exc:
        flash(str(exc), "err")
        return redirect(url_for("profile"))
    if not body and not media:
        flash("Matn yoki rasm/video qo'shing.", "err")
        return redirect(url_for("profile"))
    run("INSERT INTO posts(user_id,body,media,media_type,created) VALUES(?,?,?,?,?)",
        (g.user["id"], body, media, media_type, int(time.time())))
    return redirect(url_for("profile"))

@app.route("/post/<int:pid>/delete", methods=["POST"])
@login_required
def post_delete(pid):
    run("DELETE FROM posts WHERE id=? AND user_id=?", (pid, g.user["id"]))
    return redirect(url_for("profile"))

@app.route("/chat")
@login_required
def chat():
    users = q("SELECT id,first_name,last_name,avatar,last_seen FROM users WHERE id!=? ORDER BY first_name,last_name",
              (g.user["id"],))
    now = int(time.time())
    return render_template("chat.html", contacts=users, contact=None, now=now, online_window=75)

@app.route("/chat/<int:uid>")
@login_required
def chat_with(uid):
    contact = q("SELECT id,first_name,last_name,avatar,last_seen FROM users WHERE id=?", (uid,), one=True)
    if not contact or uid == g.user["id"]:
        abort(404)
    users = q("SELECT id,first_name,last_name,avatar,last_seen FROM users WHERE id!=? ORDER BY first_name,last_name",
              (g.user["id"],))
    return render_template("chat.html", contacts=users, contact=contact, now=int(time.time()), online_window=75)

@app.route("/api/presence", methods=["POST"])
@login_required
def api_presence():
    now = int(time.time())
    run("UPDATE users SET last_seen=? WHERE id=?", (now, g.user["id"]))
    online_ids = [row["id"] for row in q("SELECT id FROM users WHERE last_seen>=?", (now - 75,))]
    users = q("SELECT id,first_name,last_name,avatar,last_seen FROM users WHERE id!=? ORDER BY first_name,last_name",
              (g.user["id"],))
    contacts = [{
        "id": row["id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "avatar_url": url_for("uploaded_file", filename=row["avatar"]) if row["avatar"] else None,
        "online": bool(row["last_seen"] and row["last_seen"] >= now - 75),
    } for row in users]
    return jsonify(ok=True, online_ids=online_ids, contacts=contacts)

@app.route("/api/chat/<int:uid>", methods=["GET", "POST"])
@login_required
def api_chat(uid):
    contact = q("SELECT id,last_seen FROM users WHERE id=?", (uid,), one=True)
    if not contact or uid == g.user["id"]:
        abort(404)
    if request.method == "GET":
        try:
            after = max(0, int(request.args.get("after", "0")))
        except ValueError:
            return jsonify(error=tr("Noto'g'ri xabar raqami")), 400
        pair = """SELECT m.id,m.sender_id,m.body,m.media,m.media_type,m.created,
                         u.first_name,u.last_name
                  FROM messages m JOIN users u ON u.id=m.sender_id
                  WHERE ((m.sender_id=? AND m.recipient_id=?) OR
                         (m.sender_id=? AND m.recipient_id=?))"""
        pair_args = (g.user["id"], uid, uid, g.user["id"])
        if after == 0:
            rows = q(pair + " ORDER BY m.id DESC LIMIT 100", pair_args)
            rows.reverse()
        else:
            rows = q(pair + " AND m.id>? ORDER BY m.id LIMIT 100", pair_args + (after,))
        return jsonify(messages=[{
            "id": row["id"], "sender_id": row["sender_id"], "body": row["body"],
            "media_type": row["media_type"],
            "media_url": url_for("uploaded_file", filename=row["media"]) if row["media"] else None,
            "created": ago(row["created"]), "name": row["first_name"] + " " + row["last_name"],
        } for row in rows], online=bool(contact["last_seen"] and contact["last_seen"] >= int(time.time()) - 75))

    body = request.form.get("body", "").strip()[:2000]
    try:
        media, media_type = save_media(request.files.get("media"), {"image", "video", "audio"})
    except ValueError as exc:
        return jsonify(error=tr(str(exc))), 400
    if not body and not media:
        return jsonify(error=tr("Xabar matni yoki fayl yuboring.")), 400
    cur = run("INSERT INTO messages(sender_id,recipient_id,body,media,media_type,created) VALUES(?,?,?,?,?,?)",
              (g.user["id"], uid, body, media, media_type, int(time.time())))
    return jsonify(ok=True, id=cur.lastrowid)

@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        a = request.form.get("action")
        u = g.user
        if a == "info":
            fn, ln = request.form.get("first_name", "").strip(), request.form.get("last_name", "").strip()
            em = request.form.get("email", "").strip().lower()
            ph = norm_phone(request.form.get("phone", ""))
            bio = request.form.get("bio", "").strip()[:200]
            avatar_file = request.files.get("avatar")
            if not fn or not ln or not ph or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", em):
                flash("Ma'lumotlar yoki rasm formati noto'g'ri (png/jpg/webp).", "err")
            elif q("SELECT 1 FROM users WHERE (phone=? OR email=?) AND id!=?", (ph, em, u["id"]), one=True):
                flash("Telefon yoki email band.", "err")
            else:
                av = save_avatar(avatar_file)
                if av is False:
                    flash("Ma'lumotlar yoki rasm formati noto'g'ri (png/jpg/webp).", "err")
                else:
                    run("UPDATE users SET first_name=?,last_name=?,phone=?,email=?,bio=?,avatar=COALESCE(?,avatar) WHERE id=?",
                        (fn, ln, ph, em, bio, av, u["id"]))
                    old_avatar = u["avatar"]
                    if av and old_avatar:
                        old_path = os.path.join(UP, os.path.basename(old_avatar))
                        try:
                            os.remove(old_path)
                        except FileNotFoundError:
                            pass
                        except OSError as exc:
                            app.logger.warning("Could not remove old avatar for user %s: %s", u["id"], exc)
                    flash("Saqlandi.", "ok")
        elif a == "password":
            if not check_password_hash(u["password"], request.form.get("old", "")): flash("Eski parol noto'g'ri.", "err")
            elif len(request.form.get("new", "")) < 6: flash("Yangi parol kamida 6 belgi.", "err")
            else:
                run("UPDATE users SET password=? WHERE id=?", (generate_password_hash(request.form["new"]), u["id"]))
                flash("Parol yangilandi.", "ok")
        return redirect(url_for("settings"))
    return render_template("settings.html")

@app.errorhandler(404)
def nf(_): return render_template("auth.html", mode="404", f={}), 404

@app.errorhandler(413)
def too_large(_):
    message = "Fayl hajmi 24 MB dan oshmasligi kerak."
    if request.path.startswith("/api/"):
        return jsonify(error=tr(message)), 413
    flash(message, "err")
    return redirect(request.referrer or url_for("profile"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=9008, debug=False)
