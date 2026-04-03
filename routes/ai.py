import json
from flask import Blueprint, request, jsonify, session
from services.db_service import get_db, query_db, execute_db
from services.ai_service import call_claude, is_ai_available
from services.harness_prompts import (
    build_draft_prompt, build_refine_prompt, build_expand_prompt,
    build_tone_prompt, build_evaluate_prompt, build_improve_prompt,
    build_deepening_prompt, build_sufficiency_prompt,
    build_preface_prompt, build_epilogue_prompt,
    format_qa_pairs
)
from routes.auth import login_required

ai_bp = Blueprint('ai', __name__, url_prefix='/api/ai')


def _get_project_and_chapter(project_id, chapter_id):
    """프로젝트와 챕터를 가져오고 권한을 확인한다."""
    project = query_db(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        return None, None
    chapter = query_db(
        'SELECT * FROM chapters WHERE id = ? AND project_id = ?',
        (chapter_id, project_id), one=True
    )
    return project, chapter


def _get_chapter_answers(project_id, chapter_id):
    """챕터의 답변을 가져온다."""
    answers = query_db(
        'SELECT q.question_text, a.answer_text '
        'FROM questions q '
        'LEFT JOIN answers a ON a.question_id = q.id AND a.project_id = ? '
        'WHERE q.chapter_id = ? ORDER BY q.question_order',
        (project_id, chapter_id)
    )
    return [{'question_text': a['question_text'], 'answer_text': a['answer_text'] or ''} for a in answers]


def _get_previous_chapters_context(project_id, chapter_number):
    """이전 챕터들의 초안 요약을 가져온다 (시간 일관성 확인용)."""
    prev_chapters = query_db(
        'SELECT c.chapter_number, c.title, '
        '(SELECT content FROM drafts WHERE chapter_id = c.id ORDER BY version DESC LIMIT 1) as content '
        'FROM chapters c WHERE c.project_id = ? AND c.chapter_number < ? ORDER BY c.sort_order',
        (project_id, chapter_number)
    )
    parts = []
    for ch in prev_chapters:
        if ch['content']:
            # 앞 200자만 포함 (맥락 확인용)
            snippet = ch['content'][:200] + ('...' if len(ch['content']) > 200 else '')
            parts.append(f"제{ch['chapter_number']}장 {ch['title']}: {snippet}")
    return "\n".join(parts)


def _save_draft(chapter_id, content, source):
    """초안을 저장하고 버전 번호를 반환한다."""
    db = get_db()
    max_ver = db.execute(
        'SELECT MAX(version) as v FROM drafts WHERE chapter_id = ?', (chapter_id,)
    ).fetchone()
    new_version = (max_ver['v'] or 0) + 1

    cursor = db.execute(
        'INSERT INTO drafts (chapter_id, version, content, source) VALUES (?, ?, ?, ?)',
        (chapter_id, new_version, content, source)
    )
    draft_id = cursor.lastrowid
    db.commit()
    return draft_id, new_version


def _save_evaluation(draft_id, chapter_id, eval_result):
    """평가 결과를 저장한다."""
    db = get_db()
    detail_parts = []
    for key in ('rubric_richness_reason', 'rubric_timeline_reason', 'rubric_emotion_reason', 'rubric_literary_reason'):
        if eval_result.get(key):
            detail_parts.append(eval_result[key])
    detail_text = "\n".join(detail_parts)

    db.execute(
        'INSERT INTO evaluations (draft_id, chapter_id, rubric_richness, rubric_timeline, '
        'rubric_emotion, rubric_literary, verdict, detail_text, improvement_note) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (draft_id, chapter_id,
         eval_result.get('rubric_richness', 0),
         eval_result.get('rubric_timeline', 'Pass'),
         eval_result.get('rubric_emotion', 0),
         eval_result.get('rubric_literary', 0),
         eval_result.get('verdict', 'pending'),
         detail_text,
         eval_result.get('improvement_note', ''))
    )
    db.commit()


def _parse_json_response(text):
    """AI 응답에서 JSON을 추출한다."""
    text = text.strip()
    # JSON 블록이 ```json ... ``` 로 감싸져 있을 수 있음
    if '```json' in text:
        text = text.split('```json')[1].split('```')[0].strip()
    elif '```' in text:
        text = text.split('```')[1].split('```')[0].strip()
    # { 로 시작하는 부분 찾기
    start = text.find('{')
    end = text.rfind('}')
    if start != -1 and end != -1:
        text = text[start:end+1]
    return json.loads(text)


