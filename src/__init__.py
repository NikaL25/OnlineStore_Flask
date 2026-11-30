import os
from flask import Flask, render_template, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, current_user
from flask_migrate import Migrate
from sqlalchemy import text

from .config import get_config, config_by_name, normalize_database_url, INSTANCE_DIR

db = SQLAlchemy()
migrate = Migrate()
DB_NAME = 'database.sqlite3'


def create_database():
    db.create_all()


def create_app(config_name: str | None = None):
    app = Flask(__name__, instance_path=str(INSTANCE_DIR))

    if config_name and config_name in config_by_name:
        config_obj = config_by_name[config_name]
    else:
        config_obj = get_config()

    app.config.from_object(config_obj)

    # Always honor runtime DATABASE_URL and SECRET_KEY environment variables
    runtime_db_url = normalize_database_url(os.environ.get('DATABASE_URL'))
    if runtime_db_url:
        app.config['SQLALCHEMY_DATABASE_URI'] = runtime_db_url

    if os.environ.get('SECRET_KEY'):
        app.config['SECRET_KEY'] = os.environ['SECRET_KEY']

    # SQLite does not use pool_recycle / pool_pre_ping in the same way, keep engine options safe
    if app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'):
        app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {}

    db.init_app(app)

    from .models.models import Customer, Cart, Product, Order
    migrate.init_app(app, db)

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template('404.html'), 404

    @app.errorhandler(500)
    def internal_server_error(error):
        db.session.rollback()
        return render_template('404.html'), 500

    @app.route('/health')
    def health_check():
        try:
            db.session.execute(text('SELECT 1'))
            return jsonify({'status': 'ok', 'database': 'connected'}), 200
        except Exception as exc:
            return jsonify({'status': 'error', 'database': str(exc)}), 500

    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(Customer, int(user_id))
        except (TypeError, ValueError):
            return None

    @app.context_processor
    def inject_global_context():
        from .utils.cloudinary_helper import resolve_image_url
        user_cart = []
        if current_user.is_authenticated:
            try:
                user_cart = Cart.query.filter_by(customer_link=current_user.id).all()
            except Exception:
                user_cart = []
        return {'cart': user_cart, 'image_url': resolve_image_url}

    from .views.views import views
    from .auth.auth import auth
    from .admin.admin import admin

    app.register_blueprint(views, url_prefix='/')
    app.register_blueprint(auth, url_prefix='/')
    app.register_blueprint(admin, url_prefix='/')

    with app.app_context():
        # Auto-create tables only for local SQLite fallback when migrations are not running
        if app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'):
            INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
            create_database()

    return app
