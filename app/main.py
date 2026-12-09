
import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import (
    FastAPI,
    HTTPException,
    Depends,
    UploadFile,
    File,
    Form
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.db.database import (
    initialize_database,
    delete_old_chat_logs,
    get_user_by_email,
    get_user_by_id,
    list_users,
    set_user_active,
    log_chat,
    set_chat_feedback,
    chat_activity,
    create_conversation,
    list_conversations,
    conversation_belongs_to,
    get_conversation_turns,
    start_turn,
    finish_turn,
    discard_turn,
    delete_conversation
)

from app.auth.authentication import (
    register_user,
    login_user,
    create_access_token,
    verify_access_token
)

from app.rag.rag_pipeline import (
    ROLE_PERMISSIONS,
    ask_policy_assistant,
    stream_policy_assistant
)
from app.rag.answer_generator import model_name
from app.ingestion.ingest import ingest_document
from app.ingestion.vector_store import delete_document_chunks


# ---------------- CONFIGURATION ----------------

BASE_DIR = Path(__file__).resolve().parent.parent

POLICY_DIR = BASE_DIR / "data" / "policies"

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

POLICY_CATEGORIES = ("academic", "faculty", "hr", "it")

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB

# The pop-up chat widget (widget/ksbl-chat.js) runs on other websites, such
# as the KSBL help-desk page. Browsers only let it call this API from the
# sites listed here (comma separated in .env).
WIDGET_DIR = BASE_DIR / "widget"
ALLOWED_ORIGINS = [
    origin.strip() for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
    ).split(",") if origin.strip()
]

# Questions one user may ask per minute (stops one account from running
# up the model bill or slowing everyone down)
QUESTIONS_PER_MINUTE = int(os.getenv("QUESTIONS_PER_MINUTE", "10"))

# Monitoring log rows older than this are deleted when the backend starts
LOG_RETENTION_DAYS = int(os.getenv("LOG_RETENTION_DAYS", "180"))

# Server log: one line per question (who asked is the user id, not email)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ksbl")


# ---------------- FASTAPI INITIALIZATION ----------------

app = FastAPI(
    title="KSBL Policy Assistant API",
    description="Backend API for the KSBL AI Policy Assistant",
    version="1.0.0"
)

security = HTTPBearer()

# Only the listed sites may call the API from a browser. Logins use a
# bearer token, not cookies, so no credentials mode is needed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"]
)

# Serves widget/ksbl-chat.js and the demo page at /widget/...
if WIDGET_DIR.is_dir():
    app.mount("/widget", StaticFiles(directory=WIDGET_DIR, html=True), name="widget")


# ---------------- REQUEST MODELS ----------------

class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    role: Literal["student", "faculty"]


class LoginRequest(BaseModel):
    email: str
    password: str


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(max_length=1000)
    # The last few messages, so follow-up questions make sense
    history: List[ChatMessage] = Field(default_factory=list, max_length=10)
    # Saved conversation to add this question to (None = don't save)
    conversation_id: Optional[int] = None


class ConversationRequest(BaseModel):
    title: str = Field(default="New chat", max_length=200)


class FeedbackRequest(BaseModel):
    log_id: int
    rating: Literal[1, -1]


class UserStatusRequest(BaseModel):
    is_active: bool


# ---------------- DATABASE INITIALIZATION ----------------

@app.on_event("startup")
def startup():
    initialize_database()

    removed = delete_old_chat_logs(LOG_RETENTION_DAYS)
    if removed:
        logger.info("Deleted %s chat log rows older than %s days",
                    removed, LOG_RETENTION_DAYS)


# ---------------- BASIC ROUTES ----------------

@app.get("/")
def home():
    return {
        "message": "Welcome to KSBL Policy Assistant API"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# ---------------- SIGNUP ----------------

@app.post("/auth/signup")
def signup(request: SignupRequest):

    success, message = register_user(
        request.full_name,
        request.email,
        request.password,
        request.role
    )

    if not success:
        raise HTTPException(
            status_code=400,
            detail=message
        )

    return {
        "success": True,
        "message": message
    }


# ---------------- LOGIN ----------------

@app.post("/auth/login")
def login(request: LoginRequest):

    success, result = login_user(
        request.email,
        request.password
    )

    if not success:
        raise HTTPException(
            status_code=429 if result.startswith("Too many") else 401,
            detail=result
        )

    token = create_access_token(result)

    return {
        "success": True,
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "user": result
    }


# ---------------- AUTHENTICATED USER ----------------

def get_authenticated_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):

    payload = verify_access_token(
        credentials.credentials
    )

    if not payload:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token."
        )

    user = get_user_by_email(payload["sub"])

    if not user or not user["is_active"]:
        raise HTTPException(
            status_code=401,
            detail="User account is unavailable."
        )

    return {
        "id": user["id"],
        "name": user["full_name"],
        "email": user["email"],
        "role": user["role"]
    }


