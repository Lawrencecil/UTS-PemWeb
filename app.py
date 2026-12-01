import os
import time
import sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'kunci-rahasia-portofolio-2026')
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024  # Maksimal ukuran file 8MB

ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
ALLOWED_CV_EXTENSIONS = {'pdf'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.instance_path, exist_ok=True)

DB_PATH = os.path.join(app.instance_path, 'portfolio.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def allowed_file(filename, allowed_set):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_set

# --- INISIALISASI DATABASE ---
def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username VARCHAR(50) UNIQUE NOT NULL,
            password VARCHAR(200) NOT NULL
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS profile (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name VARCHAR(100) NOT NULL,
            role VARCHAR(100) NOT NULL,
            bio TEXT NOT NULL,
            email VARCHAR(120) NOT NULL,
            github_url VARCHAR(200) DEFAULT '',
            linkedin_url VARCHAR(200) DEFAULT '',
            photo VARCHAR(250) DEFAULT '',
            cv_file VARCHAR(250) DEFAULT '',
            status_text VARCHAR(200) DEFAULT ''
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS skill (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(60) NOT NULL,
            category VARCHAR(60) NOT NULL
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS experience (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title VARCHAR(100) NOT NULL,
            organization VARCHAR(120) NOT NULL,
            period VARCHAR(60) NOT NULL,
            category VARCHAR(50) DEFAULT 'Pengalaman'
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS project (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title VARCHAR(100) NOT NULL,
            description TEXT NOT NULL,
            tech_stack VARCHAR(120) NOT NULL,
            link VARCHAR(200) DEFAULT ''
        )
    ''')

    cur.execute("PRAGMA table_info(profile)")
    columns = [row['name'] for row in cur.fetchall()]
    if 'photo' not in columns:
        cur.execute("ALTER TABLE profile ADD COLUMN photo VARCHAR(250) DEFAULT ''")
    if 'cv_file' not in columns:
        cur.execute("ALTER TABLE profile ADD COLUMN cv_file VARCHAR(250) DEFAULT ''")
    if 'status_text' not in columns:
        cur.execute("ALTER TABLE profile ADD COLUMN status_text VARCHAR(200) DEFAULT ''")

    # Akun admin bawaan
    cur.execute("SELECT COUNT(*) as total FROM user WHERE username = 'admin'")
    if cur.fetchone()['total'] == 0:
        cur.execute(
            "INSERT INTO user (username, password) VALUES (?, ?)",
            ('admin', generate_password_hash('admin123'))
        )

    # Baris profil kosong agar form admin menampilkan placeholder bersih
    cur.execute("SELECT * FROM profile LIMIT 1")
    existing_profile = cur.fetchone()
    if not existing_profile:
        cur.execute('''
            INSERT INTO profile (full_name, role, bio, email, github_url, linkedin_url, photo, cv_file, status_text)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', ('', '', '', '', '', '', '', '', ''))
    else:
        # Bersihkan teks template lama yang belum diubah agar form tampil bersih dengan placeholder
        template_defaults = {
            'full_name': 'Nama Lengkap Anda',
            'role': 'Web Developer & UI Designer',
            'bio': 'Saya membangun aplikasi web modern yang bersih, cepat, dan responsif di berbagai perangkat menggunakan Python dan teknologi web terkini.',
            'email': 'emailanda@example.com',
            'github_url': 'https://github.com',
            'linkedin_url': 'https://linkedin.com',
            'status_text': 'Open for Collaboration & Web Development Projects • Portofolio 2026'
        }
        cleaned = {}
        for col, default_val in template_defaults.items():
            current_val = existing_profile[col] or ''
            cleaned[col] = '' if current_val.strip() == default_val else current_val

        cur.execute('''
            UPDATE profile
            SET full_name = ?, role = ?, bio = ?, email = ?, github_url = ?, linkedin_url = ?, status_text = ?
            WHERE id = ?
        ''', (
            cleaned['full_name'],
            cleaned['role'],
            cleaned['bio'],
            cleaned['email'],
            cleaned['github_url'],
            cleaned['linkedin_url'],
            cleaned['status_text'],
            existing_profile['id']
        ))

    conn.commit()
    conn.close()

init_db()

# --- DECORATOR PROTEKSI LOGIN ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_logged_in' not in session:
            flash('Silakan login terlebih dahulu untuk mengakses dasbor.', 'info')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- CONTEXT PROCESSOR ---
@app.context_processor
def inject_profile():
    conn = get_db()
    profile = conn.execute("SELECT * FROM profile LIMIT 1").fetchone()
    conn.close()
    return dict(site_profile=profile)

# --- ROUTES PUBLIK ---
@app.route('/')
def index():
    conn = get_db()
    profile = conn.execute("SELECT * FROM profile LIMIT 1").fetchone()
    skills = conn.execute("SELECT * FROM skill").fetchall()
    experiences = conn.execute("SELECT * FROM experience ORDER BY id DESC").fetchall()
    projects = conn.execute("SELECT * FROM project ORDER BY id DESC").fetchall()
    conn.close()
    return render_template('index.html', profile=profile, skills=skills, experiences=experiences, projects=projects)

# --- ROUTES AUTENTIKASI ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'admin_logged_in' in session:
        return redirect(url_for('admin'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        errors = {}
        if not username:
            errors['username'] = 'Username wajib diisi.'
        if not password:
            errors['password'] = 'Password wajib diisi.'

        if not errors:
            conn = get_db()
            user = conn.execute("SELECT * FROM user WHERE username = ?", (username,)).fetchone()
            conn.close()
            if user and check_password_hash(user['password'], password):
                session['admin_logged_in'] = True
                flash('Berhasil masuk ke dasbor admin.', 'success')
                return redirect(url_for('admin'))
            errors['auth'] = 'Username atau password salah.'

        return render_template('login.html', errors=errors, username=username)

    return render_template('login.html', errors={}, username='')

@app.route('/logout')
def logout():
    session.pop('admin_logged_in', None)
    flash('Anda telah keluar dari sesi admin.', 'info')
    return redirect(url_for('index'))

# --- ROUTES DASBOR & CRUD ADMIN ---
@app.route('/admin')
@login_required
def admin():
    conn = get_db()
    profile = conn.execute("SELECT * FROM profile LIMIT 1").fetchone()
    skills = conn.execute("SELECT * FROM skill").fetchall()
    experiences = conn.execute("SELECT * FROM experience ORDER BY id DESC").fetchall()
    projects = conn.execute("SELECT * FROM project ORDER BY id DESC").fetchall()
    conn.close()
    return render_template('admin.html', profile=profile, skills=skills, experiences=experiences, projects=projects, errors={})

@app.route('/admin/profile', methods=['POST'])
@login_required
def update_profile():
    conn = get_db()
    profile = conn.execute("SELECT * FROM profile LIMIT 1").fetchone()

    full_name = request.form.get('full_name', '').strip()
    role = request.form.get('role', '').strip()
    bio = request.form.get('bio', '').strip()
    email = request.form.get('email', '').strip()
    github_url = request.form.get('github_url', '').strip()
    linkedin_url = request.form.get('linkedin_url', '').strip()
    status_text = request.form.get('status_text', '').strip()
    photo_file = request.files.get('photo')
    cv_upload = request.files.get('cv_file')

    errors = {}
    if not full_name:
        errors['full_name'] = 'Nama lengkap tidak boleh kosong.'
    if not role:
        errors['role'] = 'Peran/gelar tidak boleh kosong.'
    if not bio:
        errors['bio'] = 'Bio singkat tidak boleh kosong.'
    if not email:
        errors['email'] = 'Email tidak boleh kosong.'

    new_photo_path = profile['photo']
    if photo_file and photo_file.filename != '':
        if allowed_file(photo_file.filename, ALLOWED_IMAGE_EXTENSIONS):
            filename = secure_filename(photo_file.filename)
            unique_name = f"{int(time.time())}_{filename}"
            photo_file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_name))
            new_photo_path = f"uploads/{unique_name}"
        else:
            errors['photo'] = 'Format foto harus JPG, JPEG, PNG, atau WEBP.'

    new_cv_path = profile['cv_file']
    if cv_upload and cv_upload.filename != '':
        if allowed_file(cv_upload.filename, ALLOWED_CV_EXTENSIONS):
            cv_name = secure_filename(cv_upload.filename)
            unique_cv = f"{int(time.time())}_{cv_name}"
            cv_upload.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_cv))
            new_cv_path = f"uploads/{unique_cv}"
        else:
            errors['cv_file'] = 'File CV harus berformat PDF.'

    if errors:
        sticky_profile = {
            'full_name': full_name,
            'role': role,
            'bio': bio,
            'email': email,
            'github_url': github_url,
            'linkedin_url': linkedin_url,
            'status_text': status_text,
            'photo': profile['photo'],
            'cv_file': profile['cv_file']
        }
        skills = conn.execute("SELECT * FROM skill").fetchall()
        experiences = conn.execute("SELECT * FROM experience ORDER BY id DESC").fetchall()
        projects = conn.execute("SELECT * FROM project ORDER BY id DESC").fetchall()
        conn.close()
        return render_template('admin.html', profile=sticky_profile, skills=skills, experiences=experiences, projects=projects, errors=errors)

    conn.execute('''
        UPDATE profile
        SET full_name = ?, role = ?, bio = ?, email = ?, github_url = ?, linkedin_url = ?, status_text = ?, photo = ?, cv_file = ?
        WHERE id = ?
    ''', (
        full_name,
        role,
        bio,
        email,
        github_url,
        linkedin_url,
        status_text,
        new_photo_path,
        new_cv_path,
        profile['id']
    ))
    conn.commit()
    conn.close()
    flash('Profil, foto, dan pengaturan berhasil diperbarui.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/skill/add', methods=['POST'])
@login_required
def add_skill():
    name = request.form.get('skill_name', '').strip()
    category = request.form.get('skill_category', '').strip()

    if not name or not category:
        flash('Nama skill dan kategori wajib diisi.', 'error')
        return redirect(url_for('admin'))

    conn = get_db()
    conn.execute("INSERT INTO skill (name, category) VALUES (?, ?)", (name, category))
    conn.commit()
    conn.close()
    flash('Skill baru berhasil ditambahkan.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/skill/delete/<int:id>', methods=['POST'])
@login_required
def delete_skill(id):
    conn = get_db()
    skill = conn.execute("SELECT * FROM skill WHERE id = ?", (id,)).fetchone()
    if not skill:
        conn.close()
        abort(404)
    conn.execute("DELETE FROM skill WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    flash('Skill berhasil dihapus.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/experience/add', methods=['POST'])
@login_required
def add_experience():
    title = request.form.get('exp_title', '').strip()
    organization = request.form.get('exp_org', '').strip()
    period = request.form.get('exp_period', '').strip()
    category = request.form.get('exp_category', 'Pengalaman').strip()

    if not title or not organization or not period:
        flash('Judul, instansi/perusahaan, dan tahun/periode wajib diisi.', 'error')
        return redirect(url_for('admin'))

    conn = get_db()
    conn.execute(
        "INSERT INTO experience (title, organization, period, category) VALUES (?, ?, ?, ?)",
        (title, organization, period, category)
    )
    conn.commit()
    conn.close()
    flash('Riwayat baru berhasil ditambahkan.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/experience/delete/<int:id>', methods=['POST'])
@login_required
def delete_experience(id):
    conn = get_db()
    exp = conn.execute("SELECT * FROM experience WHERE id = ?", (id,)).fetchone()
    if not exp:
        conn.close()
        abort(404)
    conn.execute("DELETE FROM experience WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    flash('Riwayat berhasil dihapus.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/project/add', methods=['GET', 'POST'])
@login_required
def add_project():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        tech_stack = request.form.get('tech_stack', '').strip()
        link = request.form.get('link', '').strip()

        errors = {}
        if not title:
            errors['title'] = 'Judul proyek wajib diisi.'
        if not description:
            errors['description'] = 'Deskripsi proyek wajib diisi.'
        if not tech_stack:
            errors['tech_stack'] = 'Teknologi yang digunakan wajib diisi.'

        if errors:
            sticky_data = {'title': title, 'description': description, 'tech_stack': tech_stack, 'link': link}
            return render_template('project_form.html', action='Tambah', p=sticky_data, errors=errors)

        conn = get_db()
        conn.execute(
            "INSERT INTO project (title, description, tech_stack, link) VALUES (?, ?, ?, ?)",
            (title, description, tech_stack, link)
        )
        conn.commit()
        conn.close()
        flash('Proyek baru berhasil ditambahkan.', 'success')
        return redirect(url_for('admin'))

    return render_template('project_form.html', action='Tambah', p={}, errors={})

@app.route('/admin/project/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_project(id):
    conn = get_db()
    project = conn.execute("SELECT * FROM project WHERE id = ?", (id,)).fetchone()
    if not project:
        conn.close()
        abort(404)

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        tech_stack = request.form.get('tech_stack', '').strip()
        link = request.form.get('link', '').strip()

        errors = {}
        if not title:
            errors['title'] = 'Judul proyek wajib diisi.'
        if not description:
            errors['description'] = 'Deskripsi proyek wajib diisi.'
        if not tech_stack:
            errors['tech_stack'] = 'Teknologi yang digunakan wajib diisi.'

        if errors:
            conn.close()
            sticky_data = {'id': id, 'title': title, 'description': description, 'tech_stack': tech_stack, 'link': link}
            return render_template('project_form.html', action='Edit', p=sticky_data, errors=errors)

        conn.execute(
            "UPDATE project SET title = ?, description = ?, tech_stack = ?, link = ? WHERE id = ?",
            (title, description, tech_stack, link, id)
        )
        conn.commit()
        conn.close()
        flash('Perubahan proyek berhasil disimpan.', 'success')
        return redirect(url_for('admin'))

    conn.close()
    return render_template('project_form.html', action='Edit', p=project, errors={})

@app.route('/admin/project/delete/<int:id>', methods=['POST'])
@login_required
def delete_project(id):
    conn = get_db()
    project = conn.execute("SELECT * FROM project WHERE id = ?", (id,)).fetchone()
    if not project:
        conn.close()
        abort(404)
    conn.execute("DELETE FROM project WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    flash('Proyek berhasil dihapus.', 'success')
    return redirect(url_for('admin'))

if __name__ == '__main__':
    app.run(debug=True)