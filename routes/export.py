from flask import Blueprint, render_template, request, redirect, url_for, session, flash, send_file
from services.db_service import query_db
from services.export_service import create_autobiography_docx
from routes.auth import login_required

export_bp = Blueprint('export', __name__)


@export_bp.route('/projects/<int:project_id>/export')
@login_required
def export_page(project_id):
    """내보내기 옵션 페이지."""
    project = query_db(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        flash('프로젝트를 찾을 수 없습니다.', 'error')
        return redirect(url_for('project.list_projects'))

    chapters = query_db(
        'SELECT c.*, '
        '(SELECT content FROM drafts WHERE chapter_id = c.id ORDER BY version DESC LIMIT 1) as draft_content '
        'FROM chapters c WHERE c.project_id = ? ORDER BY c.sort_order',
        (project_id,)
    )

    completed = sum(1 for ch in chapters if ch['draft_content'])

    return render_template('export/options.html',
                           project=project, chapters=chapters,
                           completed=completed, total=len(chapters))


@export_bp.route('/projects/<int:project_id>/export/docx', methods=['POST'])
@login_required
def export_docx(project_id):
    """DOCX 파일로 내보내기."""
    project = query_db(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        flash('프로젝트를 찾을 수 없습니다.', 'error')
        return redirect(url_for('project.list_projects'))

    chapters = query_db(
        'SELECT c.*, '
        '(SELECT content FROM drafts WHERE chapter_id = c.id ORDER BY version DESC LIMIT 1) as draft_content '
        'FROM chapters c WHERE c.project_id = ? ORDER BY c.sort_order',
        (project_id,)
    )

    buffer = create_autobiography_docx(project, chapters)
    filename = f"{project['title']}_{project['author_name']}.docx"

    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )
