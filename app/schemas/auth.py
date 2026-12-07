from typing import Optional, Dict, Any
from pydantic import BaseModel, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

class UserSignupRequest(BaseModel):
    email: str = Field(..., pattern=EMAIL_PATTERN)
    password: str = Field(..., min_length=6)
    full_name: Optional[str] = None
    username: Optional[str] = None
    confirm_password: Optional[str] = None

class GoogleSignUpRequest(BaseModel):
    email: str = Field(..., pattern=EMAIL_PATTERN)

class EmailVerifyCodeRequest(BaseModel):
    email: str = Field(..., pattern=EMAIL_PATTERN)
    code: str

class ResendCodeRequest(BaseModel):
    email: str = Field(..., pattern=EMAIL_PATTERN)

class UserLoginRequest(BaseModel):
    email: Optional[str] = None
    identifier: Optional[str] = None
    password: str

class GoogleLoginStrictRequest(BaseModel):
    email: str = Field(..., pattern=EMAIL_PATTERN)

class EmailVerificationRequest(BaseModel):
    token: str

class GoogleLoginRequest(BaseModel):
    credential: Optional[str] = None
    email: Optional[str] = Field(None, pattern=EMAIL_PATTERN)
    name: Optional[str] = None
    avatar_url: Optional[str] = None

class ProfileUpdateUsernameRequest(BaseModel):
    new_username: str

class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    avatar_url: Optional[str] = None

class UserResponse(BaseModel):
    id: str
    email: str
    full_name: Optional[str] = None
    username: Optional[str] = None
    is_active: bool = True
    is_verified: bool = False
    avatar_url: Optional[str] = None
    created_at: str

class TokenResponse(BaseModel):
    success: bool = True
    token: Optional[str] = None
    access_token: str
    token_type: str = "bearer"
    username: Optional[str] = None
    email: Optional[str] = None
    user: UserResponse
