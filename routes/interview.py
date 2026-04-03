from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from services.db_service import get_db, query_db, execute_db
from services.ai_service import is_ai_available
from routes.auth import login_required

interview_bp = Blueprint('interview', __name__)


@interview_bp.route('/projects/<int:project_id>/interview/<int:chapter_id>')
@login_required
def session_page(project_id, chapter_id):
    """인터뷰 세션 페이지 - 한 챕터의 질문들을 하나씩 보여준다."""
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

    questions = query_db(
        'SELECT q.*, a.answer_text, a.id as answer_id '
        'FROM questions q '
        'LEFT JOIN answers a ON a.question_id = q.id AND a.project_id = ? '
        'WHERE q.chapter_id = ? '
        'ORDER BY q.question_order',
        (project_id, chapter_id)
    )

    # 챕터 상태 업데이트
    if chapter['status'] == 'not_started':
        execute_db(
            'UPDATE chapters SET status = "interviewing", updated_at = CURRENT_TIMESTAMP WHERE id = ?',
            (chapter_id,)
        )

    return render_template('interview/session.html',
                           project=project, chapter=chapter, questions=questions,
                           ai_available=is_ai_available())


@interview_bp.route('/api/answers/save', methods=['POST'])
@login_required
def save_answer():
    """단일 답변 저장 (AJAX)."""
    data = request.get_json()
    question_id = data.get('question_id')
    answer_text = data.get('answer_text', '')
    project_id = data.get('project_id')

    if not question_id or not project_id:
        return jsonify({'error': '필수 항목이 누락되었습니다.'}), 400

    # 프로젝트 소유자 확인
    project = query_db(
        'SELECT id FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    existing = query_db(
        'SELECT id FROM answers WHERE question_id = ? AND project_id = ?',
        (question_id, project_id), one=True
    )

    if existing:
        execute_db(
            'UPDATE answers SET answer_text = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
            (answer_text, existing['id'])
        )
    else:
        execute_db(
            'INSERT INTO answers (question_id, project_id, answer_text) VALUES (?, ?, ?)',
            (question_id, project_id, answer_text)
        )

    return jsonify({'success': True})


@interview_bp.route('/api/answers/save-batch', methods=['POST'])
@login_required
def save_answers_batch():
    """여러 답변 한번에 저장 (AJAX)."""
    data = request.get_json()
    project_id = data.get('project_id')
    answers = data.get('answers', [])

    if not project_id:
        return jsonify({'error': '프로젝트 ID가 필요합니다.'}), 400

    project = query_db(
        'SELECT id FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    db = get_db()
    for ans in answers:
        question_id = ans.get('question_id')
        answer_text = ans.get('answer_text', '')

        existing = db.execute(
            'SELECT id FROM answers WHERE question_id = ? AND project_id = ?',
            (question_id, project_id)
        ).fetchone()

        if existing:
            db.execute(
                'UPDATE answers SET answer_text = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
                (answer_text, existing['id'])
            )
        else:
            db.execute(
                'INSERT INTO answers (question_id, project_id, answer_text) VALUES (?, ?, ?)',
                (question_id, project_id, answer_text)
            )
    db.commit()

    return jsonify({'success': True, 'saved': len(answers)})


@interview_bp.route('/api/chapters/<int:chapter_id>/answers')
@login_required
def get_chapter_answers(chapter_id):
    """챕터의 모든 답변을 가져온다 (AJAX)."""
    project_id = request.args.get('project_id', type=int)
    if not project_id:
        return jsonify({'error': '프로젝트 ID가 필요합니다.'}), 400

    answers = query_db(
        'SELECT q.id as question_id, q.question_text, a.answer_text '
        'FROM questions q '
        'LEFT JOIN answers a ON a.question_id = q.id AND a.project_id = ? '
        'WHERE q.chapter_id = ? '
        'ORDER BY q.question_order',
        (project_id, chapter_id)
    )

    return jsonify({
        'answers': [
            {
                'question_id': a['question_id'],
                'question_text': a['question_text'],
                'answer_text': a['answer_text'] or ''
            }
            for a in answers
        ]
    })