# ═══════════════════════════════════════════════════
# 초안 생성
# ═══════════════════════════════════════════════════

@ai_bp.route('/generate-draft', methods=['POST'])
@login_required
def generate_draft():
    """인터뷰 답변으로부터 자서전 초안을 생성한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    chapter_id = data.get('chapter_id')
    project_id = data.get('project_id')

    project, chapter = _get_project_and_chapter(project_id, chapter_id)
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403
    if not chapter:
        return jsonify({'error': '챕터를 찾을 수 없습니다.'}), 404

    qa_list = _get_chapter_answers(project_id, chapter_id)

    system_prompt, user_prompt = build_draft_prompt(
        chapter, qa_list,
        purpose=project.get('purpose', 'family'),
        faith_background=project.get('faith_background', 'none')
    )
    if not system_prompt:
        return jsonify({'error': '답변이 없습니다. 먼저 인터뷰를 진행해 주세요.'}), 400

    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500

    draft_id, new_version = _save_draft(chapter_id, result, 'ai_generated')

    db = get_db()
    db.execute(
        'UPDATE chapters SET status = "drafting", updated_at = CURRENT_TIMESTAMP WHERE id = ?',
        (chapter_id,)
    )
    db.commit()

    return jsonify({'success': True, 'content': result, 'version': new_version, 'draft_id': draft_id})


# ═══════════════════════════════════════════════════
# Harness 평가
# ═══════════════════════════════════════════════════

@ai_bp.route('/evaluate', methods=['POST'])
@login_required
def evaluate_draft():
    """원고를 4개 루브릭으로 평가한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    chapter_id = data.get('chapter_id')
    project_id = data.get('project_id')
    content = data.get('content', '')
    draft_id = data.get('draft_id')

    project, chapter = _get_project_and_chapter(project_id, chapter_id)
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    if not content.strip():
        return jsonify({'error': '평가할 원고가 없습니다.'}), 400

    prev_context = _get_previous_chapters_context(project_id, chapter['chapter_number'])
    system_prompt, user_prompt = build_evaluate_prompt(chapter, content, prev_context)

    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500

    try:
        eval_result = _parse_json_response(result)
    except (json.JSONDecodeError, ValueError):
        return jsonify({'error': 'AI 평가 결과를 처리할 수 없습니다.'}), 500

    # 평가 결과 저장
    if draft_id:
        _save_evaluation(draft_id, chapter_id, eval_result)

    return jsonify({'success': True, 'evaluation': eval_result})


# ═══════════════════════════════════════════════════
# 자동 개선 루프
# ═══════════════════════════════════════════════════

