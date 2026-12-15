import hmac, uuid, json, secrets
from datetime import datetime
from functools import wraps

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    Response,
    session,
    stream_with_context,
    url_for,
)
from passlib.hash import pbkdf2_sha256 as sha256
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from extensions import db
from models import ChatConversation, ChatMessage, Ingredient, Menu, User

from vercel.blob import sync as blob
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


bp =  Blueprint('bp',__name__)


def _csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


@bp.before_request
def load_current_user():
    user_id = session.get("user_id")
    g.current_user = db.session.get(User, user_id) if isinstance(user_id, int) else None
    if user_id is not None and g.current_user is None:
        session.clear()

    protected_endpoints = {
        "bp.register",
        "bp.login",
        "bp.logout",
        "bp.chats",
        "bp.new_chat",
    }
    if request.method == "POST" and request.endpoint in protected_endpoints:
        submitted_token = request.form.get("_csrf_token", "")
        expected_token = session.get("_csrf_token", "")
        if not submitted_token or not expected_token or not hmac.compare_digest(
            submitted_token, expected_token
        ):
            abort(400, description="Invalid or missing CSRF token.")


def admin_login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.current_user is None or not g.current_user.is_admin:
            flash("Admin access required.", "error")
            return redirect(url_for("bp.login"))
        return view(*args, **kwargs)

    return wrapped_view

@bp.app_context_processor
def inject_template_auth():
    return {
        "csrf_token": _csrf_token(),
        "logged_in_user": g.current_user,
    }


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.current_user is None:
            if request.headers.get("Accept") == "text/event-stream":
                return jsonify(error="Please log in to continue."), 401
            flash("Please log in to access your chats.", "error")
            return redirect(url_for("bp.login"))
        return view(*args, **kwargs)

    return wrapped_view


def _stream_chunk_text(message_chunk):
    content = getattr(message_chunk, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block if isinstance(block, str) else block["text"]
            for block in content
            if isinstance(block, str)
            or (
                isinstance(block, dict)
                and block.get("type") == "text"
                and isinstance(block.get("text"), str)
            )
        )
    return ""


