document.addEventListener('DOMContentLoaded', function() {
    var container = document.querySelector('.editor-container');
    var projectId = parseInt(container.dataset.projectId);
    var chapterId = parseInt(container.dataset.chapterId);
    var aiAvailable = container.dataset.aiAvailable === 'true';

    var editorEl = document.getElementById('editor-content');
    var versionSelect = document.getElementById('version-select');
    var btnSave = document.getElementById('btn-save');
    var btnPipeline = document.getElementById('btn-pipeline');
    var btnGenerateFirst = document.getElementById('btn-generate-first');
    var btnEvaluate = document.getElementById('btn-evaluate');
    var btnRewrite = document.getElementById('btn-rewrite');
    var btnRefine = document.getElementById('btn-refine');
    var btnExpand = document.getElementById('btn-expand');
    var btnModify = document.getElementById('btn-modify');
    var btnAutoImprove = document.getElementById('btn-auto-improve');
    var toneButtons = document.querySelectorAll('.tone-btn');

    var currentDraftId = null;
    var currentEvaluation = null;

    // === 저장 ===
    if (btnSave) {
        btnSave.addEventListener('click', function() {
            if (!editorEl || !editorEl.value.trim()) return;
            btnSave.disabled = true;
            btnSave.textContent = '저장 중...';

            fetchAPI('/api/drafts/save', {
                method: 'POST',
                body: JSON.stringify({ chapter_id: chapterId, content: editorEl.value })
            }).then(function(data) {
                btnSave.textContent = '저장됨';
                currentDraftId = null; // 새 버전이므로 리셋
                setTimeout(function() { btnSave.textContent = '저장'; btnSave.disabled = false; }, 1500);
                refreshVersions();
            }).catch(function(err) {
                alert(err.message);
                btnSave.textContent = '저장';
                btnSave.disabled = false;
            });
        });
    }

    // === 버전 선택 ===
    if (versionSelect) {
        versionSelect.addEventListener('change', function() {
            fetchAPI('/api/drafts/get/' + parseInt(this.value))
                .then(function(data) { if (editorEl) editorEl.value = data.content; })
                .catch(function(err) { alert(err.message); });
        });
    }

    // === Harness 평가 결과 표시 ===
    function showEvaluation(evalData) {
        if (!evalData) return;
        currentEvaluation = evalData;

        var panel = document.getElementById('eval-panel');
        panel.style.display = 'block';

        // 점수 표시
        document.getElementById('score-richness').textContent = evalData.rubric_richness + '/10';
        document.getElementById('score-timeline').textContent = evalData.rubric_timeline;
        document.getElementById('score-emotion').textContent = evalData.rubric_emotion + '/10';
        document.getElementById('score-literary').textContent = evalData.rubric_literary + '/10';

        // 바 채우기
        document.getElementById('fill-richness').style.width = (evalData.rubric_richness * 10) + '%';
        document.getElementById('fill-emotion').style.width = (evalData.rubric_emotion * 10) + '%';
        document.getElementById('fill-literary').style.width = (evalData.rubric_literary * 10) + '%';

        // 색상
        setScoreColor('fill-richness', evalData.rubric_richness, 7);
        setScoreColor('fill-emotion', evalData.rubric_emotion, 6);
        setScoreColor('fill-literary', evalData.rubric_literary, 7);

        var timelineEl = document.getElementById('score-timeline');
        timelineEl.style.color = evalData.rubric_timeline === 'Pass' ? 'var(--success)' : 'var(--error)';

        // 판정
        var verdictEl = document.getElementById('eval-verdict');
        if (evalData.verdict === '승인') {
            verdictEl.textContent = '승인';
            verdictEl.className = 'eval-verdict verdict-pass';
        } else {
            verdictEl.textContent = '보완 필요';
            verdictEl.className = 'eval-verdict verdict-fail';
        }

        // 개선 노트
        var noteEl = document.getElementById('eval-note');
        var actionsEl = document.getElementById('eval-actions');
        if (evalData.improvement_note && evalData.verdict !== '승인') {
            noteEl.textContent = evalData.improvement_note;
            noteEl.style.display = 'block';
            actionsEl.style.display = 'block';
        } else {
            noteEl.style.display = 'none';
            actionsEl.style.display = 'none';
        }
    }

    function setScoreColor(fillId, score, threshold) {
        var el = document.getElementById(fillId);
        if (score >= threshold) {
            el.style.background = 'var(--success)';
        } else if (score >= threshold - 2) {
            el.style.background = 'var(--warning)';
        } else {
            el.style.background = 'var(--error)';
        }
    }

    // === 파이프라인 실행 (초안+평가+개선) ===
    function runPipeline() {
        showLoading('AI가 초안을 생성하고 품질을 평가하고 있습니다...\n이 과정은 1~2분 소요될 수 있습니다.');

        fetchAPI('/api/ai/generate-and-evaluate', {
            method: 'POST',
            body: JSON.stringify({ chapter_id: chapterId, project_id: projectId })
        }).then(function(data) {
            hideLoading();
            if (!editorEl || editorEl.style.display === 'none') {
                // editor-empty 상태에서 에디터 표시
                var emptyState = document.getElementById('editor-empty-state');
                if (emptyState) emptyState.style.display = 'none';
                if (editorEl) {
                    editorEl.style.display = 'block';
                }
            }
            if (editorEl) editorEl.value = data.content;
            currentDraftId = data.draft_id;

            if (data.evaluation) {
                showEvaluation(data.evaluation);
            }
            refreshVersions();
        }).catch(function(err) {
            hideLoading();
            alert(err.message);
        });
    }

    if (btnPipeline) btnPipeline.addEventListener('click', function() {
        if (editorEl && editorEl.value.trim()) {
            if (!confirm('새 초안을 생성하면 현재 내용은 버전 기록에 보관됩니다. 계속하시겠습니까?')) return;
        }
        runPipeline();
    });

    if (btnGenerateFirst) btnGenerateFirst.addEventListener('click', runPipeline);

    // === 재작성 + 재평가 ===
    if (btnRewrite) {
        btnRewrite.addEventListener('click', function() {
            if (!confirm('이 챕터를 처음부터 다시 작성합니다. 계속하시겠습니까?')) return;
            runPipeline();
        });
    }

    // === 평가만 실행 ===
    if (btnEvaluate) {
        btnEvaluate.addEventListener('click', function() {
            if (!editorEl || !editorEl.value.trim()) {
                alert('평가할 원고가 없습니다.');
                return;
            }
            showLoading('AI가 원고를 평가하고 있습니다...');

            fetchAPI('/api/ai/evaluate', {
                method: 'POST',
                body: JSON.stringify({
                    chapter_id: chapterId,
                    project_id: projectId,
                    content: editorEl.value,
                    draft_id: currentDraftId
                })
            }).then(function(data) {
                hideLoading();
                showEvaluation(data.evaluation);
            }).catch(function(err) {
                hideLoading();
                alert(err.message);
            });
        });
    }

    // === 자동 개선 ===
    if (btnAutoImprove) {
        btnAutoImprove.addEventListener('click', function() {
            if (!currentEvaluation) return;
            showLoading('AI가 원고를 개선하고 있습니다...');

            fetchAPI('/api/ai/auto-improve', {
                method: 'POST',
                body: JSON.stringify({
                    chapter_id: chapterId,
                    project_id: projectId,
                    content: editorEl.value,
                    evaluation: currentEvaluation
                })
            }).then(function(data) {
                hideLoading();
                editorEl.value = data.content;
                currentDraftId = data.draft_id;
                refreshVersions();

                // 개선 후 자동 재평가
                showLoading('개선된 원고를 재평가하고 있습니다...');
                return fetchAPI('/api/ai/evaluate', {
                    method: 'POST',
                    body: JSON.stringify({
                        chapter_id: chapterId,
                        project_id: projectId,
                        content: data.content,
                        draft_id: data.draft_id
                    })
                });
            }).then(function(data) {
                hideLoading();
                if (data && data.evaluation) showEvaluation(data.evaluation);
            }).catch(function(err) {
                hideLoading();
                alert(err.message);
            });
        });
    }

    // === 문장 다듬기 ===
    if (btnRefine) {
        btnRefine.addEventListener('click', function() {
            if (!editorEl || !editorEl.value.trim()) { alert('다듬을 텍스트가 없습니다.'); return; }
            var instruction = document.getElementById('refine-instruction').value;
            showLoading('AI가 문장을 다듬고 있습니다...');
            fetchAPI('/api/ai/refine', {
                method: 'POST',
                body: JSON.stringify({ text: editorEl.value, instruction: instruction })
            }).then(function(data) { hideLoading(); editorEl.value = data.content; })
            .catch(function(err) { hideLoading(); alert(err.message); });
        });
    }

    // === 선택 부분 확장 ===
    if (btnExpand) {
        btnExpand.addEventListener('click', function() {
            if (!editorEl) return;
            var start = editorEl.selectionStart;
            var end = editorEl.selectionEnd;
            var selected = editorEl.value.substring(start, end);
            if (!selected.trim()) { alert('확장할 텍스트를 드래그하여 선택해 주세요.'); return; }
            showLoading('AI가 내용을 확장하고 있습니다...');
            fetchAPI('/api/ai/expand', {
                method: 'POST',
                body: JSON.stringify({ full_text: editorEl.value, selected_text: selected })
            }).then(function(data) {
                hideLoading();
                editorEl.value = editorEl.value.substring(0, start) + data.content + editorEl.value.substring(end);
            }).catch(function(err) { hideLoading(); alert(err.message); });
        });
    }

    // === 수정 요청 ===
    if (btnModify) {
        btnModify.addEventListener('click', function() {
            if (!editorEl || !editorEl.value.trim()) { alert('수정할 텍스트가 없습니다.'); return; }
            var instruction = document.getElementById('modify-instruction').value;
            if (!instruction.trim()) { alert('수정 요청 내용을 입력해 주세요.'); return; }
            showLoading('AI가 요청대로 수정하고 있습니다...');
            fetchAPI('/api/ai/refine', {
                method: 'POST',
                body: JSON.stringify({ text: editorEl.value, instruction: instruction })
            }).then(function(data) { hideLoading(); editorEl.value = data.content; })
            .catch(function(err) { hideLoading(); alert(err.message); });
        });
    }

    // === 톤 변경 ===
    toneButtons.forEach(function(btn) {
        btn.addEventListener('click', function() {
            if (!editorEl || !editorEl.value.trim()) { alert('변환할 텍스트가 없습니다.'); return; }
            showLoading('AI가 톤을 변경하고 있습니다...');
            fetchAPI('/api/ai/adjust-tone', {
                method: 'POST',
                body: JSON.stringify({ text: editorEl.value, tone: this.dataset.tone })
            }).then(function(data) { hideLoading(); editorEl.value = data.content; })
            .catch(function(err) { hideLoading(); alert(err.message); });
        });
    });

    // === 버전 갱신 ===
    function refreshVersions() {
        fetchAPI('/api/drafts/' + chapterId + '/history').then(function(data) {
            if (!versionSelect) return;
            versionSelect.innerHTML = '';
            data.versions.forEach(function(v) {
                var opt = document.createElement('option');
                opt.value = v.id;
                var src = v.source === 'ai_generated' ? 'AI 생성' :
                          v.source === 'user_edited' ? '직접 편집' : 'AI 개선';
                opt.textContent = 'v' + v.version + ' - ' + src + ' (' + v.created_at.substring(0, 16) + ')';
                versionSelect.appendChild(opt);
            });
        }).catch(function() {});
    }

    // Ctrl+S 저장
    document.addEventListener('keydown', function(e) {
        if (e.ctrlKey && e.key === 's') { e.preventDefault(); if (btnSave) btnSave.click(); }
    });

    // 초기 평가 결과 로드 (있으면)
    {% if evaluation %}
    showEvaluation({{ evaluation | tojson }});
    {% endif %}
});
