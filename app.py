import os, sqlite3
from functools import wraps
from flask import Flask, g, render_template, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'campusfind.db')
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('CAMPUSFIND_SECRET', 'change-this-secret-before-deployment')
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.environ.get('COOKIE_SECURE', '0') == '1'


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db

@app.teardown_appcontext
def close_db(_=None):
    conn = g.pop('db', None)
    if conn is not None: conn.close()


def init_db():
    con = sqlite3.connect(DB_PATH)
    con.execute('PRAGMA foreign_keys = ON')
    con.executescript('''
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
      role TEXT NOT NULL DEFAULT 'student', created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS items (
      id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL CHECK(type IN ('Lost','Found')),
      name TEXT NOT NULL, category TEXT NOT NULL, location TEXT NOT NULL, item_date TEXT NOT NULL,
      description TEXT DEFAULT '', contact TEXT DEFAULT '', user_id INTEGER NOT NULL,
      status TEXT NOT NULL DEFAULT 'Open', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS claims (
      id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
      proof TEXT NOT NULL, contact TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP, reviewed_by INTEGER,
      FOREIGN KEY(item_id) REFERENCES items(id), FOREIGN KEY(user_id) REFERENCES users(id),
      FOREIGN KEY(reviewed_by) REFERENCES users(id), UNIQUE(item_id,user_id)
    );
    ''')
    admin_email = os.environ.get('CAMPUSFIND_ADMIN_EMAIL', 'admin@campusfind.local').lower()
    admin_password = os.environ.get('CAMPUSFIND_ADMIN_PASSWORD', 'Admin@12345')
    row = con.execute('SELECT id FROM users WHERE email=?', (admin_email,)).fetchone()
    if not row:
        con.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)',
                    ('CampusFind Admin', admin_email, generate_password_hash(admin_password), 'admin'))
    con.commit(); con.close()
    init_db()


def current_user():
    uid = session.get('user_id')
    if not uid: return None
    row = db().execute('SELECT id,name,email,role FROM users WHERE id=?', (uid,)).fetchone()
    return dict(row) if row else None


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not current_user(): return jsonify(error='Please log in first.'), 401
        return fn(*args, **kwargs)
    return wrapped


def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user: return jsonify(error='Please log in first.'), 401
        if user['role'] != 'admin': return jsonify(error='Admin access required.'), 403
        return fn(*args, **kwargs)
    return wrapped

@app.get('/')
def home(): return render_template('index.html')

@app.get('/api/me')
def me(): return jsonify(user=current_user())

@app.post('/api/register')
def register():
    data = request.get_json(silent=True) or {}
    name, email, password = (str(data.get(k,'')).strip() for k in ('name','email','password'))
    if not name or not email or len(password) < 8: return jsonify(error='Enter your name and email. Password must be at least 8 characters.'), 400
    try:
        cur = db().execute('INSERT INTO users(name,email,password_hash) VALUES(?,?,?)',
                           (name, email.lower(), generate_password_hash(password)))
        db().commit(); session['user_id'] = cur.lastrowid
        return jsonify(user=current_user()), 201
    except sqlite3.IntegrityError: return jsonify(error='This email is already registered.'), 409

@app.post('/api/login')
def login():
    data = request.get_json(silent=True) or {}; email=str(data.get('email','')).strip().lower(); password=str(data.get('password',''))
    row = db().execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    if not row or not check_password_hash(row['password_hash'], password): return jsonify(error='Invalid email or password.'), 401
    session.clear(); session['user_id'] = row['id']
    return jsonify(user=current_user())

@app.post('/api/logout')
def logout(): session.clear(); return jsonify(message='Logged out.')

@app.get('/api/items')
def list_items():
    rows = db().execute('''SELECT i.id,i.type,i.name,i.category,i.location,i.item_date AS date,i.description,i.status,u.name AS reporter
      FROM items i JOIN users u ON u.id=i.user_id WHERE i.status='Open' ORDER BY i.created_at DESC''').fetchall()
    return jsonify(items=[dict(r) for r in rows])

