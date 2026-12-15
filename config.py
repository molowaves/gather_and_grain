import os

SECRET_KEY = os.environ.get('SECRET_KEY')
GROQ_API_KEY = os.environ.get('GROQ_API_KEY')
SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL')