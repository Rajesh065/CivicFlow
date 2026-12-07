from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3, csv, io, json, os, uuid

ROOT = Path(__file__).resolve().parent
DB = ROOT / "civicflow.db"
UPLOADS = ROOT / "static" / "uploads"
UPLOADS.mkdir(exist_ok=True)
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
          password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'resident', department TEXT DEFAULT '',
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reports(
          id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
          description TEXT NOT NULL, category TEXT NOT NULL, priority TEXT NOT NULL,
          location TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Submitted',
          department TEXT NOT NULL, reporter_id INTEGER, assigned_to INTEGER,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL, image TEXT DEFAULT '',
          resolution TEXT DEFAULT '', FOREIGN KEY(reporter_id) REFERENCES users(id),
          FOREIGN KEY(assigned_to) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS comments(
          id INTEGER PRIMARY KEY AUTOINCREMENT, report_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
          body TEXT NOT NULL, created_at TEXT NOT NULL,
          FOREIGN KEY(report_id) REFERENCES reports(id), FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS activity(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT NOT NULL,
          detail TEXT NOT NULL, created_at TEXT NOT NULL);
        """)
        if not con.execute("SELECT id FROM users LIMIT 1").fetchone():
            now=datetime.now().isoformat(timespec="seconds")
            con.execute("INSERT INTO users(name,email,password,role,department,created_at) VALUES(?,?,?,?,?,?)",
                ("Platform Admin","admin@civicflow.local",generate_password_hash("Admin@123"),"admin","Administration",now))
            con.execute("INSERT INTO users(name,email,password,role,department,created_at) VALUES(?,?,?,?,?,?)",
                ("Field Officer","officer@civicflow.local",generate_password_hash("Officer@123"),"officer","Public Works",now))
            con.execute("INSERT INTO users(name,email,password,role,department,created_at) VALUES(?,?,?,?,?,?)",
                ("Demo Resident","resident@civicflow.local",generate_password_hash("Resident@123"),"resident","",now))
            admin=con.execute("SELECT id FROM users WHERE email='admin@civicflow.local'").fetchone()["id"]
            resident=con.execute("SELECT id FROM users WHERE email='resident@civicflow.local'").fetchone()["id"]
            samples=[
              ("Broken streetlight near bus stop","Streetlight has not worked for three nights; the crossing is very dark.","Lighting","Medium","Main Road, Ward 4","Electrical"),
              ("Overflowing public bin","Waste is spilling onto the footpath and needs collection.","Sanitation","High","Market Street, Ward 2","Sanitation"),
              ("Pothole on school approach road","A deep pothole is creating a hazard for two-wheelers and school buses.","Roads","High","School Road, Ward 7","Public Works")]
            for t,d,c,p,l,dep in samples:
                ref="CF-"+uuid.uuid4().hex[:8].upper()
                con.execute("INSERT INTO reports(ref,title,description,category,priority,location,department,reporter_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (ref,t,d,c,p,l,dep,resident,now,now))

def current_user():
    if not session.get("user_id"): return None
    with db() as con: return con.execute("SELECT * FROM users WHERE id=?",(session["user_id"],)).fetchone()

def login_required(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        if not current_user():
            flash("Please sign in to continue.","warning")
            return redirect(url_for("login", next=request.path))
        return fn(*a,**kw)
    return wrapped

def roles(*allowed):
    def deco(fn):
        @wraps(fn)
        def wrapped(*a,**kw):
            u=current_user()
            if not u: return redirect(url_for("login"))
            if u["role"] not in allowed:
                flash("You do not have permission to access that page.","danger")
                return redirect(url_for("dashboard"))
            return fn(*a,**kw)
        return wrapped
    return deco

def log_action(action, detail):
    u=current_user()
    with db() as con:
        con.execute("INSERT INTO activity(user_id,action,detail,created_at) VALUES(?,?,?,?)",
                    (u["id"] if u else None,action,detail,datetime.now().isoformat(timespec="seconds")))

@app.context_processor
def inject():
    return {"user":current_user(),"year":datetime.now().year}

@app.route("/")
def index():
    with db() as con:
        total=con.execute("SELECT COUNT(*) n FROM reports").fetchone()["n"]
        resolved=con.execute("SELECT COUNT(*) n FROM reports WHERE status='Resolved'").fetchone()["n"]
        recent=con.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 5").fetchall()
    return render_template("index.html",total=total,resolved=resolved,recent=recent)

@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        with db() as con: u=con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        if u and check_password_hash(u["password"],password):
            session["user_id"]=u["id"]
            flash(f"Welcome back, {u['name']}!","success")
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Email or password is incorrect.","danger")
    return render_template("login.html")

@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        if len(name)<2 or "@" not in email or len(password)<8:
            flash("Enter a valid name and email; password must be at least 8 characters.","danger")
        else:
            try:
                with db() as con:
                    con.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,?,?)",
                        (name,email,generate_password_hash(password),"resident",datetime.now().isoformat(timespec="seconds")))
                flash("Account created. Sign in to continue.","success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError: flash("That email is already registered.","warning")
    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear(); flash("You have been signed out.","success"); return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    u=current_user()
    with db() as con:
        if u["role"]=="resident":
            rows=con.execute("SELECT * FROM reports WHERE reporter_id=? ORDER BY id DESC",(u["id"],)).fetchall()
            scope="Your reports"
        elif u["role"]=="officer":
            rows=con.execute("SELECT * FROM reports WHERE department=? OR assigned_to=? ORDER BY id DESC",(u["department"],u["id"])).fetchall()
            scope="Department queue"
        else:
            rows=con.execute("SELECT * FROM reports ORDER BY id DESC").fetchall(); scope="All community reports"
        stats={
          "total":len(rows),
          "open":sum(r["status"]!="Resolved" for r in rows),
          "high":sum(r["priority"]=="High" for r in rows),
          "resolved":sum(r["status"]=="Resolved" for r in rows)}
    return render_template("dashboard.html",rows=rows,stats=stats,scope=scope)

@app.route("/reports/new",methods=["GET","POST"])
@login_required
def new_report():
    if request.method=="POST":
        title=request.form.get("title","").strip()
        desc=request.form.get("description","").strip()
        category=request.form.get("category","Other")
        priority=request.form.get("priority","Medium")
        location=request.form.get("location","").strip()
        departments={"Roads":"Public Works","Drainage":"Public Works","Lighting":"Electrical",
                     "Sanitation":"Sanitation","Water":"Water Services","Safety":"Emergency Services","Other":"Municipal Services"}
        if len(title)<5 or len(desc)<15 or len(location)<3:
            flash("Please provide a clear title, at least 15 characters of detail, and a location.","danger")
            return render_template("new_report.html")
        image_name=""
        f=request.files.get("image")
        if f and f.filename:
            ext=Path(secure_filename(f.filename)).suffix.lower()
            if ext not in {".png",".jpg",".jpeg",".webp"}:
                flash("Upload a PNG, JPG, JPEG, or WEBP image.","danger")
                return render_template("new_report.html")
            image_name=uuid.uuid4().hex+ext
            f.save(UPLOADS/image_name)
        now=datetime.now().isoformat(timespec="seconds"); ref="CF-"+uuid.uuid4().hex[:8].upper()
        with db() as con:
            con.execute("""INSERT INTO reports(ref,title,description,category,priority,location,department,reporter_id,created_at,updated_at,image)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(ref,title,desc,category,priority,location,departments.get(category,"Municipal Services"),
            current_user()["id"],now,now,image_name))
        log_action("Report submitted",f"{ref}: {title}")
        flash(f"Report {ref} submitted successfully.","success")
        return redirect(url_for("report_detail",report_id=ref))
    return render_template("new_report.html")

@app.route("/reports/<report_id>")
@login_required
def report_detail(report_id):
    with db() as con:
        r=con.execute("SELECT reports.*,users.name reporter FROM reports LEFT JOIN users ON users.id=reports.reporter_id WHERE ref=?",(report_id,)).fetchone()
        if not r: return render_template("404.html"),404
        comments=con.execute("SELECT comments.*,users.name FROM comments JOIN users ON users.id=comments.user_id WHERE report_id=? ORDER BY comments.id",(r["id"],)).fetchall()
    u=current_user()
    if u["role"]=="resident" and r["reporter_id"]!=u["id"]:
        flash("That report is not visible to your account.","danger"); return redirect(url_for("dashboard"))
    return render_template("detail.html",r=r,comments=comments)

@app.route("/reports/<report_id>/comment",methods=["POST"])
@login_required
def add_comment(report_id):
    body=request.form.get("body","").strip()
    with db() as con:
        r=con.execute("SELECT * FROM reports WHERE ref=?",(report_id,)).fetchone()
        if not r: return render_template("404.html"),404
        u=current_user()
        if u["role"]=="resident" and r["reporter_id"]!=u["id"]: return "Forbidden",403
        if len(body)<2: flash("Comment cannot be empty.","warning")
        else:
            con.execute("INSERT INTO comments(report_id,user_id,body,created_at) VALUES(?,?,?,?)",
                (r["id"],u["id"],body,datetime.now().isoformat(timespec="seconds")))
    return redirect(url_for("report_detail",report_id=report_id))

@app.route("/reports/<report_id>/update",methods=["POST"])
@roles("admin","officer")
def update_report(report_id):
    status=request.form.get("status")
    allowed={"Submitted","Acknowledged","In Progress","On Hold","Resolved"}
    resolution=request.form.get("resolution","").strip()
    if status not in allowed: flash("Invalid status selected.","danger")
    else:
        with db() as con:
            r=con.execute("SELECT id FROM reports WHERE ref=?",(report_id,)).fetchone()
            if not r: return render_template("404.html"),404
            con.execute("UPDATE reports SET status=?,resolution=?,updated_at=? WHERE ref=?",
                (status,resolution,datetime.now().isoformat(timespec="seconds"),report_id))
        log_action("Status updated",f"{report_id} changed to {status}")
        flash("Report status updated.","success")
    return redirect(url_for("report_detail",report_id=report_id))

@app.route("/analytics")
@login_required
def analytics():
    with db() as con:
        by_status=con.execute("SELECT status,COUNT(*) count FROM reports GROUP BY status").fetchall()
        by_category=con.execute("SELECT category,COUNT(*) count FROM reports GROUP BY category ORDER BY count DESC").fetchall()
        by_month=con.execute("SELECT substr(created_at,1,7) month,COUNT(*) count FROM reports GROUP BY month ORDER BY month DESC LIMIT 8").fetchall()
    return render_template("analytics.html",by_status=by_status,by_category=by_category,by_month=list(reversed(by_month)))

@app.route("/map")
@login_required
def map_view():
    with db() as con: rows=con.execute("SELECT ref,title,location,status,priority,category FROM reports ORDER BY id DESC").fetchall()
    return render_template("map.html",rows=rows)

@app.route("/admin/users")
@roles("admin")
def users():
    with db() as con: rows=con.execute("SELECT id,name,email,role,department,created_at FROM users ORDER BY id DESC").fetchall()
    return render_template("users.html",rows=rows)

@app.route("/admin/users/<int:user_id>/role",methods=["POST"])
@roles("admin")
def change_role(user_id):
    role=request.form.get("role")
    if role not in {"resident","officer","admin"}: flash("Invalid role.","danger")
    elif user_id==current_user()["id"]: flash("You cannot change your own role.","warning")
    else:
        with db() as con: con.execute("UPDATE users SET role=? WHERE id=?",(role,user_id))
        flash("User role updated.","success")
    return redirect(url_for("users"))

@app.route("/export.csv")
@roles("admin","officer")
def export_csv():
    with db() as con: rows=con.execute("SELECT ref,title,category,priority,location,status,department,created_at,updated_at FROM reports ORDER BY id DESC").fetchall()
    out=io.StringIO(); w=csv.writer(out)
    w.writerow(["Reference","Title","Category","Priority","Location","Status","Department","Created","Updated"])
    for r in rows: w.writerow(list(r))
    mem=io.BytesIO(out.getvalue().encode("utf-8-sig")); mem.seek(0)
    return send_file(mem,mimetype="text/csv",as_attachment=True,download_name="civicflow_reports.csv")

@app.route("/health")
def health(): return jsonify(status="ok",service="CivicFlow",timestamp=datetime.now().isoformat())

@app.errorhandler(413)
def too_large(e): flash("Image is too large. Maximum upload size is 8 MB.","danger"); return redirect(url_for("new_report"))
@app.errorhandler(404)
def not_found(e): return render_template("404.html"),404

if __name__=="__main__":
    init_db()
    app.run(debug=True,host="127.0.0.1",port=5000)
else:
    init_db()
