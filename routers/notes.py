from typing import List, Optional

from pydantic import BaseModel

from fastapi import Depends, HTTPException, APIRouter, Query
from fastapi.responses import HTMLResponse

from fastapi_limiter.depends import RateLimiter

from fastapi_cache.decorator import cache
from fastapi_cache import FastAPICache

from sqlmodel import Session, select, col, or_, asc, desc

from datetime import datetime

import uuid

from database.db_notes import NoteRead, Note, NoteCreate, NoteUpdate
from database.db_users import User
from database.db_session import get_session
from dependencies import get_current_user
from gen_key import notes_key_builder

class BulkRequest(BaseModel):
    ids: List[int]

router = APIRouter()


async def delete_cache(current_user: User):
    redis = FastAPICache.get_backend().redis


    pattern = f"notes_list:user:{current_user.id}:*"

    # Получаем список ключей
    keys = await redis.keys(pattern)

    # Если ключи есть — удаляем их разом
    if keys:
        await redis.delete(*keys)
        print(f"🗑 Удален кэш пользователя {current_user.id}: {len(keys)} ключей")



# 1. Создать заметку (Только для авторизованных)
@router.post("/notes/", response_model=NoteRead, dependencies=[Depends(RateLimiter(times=3, seconds=10))])
async def create_note(
        note: NoteCreate,
        # В current_user автоматически попадет тот, кто залогинен
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session),
):
    new_note = Note(title=note.title, content=note.content, user_id=current_user.id, tags=note.tags)

    session.add(new_note)
    session.commit()
    session.refresh(new_note)

    await delete_cache(current_user)

    return new_note


# 2. Получить МОИ заметки
@router.get("/notes/", response_model=List[NoteRead])
@cache(expire=60, key_builder=notes_key_builder)
async def read_notes(
        q: Optional[str] = None,  # Поисковый запрос
        sort_by: str = "date",  # По чему сортировать: "date" или "title"
        order: str = "desc",  # Направление: "desc" (сначала новые) или "asc"
        date_start: Optional[datetime] = None, # Формат 2023-10-05
        date_end: Optional[datetime] = None,
        sort_by_pinned: Optional[bool] = False,
        show_deleted: bool = False,
        tags: List[str] = Query(None),
        offset: int = 0,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session),
        nocache: Optional[str] = None
):
    statement = select(Note).where(Note.user_id == current_user.id)

    statement = statement.where(Note.is_deleted == show_deleted)

    if q:
        statement = statement.where(
            or_(
                col(Note.title).ilike(f"%{q}%"),
                col(Note.content).ilike(f"%{q}%")
            )
        )

    if tags:
        statement = statement.where(col(Note.tags).contains(tags))

    if date_start:
        statement = statement.where(Note.created_at >= date_start)
    if date_end:
        statement = statement.where(Note.created_at <= date_end)

    if sort_by_pinned:
        statement = statement.order_by(desc(Note.is_pinned))


    sort_column = Note.created_at if sort_by == "date" else Note.title

    if order == "asc":
        statement = statement.order_by(asc(sort_column))
    else:
        statement = statement.order_by(desc(sort_column))
    statement = statement.limit(12).offset(offset)

    results = session.exec(statement).all()

    return results