# ---------------- ROLE-BASED ACCESS ----------------

def require_role(required_role):

    def role_checker(
        current_user: dict = Depends(get_authenticated_user)
    ):

        if current_user["role"] != required_role:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this resource."
            )

        return current_user

    return role_checker


# ---------------- USER PROFILE ----------------

@app.get("/auth/me")
def get_current_user(
    current_user: dict = Depends(get_authenticated_user)
):
    return current_user


# ---------------- STUDENT INTERFACE ----------------

@app.get("/student/dashboard")
def student_dashboard(
    user: dict = Depends(require_role("student"))
):
    return {
        "message": "Welcome to the Student Interface",
        "user": user
    }


# ---------------- FACULTY INTERFACE ----------------

@app.get("/faculty/dashboard")
def faculty_dashboard(
    user: dict = Depends(require_role("faculty"))
):
    return {
        "message": "Welcome to the Faculty Interface",
        "user": user
    }


# ---------------- ADMIN INTERFACE ----------------

@app.get("/admin/dashboard")
def admin_dashboard(
    user: dict = Depends(require_role("admin"))
):
    return {
        "message": "Welcome to the Admin Interface",
        "user": user
    }


# ---------------- ADMIN POLICY DOCUMENT UPLOAD ----------------

@app.post("/admin/upload-policy")
async def upload_policy_document(
    file: UploadFile = File(...),
    category: Literal["academic", "faculty", "hr", "it"] = Form(...),
    admin: dict = Depends(require_role("admin"))
):

    # Check filename
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Please select a document."
        )

    # Get a safe filename
    filename = Path(
        file.filename.replace("\\", "/")
    ).name

    file_extension = Path(filename).suffix.lower()

    # Check supported file format
    if file_extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and TXT files are supported."
        )

    # Create the selected category folder
    category_folder = POLICY_DIR / category
    category_folder.mkdir(parents=True, exist_ok=True)

    file_path = category_folder / filename

    # Prevent overwriting an existing document
    if file_path.exists():
        raise HTTPException(
            status_code=409,
            detail="A document with this filename already exists in this category."
        )

    # Read and validate file size
    file_content = await file.read(MAX_FILE_SIZE + 1)

    if not file_content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded document is empty."
        )

    if len(file_content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size must not exceed 20 MB."
        )

    try:

        # Save the uploaded document
        file_path.write_bytes(file_content)

        # Process document and store chunks in ChromaDB
        result = ingest_document(
            file_path=file_path,
            category=category
        )

        logger.info("admin=%s uploaded %s/%s (%s chunks)",
                    admin["id"], category, filename, result["total_chunks"])

        return {
            "success": True,
            "message": "Policy document uploaded and processed successfully.",
            "document_name": filename,
            "category": category,
            "total_chunks": result["total_chunks"]
        }

    except Exception as error:

        # Remove the saved file if ingestion fails
        if file_path.exists():
            file_path.unlink()

        raise HTTPException(
            status_code=500,
            detail=f"Unable to process the policy document: {str(error)}"
        )

    finally:
        await file.close()


# ---------------- ADMIN LIST POLICY DOCUMENTS ----------------

@app.get("/admin/policies")
def list_policy_documents(
    admin: dict = Depends(require_role("admin"))
):

    documents = []

    for category in POLICY_CATEGORIES:

        category_folder = POLICY_DIR / category

        if not category_folder.is_dir():
            continue

        for file_path in sorted(category_folder.iterdir()):

            if file_path.suffix.lower() in ALLOWED_EXTENSIONS:

                documents.append({
                    "document_name": file_path.name,
                    "category": category,
                    "size_kb": round(file_path.stat().st_size / 1024, 1)
                })

    return {"documents": documents}


# ---------------- ADMIN DELETE POLICY DOCUMENT ----------------

