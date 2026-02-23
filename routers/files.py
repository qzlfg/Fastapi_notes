import shutil
import uuid
from pathlib import Path

from PIL import Image

from fastapi import UploadFile, File, APIRouter, Depends

from database.db_users import User
from dependencies import get_current_user

router = APIRouter()

BASE_DIR = Path(".")
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"

# Максимальный размер (ширина или высота), до которого уменьшаем картинки
MAX_IMAGE_SIZE = 1600
# Качество сжатия (от 1 до 100)
IMAGE_QUALITY = 80

# Создаем папки
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/upload")
async def upload_file(
        file: UploadFile = File(...),
        current_user: User = Depends(get_current_user)
):
    original_ext = file.filename.split(".")[-1].lower()
    filename_base = str(uuid.uuid4())

    file_path = UPLOAD_DIR / f"{filename_base}.{original_ext}"
    final_url = f"http://127.0.0.1:8000/static/uploads/{filename_base}.{original_ext}"

    try:
        image = Image.open(file.file)


        if image.format == 'GIF':
            file.file.seek(0)
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)

        else:
            if image.mode in ("RGBA", "P"):
                image = image.convert("RGBA")
            else:
                image = image.convert("RGB")

            image.thumbnail((MAX_IMAGE_SIZE, MAX_IMAGE_SIZE))

            file_path = UPLOAD_DIR / f"{filename_base}.webp"
            final_url = f"http://127.0.0.1:8000/static/uploads/{filename_base}.webp"

            image.save(file_path, format="WEBP", quality=IMAGE_QUALITY, optimize=True)

    except Exception:
        file.file.seek(0)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    return {"url": final_url}