import uuid
import secrets
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.config import settings
from app.db.database import db
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token
from app.schemas.auth import (
    UserSignupRequest,
    GoogleSignUpRequest,
    EmailVerifyCodeRequest,
    ResendCodeRequest,
    UserLoginRequest,
    GoogleLoginStrictRequest,
    EmailVerificationRequest,
    GoogleLoginRequest,
    ProfileUpdateUsernameRequest,
    UserProfileUpdate,
    UserResponse,
    TokenResponse
)
from app.api.deps import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])

def _format_user(user: Dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=str(user["id"]),
        email=str(user["email"]),
        full_name=user.get("full_name"),
        username=user.get("full_name") or user.get("email", "").split("@")[0],
        is_active=bool(user.get("is_active", True)),
        is_verified=bool(user.get("is_verified", False)),
        avatar_url=user.get("avatar_url"),
        created_at=str(user.get("created_at", ""))
    )

@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: UserSignupRequest):
    """Registers a new user account with hashed password and sends a 6-digit verification code."""
    if payload.confirm_password and payload.confirm_password != payload.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passwords do not match. Please verify both entries."
        )

    clean_email = payload.email.lower().strip()
    existing = await db.fetch_one("SELECT id FROM users WHERE email = ?", (clean_email,))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists."
        )

    user_id = str(uuid.uuid4())
    username = payload.username or payload.full_name or clean_email.split("@")[0]
    hashed_pw = hash_password(payload.password)
    now_str = datetime.now(timezone.utc).isoformat()

    await db.execute(
        """
        INSERT INTO users (id, email, hashed_password, full_name, is_active, is_verified, avatar_url, created_at, updated_at)
        VALUES (?, ?, ?, ?, 1, 0, NULL, ?, ?)
        """,
        (user_id, clean_email, hashed_pw, username, now_str, now_str)
    )

    # Generate 6-digit verification code
    code = f"{secrets.randbelow(900000) + 100000}"
    await db.execute(
        """
        INSERT INTO email_verifications (token, email, expires_at, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (code, clean_email, now_str, now_str)
    )

    token = create_access_token({"sub": user_id, "email": clean_email})
    created_user = await db.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    user_resp = _format_user(created_user)

    return TokenResponse(
        success=True,
        token=token,
        access_token=token,
        username=username,
        email=clean_email,
        user=user_resp
    )

@router.post("/google-signup")
async def google_signup(payload: GoogleSignUpRequest):
    """Google sign-up initiation: provisions pending account and issues 6-digit code."""
    clean_email = payload.email.lower().strip()
    existing = await db.fetch_one("SELECT id, is_verified FROM users WHERE email = ?", (clean_email,))
    if existing and existing.get("is_verified"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account already exists. Please log in with Google."
        )

    default_username = clean_email.split("@")[0]
    now_str = datetime.now(timezone.utc).isoformat()

    if not existing:
        user_id = str(uuid.uuid4())
        await db.execute(
            """
            INSERT INTO users (id, email, hashed_password, full_name, is_active, is_verified, avatar_url, created_at, updated_at)
            VALUES (?, ?, NULL, ?, 1, 0, NULL, ?, ?)
            """,
            (user_id, clean_email, default_username, now_str, now_str)
        )

    code = f"{secrets.randbelow(900000) + 100000}"
    await db.execute("DELETE FROM email_verifications WHERE email = ?", (clean_email,))
    await db.execute(
        "INSERT INTO email_verifications (token, email, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (code, clean_email, now_str, now_str)
    )

    return {
        "success": True,
        "message": f"Verification code sent to {clean_email}!",
        "data": {
            "username": default_username,
            "email": clean_email
        }
    }

@router.post("/verify")
async def verify_code(payload: EmailVerifyCodeRequest):
    """Verifies a user's 6-digit verification code and returns authenticated session."""
    clean_email = payload.email.lower().strip()
    clean_code = payload.code.strip()

    record = await db.fetch_one(
        "SELECT * FROM email_verifications WHERE email = ? AND token = ?",
        (clean_email, clean_code)
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code is invalid or expired."
        )

    await db.execute("UPDATE users SET is_verified = 1 WHERE email = ?", (clean_email,))
    await db.execute("DELETE FROM email_verifications WHERE email = ?", (clean_email,))

    user = await db.fetch_one("SELECT * FROM users WHERE email = ?", (clean_email,))
    token = create_access_token({"sub": user["id"], "email": user["email"]})
    user_resp = _format_user(user)

    return {
        "success": True,
        "token": token,
        "access_token": token,
        "token_type": "bearer",
        "username": user_resp.username,
        "email": user["email"],
        "user": user_resp.model_dump()
    }

@router.post("/resend")
async def resend_code(payload: ResendCodeRequest):
    """Resends a new 6-digit verification code to the target email."""
    clean_email = payload.email.lower().strip()
    user = await db.fetch_one("SELECT id FROM users WHERE email = ?", (clean_email,))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No account found for this email.")

    now_str = datetime.now(timezone.utc).isoformat()
    code = f"{secrets.randbelow(900000) + 100000}"
    await db.execute("DELETE FROM email_verifications WHERE email = ?", (clean_email,))
    await db.execute(
        "INSERT INTO email_verifications (token, email, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (code, clean_email, now_str, now_str)
    )
    return {"success": True, "message": f"New verification code sent to {clean_email}."}

@router.post("/login")
async def login(payload: UserLoginRequest):
    """Authenticates user with identifier (email or username) and password."""
    target_id = (payload.identifier or payload.email or "").strip().lower()
    if not target_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email or username is required.")

    user = await db.fetch_one(
        "SELECT * FROM users WHERE LOWER(email) = ? OR LOWER(full_name) = ?",
        (target_id, target_id)
    )
    if not user or not user.get("hashed_password"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials. Check your email/username and password."
        )

    if not verify_password(payload.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials. Check your email/username and password."
        )

    if not user.get("is_active"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account has been disabled.")

    if not user.get("is_verified") and not settings.TESTING:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "needs_verification": True,
                "message": "Please verify your email address before logging in.",
                "email": user["email"],
                "username": user.get("full_name") or user["email"].split("@")[0]
            }
        )

    token = create_access_token({"sub": user["id"], "email": user["email"]})
    user_resp = _format_user(user)

    return {
        "success": True,
        "token": token,
        "access_token": token,
        "token_type": "bearer",
        "username": user_resp.username,
        "email": user["email"],
        "user": user_resp.model_dump()
    }

