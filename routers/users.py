from fastapi import Depends, HTTPException, APIRouter, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse

from fastapi_limiter.depends import RateLimiter

from fastapi_cache import FastAPICache

from sqlmodel import Session, select

from jose import JWTError, jwt

from internal.token import create_access_token, create_refresh_token, REFRESH_SECRET_KEY, ALGORITHM, RefreshTokenRequest, Token
from database.db_users import User, UserCreate, UserRead, UserChangePassword
from database.db_session import get_session
from dependencies import get_password_hash, verify_password, get_current_user



router = APIRouter()

@router.post("/register")
def register(user: UserCreate, session: Session = Depends(get_session)):
    # Проверяем, есть ли такой юзер
    statement = select(User).where(User.username == user.username)
    existing_user = session.exec(statement).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already registered")

    hashed_pwd = get_password_hash(user.password)
    new_user = User(username=user.username, hashed_password=hashed_pwd)

    session.add(new_user)
    session.commit()
    return JSONResponse(status_code=status.HTTP_201_CREATED, content={"message": "User created successfully"})


@router.post("/token", dependencies=[Depends(RateLimiter(times=5, seconds=60))])
def login(form_data: OAuth2PasswordRequestForm = Depends(), session: Session = Depends(get_session)):
    statement = select(User).where(User.username == form_data.username)
    user = session.exec(statement).first()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect username or password", headers={"WWW-Authenticate": "Basic"})

    # Генерируем токен
    access_token = create_access_token(data={"sub": user.username})
    refresh_token = create_refresh_token(data={"sub": user.username})

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer"
    }

@router.post("/refresh", response_model=Token)
def refresh_access_token(request: RefreshTokenRequest, session: Session = Depends(get_session)):
    try:
        payload = jwt.decode(request.refresh_token, REFRESH_SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    statement = select(User).where(User.username == username)
    user = session.exec(statement).first()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")

    new_access_token = create_access_token(data={"sub": user.username})
    new_refresh_token = create_refresh_token(data={"sub": user.username})

    return {
        "access_token": new_access_token,
        "refresh_token": new_refresh_token,
        "token_type": "bearer"
    }

@router.get("/users/me", response_model=UserRead)
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/users/me/password")
async def change_password(
        password_data: UserChangePassword,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    if not verify_password(password_data.old_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Старый пароль неверен")

    new_hashed_password = get_password_hash(password_data.new_password)

    current_user.hashed_password = new_hashed_password
    session.add(current_user)
    session.commit()

    redis = FastAPICache.get_backend().redis
    await redis.delete(f"user_profile:{current_user.username}")

    return {"message": "Пароль успешно изменен"}