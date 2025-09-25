import asyncio
import logging
import re
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.enums.parse_mode import ParseMode

from stickerpack import StickerPack
from tguser import TGUser, get_profile_url
from database import init_db, get_floor_price
from config import TG_BOT_TOKEN

CHANNEL_USERNAME = "postedcrypto"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("logs/bot.log", encoding="utf-8"), logging.StreamHandler()]
)

class ProfileStates(StatesGroup):
    waiting_for_username_or_id = State()
    waiting_for_format = State()
    waiting_for_result = State()

format_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="By collections", callback_data="by_collections")],
        [InlineKeyboardButton(text="By packs", callback_data="by_characters")]
    ]
)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

tguser = TGUser()
stickerpack = StickerPack()
db = None  # global DB object


def escape_markdown(text: str) -> str:
    """
    Экранирует спецсимволы для Telegram Markdown v1.
    """
    return re.sub(r'([*_`\[\]()])', r'\\\1', str(text))


async def is_subscribed(user_id):
    try:
        member = await bot.get_chat_member(f"@{CHANNEL_USERNAME}", user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception as e:
        logging.warning(f"Subscription check failed for {user_id}: {e}")
        return False


async def on_startup():
    global db
    try:
        db = await init_db()
        await tguser.init_session()
        await stickerpack.init_session()
        await stickerpack.auth()
        logging.info("Bot startup complete.")
    except Exception as e:
        logging.error(f"Ошибка при инициализации: {e}")


async def on_shutdown():
    try:
        await tguser.close_session()
        await stickerpack.close_session()
        global db
        if db:
            await db.close()
        logging.info("Bot shutdown complete.")
    except Exception as e:
        logging.error(f"Ошибка при завершении работы: {e}")

async def ask_format(message, state, user_id, user_input):
    try:
        sent = await message.answer(
            "In what format would you like to display the statistics?",
            reply_markup=format_keyboard
        )
        await state.update_data(user_id=user_id, user_input=user_input, select_msg_id=sent.message_id)
        await state.set_state(ProfileStates.waiting_for_format)
    except Exception as e:
        logging.error(f"Ошибка при отправке клавиатуры выбора формата: {e}")

def split_message(text, max_length=4000):
    """Разбивает текст по строкам, чтобы не резать строки и коллекции."""
    if len(text) <= max_length:
        return [text]
    lines = text.split('\n')
    chunks = []
    current = ""
    for line in lines:
        if len(current) + len(line) + 1 > max_length:
            chunks.append(current.rstrip())
            current = ""
        current += line + "\n"
    if current.strip():
        chunks.append(current.rstrip())
    return chunks

async def get_current_prices(user_stickers):
    current_prices = {}
    try:
        for collection, chars in user_stickers.items():
            current_prices[collection] = {}
            for char, v in chars.items():
                try:
                    floor = await get_floor_price(db, collection, char)
                    if floor is None:
                        floor = 0
                    current_prices[collection][char] = floor * v["count"]
                except Exception as e:
                    logging.error(f"Ошибка получения флора для {collection} - {char}: {e}")
                    current_prices[collection][char] = 0
    except Exception as e:
        logging.error(f"Ошибка при расчете текущих цен: {e}")
    return current_prices

def format_by_collections(user_id, user_input, buy_prices, current_prices):
    try:
        sorted_items = sorted(
            buy_prices.items(),
            key=lambda item: sum([v["buy_total"] for v in item[1].values()]),
            reverse=True
        )
        lines = [
            f"👤 {escape_markdown(user_input)} profile:",
            f"🔗 [View in Sticker Pack]({get_profile_url(str(user_id))})",
            ""
        ]
        total_init = 0
        total_current = 0
        for collection, chars in sorted_items:
            packs = sum([v["count"] for v in chars.values()])
            init_sum = sum([v["buy_total"] for v in chars.values()])
            curr_sum = sum([current_prices.get(collection, {}).get(char, 0) for char in chars])
            pnl = curr_sum - init_sum
            icon = "🟢" if pnl > 0 else "🔴"
            lines.append(f"{icon} {escape_markdown(collection)} - {packs}x | Init: {init_sum:.2f} | Current: {curr_sum:.2f} | PNL: {pnl:+.2f}")
            lines.append("")
            total_init += init_sum
            total_current += curr_sum
        lines.append(f"💰 Total Initial: {total_init:.2f}")
        lines.append(f"📈 Total Current: {total_current:.2f}")
        lines.append(f"📊 PNL: {total_current-total_init:+.2f}")
        return "\n".join(lines)
    except Exception as e:
        logging.error(f"Error formatting by collections: {e}")
        return "Error generating statistics."

def format_by_characters(user_id, user_input, buy_prices, current_prices):
    try:
        sorted_collections = sorted(
            buy_prices.items(),
            key=lambda item: sum([v["buy_total"] for v in item[1].values()]),
            reverse=True
        )
        lines = [
            f"👤 {escape_markdown(user_input)} profile:",
            f"🔗 [View in Sticker Pack]({get_profile_url(str(user_id))})",
            ""
        ]
        total_init = 0
        total_current = 0
        for collection, chars in sorted_collections:
            sorted_chars = sorted(
                chars.items(),
                key=lambda item: item[1]["buy_total"],
                reverse=True
            )
            packs = sum([v["count"] for v in chars.values()])
            init_sum = sum([v["buy_total"] for v in chars.values()])
            curr_sum = sum([current_prices.get(collection, {}).get(char, 0) for char in chars])
            pnl = curr_sum - init_sum
            icon = "🟢" if pnl > 0 else "🔴"
            lines.append(f"{icon} {escape_markdown(collection)} - {packs}x | Init: {init_sum:.2f} | Current: {curr_sum:.2f} | PNL: {pnl:+.2f}")
            for char, v in sorted_chars:
                char_init = v["buy_total"]
                char_count = v["count"]
                char_curr = current_prices.get(collection, {}).get(char, 0)
                char_pnl = char_curr - char_init
                avg_price = char_init / char_count if char_count else 0
                lines.append(f"*{escape_markdown(char)}* - {char_count}x | Avg: {avg_price:.2f} | Init: {char_init:.2f} | Current: {char_curr:.2f} | PNL: {char_pnl:+.2f}")
            lines.append("")
            total_init += init_sum
            total_current += curr_sum
        lines.append(f"💰 Total Initial: {total_init:.2f}")
        lines.append(f"📈 Total Current: {total_current:.2f}")
        lines.append(f"📊 PNL: {total_current-total_init:+.2f}")
        return "\n".join(lines)
    except Exception as e:
        logging.error(f"Error formatting by characters: {e}")
        return "Error generating statistics."

@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Send id or username, or use /me to view your portfolio.\n\n"
        "You can read more about the bot [here](https://t.me/postedcrypto/27).\n\n"
        "To use the bot you must be subscribed @postedcrypto",
        parse_mode=ParseMode.MARKDOWN,
        disable_web_page_preview=True
    )

