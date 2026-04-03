document.addEventListener('DOMContentLoaded', function() {
    var container = document.getElementById('interview-app');
    var projectId = parseInt(container.dataset.projectId);
    var chapterId = parseInt(container.dataset.chapterId);
    var chapterNumber = container.dataset.chapterNumber;
    var chapterTitle = container.dataset.chapterTitle;
    var aiAvailable = container.dataset.aiAvailable === 'true';

    var introEl = document.getElementById('interview-intro');
    var progressEl = document.getElementById('interview-progress');
    var wrapperEl = document.getElementById('questions-wrapper');
    var navEl = document.getElementById('interview-nav');
    var cards = document.querySelectorAll('.question-card');
    var btnStart = document.getElementById('btn-start-interview');
    var btnPrev = document.getElementById('btn-prev');
    var btnNext = document.getElementById('btn-next');
    var btnDeepen = document.getElementById('btn-deepen');
    var progressFill = document.getElementById('progress-fill');
    var progressLabel = document.getElementById('progress-label');
    var completePanel = document.getElementById('complete-panel');
    var btnGenerateEval = document.getElementById('btn-generate-evaluate');

    var currentIndex = 0;
    var totalQuestions = cards.length;
    var saveTimers = {};

    // 시작 버튼
    btnStart.addEventListener('click', function() {
        introEl.style.display = 'none';
        progressEl.style.display = 'flex';
        wrapperEl.style.display = 'block';
        navEl.style.display = 'flex';
        showCard(0);
    });

    // 이미 답변이 있으면 인트로 건너뛰기
    var hasAnyAnswer = false;
    cards.forEach(function(card) {
        var textarea = card.querySelector('.answer-input:not(.deepening-input)');
        if (textarea && textarea.value.trim()) hasAnyAnswer = true;
    });
    if (hasAnyAnswer) {
        btnStart.click();
    }

    function showCard(index) {
        cards.forEach(function(card) { card.classList.remove('active'); });
        if (index < totalQuestions) {
            cards[index].classList.add('active');
            var textarea = cards[index].querySelector('.answer-input:not(.deepening-input)');
            if (textarea) textarea.focus();
        }

        btnPrev.disabled = index === 0;
        btnNext.textContent = index >= totalQuestions - 1 ? '완료' : '다음';

        // 심화 질문 버튼: 답변이 있을 때만 활성화
        if (btnDeepen) {
            var currentTextarea = cards[index] ? cards[index].querySelector('.answer-input:not(.deepening-input)') : null;
            btnDeepen.disabled = !currentTextarea || !currentTextarea.value.trim() || !aiAvailable;
        }

        var pct = Math.round(((index + 1) / totalQuestions) * 100);
        progressFill.style.width = pct + '%';
        progressLabel.textContent = (index + 1) + ' / ' + totalQuestions;
    }

    function saveAnswer(questionId, answerText) {
        var statusEl = document.getElementById('save-status-' + questionId);
        if (statusEl) statusEl.textContent = '저장 중...';

        fetchAPI('/api/answers/save', {
            method: 'POST',
            body: JSON.stringify({
                question_id: questionId,
                answer_text: answerText,
                project_id: projectId
            })
        }).then(function() {
            if (statusEl) {
                statusEl.textContent = '저장됨';
                setTimeout(function() { statusEl.textContent = ''; }, 2000);
            }
        }).catch(function(err) {
            if (statusEl) statusEl.textContent = '저장 실패';
        });
    }

    // 자동 저장
    cards.forEach(function(card) {
        var textarea = card.querySelector('.answer-input:not(.deepening-input)');
        if (!textarea) return;
        var qId = textarea.dataset.questionId;

        textarea.addEventListener('input', function() {
            if (saveTimers[qId]) clearTimeout(saveTimers[qId]);
            saveTimers[qId] = setTimeout(function() {
                saveAnswer(parseInt(qId), textarea.value);
            }, 1000);

            // 심화 질문 버튼 상태 업데이트
            if (btnDeepen) {
                btnDeepen.disabled = !textarea.value.trim() || !aiAvailable;
            }
        });
    });

    function saveCurrentAnswer() {
        var card = cards[currentIndex];
        if (!card) return;
        var textarea = card.querySelector('.answer-input:not(.deepening-input)');
        var qId = parseInt(textarea.dataset.questionId);
        if (saveTimers[qId]) clearTimeout(saveTimers[qId]);
        saveAnswer(qId, textarea.value);

        // 심화 질문의 추가 답변도 원래 답변에 병합
        var deepInput = card.querySelector('.deepening-input');
        if (deepInput && deepInput.value.trim()) {
            var combined = textarea.value + '\n\n[추가] ' + deepInput.value;
            textarea.value = combined;
            saveAnswer(qId, combined);
            deepInput.value = '';
        }
    }

    // 다음/이전 버튼
    btnNext.addEventListener('click', function() {
        saveCurrentAnswer();
        if (currentIndex < totalQuestions - 1) {
            currentIndex++;
            showCard(currentIndex);
        } else {
            // 마지막 질문 완료
            cards.forEach(function(c) { c.classList.remove('active'); });
            navEl.style.display = 'none';
            progressEl.style.display = 'none';
            wrapperEl.style.display = 'none';
            completePanel.style.display = 'block';

            // 충분성 판단 실행
            if (aiAvailable) {
                checkSufficiency();
            }
        }
    });

    btnPrev.addEventListener('click', function() {
        saveCurrentAnswer();
        if (currentIndex > 0) {
            currentIndex--;
            showCard(currentIndex);
        }
    });

    // 심화 질문 버튼
    if (btnDeepen) {
        btnDeepen.addEventListener('click', function() {
            var card = cards[currentIndex];
            var textarea = card.querySelector('.answer-input:not(.deepening-input)');
            var qId = textarea.dataset.questionId;
            var questionText = textarea.dataset.questionText;
            var answer = textarea.value.trim();

            if (!answer) return;

            btnDeepen.disabled = true;
            btnDeepen.textContent = '생성 중...';

            fetchAPI('/api/ai/deepen', {
                method: 'POST',
                body: JSON.stringify({
                    chapter_id: chapterId,
                    project_id: projectId,
                    original_question: questionText,
                    user_answer: answer
                })
            }).then(function(data) {
                var deepArea = document.getElementById('deepening-' + qId);
                var empathyEl = document.getElementById('empathy-' + qId);
                var deepQEl = document.getElementById('deep-q-' + qId);

                empathyEl.textContent = data.empathy || '';
                deepQEl.textContent = data.question || '';
                deepArea.style.display = 'block';

                btnDeepen.textContent = '심화 질문';
                btnDeepen.disabled = false;
            }).catch(function(err) {
                alert(err.message);
                btnDeepen.textContent = '심화 질문';
                btnDeepen.disabled = false;
            });
        });
    }

    // 충분성 판단
    function checkSufficiency() {
        var resultEl = document.getElementById('sufficiency-result');
        var statusEl = document.getElementById('sufficiency-status');
        var suggestionEl = document.getElementById('sufficiency-suggestion');

        statusEl.textContent = '답변 충분성을 확인하고 있습니다...';
        resultEl.style.display = 'block';

        fetchAPI('/api/ai/check-sufficiency', {
            method: 'POST',
            body: JSON.stringify({
                chapter_id: chapterId,
                project_id: projectId
            })
        }).then(function(data) {
            var s = data.sufficiency || data;
            if (s.sufficient) {
                statusEl.textContent = '충분한 이야기가 수집되었습니다. AI 초안 생성을 진행할 수 있습니다.';
                statusEl.className = 'sufficiency-status sufficient';
            } else {
                statusEl.textContent = '더 풍성한 원고를 위해 추가 정보가 도움이 됩니다.';
                statusEl.className = 'sufficiency-status insufficient';
                if (s.suggestion) {
                    suggestionEl.textContent = s.suggestion;
                }
            }
        }).catch(function() {
            statusEl.textContent = '충분성 판단을 건너뜁니다.';
        });
    }

    // 파이프라인 실행: 초안 생성 + 평가 + 자동 개선
    if (btnGenerateEval) {
        btnGenerateEval.addEventListener('click', function() {
            showLoading('AI가 초안을 생성하고 품질을 평가하고 있습니다...\n이 과정은 1~2분 소요될 수 있습니다.');
            btnGenerateEval.disabled = true;

            fetchAPI('/api/ai/generate-and-evaluate', {
                method: 'POST',
                body: JSON.stringify({
                    chapter_id: chapterId,
                    project_id: projectId
                })
            }).then(function(data) {
                hideLoading();
                // 에디터로 이동
                window.location.href = '/projects/' + projectId + '/editor/' + chapterId;
            }).catch(function(err) {
                hideLoading();
                alert(err.message);
                btnGenerateEval.disabled = false;
            });
        });
    }

    // 키보드 네비게이션
    document.addEventListener('keydown', function(e) {
        if (e.ctrlKey && e.key === 'Enter') {
            btnNext.click();
        }
    });
});