@ai_bp.route('/auto-improve', methods=['POST'])
@login_required
def auto_improve():
    """평가 미달 원고를 자동으로 개선한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    chapter_id = data.get('chapter_id')
    project_id = data.get('project_id')
    content = data.get('content', '')
    eval_result = data.get('evaluation', {})

    project, chapter = _get_project_and_chapter(project_id, chapter_id)
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    # 개선 프롬프트 생성
    system_prompt, user_prompt = build_improve_prompt(
        chapter, content, eval_result,
        purpose=project.get('purpose', 'family'),
        faith_background=project.get('faith_background', 'none')
    )

    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500

    # 개선된 원고 저장
    draft_id, new_version = _save_draft(chapter_id, result, 'ai_refined')

    return jsonify({
        'success': True,
        'content': result,
        'version': new_version,
        'draft_id': draft_id
    })


# ═══════════════════════════════════════════════════
# 초안 생성 + 평가 + 자동 개선 (파이프라인)
# ═══════════════════════════════════════════════════

@ai_bp.route('/generate-and-evaluate', methods=['POST'])
@login_required
def generate_and_evaluate():
    """초안 생성 → 평가 → 미달 시 자동 개선 (최대 2회)을 한 번에 수행한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    chapter_id = data.get('chapter_id')
    project_id = data.get('project_id')

    project, chapter = _get_project_and_chapter(project_id, chapter_id)
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403
    if not chapter:
        return jsonify({'error': '챕터를 찾을 수 없습니다.'}), 404

    qa_list = _get_chapter_answers(project_id, chapter_id)

    # 1. 초안 생성
    system_prompt, user_prompt = build_draft_prompt(
        chapter, qa_list,
        purpose=project.get('purpose', 'family'),
        faith_background=project.get('faith_background', 'none')
    )
    if not system_prompt:
        return jsonify({'error': '답변이 없습니다.'}), 400

    success, content = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': content}), 500

    draft_id, version = _save_draft(chapter_id, content, 'ai_generated')

    db = get_db()
    db.execute('UPDATE chapters SET status = "drafting", updated_at = CURRENT_TIMESTAMP WHERE id = ?', (chapter_id,))
    db.commit()

    # 2. 평가
    prev_context = _get_previous_chapters_context(project_id, chapter['chapter_number'])
    eval_sys, eval_user = build_evaluate_prompt(chapter, content, prev_context)
    success, eval_text = call_claude(eval_sys, eval_user)

    if not success:
        return jsonify({
            'success': True, 'content': content, 'version': version,
            'draft_id': draft_id, 'evaluation': None,
            'message': '초안은 생성되었으나 평가에 실패했습니다.'
        })

    try:
        eval_result = _parse_json_response(eval_text)
    except (json.JSONDecodeError, ValueError):
        return jsonify({
            'success': True, 'content': content, 'version': version,
            'draft_id': draft_id, 'evaluation': None,
            'message': '초안은 생성되었으나 평가 결과 해석에 실패했습니다.'
        })

    _save_evaluation(draft_id, chapter_id, eval_result)
    history = [{'round': 0, 'evaluation': eval_result}]

    # 3. 자동 개선 루프 (최대 2회)
    for attempt in range(1, 3):
        if eval_result.get('verdict') == '승인':
            break

        imp_sys, imp_user = build_improve_prompt(
            chapter, content, eval_result,
            purpose=project.get('purpose', 'family'),
            faith_background=project.get('faith_background', 'none')
        )
        success, improved = call_claude(imp_sys, imp_user)
        if not success:
            break

        content = improved
        draft_id, version = _save_draft(chapter_id, content, 'ai_refined')

        # 재평가
        eval_sys, eval_user = build_evaluate_prompt(chapter, content, prev_context)
        success, eval_text = call_claude(eval_sys, eval_user)
        if not success:
            break

        try:
            eval_result = _parse_json_response(eval_text)
        except (json.JSONDecodeError, ValueError):
            break

        _save_evaluation(draft_id, chapter_id, eval_result)
        history.append({'round': attempt, 'evaluation': eval_result})

    # 최종 상태 업데이트
    if eval_result.get('verdict') == '승인':
        db.execute('UPDATE chapters SET status = "complete", updated_at = CURRENT_TIMESTAMP WHERE id = ?', (chapter_id,))
    else:
        db.execute('UPDATE chapters SET status = "editing", updated_at = CURRENT_TIMESTAMP WHERE id = ?', (chapter_id,))
    db.commit()

    need_more_info = eval_result.get('verdict') != '승인'

    return jsonify({
        'success': True,
        'content': content,
        'version': version,
        'draft_id': draft_id,
        'evaluation': eval_result,
        'history': history,
        'need_more_info': need_more_info,
        'message': '추가 정보가 필요합니다.' if need_more_info else '승인되었습니다.'
    })


# ═══════════════════════════════════════════════════
# 인터뷰 심화 질문
# ═══════════════════════════════════════════════════

@ai_bp.route('/deepen', methods=['POST'])
@login_required
def deepen_question():
    """답변에 대한 심화 질문을 생성한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    chapter_id = data.get('chapter_id')
    project_id = data.get('project_id')
    original_question = data.get('original_question', '')
    user_answer = data.get('user_answer', '')

    project, chapter = _get_project_and_chapter(project_id, chapter_id)
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    system_prompt, user_prompt = build_deepening_prompt(chapter, original_question, user_answer)

    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500

    try:
        parsed = _parse_json_response(result)
    except (json.JSONDecodeError, ValueError):
        return jsonify({'empathy': '', 'question': '그 이야기를 좀 더 자세히 들려주시겠어요?'})

    return jsonify({
        'success': True,
        'empathy': parsed.get('empathy', ''),
        'question': parsed.get('question', '')
    })


# ═══════════════════════════════════════════════════
# 충분성 판단
# ═══════════════════════════════════════════════════

@ai_bp.route('/check-sufficiency', methods=['POST'])
@login_required
def check_sufficiency():
    """인터뷰 답변의 충분성을 판단한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    chapter_id = data.get('chapter_id')
    project_id = data.get('project_id')

    project, chapter = _get_project_and_chapter(project_id, chapter_id)
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    qa_list = _get_chapter_answers(project_id, chapter_id)

    system_prompt, user_prompt = build_sufficiency_prompt(chapter, qa_list)

    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500

    try:
        parsed = _parse_json_response(result)
    except (json.JSONDecodeError, ValueError):
        # 기본 판단: 답변이 있으면 충분하다고 간주
        total = sum(len(qa.get('answer_text', '')) for qa in qa_list)
        return jsonify({'sufficient': total >= 150, 'suggestion': ''})

    return jsonify({'success': True, 'sufficiency': parsed})