@dp.message(Command("me"))
async def cmd_me(message: types.Message, state: FSMContext):
    try:
        user_id = str(message.from_user.id)
        user_input = f"@{message.from_user.username}" if message.from_user.username else user_id
        if not await is_subscribed(message.from_user.id):
            await message.answer("You must be subscribed to @postedcrypto to use this bot.")
            return
        await ask_format(message, state, user_id, user_input)
    except Exception as e:
        logging.error(f"Error in /me: {e}")
        await message.answer("Error processing /me command.")

@dp.message()
async def any_message(message: types.Message, state: FSMContext):
    try:
        if message.text and message.text.startswith("/"):
            await message.answer("Unknown command.")
            return
        if not message.text:
            await message.answer("Please send id or username as text.")
            return
        if not await is_subscribed(message.from_user.id):
            await message.answer("You must be subscribed to @postedcrypto to use this bot.")
            return
        user_input = message.text.strip()
        user_id = await tguser.get_user_id(user_input)
        if not user_id:
            await message.answer("Could not get user id. Try again.")
            return
        await ask_format(message, state, user_id, user_input)
    except Exception as e:
        logging.error(f"Error processing message: {e}")
        await message.answer("Error processing request.")

@dp.callback_query(F.data.in_(["by_collections", "by_characters"]))
async def process_format_callback(callback: types.CallbackQuery, state: FSMContext):
    try:
        data = await state.get_data()
        user_id = data["user_id"]
        user_input = data["user_input"]
        format_type = callback.data
        if not await is_subscribed(callback.from_user.id):
            await callback.message.edit_text("You must be subscribed to @postedcrypto to use this bot.", reply_markup=None)
            await state.clear()
            return
        await callback.message.edit_text("Collecting data, please wait...")

        prices = await stickerpack.get_stickers_prices(user_id)
        if prices == False:
            await callback.message.edit_text("Could not get user's stickers.", reply_markup=None)
            await state.clear()
            return

        current_prices = await get_current_prices(prices)

        if format_type == "by_collections":
            text = format_by_collections(user_id, user_input, prices, current_prices)
        else:
            text = format_by_characters(user_id, user_input, prices, current_prices)

        chunks = split_message(text)
        await callback.message.edit_text(chunks[0], parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True, reply_markup=None)
        for chunk in chunks[1:]:
            await callback.message.answer(chunk, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)
        await state.clear()
    except Exception as e:
        logging.error(f"Error generating statistics: {e}")
        await callback.message.edit_text("Error generating statistics.", reply_markup=None)
        await state.clear()

@dp.message()
async def fallback_handler(message: types.Message):
    await message.answer("Please send id or username as text.")

def main():
    asyncio.run(start_bot())

async def start_bot():
    await on_startup()
    try:
        await dp.start_polling(bot)
    finally:
        await on_shutdown()

if __name__ == "__main__":
    main()