@app.delete("/admin/policies/{category}/{document_name}")
def delete_policy_document(
    category: Literal["academic", "faculty", "hr", "it"],
    document_name: str,
    admin: dict = Depends(require_role("admin"))
):

    # Only accept a bare filename, never a path
    if Path(document_name).name != document_name:
        raise HTTPException(
            status_code=400,
            detail="Invalid document name."
        )

    file_path = POLICY_DIR / category / document_name

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Document not found in this category."
        )

    # Remove the chunks first, so the assistant stops using the document
    delete_document_chunks(document_name, category)

    file_path.unlink()

    logger.info("admin=%s deleted %s/%s", admin["id"], category, document_name)

    return {
        "success": True,
        "message": f"{document_name} was deleted from {category}."
    }


# ---------------- OPEN A CITED DOCUMENT ----------------

@app.get("/documents/{category}/{document_name}")
def get_policy_document(
    category: Literal["academic", "faculty", "hr", "it"],
    document_name: str,
    current_user: dict = Depends(get_authenticated_user)
):
    """Let a user open a cited policy file, if their role may read it."""

    if category not in ROLE_PERMISSIONS.get(current_user["role"], []):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to access this document."
        )

    if Path(document_name).name != document_name:
        raise HTTPException(status_code=400, detail="Invalid document name.")

    file_path = POLICY_DIR / category / document_name

    if not file_path.is_file() or file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=404, detail="Document not found.")

    return FileResponse(file_path, filename=document_name)


# ---------------- ADMIN ACTIVITY (MONITORING) ----------------

@app.get("/admin/activity")
def admin_activity(
    days: int = 30,
    admin: dict = Depends(require_role("admin"))
):
    return chat_activity(days=max(1, min(days, 365)))


# ---------------- ADMIN USER MANAGEMENT ----------------

@app.get("/admin/users")
def admin_list_users(
    admin: dict = Depends(require_role("admin"))
):
    return {"users": list_users()}


@app.patch("/admin/users/{user_id}")
def admin_set_user_status(
    user_id: int,
    request: UserStatusRequest,
    admin: dict = Depends(require_role("admin"))
):

    if user_id == admin["id"]:
        raise HTTPException(
            status_code=400,
            detail="You cannot deactivate your own account."
        )

    user = get_user_by_id(user_id)

    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    set_user_active(user_id, request.is_active)

    if request.is_active and user["pending_approval"]:
        state = "approved"
    else:
        state = "activated" if request.is_active else "deactivated"

    logger.info("admin=%s %s user=%s", admin["id"], state, user_id)

    return {"success": True, "message": f"{user['full_name']} was {state}."}


# ---------------- CHAT HISTORY ----------------

@app.get("/conversations")
def get_conversations(
    current_user: dict = Depends(get_authenticated_user)
):
    return {"conversations": list_conversations(current_user["id"])}


@app.post("/conversations")
def new_conversation(
    request: ConversationRequest,
    current_user: dict = Depends(get_authenticated_user)
):
    conversation_id = create_conversation(current_user["id"], request.title)
    return {"id": conversation_id}


@app.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    current_user: dict = Depends(get_authenticated_user)
):

    turns = get_conversation_turns(conversation_id, current_user["id"])

    if turns is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    return {"id": conversation_id, "turns": turns}


@app.delete("/conversations/{conversation_id}")
def remove_conversation(
    conversation_id: int,
    current_user: dict = Depends(get_authenticated_user)
):

    if not delete_conversation(conversation_id, current_user["id"]):
        raise HTTPException(status_code=404, detail="Conversation not found.")

    return {"success": True}


# ---------------- AI CHAT ENDPOINTS ----------------

_recent_questions = defaultdict(deque)     # user id -> times of recent questions
_questions_lock = threading.Lock()


def _check_rate_limit(user):
    """At most QUESTIONS_PER_MINUTE questions per user per minute.
    Kept in memory: a backend restart clears it."""

    now = time.time()

    with _questions_lock:

        times = _recent_questions[user["id"]]

        while times and now - times[0] > 60:
            times.popleft()

        if len(times) >= QUESTIONS_PER_MINUTE:
            wait = int(60 - (now - times[0])) + 1
            raise HTTPException(
                status_code=429,
                detail=f"You're asking very quickly. Please wait {wait} seconds and try again."
            )

        times.append(now)


def _check_question(request, user):

    if not request.question.strip():
        raise HTTPException(
            status_code=400,
            detail="Please enter a question."
        )

    if request.conversation_id is not None and not conversation_belongs_to(
        request.conversation_id, user["id"]
    ):
        raise HTTPException(status_code=404, detail="Conversation not found.")

    _check_rate_limit(user)

    return [m.model_dump() for m in request.history]


