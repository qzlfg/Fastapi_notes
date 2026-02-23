from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import ORJSONResponse

from fastapi_limiter import FastAPILimiter

from fastapi_cache import FastAPICache
from fastapi_cache.backends.redis import RedisBackend

from pathlib import Path

import redis.asyncio as redis

from database import db_session

from routers import notes, users, files


# --- ПРИЛОЖЕНИЕ ---
description = """
ChimichangApp API helps you do awesome stuff. 🚀

## Items

You can **read items**.

## Users

You will be able to:

* **Create users** (_not implemented_).
* **Read users** (_not implemented_).
"""

app = FastAPI(title="NoteManager",
    description=description,
    summary="Deadpool's favorite app. Nuff said.",
    version="0.0.1",
    terms_of_service="http://example.com/terms/",
    contact={
        "name": "Deadpoolio the Amazing",
        "url": "http://x-force.example.com/contact/",
        "email": "dp@x-force.example.com",
    },
    license_info={
        "name": "Apache 2.0",
        "url": "https://www.apache.org/licenses/LICENSE-2.0.html",
    },
    default_response_class=ORJSONResponse
)


STATIC_DIR = Path(".") / "static"

# 2. Подключаем статику к главному приложению
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")



app.include_router(notes.router)
app.include_router(users.router)
app.include_router(files.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def on_startup():
    db_session.create_db_and_tables()

    redis_connection = redis.from_url("redis://localhost:6379", encoding="utf-8", decode_responses=False)

    await FastAPILimiter.init(redis_connection)

    FastAPICache.init(RedisBackend(redis_connection), prefix="fastapi-cache")