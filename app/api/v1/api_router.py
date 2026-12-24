from fastapi import APIRouter
from app.api.v1.endpoints import (
    health,
    transliterate,
    stream,
    feedback,
    auth,
    history,
    phrases,
    user_settings,
    evaluation
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, tags=["Authentication"])
api_router.include_router(transliterate.router, tags=["Transliteration"])
api_router.include_router(stream.router, tags=["Streaming"])
api_router.include_router(feedback.router, tags=["Adaptive Learning Feedback"])
api_router.include_router(history.router, tags=["Chat History"])
api_router.include_router(phrases.router, tags=["Saved Phrases"])
api_router.include_router(user_settings.router, tags=["User Settings"])
api_router.include_router(evaluation.router, tags=["Evaluation & Benchmarks"])
