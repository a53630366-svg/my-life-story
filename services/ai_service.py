"""Claude API 연동 서비스"""

import anthropic
from flask import current_app


def get_client():
    """Anthropic 클라이언트를 생성한다."""
    api_key = current_app.config.get('CLAUDE_API_KEY', '')
    if not api_key:
        return None
    return anthropic.Anthropic(api_key=api_key)


def call_claude(system_prompt, user_prompt):
    """Claude API를 호출하여 텍스트를 생성한다.

    Returns:
        tuple: (성공 여부, 결과 텍스트 또는 에러 메시지)
    """
    client = get_client()
    if not client:
        return False, "API 키가 설정되지 않았습니다. 환경변수 ANTHROPIC_API_KEY를 설정해 주세요."

    model = current_app.config.get('CLAUDE_MODEL', 'claude-sonnet-4-20250514')
    max_tokens = current_app.config.get('MAX_TOKENS', 4096)

    try:
        message = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}]
        )
        text = message.content[0].text
        return True, text
    except anthropic.AuthenticationError:
        return False, "API 키가 유효하지 않습니다. ANTHROPIC_API_KEY를 확인해 주세요."
    except anthropic.RateLimitError:
        return False, "API 요청 한도를 초과했습니다. 잠시 후 다시 시도해 주세요."
    except anthropic.APIConnectionError:
        return False, "API 서버에 연결할 수 없습니다. 인터넷 연결을 확인해 주세요."
    except Exception as e:
        return False, f"AI 처리 중 오류가 발생했습니다: {str(e)}"


def is_ai_available():
    """AI 기능이 사용 가능한지 확인한다."""
    return bool(current_app.config.get('CLAUDE_API_KEY', ''))