def _start_turn(request):
    """Save the question in its conversation; returns the turn id or None."""

    if request.conversation_id is None:
        return None

    try:
        return start_turn(request.conversation_id, request.question)
    except Exception:
        logger.exception("Could not save the question to the conversation")
        return None


def _finish_turn(turn_id, result, log_id):

    if turn_id is None:
        return

    try:
        if result is None:
            discard_turn(turn_id)
        else:
            finish_turn(turn_id, result["answer"], result["sources"], log_id)
    except Exception:
        logger.exception("Could not save the answer to the conversation")


def _sources_text(sources):
    return "; ".join(
        f"{s['document_name']} p{s.get('page')}" for s in sources
    )


def _log(user, question, result, started, error=None):
    """Save one question to the monitoring log; never breaks the chat."""

    latency_ms = (time.perf_counter() - started) * 1000
    answered = bool(result and result["answered"])

    logger.info(
        "chat user=%s role=%s answered=%s latency=%.0fms%s",
        user["id"], user["role"], answered, latency_ms,
        f" error={error}" if error else ""
    )

    try:
        return log_chat(
            user_id=user["id"],
            role=user["role"],
            question=question,
            answered=answered,
            latency_ms=latency_ms,
            sources=_sources_text(result["retrieved_sources"]) if result else "",
            model=model_name(),
            error=error
        )
    except Exception:
        logger.exception("Could not write chat log")
        return None


@app.post("/chat")
def chat(
    request: ChatRequest,
    current_user: dict = Depends(get_authenticated_user)
):

    history = _check_question(request, current_user)
    started = time.perf_counter()
    turn_id = _start_turn(request)

    try:

        result = ask_policy_assistant(
            question=request.question,
            user_role=current_user["role"],
            history=history
        )

    except PermissionError as error:

        _finish_turn(turn_id, None, None)

        raise HTTPException(
            status_code=403,
            detail=str(error)
        )

    except ValueError as error:

        _finish_turn(turn_id, None, None)

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        logger.exception("Chat failed")
        _log(current_user, request.question, None, started, type(error).__name__)
        _finish_turn(turn_id, None, None)

        raise HTTPException(
            status_code=500,
            detail="Unable to process your question. Please try again."
        )

    log_id = _log(current_user, request.question, result, started)
    _finish_turn(turn_id, result, log_id)

    return {
        "success": True,
        "question": request.question,
        "answer": result["answer"],
        "answered": result["answered"],
        "sources": result["sources"],
        "log_id": log_id
    }


@app.post("/chat/stream")
def chat_stream(
    request: ChatRequest,
    current_user: dict = Depends(get_authenticated_user)
):
    """
    Same as /chat, but the answer arrives while it is being written.
    The response is one JSON object per line:
      {"type": "token", "text": "..."}            (many)
      {"type": "done", "answer", "answered", "sources", "log_id"}
      {"type": "error", "detail": "..."}           (instead of done)
    """

    history = _check_question(request, current_user)

    if current_user["role"] not in ("student", "faculty", "admin"):
        raise HTTPException(status_code=403, detail="Invalid user role.")

    def events():

        started = time.perf_counter()
        turn_id = _start_turn(request)
        finished = False

        try:

            for kind, value in stream_policy_assistant(
                question=request.question,
                user_role=current_user["role"],
                history=history
            ):

                if kind == "token":
                    yield json.dumps({"type": "token", "text": value}) + "\n"
                    continue

                log_id = _log(current_user, request.question, value, started)
                _finish_turn(turn_id, value, log_id)
                finished = True

                yield json.dumps({
                    "type": "done",
                    "answer": value["answer"],
                    "answered": value["answered"],
                    "sources": value["sources"],
                    "log_id": log_id
                }) + "\n"

        except Exception as error:

            logger.exception("Streaming chat failed")
            _log(current_user, request.question, None, started, type(error).__name__)

            if not finished:
                _finish_turn(turn_id, None, None)

            yield json.dumps({
                "type": "error",
                "detail": "Unable to process your question. Please try again."
            }) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")


@app.post("/chat/feedback")
def chat_feedback(
    request: FeedbackRequest,
    current_user: dict = Depends(get_authenticated_user)
):

    if not set_chat_feedback(request.log_id, current_user["id"], request.rating):
        raise HTTPException(status_code=404, detail="Answer not found.")

    return {"success": True}