@bp.route("/", methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        question:str = request.form.get("q_text")
        if question:
            # response:str = llm.invoke([["system",system_prompt], ["user", question]])
            return render_template('index.html')
        else:
            flash("Question text needed")
            return redirect(url_for('index'))

    return render_template('index.html')


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.current_user is not None:
        return redirect(url_for("bp.chats"))

    form_data = {"username": "", "email": "", "phone": ""}
    errors = []
    if request.method == "POST":
        form_data.update({
            "username": request.form.get("username", "").strip(),
            "email": request.form.get("email", "").strip(),
            "phone": request.form.get("phone", "").strip(),
        })
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not form_data["username"] or len(form_data["username"]) > 100:
            errors.append("Enter a username no longer than 100 characters.")
        if "@" not in form_data["email"] or len(form_data["email"]) > 100:
            errors.append("Enter a valid email address no longer than 100 characters.")
        if not form_data["phone"] or len(form_data["phone"]) > 15:
            errors.append("Enter a phone number no longer than 15 characters.")
        if len(password) < 8 or len(password) > 128:
            errors.append("Password must be between 8 and 128 characters.")
        if password != confirm_password:
            errors.append("The passwords do not match.")

        if not errors:
            existing_user = User.query.filter(
                or_(
                    User.username == form_data["username"],
                    User.email == form_data["email"],
                    User.phone == form_data["phone"],
                )
            ).first()
            if existing_user is not None:
                errors.append("An account already uses that username, email, or phone number.")

        if errors:
            return render_template(
                "register.html",
                form_data=form_data,
                errors=errors,
            ), 400

        user = User(
            username=form_data["username"],
            email=form_data["email"],
            phone=form_data["phone"],
        )
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            errors.append("An account already uses that username, email, or phone number.")
            return render_template(
                "register.html",
                form_data=form_data,
                errors=errors,
            ), 409

        session.clear()
        session["user_id"] = user.id
        flash("Your account is ready. Start a conversation.", "success")
        return redirect(url_for("bp.chats"))

    return render_template("register.html", form_data=form_data, errors=errors)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.current_user is not None:
        return redirect(url_for("bp.chats"))

    identifier = ""
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter(
            or_(
                User.username == identifier,
                User.email == identifier,
                User.phone == identifier,
            )
        ).first()

        if user is None or not sha256.verify(password, user.password):
            flash("The username, email, phone, or password is incorrect.", "error")
            return render_template("login.html", identifier=identifier), 401

        session.clear()
        session["user_id"] = user.id
        flash("You are now logged in.", "success")
        return redirect(url_for("bp.chats"))

    return render_template("login.html", identifier=identifier)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You are now logged out.", "success")
    return redirect(url_for("bp.index"))



@bp.route("/chats", methods=["GET", "POST"])
@login_required
def chats():
    if request.method == "POST":
        message_text = request.form.get("message", "").strip()
        if not message_text:
            return jsonify(error="Enter a message to start a chat."), 400

        conversation_id = request.form.get("conversation_id", type=int)
        if conversation_id is None:
            abort(400, description="A conversation ID is required.")

        conversation = ChatConversation.query.filter_by(
            id=conversation_id,
            user_id=g.current_user.id,
        ).first_or_404()

        db.session.add(ChatMessage(
            conversation_id=conversation.id,
            role="user",
            content=message_text,
        ))
        if conversation.title == "New conversation":
            conversation.title = " ".join(message_text.split())[:120]
        conversation.updated_at = datetime.utcnow()
        db.session.commit()

        # Extract plain primitive ID before the outer session closes
        conv_id = conversation.id

        def stream_response():
            yield "event: start\ndata: {}\n\n"
            try:
                from langchain_core.messages import AIMessage, HumanMessage
                from agent.agents import agent

                history = ChatMessage.query.filter_by(
                    conversation_id=conv_id,
                ).order_by(ChatMessage.id).all()

                messages = [
                    HumanMessage(content=m.content)
                    if m.role == "user"
                    else AIMessage(content=m.content)
                    for m in history
                ]

                assistant_parts = []
                for message_chunk, _metadata in agent.stream(
                    {"messages": messages},
                    stream_mode="messages",
                ):
                    if getattr(message_chunk, "type", None) not in {"AIMessageChunk", "ai"}:
                        continue
                    text = _stream_chunk_text(message_chunk)
                    if not text:
                        continue
                    assistant_parts.append(text)
                    yield f"data: {json.dumps({'token': text}, ensure_ascii=False)}\n\n"

                if not assistant_parts:
                    yield (
                        "event: error\n"
                        'data: {"error":"The model stream returned no text chunks."}\n\n'
                    )
                    return

                assistant_content = "".join(assistant_parts)

                # Save using conv_id instead of the detached `conversation` object
                db.session.add(ChatMessage(
                    conversation_id=conv_id,
                    role="assistant",
                    content=assistant_content,
                ))
                db.session.query(ChatConversation).filter_by(id=conv_id).update(
                    {"updated_at": datetime.utcnow()}
                )
                db.session.commit()
                yield "event: done\ndata: {}\n\n"

            except Exception as e:
                db.session.rollback()
                current_app.logger.exception("Error during chat stream.")
                yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

        return Response(
            stream_with_context(stream_response()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    conversations_query = ChatConversation.query.filter_by(
        user_id=g.current_user.id,
    )
    conversation_id = request.args.get("conversation_id", type=int)
    if conversation_id is not None:
        conversation = conversations_query.filter_by(
            id=conversation_id,
        ).first_or_404()
    else:
        conversation = conversations_query.order_by(
            ChatConversation.updated_at.desc(),
        ).first()
        if conversation is None:
            conversation = ChatConversation(user_id=g.current_user.id)
            db.session.add(conversation)
            db.session.commit()
        return redirect(url_for("bp.chats", conversation_id=conversation.id))

    conversations = conversations_query.order_by(
        ChatConversation.updated_at.desc(),
    ).all()
    return render_template(
        "chats.html",
        conversations=conversations,
        conversation=conversation,
    )



# @bp.route("/chats", methods=["GET", "POST"])
# @login_required
# def chats():
#     if request.method == "POST":
#         message_text = request.form.get("message", "").strip()
#         if not message_text:
#             return jsonify(error="Enter a message to start a chat."), 400

#         conversation_id = request.form.get("conversation_id", type=int)
#         if conversation_id is None:
#             abort(400, description="A conversation ID is required.")
#         conversation = ChatConversation.query.filter_by(
#             id=conversation_id,
#             user_id=g.current_user.id,
#         ).first_or_404()

#         db.session.add(ChatMessage(
#             conversation=conversation,
#             role="user",
#             content=message_text,
#         ))
#         if conversation.title == "New conversation":
#             conversation.title = " ".join(message_text.split())[:120]
#         conversation.updated_at = datetime.utcnow()
#         db.session.commit()

#         def stream_response():
#             yield "event: start\ndata: {}\n\n"
#             from langchain.messages import AIMessage, HumanMessage
#             from agent.agents import agent

#             history = ChatMessage.query.filter_by(
#                 conversation_id=conversation.id,
#             ).order_by(ChatMessage.id).all()
#             messages = [
#                 HumanMessage(content=stored_message.content)
#                 if stored_message.role == "user"
#                 else AIMessage(content=stored_message.content)
#                 for stored_message in history
#             ]
#             assistant_parts = []
#             for message_chunk, _metadata in agent.stream(
#                 {"messages": messages},
#                 stream_mode="messages",
#             ):
#                 if getattr(message_chunk, "type", None) not in {"AIMessageChunk", "ai"}:
#                     continue
#                 text = _stream_chunk_text(message_chunk)
#                 if not text:
#                     continue
#                 assistant_parts.append(text)
#                 yield f"data: {json.dumps({'token': text}, ensure_ascii=False)}\n\n"

#             if not assistant_parts:
#                 yield (
#                     "event: error\n"
#                     "data: {\"error\":\"The model stream returned no text chunks.\"}\n\n"
#                 )
#                 return

#             assistant_content = "".join(assistant_parts)
#             db.session.add(ChatMessage(
#                 conversation=conversation,
#                 role="assistant",
#                 content=assistant_content,
#             ))
#             conversation.updated_at = datetime.utcnow()
#             try:
#                 db.session.commit()
#             except SQLAlchemyError:
#                 db.session.rollback()
#                 current_app.logger.exception("Failed to save the assistant chat response.")
#                 yield (
#                     "event: error\n"
#                     "data: {\"error\":\"The assistant responded, but the reply could not be saved.\"}\n\n"
#                 )
#                 return
#             yield "event: done\ndata: {}\n\n"

#         return Response(
#             stream_with_context(stream_response()),
#             mimetype="text/event-stream",
#             headers={
#                 "Cache-Control": "no-cache",
#                 "X-Accel-Buffering": "no",
#             },
#         )

#     conversation_id = request.args.get("conversation_id", type=int)
#     conversations_query = ChatConversation.query.filter_by(
#         user_id=g.current_user.id,
#     )
#     if conversation_id is not None:
#         conversation = conversations_query.filter_by(id=conversation_id).first_or_404()
#     else:
#         conversation = conversations_query.order_by(
#             ChatConversation.updated_at.desc(),
#         ).first()
#         if conversation is None:
#             conversation = ChatConversation(
#                 user_id=g.current_user.id,
#             )
#             db.session.add(conversation)
#             db.session.commit()
#         return redirect(url_for("bp.chats", conversation_id=conversation.id))

#     conversations = conversations_query.order_by(
#         ChatConversation.updated_at.desc(),
#     ).all()
#     return render_template(
#         "chats.html",
#         conversations=conversations,
#         conversation=conversation,
#     )


@bp.route("/chats/new", methods=["POST"])
@login_required
def new_chat():
    conversation = ChatConversation(
        user_id=g.current_user.id,
    )
    db.session.add(conversation)
    db.session.commit()
    return redirect(url_for("bp.chats", conversation_id=conversation.id))


@bp.route("/menus")
def menus():
    page = max(request.args.get("page", 1, type=int), 1)
    pagination = Menu.query.order_by(Menu.id.desc()).paginate(
        page=page,
        per_page=9,
        error_out=False,
    )
    if pagination.pages and page > pagination.pages:
        return redirect(url_for("bp.menus", page=pagination.pages))

    return render_template(
        "menu.html",
        menus=pagination.items,
        pagination=pagination,
    )



@bp.route("/admin/menus", methods=["GET", "POST"])
@login_required
def admin_menus():
    form_data = {
        "name": "",
        "description": "",
        "price": "",
        "ingredients": "",
        "image": "",
    }

    if request.method == "POST":
        form_data.update({
            "name": request.form.get("name", "").strip(),
            "description": request.form.get("description", "").strip(),
            "price": request.form.get("price", "").strip(),
            "ingredients": request.form.get("ingredients", "").strip(),
            "image": request.form.get("image", "").strip(),
        })
        errors = []

        if not form_data["name"]:
            errors.append("Add a name for this dish.")

        try:
            price = int(form_data["price"])
            if price < 1:
                errors.append("Price must be at least $1.")
        except ValueError:
            price = 0
            errors.append("Enter a whole-dollar price.")

        image_file = request.files.get("image_file")
        has_uploaded_file = image_file and image_file.filename != ""
      
        if has_uploaded_file:
            if not allowed_file(image_file.filename):
                errors.append("Image must be PNG, JPG, WEBP, or GIF.")
        # elif form_data["image"] and not form_data["image"].startswith(("http://", "https://")):
        #     errors.append("Image URL must start with http:// or https://.")

        if errors:
            return render_template(
                "admin_menu.html",
                menus=Menu.query.order_by(Menu.id.desc()).all(),
                form_data=form_data,
                errors=errors,
            ), 400

        # Upload file to Vercel Blob if provided
        image_url = form_data["image"] or None
        if has_uploaded_file:
            safe_name = secure_filename(image_file.filename)
            unique_path = f"menus/{uuid.uuid4().hex}-{safe_name}"
            try:
                result = blob.put_blob(
                    unique_path,
                    image_file.read(),
                    access="public",
                    content_type=image_file.mimetype,
                )
                image_url = result.url
            except Exception as e:
                errors.append(f"Image upload failed: {str(e)}")
                return render_template(
                    "admin_menu.html",
                    menus=Menu.query.order_by(Menu.id.desc()).all(),
                    form_data=form_data,
                    errors=errors,
                ), 500

        menu = Menu(
            name=form_data["name"],
            description=form_data["description"] or None,
            price=price,
            image=image_url,
        )
        menu.ingredients.extend(
            Ingredient(name=name.strip())
            for name in form_data["ingredients"].split(",")
            if name.strip()
        )
        db.session.add(menu)
        db.session.commit()
        flash(f"{menu.name} has been added to the menu.", "success")
        return redirect(url_for("bp.admin_menus"))

    return render_template(
        "admin_menu.html",
        menus=Menu.query.order_by(Menu.id.desc()).all(),
        form_data=form_data,
        errors=[],
    )
