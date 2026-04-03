import os

SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-change-in-production')
DATABASE_PATH = os.environ.get('DATABASE_PATH', os.path.join(os.path.dirname(__file__), 'database', 'autobiography.db'))
CLAUDE_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')
CLAUDE_MODEL = os.environ.get('CLAUDE_MODEL', 'claude-sonnet-4-20250514')
MAX_TOKENS = int(os.environ.get('MAX_TOKENS', '4096'))
