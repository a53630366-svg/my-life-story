import os
import sys
from flask import Flask

import config
from services.db_service import init_db


def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = config.SECRET_KEY
    app.config['DATABASE_PATH'] = config.DATABASE_PATH
    app.config['CLAUDE_API_KEY'] = config.CLAUDE_API_KEY
    app.config['CLAUDE_MODEL'] = config.CLAUDE_MODEL
    app.config['MAX_TOKENS'] = config.MAX_TOKENS

    # DB 초기화
    init_db(app)

    # 블루프린트 등록
    from routes.auth import auth_bp
    from routes.project import project_bp
    from routes.interview import interview_bp
    from routes.editor import editor_bp
    from routes.ai import ai_bp
    from routes.export import export_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(project_bp)
    app.register_blueprint(interview_bp)
    app.register_blueprint(editor_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(export_bp)

    # 랜딩 페이지
    @app.route('/')
    def index():
        from flask import render_template, session
        return render_template('index.html', logged_in='user_id' in session)

    # 에러 핸들러
    @app.errorhandler(404)
    def not_found(e):
        from flask import render_template
        return render_template('error.html', code=404, message='페이지를 찾을 수 없습니다.'), 404

    @app.errorhandler(500)
    def server_error(e):
        from flask import render_template
        return render_template('error.html', code=500, message='서버 오류가 발생했습니다.'), 500

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(debug=True, port=5000)
