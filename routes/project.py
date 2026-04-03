from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from services.db_service import get_db, query_db, execute_db
from routes.auth import login_required
from database.seed_data import seed_project_chapters

project_bp = Blueprint('project', __name__, url_prefix='/projects')


@project_bp.route('/')
@login_required
def list_projects():
    projects = query_db(
        'SELECT * FROM projects WHERE user_id = ? ORDER BY updated_at DESC',
        (session['user_id'],)
    )
    return render_template('project/list.html', projects=projects)


@project_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_project():
    if request.method == 'POST':
        title = request.form.get('title', '나의 자서전').strip()
        author_name = request.form.get('author_name', '').strip()
        birth_year = request.form.get('birth_year', '').strip()
        purpose = request.form.get('purpose', 'family')
        faith_background = request.form.get('faith_background', 'none')
        chapter_count = request.form.get('chapter_count', '7')

        if not author_name:
            flash('성함을 입력해 주세요.', 'error')
            return render_template('project/new.html')

        birth_year_val = int(birth_year) if birth_year.isdigit() else None
        chapter_count_val = int(chapter_count) if chapter_count.isdigit() else 7
        chapter_count_val = max(5, min(7, chapter_count_val))

        db = get_db()
        cursor = db.execute(
            'INSERT INTO projects (user_id, title, author_name, birth_year, purpose, faith_background, chapter_count) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (session['user_id'], title, author_name, birth_year_val, purpose, faith_background, chapter_count_val)
        )
        project_id = cursor.lastrowid
        db.commit()

        # 챕터와 질문 생성
        seed_project_chapters(db, project_id, chapter_count_val)

        return redirect(url_for('project.overview', project_id=project_id))

    return render_template('project/new.html')


@project_bp.route('/<int:project_id>')
@login_required
def overview(project_id):
    project = query_db(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        flash('프로젝트를 찾을 수 없습니다.', 'error')
        return redirect(url_for('project.list_projects'))

    chapters = query_db(
        'SELECT c.*, '
        '(SELECT COUNT(*) FROM questions WHERE chapter_id = c.id) as total_questions, '
        '(SELECT COUNT(*) FROM answers a JOIN questions q ON a.question_id = q.id '
        ' WHERE q.chapter_id = c.id AND a.project_id = ? AND a.answer_text IS NOT NULL AND a.answer_text != "") as answered_questions, '
        '(SELECT COUNT(*) FROM drafts WHERE chapter_id = c.id) as draft_count, '
        '(SELECT verdict FROM evaluations e JOIN drafts d ON e.draft_id = d.id '
        ' WHERE d.chapter_id = c.id ORDER BY e.created_at DESC LIMIT 1) as last_verdict '
        'FROM chapters c WHERE c.project_id = ? ORDER BY c.sort_order',
        (project_id, project_id)
    )

    return render_template('project/overview.html', project=project, chapters=chapters)


@project_bp.route('/<int:project_id>/delete', methods=['POST'])
@login_required
def delete_project(project_id):
    execute_db(
        'DELETE FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id'])
    )
    flash('프로젝트가 삭제되었습니다.', 'success')
    return redirect(url_for('project.list_projects'))
