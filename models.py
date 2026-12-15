from datetime import datetime
from extensions import db
from passlib.hash import pbkdf2_sha256 as sha256


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), nullable=False, unique=True)
    email = db.Column(db.String(100), nullable=False, unique=True)
    phone = db.Column(db.String(15), nullable=False, unique=True)
    password =  db.Column(db.String(100), nullable=False)
    is_email_verified = db.Column(db.Boolean(), default = False)
    is_phone_verified = db.Column(db.Boolean(), default = False)

    date_joined = db.Column(db.DateTime(), default=datetime.now)


    def set_password(self, password):
        self.password =  sha256.hash(password)

    @staticmethod
    def authenticate(username, password):
        user = User.query.filter((User.username==username)|(User.email==username)|(User.phone==username)).first()
        if user and sha256.verify(password, user.password):
            return True
        return False


    def __str__(self):
        return f"<User {self.username}>"


class ChatConversation(db.Model):
    __tablename__ = "chat_conversations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(120), nullable=False, default="New conversation")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        index=True,
    )
    messages = db.relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id",
    )


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.Integer,
        db.ForeignKey("chat_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    conversation = db.relationship("ChatConversation", back_populates="messages")


class Menu(db.Model):

    __tablename__ = 'menu'

    id = db.Column(db.Integer, primary_key=True, index=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    ingredients = db.relationship("Ingredient", back_populates="menu")
    price = db.Column(db.Integer, nullable=False)
    image = db.Column(db.String(250), nullable=True)

    def __repr__(self):
        return self.name



class Ingredient(db.Model):

    __tablename__ = 'ingredients'

    id = db.Column(db.Integer, primary_key=True, index=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    menu_id = db.Column(db.Integer, db.ForeignKey('menu.id'))
    menu = db.relationship("Menu", back_populates="ingredients")


    def __repr__(self):
        return self.name
