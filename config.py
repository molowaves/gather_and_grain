import os

SECRET_KEY = os.environ.get('SECRET_KEY')
GROQ_API_KEY = os.environ.get('GROQ_API_KEY')
SQLALCHEMY_DATABASE_URI = os.environ.get('SQLALCHEMY_DATABASE_URI')
BLOB_STORE_ID =  os.environ.get('BLOB_STORE_ID')
BLOB_READ_WRITE_TOKEN= os.environ.get('BLOB_READ_WRITE_TOKEN')

