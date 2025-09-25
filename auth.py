from pyrogram import Client
from pyrogram.raw.functions.messages import RequestAppWebView
from pyrogram.raw.types import InputBotAppShortName, InputUser
from pyrogram.raw.functions.users import GetUsers
from urllib.parse import unquote
import asyncio

from config import API_ID, API_HASH, SESSION_NAME, SESSION_PATH

async def get_init_params(market: str) -> str:
    
    if market == "StickerPack":
        adress = "sticker_bot"
        short_name = "open"
    elif market == "MRKT":
        adress = "mrkt"
        short_name = "app"
    elif market == "Harbor":
        adress = "harbor_market_bot"
        short_name = "app"


    async with Client(market, api_id=API_ID, api_hash=API_HASH, workdir=SESSION_PATH) as client:
        peer = await client.resolve_peer(adress)
        user_full = await client.invoke(GetUsers(id=[peer]))
        bot_raw = user_full[0]
        bot = InputUser(user_id=bot_raw.id, access_hash=bot_raw.access_hash)
        bot_app = InputBotAppShortName(bot_id=bot, short_name=short_name)
        web_view = await client.invoke(
            RequestAppWebView(
                peer=peer,
                app=bot_app,
                platform="desktop",
            )
        )
        initData = unquote(web_view.url.split('tgWebAppData=', 1)[1].split('&tgWebAppVersion', 1)[0])
        return initData
