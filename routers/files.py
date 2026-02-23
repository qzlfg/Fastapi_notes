import shutil
import uuid
from pathlib import Path

from PIL import Image

from fastapi import UploadFile, File, APIRouter, Depends

from database.db_users import User
from dependencies import get_current_user

router = APIRouter()

# Настройки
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
    # 1. Генерируем уникальное имя файла
    # Сначала берем оригинальное расширение на случай, если это не картинка
    original_ext = file.filename.split(".")[-1].lower()
    filename_base = str(uuid.uuid4())

    file_path = UPLOAD_DIR / f"{filename_base}.{original_ext}"
    final_url = f"http://127.0.0.1:8000/static/uploads/{filename_base}.{original_ext}"

    try:
        # 2. Пытаемся открыть файл как картинку
        image = Image.open(file.file)

        # --- БЛОК ОПТИМИЗАЦИИ ---

        # Если это GIF (анимация), мы её не трогаем, сохраняем как есть
        if image.format == 'GIF':
            # Возвращаем курсор файла в начало, чтобы прочитать его заново
            file.file.seek(0)
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)

        else:
            # Конвертируем в RGB (нужно для сохранения в JPG/WebP, если исходник был PNG с прозрачностью)
            # Если есть прозрачность (RGBA), WebP её поддерживает, но для надежности часто делают так:
            if image.mode in ("RGBA", "P"):
                image = image.convert("RGBA")
            else:
                image = image.convert("RGB")

            # Меняем размер, если картинка гигантская (сохраняя пропорции)
            image.thumbnail((MAX_IMAGE_SIZE, MAX_IMAGE_SIZE))

            # Меняем имя файла на .webp
            file_path = UPLOAD_DIR / f"{filename_base}.webp"
            final_url = f"http://127.0.0.1:8000/static/uploads/{filename_base}.webp"

            # Сохраняем оптимизированную версию
            image.save(file_path, format="WEBP", quality=IMAGE_QUALITY, optimize=True)

    except Exception:
        # 3. Если произошла ошибка (значит, это не картинка, а документ/видео)
        # Просто сохраняем файл как есть
        file.file.seek(0)  # Обязательно сбросить каретку в начало!
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    return {"url": final_url}