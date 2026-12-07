"""
FastAPI Server for NEXUS
Exposes WebSocket streaming endpoint (/ws/transliterate)
and the Authentication & Email Verification Endpoints.
"""

import json
from typing import Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.transliteration import transliterate_stream, transliterate
from src.auth import (
    register_user,
    register_google_user,
    verify_code,
    resend_code,
    login_with_credentials,
    login_with_google_strict,
    validate_token,
    update_user_profile,
)

app = FastAPI(
    title="NEXUS Transliteration API",
    description="English-to-Kannada Phonetic Transliteration Engine with Email Auth",
    version="2.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----------------- Transliteration Models -----------------
class TransliterateRequest(BaseModel):
    text: str

# ----------------- Auth Models -----------------
class SignUpRequest(BaseModel):
    username: str
    email: str
    password: str
    confirm_password: str

class VerifyRequest(BaseModel):
    email: str
    code: str

class ResendRequest(BaseModel):
    email: str

class LoginRequest(BaseModel):
    identifier: str  # Email or Username
    password: str

class GoogleLoginRequest(BaseModel):
    email: str

class GoogleSignUpRequest(BaseModel):
    email: str

class UpdateProfileRequest(BaseModel):
    new_username: str

# ----------------- General Endpoints -----------------
@app.get("/api/health")
def health_check():
    return {"status": "healthy", "service": "NEXUS Transliteration Engine", "version": "2.3.0"}

@app.post("/api/transliterate")
def api_transliterate(payload: TransliterateRequest):
    return transliterate(payload.text)

# ----------------- Auth Endpoints -----------------
@app.post("/api/auth/signup")
def api_signup(payload: SignUpRequest):
    """
    Sign Up asking upfront:
    - Username
    - Enter your mail
    - Password
    - Confirm password
    """
    success, msg, data = register_user(
        username=payload.username,
        email=payload.email,
        password=payload.password,
        confirm_password=payload.confirm_password,
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg, "data": data}

@app.post("/api/auth/google-signup")
def api_google_signup(payload: GoogleSignUpRequest):
    """
    Sign Up with Google:
    - Auto-derives default username from the email
    - Requires mandatory 6-digit verification code
    """
    success, msg, data = register_google_user(email=payload.email)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg, "data": data}

@app.post("/api/auth/verify")
def api_verify(payload: VerifyRequest):
    """Verifies the 6-digit code received on the user's email."""
    success, msg, data = verify_code(email=payload.email, code=payload.code)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg, "data": data}

@app.post("/api/auth/resend")
def api_resend(payload: ResendRequest):
    """Resends a fresh verification code to the mail."""
    success, msg, data = resend_code(email=payload.email)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg, "data": data}

@app.post("/api/auth/login")
def api_login(payload: LoginRequest):
    """
    Log In:
    - Enter your mail / Username (unique username)
    - Enter your password
    """
    success, msg, data = login_with_credentials(identifier=payload.identifier, password=payload.password)
    if not success:
        if data and data.get("needs_verification"):
            raise HTTPException(
                status_code=403,
                detail={"message": msg, "needs_verification": True, "email": data.get("email"), "username": data.get("username")},
            )
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg, "data": data}

@app.post("/api/auth/google-login")
def api_google_login(payload: GoogleLoginRequest):
    """Sign in with Google: ONLY works if the mail has already been registered!"""
    success, msg, data = login_with_google_strict(email=payload.email)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg, "data": data}

@app.get("/api/auth/me")
def api_me(authorization: Optional[str] = Header(None)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header.")
    token = authorization.replace("Bearer ", "").strip()
    user = validate_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid. Please log in.")
    return {"user": user}

@app.post("/api/auth/profile/update")
def api_update_profile(payload: UpdateProfileRequest, authorization: Optional[str] = Header(None)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header.")
    token = authorization.replace("Bearer ", "").strip()
    success, msg, data = update_user_profile(token=token, new_username=payload.new_username)
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg, "user": data}

# ----------------- WebSocket Streaming -----------------
def _normalize_event(event: dict) -> dict:
    """
    Standardizes the streamed event contract without inventing values.

    Canonical completion event: {"type": "done", "final": str, "total_ms": int, "summary": dict}
    Canonical token score:      {"type": "token", ..., "score": float}

    Legacy / alternate producer keys are mapped when present:
      done.text / done.totalMs          -> final / total_ms
      token.confidence                  -> score
      candidate.fused_score / .confidence -> candidate.score

    The active candidate ranker already emits `score` (an uncalibrated
    multi-factor candidate score, not a probability), so this is a no-op for
    the current pipeline and a safety net for other/future producers.
    """
    event_type = event.get("type")

    if event_type == "done":
        if "final" not in event and "text" in event:
            event["final"] = event.pop("text")
        if "total_ms" not in event and "totalMs" in event:
            event["total_ms"] = event.pop("totalMs")
    elif event_type == "token":
        if "score" not in event and "confidence" in event:
            event["score"] = event.pop("confidence")
        for candidate in event.get("candidates") or []:
            if "score" not in candidate:
                if "fused_score" in candidate:
                    candidate["score"] = candidate["fused_score"]
                elif "confidence" in candidate:
                    candidate["score"] = candidate["confidence"]

    return event


@app.websocket("/ws/transliterate")
async def websocket_transliterate(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            data_raw = await websocket.receive_text()

            try:
                data = json.loads(data_raw)
            except json.JSONDecodeError:
                await websocket.send_text(
                    json.dumps({"type": "error", "message": "Malformed JSON payload."})
                )
                continue

            text = data.get("text", "") if isinstance(data, dict) else ""

            # Stream pipeline events to client. A failure for one request is
            # reported as an error event without killing the connection, so the
            # client can retry on the same socket.
            try:
                for event in transliterate_stream(text):
                    await websocket.send_text(
                        json.dumps(_normalize_event(event), ensure_ascii=False)
                    )
            except Exception as e:
                await websocket.send_text(
                    json.dumps(
                        {"type": "error", "message": f"Transliteration failed: {e}"},
                        ensure_ascii=False,
                    )
                )

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_text(
                json.dumps({"type": "error", "message": str(e)}, ensure_ascii=False)
            )
        except Exception:
            pass
        finally:
            try:
                await websocket.close()
            except Exception:
                pass