# 3. Удалить заметку (с проверкой прав)
@router.delete("/notes/{note_id}")
async def soft_delete_note(
        note_id: int,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    note: Note | None = session.get(Note, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    # ПРОВЕРКА: Пытается ли пользователь удалить ЧУЖУЮ заметку?
    if note.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this note")

    note.is_deleted = True
    note.is_pinned = False

    session.add(note)
    session.commit()

    await delete_cache(current_user)

    return {"message": "Note deleted"}


@router.post("/notes/{note_id}/restore")
async def restore_note(
        note_id: int,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    note = session.get(Note, note_id)
    if not note or note.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Note not found")

    note.is_deleted = False

    session.add(note)
    session.commit()

    await delete_cache(current_user)

    return {"message": "Restored"}

@router.delete("/notes/{note_id}/hard")
async def hard_delete_note(
        note_id: int,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    note = session.get(Note, note_id)
    if not note or note.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Note not found")

    session.delete(note)
    session.commit()

    await delete_cache(current_user)

    return {"message": "Deleted forever"}

# 4. Изменить заметку
@router.patch("/notes/{note_id}", response_model=NoteRead, dependencies=[Depends(RateLimiter(times=20, seconds=60))])
async def update_note(
        note_id: int,
        note_update: NoteUpdate,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    note = session.get(Note, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    if note.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this note")

    if note_update.title:
        note.title = note_update.title
    if note_update.content:
        note.content = note_update.content
    if note_update.tags:
        note.tags = note_update.tags

    session.add(note)
    session.commit()
    session.refresh(note)

    await delete_cache(current_user)

    return note

@router.patch("/notes/{note_id}/pin", dependencies=[Depends(RateLimiter(times=15, seconds=60))])
async def toggle_is_pinned(
        note_id:int,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    note: Note | None = session.get(Note, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    if note.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to pin/unpin this note")

    note.is_pinned = not note.is_pinned

    session.add(note)
    session.commit()
    session.refresh(note)

    await delete_cache(current_user)

    return {"is_pinned": note.is_pinned}


@router.post("/notes/bulk/hard_delete")
async def bulk_hard_delete_notes(
        request: BulkRequest,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    # Удаляем НАВСЕГДА только те заметки, которые принадлежат юзеру
    statement = select(Note).where(Note.id.in_(request.ids)).where(Note.user_id == current_user.id)
    notes_to_delete = session.exec(statement).all()

    for note in notes_to_delete:
        session.delete(note)  # Физическое удаление

    session.commit()

    await delete_cache(current_user)

    return {"message": f"Permanently deleted {len(notes_to_delete)} notes"}


@router.post("/notes/bulk/delete")
async def bulk_delete_notes(
        request: BulkRequest,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    # Удаляем только те заметки, которые принадлежат текущему юзеру И есть в списке ids
    statement = select(Note).where(Note.id.in_(request.ids)).where(Note.user_id == current_user.id)
    notes_to_delete = session.exec(statement).all()

    for note in notes_to_delete:
        note.is_deleted = True
        note.is_pinned = False
        session.add(note)

    session.commit()

    await delete_cache(current_user)

    return {"message": f"Deleted {len(notes_to_delete)} notes"}


@router.post("/notes/bulk/pin")
async def bulk_toggle_pin(
        request: BulkRequest,
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session)
):
    statement = select(Note).where(Note.id.in_(request.ids)).where(Note.user_id == current_user.id)
    notes_to_pin = session.exec(statement).all()

    count = 0
    for note in notes_to_pin:
        note.is_pinned = not note.is_pinned  # Инвертируем статус
        session.add(note)
        count += 1

    session.commit()

    await delete_cache(current_user)

    return {"message": f"Toggled pin for {count} notes"}


@router.post("/notes/{note_id}/share")
def share_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    note = session.get(Note, note_id)
    if not note or note.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Note not found")

    if not note.public_id:
        note.public_id = str(uuid.uuid4())
        session.add(note)
        session.commit()
        session.refresh(note)

    return {"public_link": f"http://127.0.0.1:8000/shared/{note.public_id}"}


@router.get("/shared/{public_id}", response_class=HTMLResponse)
def get_shared_note(public_id: str, session: Session = Depends(get_session)):
    statement = select(Note).where(Note.public_id == public_id)
    note = session.exec(statement).first()
    if not note:
        return "<h1>Заметка не найдена 🤷‍♂️</h1>"

    return f"""
    <html>
        <head><title>{note.title}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        </head>
        <body class="bg-light pt-5"><div class="container">
        <div class="card shadow p-4 mx-auto" style="max-width: 800px;">
            <small class="text-muted">Поделились заметкой</small>
            <h1 class="mb-4">{note.title}</h1>
            <p style="white-space: pre-wrap; font-size: 1.2rem;">{note.content}</p>
        </div></div></body>
    </html>
    """