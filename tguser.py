import base64
import logging
from pyrogram import Client

from config import API_ID, API_HASH, SESSION_PATH

class TGUser:
    def __init__(self):
        self.app = None
        self.logger = logging.getLogger("tguser")

    async def init_session(self):
        try:
            if self.app is None or not self.app.is_connected:
                self.app = Client("tguser", API_ID, API_HASH, workdir=SESSION_PATH)
                await self.app.start()
                self.logger.info("TGUser session started.")
        except Exception as e:
            self.logger.error(f"Ошибка при инициализации TGUser: {e}")

    async def close_session(self):
        try:
            if self.app is not None:
                await self.app.stop()
                self.app = None
                self.logger.info("TGUser session closed.")
        except Exception as e:
            self.logger.error(f"Ошибка при закрытии TGUser: {e}")

    async def get_user_id(self, username_or_id: str) -> str | bool:
        if str(username_or_id).isdigit():
            return username_or_id
        await self.init_session()
        try:
            user = await self.app.get_users(username_or_id)
            return user.id
        except Exception as e:
            self.logger.error(f"Ошибка получения user_id для {username_or_id}: {e}")
            return False


def get_profile_url(user_id: str) -> str:
    """Генерирует URL профиля пользователя"""
    id_bytes = user_id.encode("utf-8")
    id_base64 = base64.urlsafe_b64encode(id_bytes).decode("utf-8")
    return f"https://t.me/sticker_bot/?startapp=tid_{id_base64}"
