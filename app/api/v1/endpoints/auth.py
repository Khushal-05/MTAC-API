from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import DbSession, enforce_login_rate_limit
from app.core.exceptions import AuthenticationError, ConflictError
from app.schemas.security import Token
from app.schemas.user import UserCreate, UserLogin, UserRead
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def register(payload: UserCreate, session: DbSession) -> UserRead:
    service = AuthService(session)
    try:
        user = await service.register_user(payload)
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.message,
        ) from exc
    return UserRead.model_validate(user)


@router.post(
    "/login",
    dependencies=[Depends(enforce_login_rate_limit)],
    response_model=Token,
    status_code=status.HTTP_200_OK,
)
async def login(payload: UserLogin, session: DbSession) -> Token:
    service = AuthService(session)
    try:
        return await service.authenticate_user(payload)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
