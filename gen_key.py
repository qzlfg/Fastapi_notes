from typing import Optional

import hashlib

from starlette.requests import Request
from starlette.responses import Response


# 1. Функция, которая строит предсказуемый ключ
def notes_key_builder(
        func,
        namespace: Optional[str] = "",
        request: Optional[Request] = None,
        response: Optional[Response] = None,
        *args,
        **kwargs,
):
    # 1. Получаем ID юзера
    user = kwargs.get('kwargs').get('current_user')
    user_id = user.id if user else "anon"

    # 2. Убираем системные объекты
    cache_kwargs = kwargs.get('kwargs').copy()
    cache_kwargs.pop('current_user', None)
    cache_kwargs.pop('session', None)

    # 🔥 ВАЖНОЕ ИСПРАВЛЕНИЕ:
    # Убираем параметр nocache, который шлет фронтенд.
    # Теперь для Redis запросы с nocache=1 и nocache=2 БУДУТ ОДИНАКОВЫМИ.
    cache_kwargs.pop('nocache', None)
    # Также убираем _t, если ты его использовал
    cache_kwargs.pop('_t', None)

    # 3. Генерируем хэш только из полезных данных (q, tags, page...)
    args_str = str(sorted(cache_kwargs.items()))
    args_hash = hashlib.md5(args_str.encode()).hexdigest()

    return f"notes_list:user:{user_id}:{args_hash}"


def users_key_builder(
        func,
        *args,
        **kwargs,
):
    print(func, args, kwargs)