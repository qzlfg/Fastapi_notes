import pickle
from pwdlib import PasswordHash

from fastapi import Depends, status, HTTPException
from fastapi.security import OAuth2PasswordBearer

from sqlmodel import Session, select

from fastapi_cache import FastAPICache

from jose import JWTError, jwt

from internal.token import ALGORITHM, SECRET_KEY
from database.db_users import User
from database.db_session import get_session


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

password_hash = PasswordHash.recommended()


def get_password_hash(password):
    return password_hash.hash(password)


def verify_password(plain_password, hashed_password):
    return password_hash.verify(plain_password, hashed_password)

async def get_current_user(token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=ALGORITHM)
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    redis = FastAPICache.get_backend().redis
    cache_key = f"user_profile:{username}"

    cached_user = await redis.get(cache_key)

    if cached_user:
        return pickle.loads(cached_user)

    statement = select(User).where(User.username == username)
    user = session.exec(statement).first()

    if user is None:
        raise credentials_exception

    await redis.set(cache_key, pickle.dumps(user), ex=600)

    return user