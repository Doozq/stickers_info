import re
import asyncio
import logging
from pyrogram import Client
from database import init_db, add_trade, get_last_market_id, set_last_market_id
from config import API_ID, API_HASH, SESSION_NAME, SESSION_PATH

CHANNEL = 'palacedeals'

class PalaceParser:
    def __init__(self):
        self.setup_logger()

        self.MESSAGE_REGEX = re.compile(
            r"""
            ➔\s*(?P<collection>[^\n]+?)\s*(?:purchase|Purchase)?\s*\n?
            (?:\s*-\s*)?Name:\s*(?P<character>.+?)\s*\#(?P<number>\d+)\s*
            (?:\([^)]+\))?\s*\n?
            (?:-\s*)?(?:Cost|Сost):\s*(?P<price_ton>[\d.,]+)\s*TON
            """,
            re.IGNORECASE | re.VERBOSE | re.MULTILINE
        )

    def setup_logger(self):
        self.logger = logging.getLogger("palace")
        self.logger.setLevel(logging.INFO)
        fh = logging.FileHandler("logs/palace.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        self.logger.addHandler(fh)
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        self.logger.addHandler(sh)

    def normalize(self, text: str) -> str:
        if text == "Chimpers":
            return "CHIMPERS"
        return text

    def parse_trade_message(self, message: str):
        match = self.MESSAGE_REGEX.search(message)
        if not match:
            self.logger.warning(f"Не удалось распарсить сообщение: {message}")
            return None
        return {
            "collection": self.normalize(match.group("collection").strip()),
            "character": self.normalize(match.group("character").strip()),
            "number": int(match.group("number")),
            "price": float(match.group("price_ton")),
        }

    async def process_existing_messages(self, app, db):
        """
        Парсит новые сделки, начиная с последнего сохранённого id.
        После завершения сохраняет id первого обработанного сообщения.
        """
        last_id = await get_last_market_id(db, CHANNEL)
        self.logger.info(f"Начинаем обработку истории сообщений. Последний обработанный id: {last_id}")
        first_message_id = None

        async for message in app.get_chat_history(CHANNEL):
            if first_message_id is None:
                first_message_id = str(message.id)
                self.logger.info(f"Первое сообщение для обработки: {first_message_id}")
            if last_id and str(message.id) == last_id:
                self.logger.info(f"Достигнут последний обработанный id: {last_id}")
                break
            if message.text:
                trade = self.parse_trade_message(message.text)
                if trade:
                    try:
                        await add_trade(
                            db,
                            trade["collection"],
                            trade["character"],
                            trade["number"],
                            trade["price"],
                            message.date,
                            "palace"
                        )
                    except Exception as e:
                        self.logger.error(f"Ошибка при добавлении сделки в БД: {e}")
            else:
                self.logger.warning(f"Пропущено сообщение без текста: {message.id}")

        if first_message_id:
            await set_last_market_id(db, CHANNEL, first_message_id)
            self.logger.info(f"Сохранён id первого обработанного сообщения: {first_message_id}")
        self.logger.info("История сообщений обработана.")

    async def run(self):
        db = await init_db()
        app = Client(
            "palace",
            api_id=API_ID,
            api_hash=API_HASH,
            workdir=SESSION_PATH
        )
        while True:
            try:
                async with app:
                    await self.process_existing_messages(app, db)
                await asyncio.sleep(30)
            except Exception as e:
                self.logger.error(f"Ошибка в основном цикле: {e}")
                await asyncio.sleep(60)
        await db.close()

if __name__ == "__main__":
    parser = PalaceParser()
    asyncio.run(parser.run())