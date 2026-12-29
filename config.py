import os
import dotenv

cwd = os.getcwd()
dotenv.load_dotenv()

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{cwd}/db.sqlite"
    MAIL_SERVER = "smtp.gmail.com"
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USE_SSL = False
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
    

class DevelopmentConfig(Config):
    DEBUG = True
    FLASK_ENV = "development"
    ENV = "development"

class ProductionConfig(Config):
    DEBUG = False
    FLASK_ENV = "production"
    ENV = "production"

class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite://"    # in memory, never the real database
    WTF_CSRF_ENABLED = False
    DEBUG = False
    FLASK_ENV = "testing"
    ENV = "testing"
