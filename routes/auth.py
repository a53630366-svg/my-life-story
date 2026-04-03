from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from services.db_service import get_db, query_db, execute_db
from functools import wraps

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('로그인이 필요합니다.', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        display_name = request.form.get('display_name', '').strip()

        if not username or not password or not display_name:
            flash('모든 항목을 입력해 주세요.', 'error')
            return render_template('auth/register.html')

        if len(password) < 4:
            flash('비밀번호는 4자 이상이어야 합니다.', 'error')
            return render_template('auth/register.html')

        existing = query_db('SELECT id FROM users WHERE username = ?', (username,), one=True)
        if existing:
            flash('이미 사용 중인 아이디입니다.', 'error')
            return render_template('auth/register.html')

        execute_db(
            'INSERT INTO users (username, password_hash, display_name) VALUES (?, ?, ?)',
            (username, generate_password_hash(password), display_name)
        )
        flash('회원가입이 완료되었습니다. 로그인해 주세요.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = query_db('SELECT * FROM users WHERE username = ?', (username,), one=True)
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['display_name'] = user['display_name']
            return redirect(url_for('project.list_projects'))
        else:
            flash('아이디 또는 비밀번호가 올바르지 않습니다.', 'error')

    return render_template('auth/login.html')


@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))