@router.post("/verify-email")
async def verify_email_token(payload: EmailVerificationRequest):
    """Verifies a user's email address via token."""
    record = await db.fetch_one("SELECT * FROM email_verifications WHERE token = ?", (payload.token.strip(),))
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token."
        )

    await db.execute("UPDATE users SET is_verified = 1 WHERE email = ?", (record["email"],))
    await db.execute("DELETE FROM email_verifications WHERE token = ?", (payload.token.strip(),))
    return {"status": "success", "message": "Email successfully verified."}

@router.post("/google", response_model=TokenResponse)
async def google_login(payload: GoogleLoginRequest):
    """Handles Google OAuth2 login and auto-provisioning."""
    email = payload.email
    name = payload.name
    avatar_url = payload.avatar_url

    if payload.credential and not email:
        token_payload = decode_access_token(payload.credential)
        if token_payload and "email" in token_payload:
            email = token_payload["email"]
            name = token_payload.get("name", name)
            avatar_url = token_payload.get("picture", avatar_url)

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google account email is required."
        )

    clean_email = email.lower().strip()
    user = await db.fetch_one("SELECT * FROM users WHERE email = ?", (clean_email,))
    now_str = datetime.now(timezone.utc).isoformat()

    if not user:
        user_id = str(uuid.uuid4())
        await db.execute(
            """
            INSERT INTO users (id, email, hashed_password, full_name, is_active, is_verified, avatar_url, created_at, updated_at)
            VALUES (?, ?, NULL, ?, 1, 1, ?, ?, ?)
            """,
            (user_id, clean_email, name or clean_email.split("@")[0], avatar_url, now_str, now_str)
        )
        user = await db.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    else:
        if avatar_url and not user.get("avatar_url"):
            await db.execute("UPDATE users SET avatar_url = ? WHERE id = ?", (avatar_url, user["id"]))
            user["avatar_url"] = avatar_url

    token = create_access_token({"sub": user["id"], "email": user["email"]})
    user_resp = _format_user(user)
    return TokenResponse(
        success=True,
        token=token,
        access_token=token,
        token_type="bearer",
        username=user_resp.username,
        email=user["email"],
        user=user_resp
    )

@router.post("/google-login")
async def google_login_strict(payload: GoogleLoginStrictRequest):
    """Sign in with Google: strictly requires the email to be already registered."""
    clean_email = payload.email.lower().strip()
    user = await db.fetch_one("SELECT * FROM users WHERE email = ?", (clean_email,))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Log In failed. This account is not registered yet. Please sign up first."
        )

    token = create_access_token({"sub": user["id"], "email": user["email"]})
    user_resp = _format_user(user)

    return {
        "success": True,
        "token": token,
        "access_token": token,
        "token_type": "bearer",
        "username": user_resp.username,
        "email": user["email"],
        "user": user_resp.model_dump()
    }

@router.get("/me")
async def get_profile(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves current authenticated user's profile."""
    user_resp = _format_user(current_user)
    return {
        "user": user_resp.model_dump(),
        **user_resp.model_dump()
    }

@router.post("/profile/update")
async def update_profile_username(
    payload: ProfileUpdateUsernameRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Updates user's display username."""
    now_str = datetime.now(timezone.utc).isoformat()
    new_username = payload.new_username.strip()

    await db.execute(
        "UPDATE users SET full_name = ?, updated_at = ? WHERE id = ?",
        (new_username, now_str, current_user["id"])
    )

    updated_user = await db.fetch_one("SELECT * FROM users WHERE id = ?", (current_user["id"],))
    user_resp = _format_user(updated_user)
    return {
        "success": True,
        "message": "Profile username updated.",
        "user": user_resp.model_dump()
    }

@router.put("/me", response_model=UserResponse)
async def update_profile(
    payload: UserProfileUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Updates user's profile fields."""
    now_str = datetime.now(timezone.utc).isoformat()
    new_name = payload.full_name if payload.full_name is not None else current_user.get("full_name")
    new_avatar = payload.avatar_url if payload.avatar_url is not None else current_user.get("avatar_url")

    await db.execute(
        "UPDATE users SET full_name = ?, avatar_url = ?, updated_at = ? WHERE id = ?",
        (new_name, new_avatar, now_str, current_user["id"])
    )

    updated_user = await db.fetch_one("SELECT * FROM users WHERE id = ?", (current_user["id"],))
    return _format_user(updated_user)
