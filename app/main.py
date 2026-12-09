
from pathlib import Path
from typing import Literal

from fastapi import (
    FastAPI,
    HTTPException,
    Depends,
    UploadFile,
    File,
    Form
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from app.db.database import (
    initialize_database,
    get_user_by_email
)

from app.auth.authentication import (
    register_user,
    login_user,
    create_access_token,
    verify_access_token
)

from app.rag.rag_pipeline import ask_policy_assistant
from app.ingestion.ingest import ingest_document
from app.ingestion.vector_store import delete_document_chunks


# ---------------- CONFIGURATION ----------------

BASE_DIR = Path(__file__).resolve().parent.parent

POLICY_DIR = BASE_DIR / "data" / "policies"

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

POLICY_CATEGORIES = ("academic", "faculty", "hr", "it")

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB


# ---------------- FASTAPI INITIALIZATION ----------------

app = FastAPI(
    title="KSBL Policy Assistant API",
    description="Backend API for the KSBL AI Policy Assistant",
    version="1.0.0"
)

security = HTTPBearer()


# ---------------- REQUEST MODELS ----------------

class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    role: Literal["student", "faculty"]


class LoginRequest(BaseModel):
    email: str
    password: str


class ChatRequest(BaseModel):
    question: str


# ---------------- DATABASE INITIALIZATION ----------------

@app.on_event("startup")
def startup():
    initialize_database()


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
            status_code=401,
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

    return {
        "success": True,
        "message": f"{document_name} was deleted from {category}."
    }


# ---------------- AI CHAT ENDPOINT ----------------

@app.post("/chat")
def chat(
    request: ChatRequest,
    current_user: dict = Depends(get_authenticated_user)
):

    if not request.question.strip():
        raise HTTPException(
            status_code=400,
            detail="Please enter a question."
        )

    try:

        result = ask_policy_assistant(
            question=request.question,
            user_role=current_user["role"]
        )

        return {
            "success": True,
            "question": request.question,
            "answer": result["answer"],
            "sources": result["sources"]
        }

    except PermissionError as error:

        raise HTTPException(
            status_code=403,
            detail=str(error)
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:

        raise HTTPException(
            status_code=500,
            detail="Unable to process your question. Please try again."
        )
