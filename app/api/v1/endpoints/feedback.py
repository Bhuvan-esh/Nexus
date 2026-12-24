import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, status
from app.schemas.feedback import FeedbackRequest, FeedbackResponse
from app.adaptive_learning.quarantine_producer import quarantine_producer
from app.db.database import db

router = APIRouter()

@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    summary="Submit user correction or feedback",
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_feedback_endpoint(payload: FeedbackRequest) -> FeedbackResponse:
    """
    Submits user corrections to the Kafka Quarantine Buffer and persists to database:
    - Decoupled from live inference (<1ms response).
    - Prevents immediate poisoning of the STAIR Table of Contents.
    - Quarantined for background phonetic validation and consensus gating.
    - Stored durably in database to prevent data loss even in fallback mode.
    """
    try:
        tracking_id = await quarantine_producer.push_to_quarantine(payload.model_dump())

        # Durable database persistence (resolves non-permanent in-memory fallback)
        now_str = datetime.now(timezone.utc).isoformat()
        record_id = str(uuid.uuid4())
        fb_type = payload.feedback_type.value if hasattr(payload.feedback_type, "value") else str(payload.feedback_type)
        await db.execute(
            """
            INSERT INTO feedback_quarantine (
                id, tracking_id, user_id, session_id, input_text,
                predicted_text, corrected_text, feedback_type, category_hint, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'quarantined', ?)
            """,
            (
                record_id,
                tracking_id,
                payload.user_id,
                payload.session_id,
                payload.input_text,
                payload.predicted_text,
                payload.corrected_text,
                fb_type,
                payload.category_hint,
                now_str
            )
        )

        return FeedbackResponse(
            status="quarantined",
            tracking_id=tracking_id,
            message="Feedback accepted into quarantine buffer for background ToC validation."
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to ingest feedback into quarantine: {str(exc)}"
        )
