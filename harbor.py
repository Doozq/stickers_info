import asyncio
import logging
from datetime import datetime, timedelta

from database import init_db, add_trade, get_last_market_id, set_last_market_id
from parser import Parser
from auth import get_init_params


class Harbor(Parser):
    def __init__(self) -> None:
        self.name = "Harbor"
        self.base_URL = "https://api.igloomarket.xyz/api/v1/"
        self.HEADERS = {
            "accept": "*/*",
            "origin": "https://igloo-market.vercel.app",
            "referer": "https://igloo-market.vercel.app/",
            "user-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36 Edg/139.0.0.0"
        }
        self.delay = timedelta(seconds=1)
        self.last_request = datetime.now()
        self.setup_logger()

    def setup_logger(self):
        self.logger = logging.getLogger("harbor")
        self.logger.setLevel(logging.INFO)
        fh = logging.FileHandler("logs/harbor.log", encoding="utf-8")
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
                "initData": init_params,
            }
            response = await self.request(url="auth", method="post", json=data)
            token = response["access_token"]
            self.session.headers.update(
                {"authorization": "Bearer " + token}
            )
            self.logger.info("Аутентификация прошла успешно.")
        except Exception as e:
            self.logger.error(f"Ошибка аутентификации: {e}")

    async def get_feed(self, offset=0):
        try:
            response = await self.request(
                url=f"sales?offset={offset}&limit=10&sort_by=updated_at&sort_dir=desc&statuses=FINISHED&statuses=PREMARKET_FULFILLED",
                method="get",
            )
            if not response or "results" not in response:
                self.logger.error("Ошибка получения ленты: неверный ответ сервера или отсутствуют элементы.")
                return [], offset
            feed = response["results"]
            new_offset = offset + 10
            return feed, new_offset
        except Exception as e:
            self.logger.error(f"Ошибка при получении ленты: {e}")
            return [], offset

    def parse_trade_item(self, item: dict) -> dict | None:
        try:
            collection = item["collection_name"]
            character = item["stickerpack_name"]
            number = item["stickerpack_id"]
            price = round(item["total_ton"], 2)
            date_utc = datetime.fromisoformat(item["updated_at"] + "+00:00")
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

    async def process_existing_messages(self):
        
        db = await init_db()
        offset = 0
        last_id = await get_last_market_id(db, self.name)
        self.logger.info(f"Начинаем обработку истории сообщений. Последний обработанный id: {last_id}")
        first_id = None
        stop = False
        while True:
            feed, offset = await self.get_feed(offset)
            
            if not feed:
                break

            for item in feed:
                if first_id is None:
                    first_id = item["updated_at"]
                    self.logger.info(f"Первое сообщение для обработки: {first_id}")
                if last_id and item["updated_at"] == last_id:
                    stop = True
                    self.logger.info(f"Достигнут последний обработанный id: {last_id}")
                    break
                trade = self.parse_trade_item(item)
                if trade:
                    await add_trade(
                        db,
                        trade["collection"],
                        trade["character"],
                        trade["number"],
                        trade["price"],
                        trade["date"],
                        self.name
                    )

            if stop:
                break
        self.logger.info("История сделок обработана.")
        if first_id:
            await set_last_market_id(db, self.name, first_id)
            self.logger.info(f"Сохранён id первого обработанного сообщения: {first_id}")
        await db.close()

    async def process_new_trades(self):
        while True:
            try:
                db = await init_db()
                offset = 0
                last_id = await get_last_market_id(db, self.name)
                self.logger.info(f"Начинаем обработку новых сделок. Последний обработанный id: {last_id}")
                first_id = None
                stop = False
                while True:
                    feed, offset = await self.get_feed(offset)
                    if not feed:
                        break
                    for item in feed:
                        if first_id is None:
                            first_id = item["updated_at"]
                            self.logger.info(f"Первое сообщение для обработки: {first_id}")
                        if last_id and item["updated_at"] == last_id:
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
                await asyncio.sleep(30)
            except Exception as e:
                self.logger.error(f"Ошибка в процессе обработки новых сделок: {e}")
                await asyncio.sleep(60)


async def main():
    harbor = Harbor()
    await harbor.init_session()
    await harbor.auth()
    trade_task = asyncio.create_task(harbor.process_new_trades())
    try:
        await trade_task
    except Exception as e:
        harbor.logger.error(f"Ошибка в основном цикле: {e}")
    finally:
        await harbor.close_session()


if __name__ == "__main__":
    asyncio.run(main())