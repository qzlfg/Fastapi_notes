from typing import Optional, List

from datetime import datetime

from sqlmodel import Field, SQLModel
from sqlalchemy import Column, VARCHAR
from sqlalchemy.dialects.postgresql import ARRAY

class Note(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(default=None, index=True)
    content: str
    user_id: int = Field(foreign_key="user.id")
    tags: List[str] = Field(default_factory=list, sa_column=Column(ARRAY(VARCHAR)), max_length=10)
    created_at: datetime = Field(default_factory=datetime.now)
    public_id: Optional[str] = Field(default=None, index=True)
    is_pinned: bool = Field(default=False)
    is_deleted: bool = Field(default=False)


class NoteCreate(SQLModel):
    title: str
    content: str
    tags: List[str]
    is_pinned: bool = False


class NoteRead(SQLModel):
    id: int
    title: str
    content: str
    tags: List[str]
    created_at: datetime
    is_pinned: bool
    is_deleted: bool


class NoteUpdate(SQLModel):
    title: str | None = None
    content: str | None = None
    tags: List[str] | None = None