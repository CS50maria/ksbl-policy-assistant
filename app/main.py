
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Literal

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