# ═══════════════════════════════════════════════════
# 문장 다듬기, 확장, 톤 변경 (기존 유지)
# ═══════════════════════════════════════════════════

@ai_bp.route('/refine', methods=['POST'])
@login_required
def refine_text():
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503
    data = request.get_json()
    text = data.get('text', '')
    instruction = data.get('instruction', '')
    if not text.strip():
        return jsonify({'error': '다듬을 텍스트가 없습니다.'}), 400
    system_prompt, user_prompt = build_refine_prompt(text, instruction)
    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500
    return jsonify({'success': True, 'content': result})


@ai_bp.route('/expand', methods=['POST'])
@login_required
def expand_text():
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503
    data = request.get_json()
    full_text = data.get('full_text', '')
    selected_text = data.get('selected_text', '')
    if not selected_text.strip():
        return jsonify({'error': '확장할 텍스트를 선택해 주세요.'}), 400
    system_prompt, user_prompt = build_expand_prompt(full_text, selected_text)
    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500
    return jsonify({'success': True, 'content': result})


@ai_bp.route('/adjust-tone', methods=['POST'])
@login_required
def adjust_tone():
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503
    data = request.get_json()
    text = data.get('text', '')
    tone = data.get('tone', '따뜻한')
    if not text.strip():
        return jsonify({'error': '변환할 텍스트가 없습니다.'}), 400
    if tone not in ('따뜻한', '격식체', '문학적'):
        return jsonify({'error': '지원하지 않는 톤입니다.'}), 400
    system_prompt, user_prompt = build_tone_prompt(text, tone)
    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500
    return jsonify({'success': True, 'content': result})


# ═══════════════════════════════════════════════════
# 서문 / 에필로그
# ═══════════════════════════════════════════════════

@ai_bp.route('/preface', methods=['POST'])
@login_required
def generate_preface():
    """전체 자서전의 서문을 생성한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    project_id = data.get('project_id')

    project = query_db(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    chapters = query_db(
        'SELECT c.chapter_number, c.title, c.core_theme, '
        '(SELECT content FROM drafts WHERE chapter_id = c.id ORDER BY version DESC LIMIT 1) as content '
        'FROM chapters c WHERE c.project_id = ? ORDER BY c.sort_order',
        (project_id,)
    )

    summary_parts = []
    for ch in chapters:
        if ch['content']:
            snippet = ch['content'][:150] + '...'
            summary_parts.append(f"제{ch['chapter_number']}장 {ch['title']} ({ch['core_theme']}): {snippet}")
    chapters_summary = "\n".join(summary_parts)

    system_prompt, user_prompt = build_preface_prompt(
        project, chapters_summary, project.get('faith_background', 'none')
    )

    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500

    return jsonify({'success': True, 'content': result})


@ai_bp.route('/epilogue', methods=['POST'])
@login_required
def generate_epilogue():
    """전체 자서전의 에필로그를 생성한다."""
    if not is_ai_available():
        return jsonify({'error': 'API 키가 설정되지 않았습니다.'}), 503

    data = request.get_json()
    project_id = data.get('project_id')

    project = query_db(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?',
        (project_id, session['user_id']), one=True
    )
    if not project:
        return jsonify({'error': '권한이 없습니다.'}), 403

    chapters = query_db(
        'SELECT c.chapter_number, c.title, c.core_theme, '
        '(SELECT content FROM drafts WHERE chapter_id = c.id ORDER BY version DESC LIMIT 1) as content '
        'FROM chapters c WHERE c.project_id = ? ORDER BY c.sort_order',
        (project_id,)
    )

    summary_parts = []
    for ch in chapters:
        if ch['content']:
            snippet = ch['content'][:150] + '...'
            summary_parts.append(f"제{ch['chapter_number']}장 {ch['title']} ({ch['core_theme']}): {snippet}")
    chapters_summary = "\n".join(summary_parts)

    system_prompt, user_prompt = build_epilogue_prompt(
        project, chapters_summary, project.get('faith_background', 'none')
    )

    success, result = call_claude(system_prompt, user_prompt)
    if not success:
        return jsonify({'error': result}), 500

    return jsonify({'success': True, 'content': result})
