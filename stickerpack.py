import asyncio
import logging
from asyncpg import Connection
from datetime import datetime, timedelta
from typing import Dict, List, Literal

from parser import Parser
from database import init_db, set_primary_price, check_accordance, get_last_trade_price, get_primary_price
from auth import get_init_params

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("logs/bot.log", encoding="utf-8"), logging.StreamHandler()]
)

class StickerPack(Parser):
    """Класс для работы со стикерпаком"""

    def __init__(self) -> None:
        self.name = "StickerPack"
        self.base_URL = "https://api.stickerdom.store/api/v1/"
        self.HEADERS = {
            "accept": "application/json",
            "origin": "https://stickerdom.store",
            "referer": "https://stickerdom.store/",
            "user-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36 Edg/139.0.0.0"
        }
        self.delay = timedelta(milliseconds=100)
        self.last_request = datetime.now()
        self.logger = logging.getLogger("stickerpack")
        self.db: Connection = None

    async def auth(self) -> None:
        try:
            init_params = await get_init_params(self.name)
            response = await self.request(
                url="auth",
                method="post",
                data=init_params
            )
            token = response["data"]
            self.session.headers.update({"Authorization": f"Bearer {token}"})
            if not self.db:
                self.db = await init_db()
            self.logger.info("StickerPack auth успешно выполнен.")
        except Exception as e:
            self.logger.error(f"Ошибка StickerPack auth: {e}")

    async def get_user_stcikers(self, user_id: str) -> Dict[str, List[Dict[str, str | int]]]:
        try:
            url = f"user/{user_id}/profile"
            response = await self.request(url, "get")
            if response["ok"] == False:
                self.logger.warning(f"Пользователь {user_id} не найден.")
                return False
            collections = response["data"]["collections"]
            user_stickers = {}
            for collection in collections:
                collection_name = collection["collection"]["title"]
                stickers = collection["characters"]
                for sticker in stickers:
                    char = sticker["name"]
                    number = sticker.get("instance")
                    if number:
                        if collection_name not in user_stickers:
                            user_stickers[collection_name] = []
                        user_stickers[collection_name].append({
                            "character": char,
                            "number": number,
                        })
            self.logger.info(f"Стикеры пользователя {user_id} успешно получены.")
            return user_stickers
        except Exception as e:
            self.logger.error(f"Ошибка получения стикеров пользователя {user_id}: {e}")
            return False

    async def get_stickers_prices(self, user_id):
        try:
            user_stickers = await self.get_user_stcikers(user_id)
            if user_stickers == False:
                return False
            buy_prices = {}
            for collection, stickers in user_stickers.items():
                buy_prices[collection] = {}
                for sticker in stickers:
                    char_name = sticker["character"]
                    number = sticker["number"]
                    buy_price = await get_last_trade_price(self.db, collection, char_name, number)
                    if buy_price is None:
                        buy_price = await get_primary_price(self.db, collection, char_name)
                        if buy_price is None:
                            self.logger.warning(f"Не удалось получить цену для {collection} - {char_name}")
                            continue
                    if char_name not in buy_prices[collection]:
                        buy_prices[collection][char_name] = {"count": 0, "buy_total": 0}
                    buy_prices[collection][char_name]["count"] += 1
                    buy_prices[collection][char_name]["buy_total"] += buy_price
            self.logger.info(f"Цены стикеров пользователя {user_id} успешно получены.")
            return buy_prices
        except Exception as e:
            self.logger.error(f"Ошибка получения цен стикеров пользователя {user_id}: {e}")
            return False

    async def set_primary_prices(self) -> None:
        """Устанавливает первичные цены для всех коллекций"""
        db = await init_db()
        for id in range(1, 37):
            url = f"collection/{id}"
            response = await self.request(url, "get")
            collection = response["data"]
            collection_name = collection["collection"]["title"]
            characters = collection["characters"]
            for character in characters:
                char_name = character["name"]
                # if not await check_accordance(db, collection_name, char_name, "Harbor"):
                #     print(f"Пропущен {collection_name} - {char_name}, нет в торгах")
                # continue
                star_primary_price = character["price"]
                primary_price = round(star_primary_price * 1.5 / 100 / 3.3, 2)
                await set_primary_price(db, collection_name, char_name, primary_price)


# if __name__ == "__main__":
#     async def main():
#         bot = StickerPack()
#         await bot.init_session()
#         await bot.auth()
#         await bot.set_primary_prices()
#         await bot.close_session()

#     asyncio.run(main())