@app.post('/api/items')
@login_required
def create_item():
    d=request.get_json(silent=True) or {}; required=['type','name','category','location','date']
    if any(not str(d.get(k,'')).strip() for k in required): return jsonify(error='Please complete all required fields.'),400
    if d['type'] not in ('Lost','Found'): return jsonify(error='Invalid report type.'),400
    cur=db().execute('INSERT INTO items(type,name,category,location,item_date,description,contact,user_id) VALUES(?,?,?,?,?,?,?,?)',
      (d['type'],d['name'].strip(),d['category'],d['location'].strip(),d['date'],d.get('description','').strip(),d.get('contact','').strip(),session['user_id']))
    db().commit(); return jsonify(id=cur.lastrowid,message='Report saved.'),201

@app.get('/api/claims/mine')
@login_required
def my_claims():
    rows=db().execute('''SELECT c.id,c.proof,c.contact,c.status,c.created_at,i.name AS item_name,i.location
      FROM claims c JOIN items i ON i.id=c.item_id WHERE c.user_id=? ORDER BY c.created_at DESC''',(session['user_id'],)).fetchall()
    return jsonify(claims=[dict(r) for r in rows])

@app.post('/api/items/<int:item_id>/claims')
@login_required
def create_claim(item_id):
    d=request.get_json(silent=True) or {}; proof=str(d.get('proof','')).strip(); contact=str(d.get('contact','')).strip()
    item=db().execute("SELECT id,type FROM items WHERE id=? AND status='Open'",(item_id,)).fetchone()
    if not item or item['type']!='Found': return jsonify(error='This found item is no longer available.'),404
    if not proof or not contact: return jsonify(error='Please provide ownership details and contact information.'),400
    try:
        db().execute('INSERT INTO claims(item_id,user_id,proof,contact) VALUES(?,?,?,?)',(item_id,session['user_id'],proof,contact)); db().commit()
        return jsonify(message='Claim submitted.'),201
    except sqlite3.IntegrityError: return jsonify(error='You have already submitted a claim for this item.'),409

@app.get('/api/admin/claims')
@admin_required
def admin_claims():
    rows=db().execute('''SELECT c.id,c.proof,c.contact,c.status,c.created_at,i.name AS item_name,i.location,u.name AS claimant,u.email
      FROM claims c JOIN items i ON i.id=c.item_id JOIN users u ON u.id=c.user_id ORDER BY CASE c.status WHEN 'Pending' THEN 0 ELSE 1 END,c.created_at DESC''').fetchall()
    return jsonify(claims=[dict(r) for r in rows])

@app.patch('/api/admin/claims/<int:claim_id>')
@admin_required
def review_claim(claim_id):
    d=request.get_json(silent=True) or {}; status=d.get('status')
    if status not in ('Approved','Rejected'): return jsonify(error='Status must be Approved or Rejected.'),400
    cur=db().execute("UPDATE claims SET status=?,reviewed_by=? WHERE id=? AND status='Pending'",(status,session['user_id'],claim_id))
    if cur.rowcount==0: return jsonify(error='Claim not found or already reviewed.'),404
    if status=='Approved':
        row=db().execute('SELECT item_id FROM claims WHERE id=?',(claim_id,)).fetchone()
        db().execute("UPDATE items SET status='Claimed' WHERE id=?",(row['item_id'],))
        db().execute("UPDATE claims SET status='Rejected' WHERE item_id=? AND id<>? AND status='Pending'",(row['item_id'],claim_id))
    db().commit(); return jsonify(message=f'Claim {status.lower()}.')

@app.get('/health')
def health(): return jsonify(status='ok')

if __name__ == '__main__':
    init_db()
    app.run(host='127.0.0.1', port=int(os.environ.get('PORT',5000)), debug=os.environ.get('FLASK_DEBUG')=='1')
