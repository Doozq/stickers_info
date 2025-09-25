import asyncio
import logging
from datetime import datetime, timedelta

from parser import Parser
from database import init_db, add_trade, get_last_market_id, set_last_market_id, set_floor_price
from auth import get_init_params


class MRKT(Parser):
    def __init__(self) -> None:
        self.name = "MRKT"
        self.base_URL = "https://api.tgmrkt.io/api/v1/"
        self.HEADERS = {
            "accept": "*/*",
            "origin": "https://cdn.tgmrkt.io",
            "referer": "https://cdn.tgmrkt.io/",
            "user-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36 Edg/139.0.0.0"
        }
        self.delay = timedelta(seconds=1)
        self.last_request = datetime.now()
        self.setup_logger()

    def setup_logger(self):
        self.logger = logging.getLogger("mrkt")
        self.logger.setLevel(logging.INFO)
        fh = logging.FileHandler("logs/mrkt.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        self.logger.addHandler(fh)
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        self.logger.addHandler(sh)

    async def auth(self) -> None:
        """Аутентификация"""
        try:
            init_params = await get_init_params(self.name)
            data = {
                "appId": None,
                "data": init_params,
                "photo": "https://t.me/i/userpic/320/0-gO-aNG2FFuU5twt5QRrSUfRymkwobIgJHRmsDa0YhmUqt37W_xisB3eaxva2De.svg",
            }
            response = await self.request(url="auth", method="post", json=data)
            token = response["token"]
            self.session.headers.update({"authorization": token})
            self.logger.info("Аутентификация прошла успешно.")
        except Exception as e:
            self.logger.error(f"Ошибка аутентификации: {e}")

    async def get_feed(self, cursor=""):
        try:
            data = {
                "count": 20,
                "cursor": cursor,
                "type": ["Sale"],
                "ordering": "Latest"
            }
            response = await self.request(
                url="stickers-feed",
                method="post",
                json=data
            )
            if not response or "items" not in response:
                self.logger.error("Ошибка получения ленты: неверный ответ сервера или отсутствуют элементы.")
                return [], cursor
            feed = response["items"]
            new_cursor = response["cursor"]
            return feed, new_cursor
        except Exception as e:
            self.logger.error(f"Ошибка при получении ленты: {e}")
            return [], cursor

    def parse_trade_item(self, item: dict) -> dict | None:
        try:
            collection = item["stickerSet"]["stickerCollectionTitle"]
            character = item["stickerSet"]["characterName"]
            number = item["stickerSet"]["instanceId"]
            price = round(item["amount"]*1e-9, 2)
            date_utc = datetime.fromisoformat(item["date"].replace("Z", "+00:00"))
            date = (date_utc + timedelta(hours=3)).replace(tzinfo=None)
            trade = {
                "collection": collection,
                "character": character,
                "number": number,
                "price": price,
                "date": date
            }
            return trade
        except KeyError as e:
            self.logger.error(f"Ошибка при парсинге элемента: {e}\nЭлемент: {item}")
            return None
        except Exception as e:
            self.logger.error(f"Неизвестная ошибка при парсинге элемента: {e}\nЭлемент: {item}")
            return None

    async def process_new_trades(self):
        while True:
            try:
                db = await init_db()
                cursor = ""
                last_id = await get_last_market_id(db, self.name)
                self.logger.info(f"Начинаем обработку новых сделок. Последний обработанный id: {last_id}")
                first_id = None
                stop = False
                while cursor is not None:
                    feed, cursor = await self.get_feed(cursor)
                    for item in feed:
                        if first_id is None:
                            first_id = item["id"]
                            self.logger.info(f"Первое сообщение для обработки: {first_id}")
                        if last_id and item["id"] == last_id:
                            stop = True
                            self.logger.info(f"Достигнут последний обработанный id: {last_id}")
                            break
                        trade = self.parse_trade_item(item)
                        if trade:
                            try:
                                await add_trade(
                                    db,
                                    trade["collection"],
                                    trade["character"],
                                    trade["number"],
                                    trade["price"],
                                    trade["date"],
                                    self.name
                                )
                            except Exception as e:
                                self.logger.error(f"Ошибка при добавлении сделки в БД: {e}")
                    if stop:
                        break
                if first_id:
                    await set_last_market_id(db, self.name, first_id)
                    self.logger.info(f"Сохранён id первого обработанного сообщения: {first_id}")
                await db.close()
                await asyncio.sleep(20)  # Пауза между циклами, чтобы не перегружать API
            except Exception as e:
                self.logger.error(f"Ошибка в процессе обработки новых сделок: {e}")
                await asyncio.sleep(30)

    async def set_floor_prices(self):
        """Получает и сохраняет минимальные цены для всех коллекций"""
        try:
            db = await init_db()
            collections = await self.request(
                url="sticker-sets/collections",
                method="get"
            )
            for collection in collections:
                collection_id = collection["id"]
                collection_name = collection["title"]
                data = {"collections": [collection_id]}
                try:
                    characters = await self.request(
                        url="sticker-sets/characters",
                        method="post",
                        json=data
                    )
                    for character in characters:
                        char_name = character["name"]
                        floor_price = round(character["floorPriceNanoTons"]*1e-9, 2)
                        await set_floor_price(db, collection_name, char_name, floor_price)
                except Exception as e:
                    self.logger.error(f"Ошибка при обработке персонажей коллекции {collection_name}: {e}")
            await db.close()
            self.logger.info("Флор-цены обновлены.")
        except Exception as e:
            self.logger.error(f"Ошибка при обновлении флор-цен: {e}")

async def periodic_floor_update(mrkt: MRKT, interval_sec: int = 300):
    while True:
        try:
            await mrkt.set_floor_prices()
        except Exception as e:
            mrkt.logger.error(f"Ошибка в периодическом обновлении флора: {e}")
        await asyncio.sleep(interval_sec)

async def main():
    mrkt = MRKT()
    await mrkt.init_session()
    await mrkt.auth()
    # Запускаем два параллельных таска: сделки и флор
    trade_task = asyncio.create_task(mrkt.process_new_trades())
    floor_task = asyncio.create_task(periodic_floor_update(mrkt, 300))
    try:
        await asyncio.gather(trade_task, floor_task)
    except Exception as e:
        mrkt.logger.error(f"Ошибка в основном цикле: {e}")
    finally:
        await mrkt.close_session()

if __name__ == "__main__":
    asyncio.run(main())