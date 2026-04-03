from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from services.db_service import get_db, query_db, execute_db
from services.ai_service import is_ai_available
from routes.auth import login_required

editor_bp = Blueprint('editor', __name__)


@editor_bp.route('/projects/<int:project_id>/editor/<int:chapter_id>')
@login_required
def chapter_editor(project_id, chapter_id):
    """챕터 에디터 페이지."""
    project = query_db(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        flash('프로젝트를 찾을 수 없습니다.', 'error')
        return redirect(url_for('project.list_projects'))

    chapter = query_db(
        'SELECT * FROM chapters WHERE id = ? AND project_id = ?',
        (chapter_id, project_id), one=True
    )
    if not chapter:
        flash('챕터를 찾을 수 없습니다.', 'error')
        return redirect(url_for('project.overview', project_id=project_id))

    # 최신 초안 가져오기
    latest_draft = query_db(
        'SELECT * FROM drafts WHERE chapter_id = ? ORDER BY version DESC LIMIT 1',
        (chapter_id,), one=True
    )

    # 버전 목록
    versions = query_db(
        'SELECT id, version, source, created_at FROM drafts WHERE chapter_id = ? ORDER BY version DESC',
        (chapter_id,)
    )

    # 답변 여부 확인
    answer_count = query_db(
        'SELECT COUNT(*) as cnt FROM answers a JOIN questions q ON a.question_id = q.id '
        'WHERE q.chapter_id = ? AND a.project_id = ? AND a.answer_text IS NOT NULL AND a.answer_text != ""',
        (chapter_id, project_id), one=True
    )

    # 최신 평가 결과
    evaluation = None
    if latest_draft:
        eval_row = query_db(
            'SELECT * FROM evaluations WHERE draft_id = ? ORDER BY created_at DESC LIMIT 1',
            (latest_draft['id'],), one=True
        )
        if eval_row:
            evaluation = {
                'rubric_richness': eval_row['rubric_richness'],
                'rubric_timeline': eval_row['rubric_timeline'],
                'rubric_emotion': eval_row['rubric_emotion'],
                'rubric_literary': eval_row['rubric_literary'],
                'verdict': eval_row['verdict'],
                'improvement_note': eval_row['improvement_note'] or ''
            }

    return render_template('editor/chapter.html',
                           project=project, chapter=chapter,
                           draft=latest_draft, versions=versions,
                           has_answers=answer_count['cnt'] > 0,
                           ai_available=is_ai_available(),
                           evaluation=evaluation)


@editor_bp.route('/api/drafts/save', methods=['POST'])
@login_required
def save_draft():
    """편집한 초안을 저장한다."""
    data = request.get_json()
    chapter_id = data.get('chapter_id')
    content = data.get('content', '')

    if not chapter_id:
        return jsonify({'error': '챕터 ID가 필요합니다.'}), 400

    db = get_db()

    # 챕터 소유권 확인
    chapter = db.execute(
        'SELECT c.id FROM chapters c JOIN projects p ON c.project_id = p.id '
        'WHERE c.id = ? AND p.user_id = ?',
        (chapter_id, session['user_id'])
    ).fetchone()
    if not chapter:
        return jsonify({'error': '권한이 없습니다.'}), 403

    max_ver = db.execute(
        'SELECT MAX(version) as v FROM drafts WHERE chapter_id = ?', (chapter_id,)
    ).fetchone()
    new_version = (max_ver['v'] or 0) + 1

    db.execute(
        'INSERT INTO drafts (chapter_id, version, content, source) VALUES (?, ?, ?, ?)',
        (chapter_id, new_version, content, 'user_edited')
    )
    db.execute(
        'UPDATE chapters SET status = "editing", updated_at = CURRENT_TIMESTAMP WHERE id = ?',
        (chapter_id,)
    )
    db.commit()

    return jsonify({'success': True, 'version': new_version})


@editor_bp.route('/api/drafts/<int:chapter_id>/history')
@login_required
def draft_history(chapter_id):
    """초안 버전 목록을 반환한다."""
    versions = query_db(
        'SELECT id, version, source, created_at FROM drafts WHERE chapter_id = ? ORDER BY version DESC',
        (chapter_id,)
    )
    return jsonify({
        'versions': [
            {
                'id': v['id'],
                'version': v['version'],
                'source': v['source'],
                'created_at': v['created_at']
            }
            for v in versions
        ]
    })


@editor_bp.route('/api/drafts/get/<int:draft_id>')
@login_required
def get_draft(draft_id):
    """특정 버전의 초안을 반환한다."""
    draft = query_db('SELECT * FROM drafts WHERE id = ?', (draft_id,), one=True)
    if not draft:
        return jsonify({'error': '초안을 찾을 수 없습니다.'}), 404

    return jsonify({
        'id': draft['id'],
        'version': draft['version'],
        'content': draft['content'],
        'source': draft['source'],
        'created_at': draft['created_at']
    })


@editor_bp.route('/projects/<int:project_id>/preview')
@login_required
def preview(project_id):
    """전체 자서전 미리보기."""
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

    return render_template('editor/preview.html', project=project, chapters=chapters)
