from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.schemas.common import ApiResponse, ok
from app.services import dashboard_service

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=ApiResponse[dict])
def stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ok(dashboard_service.get_stats(db, user))
