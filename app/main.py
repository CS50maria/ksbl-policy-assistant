
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Literal

from app.db.database import initialize_database
from app.auth.authentication import register_user, login_user


# ---------------- APPLICATION SETUP ----------------

app = FastAPI(
    title="KSBL Policy Assistant API",
    description="Backend API for the KSBL AI Policy Assistant",
    version="1.0.0"
)


# ---------------- REQUEST MODELS ----------------

class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    role: Literal["student", "faculty"]


class LoginRequest(BaseModel):
    email: str
    password: str


# ---------------- DATABASE INITIALIZATION ----------------

@app.on_event("startup")
def startup():
    initialize_database()


# ---------------- HOME ENDPOINT ----------------

@app.get("/")
def home():
    return {
        "message": "Welcome to KSBL Policy Assistant API"
    }


# ---------------- HEALTH CHECK ----------------

@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


# ---------------- SIGNUP ENDPOINT ----------------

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


# ---------------- LOGIN ENDPOINT ----------------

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

    return {
        "success": True,
        "message": "Login successful",
        "user": result
    }
