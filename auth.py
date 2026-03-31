"""
DINAMO Pro Authentication Module.
Handles user registration, login, logout using Flask-Login.
Passwords hashed with Werkzeug pbkdf2.
"""
import os
import logging
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')
login_manager = LoginManager()


class User(UserMixin):
    """
    In-memory User model backed by database.
    UserMixin provides: is_authenticated, is_active, is_anonymous, get_id()
    """
    def __init__(self, id: int, username: str, password_hash: str):
        self.id = id
        self.username = username
        self.password_hash = password_hash

    @staticmethod
    def from_db_row(row) -> 'User | None':
        if row is None:
            return None
        return User(id=row[0], username=row[1], password_hash=row[2])

    def check_password(self, password: str) -> bool:
        from werkzeug.security import check_password_hash
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def hash_password(password: str) -> str:
        from werkzeug.security import generate_password_hash
        return generate_password_hash(password, method='pbkdf2:sha256', salt_length=16)


@login_manager.user_loader
def load_user(user_id: str) -> 'User | None':
    """Flask-Login callback: load user from DB by ID."""
    from db import db
    row = db.get_user_by_id(int(user_id))
    return User.from_db_row(row)


@login_manager.unauthorized_handler
def unauthorized():
    """Redirect to login if accessing protected route without auth."""
    flash('Silakan login terlebih dahulu.', 'warning')
    return redirect(url_for('auth.login', next=request.url))


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    from db import db

    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        from utils.rate_limiter import is_rate_limited_strict, get_client_key
        client_key = get_client_key(request)
        if is_rate_limited_strict(f'login:{client_key}', max_requests=5, window_seconds=300):
            flash('Terlalu banyak percobaan login. Coba lagi dalam 5 menit.', 'danger')
            return render_template('auth/login.html')

        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        if not username or not password:
            flash('Username dan password wajib diisi.', 'error')
            return render_template('auth/login.html')

        row = db.get_user_by_username(username)
        user = User.from_db_row(row)

        if user is None or not user.check_password(password):
            flash('Username atau password salah.', 'error')
            logger.warning("Failed login attempt for username: %s", username)
            return render_template('auth/login.html')

        login_user(user, remember=True)
        logger.info("User '%s' logged in", username)

        next_page = request.args.get('next')
        return redirect(next_page or url_for('index'))

    return render_template('auth/login.html')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    from db import db

    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm  = request.form.get('confirm_password', '')

        # Validation
        if not username or len(username) < 3:
            flash('Username minimal 3 karakter.', 'error')
            return render_template('auth/register.html')

        if not username.isalnum():
            flash('Username hanya boleh huruf dan angka.', 'error')
            return render_template('auth/register.html')

        if len(password) < 8:
            flash('Password minimal 8 karakter.', 'error')
            return render_template('auth/register.html')

        if password != confirm:
            flash('Konfirmasi password tidak cocok.', 'error')
            return render_template('auth/register.html')

        if db.get_user_by_username(username):
            flash('Username sudah digunakan.', 'error')
            return render_template('auth/register.html')

        password_hash = User.hash_password(password)
        db.create_user(username, password_hash)

        logger.info("New user registered: %s", username)
        flash('Registrasi berhasil! Silakan login.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html')


@auth_bp.route('/logout')
@login_required
def logout():
    username = current_user.username
    logout_user()
    logger.info("User '%s' logged out", username)
    flash('Anda telah logout.', 'info')
    return redirect(url_for('auth.login'))
