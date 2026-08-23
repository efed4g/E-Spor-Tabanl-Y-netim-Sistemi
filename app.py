import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, jsonify, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

# --- GÜVENLİK & ORTAM DEĞİŞKENLERİ ---
# GitHub ve Prodüksiyon ortamları için SECRET_KEY ortam değişkeninden okunur
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'esports-super-secret-key-2026-fallback')
DB_PATH = os.environ.get('DATABASE_PATH', 'esports.db')

# --- VERİTABANI BAĞLANTISI VE BAŞLATMA ---
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    """Gunicorn veya Flask başlatıldığında veritabanı tablolarını ve varsayılan admin hesabını kurar."""
    with app.app_context():
        db = get_db()
        cur = db.cursor()
        cur.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'admin',
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            nickname TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS teams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS team_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_id INTEGER,
            player_id INTEGER,
            FOREIGN KEY(team_id) REFERENCES teams(id),
            FOREIGN KEY(player_id) REFERENCES players(id)
        );
        CREATE TABLE IF NOT EXISTS tournaments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT DEFAULT 'roundrobin',
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tournament_id INTEGER,
            team_a INTEGER,
            team_b INTEGER,
            score_a INTEGER DEFAULT 0,
            score_b INTEGER DEFAULT 0,
            played INTEGER DEFAULT 0,
            scheduled_at TEXT,
            FOREIGN KEY(tournament_id) REFERENCES tournaments(id),
            FOREIGN KEY(team_a) REFERENCES teams(id),
            FOREIGN KEY(team_b) REFERENCES teams(id)
        );
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            date_info TEXT,
            created_at TEXT
        );
        ''')
        
        # 1. Varsayılan Admin Hesabı Oluşturma (Eğer yoksa)
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] == 0:
            default_pass_hash = generate_password_hash('admin123')
            cur.execute("INSERT INTO users (username, password, role, created_at) VALUES (?, ?, ?, ?)",
                        ('admin', default_pass_hash, 'admin', datetime.utcnow().isoformat()))
            print(">>> Varsayılan Admin Hesabı Oluşturuldu: (Kullanıcı Adı: admin, Şifre: admin123) <<<")

        # 2. Örnek Duyurular Oluşturma (Eğer yoksa)
        cur.execute("SELECT COUNT(*) FROM announcements")
        if cur.fetchone()[0] == 0:
            sample_announcements = [
                ("VCT TURKEY STAGE 1", "Valorant Türkiye turnuva başvuruları başladı. Son başvuru tarihi 15 Ocak!", "20-25 Aralık"),
                ("CS2 MAJOR ELEMELERİ", "Counter-Strike 2 Major eleme karşılaşmaları takvimi açıklandı.", "28 Aralık - 2 Ocak"),
                ("LEAGUE OF LEGENDS SEZON FİNALİ", "Büyük LoL Şampiyonluk Ligi final maçı canlı yayında olacak.", "5-10 Ocak")
            ]
            for title, content, date_info in sample_announcements:
                cur.execute("INSERT INTO announcements (title, content, date_info, created_at) VALUES (?, ?, ?, ?)",
                            (title, content, date_info, datetime.utcnow().isoformat()))

        # 3. Örnek Turnuvalar Oluşturma (Eğer yoksa)
        cur.execute("SELECT COUNT(*) FROM tournaments")
        if cur.fetchone()[0] == 0:
            sample_tournaments = [
                ("DOTA 2 ULUSLARARASI SHOWDOWN", "roundrobin"),
                ("VALORANT MASTERS ISTANBUL", "knockout"),
                ("CS2 CHAMPIONS CUP", "roundrobin")
            ]
            for name, t_type in sample_tournaments:
                cur.execute("INSERT INTO tournaments (name, type, created_at) VALUES (?, ?, ?)",
                            (name, t_type, datetime.utcnow().isoformat()))
        db.commit()

# --- GUNICORN & UYGULAMA YÜKLENİRKEN VERİTABANINI OTOMATİK KUR ---
init_db()

# --- GELİŞMİŞ YETKİLENDİRME (ROLE-BASED ADMIN CHECK) ---
def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            flash('Lütfen önce yönetici girişi yapın.', 'warning')
            return redirect(url_for('index'))
        
        # GERÇEK ROL KONTROLÜ: Kullanıcının rolü gerçekten 'admin' mi?
        if session.get('role') != 'admin':
            flash('Bu işlem için yönetici (admin) yetkisi gereklidir.', 'danger')
            return redirect(url_for('index'))
            
        return f(*args, **kwargs)
    return decorated

def row_to_dict(r):
    if r is None:
        return {}
    return {k: r[k] for k in r.keys()}

# --- ROTALAR ---

@app.route('/')
def index():
    db = get_db()
    cur = db.cursor()
    
    # İstatistikler
    counts = {}
    for k, q in [('players', 'SELECT COUNT(*) FROM players'), 
                 ('teams', 'SELECT COUNT(*) FROM teams'), 
                 ('tournaments', 'SELECT COUNT(*) FROM tournaments'), 
                 ('matches', 'SELECT COUNT(*) FROM matches')]:
        cur.execute(q)
        counts[k] = cur.fetchone()[0]
    
    # Canlı ve Yaklaşan Maçlar
    cur.execute('''SELECT m.*, ta.name as team_a_name, tb.name as team_b_name, t.name as tournament_name
                   FROM matches m
                   LEFT JOIN teams ta ON ta.id = m.team_a
                   LEFT JOIN teams tb ON tb.id = m.team_b
                   LEFT JOIN tournaments t ON t.id = m.tournament_id
                   WHERE m.played = 0 ORDER BY m.id DESC LIMIT 6''')
    live_matches = [row_to_dict(r) for r in cur.fetchall()]
    
    # Turnuvalar
    cur.execute('SELECT * FROM tournaments ORDER BY id DESC LIMIT 6')
    tournaments_list = [row_to_dict(r) for r in cur.fetchall()]
    
    # Duyurular
    cur.execute('SELECT * FROM announcements ORDER BY id DESC LIMIT 6')
    announcements_list = [row_to_dict(r) for r in cur.fetchall()]
    
    # Takımlar ve Oyuncular
    cur.execute('SELECT * FROM teams ORDER BY name')
    teams_list = [row_to_dict(r) for r in cur.fetchall()]
    
    cur.execute('SELECT * FROM players ORDER BY name')
    players_list = [row_to_dict(r) for r in cur.fetchall()]
    
    cur.execute('''SELECT m.*, ta.name as team_a_name, tb.name as team_b_name, t.name as tournament_name
                   FROM matches m
                   LEFT JOIN teams ta ON ta.id = m.team_a
                   LEFT JOIN teams tb ON tb.id = m.team_b
                   LEFT JOIN tournaments t ON t.id = m.tournament_id
                   ORDER BY m.id DESC''')
    matches_list = [row_to_dict(r) for r in cur.fetchall()]
    
    return render_template('index.html', 
                           counts=counts, 
                           live_matches=live_matches, 
                           tournaments=tournaments_list, 
                           announcements=announcements_list,
                           teams=teams_list,
                           players=players_list,
                           matches=matches_list)

# --- API ENDPOINTLERİ ---

@app.route('/api/scores')
def get_scores():
    db = get_db()
    c = db.cursor()
    
    c.execute('''SELECT m.*, t1.name as team_a_name, t2.name as team_b_name 
                 FROM matches m 
                 JOIN teams t1 ON m.team_a = t1.id 
                 JOIN teams t2 ON m.team_b = t2.id 
                 WHERE m.played = 0 ORDER BY m.id DESC''')
    live = [dict(row) for row in c.fetchall()]

    c.execute('''SELECT m.*, t1.name as team_a_name, t2.name as team_b_name 
                 FROM matches m 
                 JOIN teams t1 ON m.team_a = t1.id 
                 JOIN teams t2 ON m.team_b = t2.id 
                 WHERE m.played = 1 ORDER BY m.id DESC LIMIT 5''')
    finished = [dict(row) for row in c.fetchall()]
    
    return jsonify({'live': live, 'finished': finished})

# --- YÖNETİCİ & KULLANICI İŞLEMLERİ ---

@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username')
    password = request.form.get('password')
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT * FROM users WHERE username = ?', (username,))
    user = cur.fetchone()
    if user and check_password_hash(user['password'], password):
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role'] = user['role']
        flash(f'Hoşgeldiniz, {user["username"]}!', 'success')
    else:
        flash('Hatalı kullanıcı adı veya şifre.', 'danger')
    return redirect(url_for('index'))

@app.route('/register', methods=['POST'])
def register():
    username = request.form.get('username')
    password = request.form.get('password')
    if not username or not password:
        flash('Lütfen tüm alanları doldurun.', 'warning')
        return redirect(url_for('index'))
        
    p_hash = generate_password_hash(password)
    db = get_db()
    cur = db.cursor()
    try:
        # Standart yeni kayıtlar varsayılan olarak 'user' rolü alır (Admin yetkileri için admin rolü gereklidir)
        cur.execute('INSERT INTO users (username, password, role, created_at) VALUES (?, ?, ?, ?)', 
                    (username, p_hash, 'user', datetime.utcnow().isoformat()))
        db.commit()
        flash('Kayıt başarılı! Şimdi giriş yapabilirsiniz.', 'success')
    except sqlite3.IntegrityError:
        flash('Bu kullanıcı adı zaten alınmış.', 'danger')
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    session.clear()
    flash('Oturum kapatıldı.', 'info')
    return redirect(url_for('index'))

@app.route('/add_player', methods=['POST'])
@admin_required
def add_player():
    name = request.form.get('name')
    nick = request.form.get('nickname', '')
    if name:
        db = get_db()
        cur = db.cursor()
        cur.execute('INSERT INTO players (name, nickname, created_at) VALUES (?, ?, ?)', 
                    (name, nick, datetime.utcnow().isoformat()))
        db.commit()
        flash('Oyuncu eklendi.', 'success')
    return redirect(url_for('index'))

@app.route('/add_team', methods=['POST'])
@admin_required
def add_team():
    name = request.form.get('name')
    if name:
        db = get_db()
        cur = db.cursor()
        cur.execute('INSERT INTO teams (name, created_at) VALUES (?, ?)', 
                    (name, datetime.utcnow().isoformat()))
        db.commit()
        flash('Takım oluşturuldu.', 'success')
    return redirect(url_for('index'))

@app.route('/add_member', methods=['POST'])
@admin_required
def add_member():
    team_id = request.form.get('team_id')
    player_id = request.form.get('player_id')
    if team_id and player_id:
        db = get_db()
        cur = db.cursor()
        cur.execute('INSERT INTO team_members (team_id, player_id) VALUES (?, ?)', (team_id, player_id))
        db.commit()
        flash('Üye takıma eklendi.', 'success')
    return redirect(url_for('index'))

@app.route('/add_tournament', methods=['POST'])
@admin_required
def add_tournament():
    name = request.form.get('name')
    t_type = request.form.get('type', 'roundrobin')
    if name:
        db = get_db()
        cur = db.cursor()
        cur.execute('INSERT INTO tournaments (name, type, created_at) VALUES (?, ?, ?)', 
                    (name, t_type, datetime.utcnow().isoformat()))
        db.commit()
        flash('Turnuva oluşturuldu.', 'success')
    return redirect(url_for('index'))

@app.route('/add_announcement', methods=['POST'])
@admin_required
def add_announcement():
    title = request.form.get('title')
    content = request.form.get('content')
    date_info = request.form.get('date_info', 'Tarih Belirtilmedi')
    if title and content:
        db = get_db()
        cur = db.cursor()
        cur.execute('INSERT INTO announcements (title, content, date_info, created_at) VALUES (?, ?, ?, ?)', 
                    (title, content, date_info, datetime.utcnow().isoformat()))
        db.commit()
        flash('Duyuru yayınlandı.', 'success')
    return redirect(url_for('index'))

@app.route('/add_match', methods=['POST'])
@admin_required
def add_match():
    t_id = request.form.get('tournament_id')
    ta = request.form.get('team_a')
    tb = request.form.get('team_b')
    if t_id and ta and tb:
        db = get_db()
        cur = db.cursor()
        cur.execute('INSERT INTO matches (tournament_id, team_a, team_b) VALUES (?, ?, ?)', (t_id, ta, tb))
        db.commit()
        flash('Maç planlandı.', 'success')
    return redirect(url_for('index'))

@app.route('/api/match/<int:match_id>/update', methods=['POST'])
@admin_required
def update_match_api(match_id):
    data = request.get_json() or {}
    sa = int(data.get('score_a') or 0)
    sb = int(data.get('score_b') or 0)
    p = int(data.get('played') or 0)
    db = get_db()
    cur = db.cursor()
    cur.execute('UPDATE matches SET score_a=?, score_b=?, played=? WHERE id=?', (sa, sb, p, match_id))
    db.commit()
    return jsonify({'success': True, 'score_a': sa, 'score_b': sb, 'played': p})

if __name__ == '__main__':
    print(">>> E-Spor Turnuva Yönetim Sistemi Başlatılıyor (http://127.0.0.1:5000) <<<")
    app.run(port=5000, debug=True)
