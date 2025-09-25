import asyncpg
from asyncpg import Connection


async def init_db() -> Connection:
    return await asyncpg.connect(
        user="postgres",
        password="dABeRU2kkvNS",
        database="stickers_info",
        host="localhost"
    )


async def create_trades_table(conn: Connection):
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id SERIAL PRIMARY KEY,
            collection TEXT NOT NULL,
            character TEXT NOT NULL,
            sticker_number INTEGER NOT NULL,
            price FLOAT NOT NULL,
            trade_date TIMESTAMP NOT NULL,
            market TEXT NOT NULL,
            UNIQUE (collection, character, sticker_number, trade_date, market)
        );
    """)


async def create_floors_table(conn: Connection):
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS floor_prices (
            id SERIAL PRIMARY KEY,
            collection TEXT NOT NULL,
            character TEXT NOT NULL,
            floor_price FLOAT NOT NULL,
            UNIQUE (collection, character)
        );
    """)


async def create_primary_prices_table(conn: Connection):
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS primary_prices (
            id SERIAL PRIMARY KEY,
            collection TEXT NOT NULL,
            character TEXT NOT NULL,
            price FLOAT NOT NULL,
            UNIQUE (collection, character)
        );
    """)
    

async def create_last_market_id_table(conn: Connection):
    await conn.execute("""
        CREATE TABLE last_market_id (
            id SERIAL PRIMARY KEY,
            market TEXT UNIQUE NOT NULL,
            last_id TEXT NOT NULL
        );
    """)


async def create_tables(conn: Connection):
    await create_trades_table(conn)
    await create_floors_table(conn)
    await create_primary_prices_table(conn)
    await create_last_market_id_table(conn)


async def add_trade(conn: Connection, collection, character, number, price, trade_date, market):
    await conn.execute("""
        INSERT INTO trades (collection, character, sticker_number, price, trade_date, market)
        VALUES ($1, $2, $3, $4, $5, $6)
        ON CONFLICT DO NOTHING;
    """, collection, character, number, price, trade_date, market)


async def get_last_trade_price(conn: Connection, collection, character, number) -> float:
    row = await conn.fetchrow("""
        SELECT price FROM trades
        WHERE collection = $1 AND character = $2 AND sticker_number = $3
        ORDER BY trade_date DESC
        LIMIT 1;
    """, collection, character, number)
    return row['price'] if row else None


async def get_floor_price(conn: Connection, collection, character) -> float:
    row = await conn.fetchrow("""
        SELECT floor_price FROM floor_prices
        WHERE collection = $1 AND character = $2;
    """, collection, character)
    return row['floor_price'] if row else None


async def set_floor_price(conn: Connection, collection, character, price) -> None:
    await conn.execute("""
        INSERT INTO floor_prices (collection, character, floor_price)
        VALUES ($1, $2, $3)
        ON CONFLICT (collection, character) DO UPDATE SET floor_price = EXCLUDED.floor_price;
    """, collection, character, price)


async def set_primary_price(conn: Connection, collection, character, price) -> None:
    await conn.execute("""
        INSERT INTO primary_prices (collection, character, price)
        VALUES ($1, $2, $3)
        ON CONFLICT (collection, character) DO NOTHING;
    """, collection, character, price)


async def get_primary_price(conn: Connection, collection, character) -> float:
    row = await conn.fetchrow("""
        SELECT price FROM primary_prices
        WHERE collection = $1 AND character = $2;
    """, collection, character)
    return row['price'] if row else None


async def clear_trades_table(conn: Connection):
    await conn.execute("TRUNCATE TABLE trades RESTART IDENTITY;")


async def get_last_market_id(conn: Connection, market: str) -> int | None:
    row = await conn.fetchrow("""
        SELECT last_id FROM last_market_id WHERE market = $1;
    """, market)
    return row['last_id'] if row else None


async def set_last_market_id(conn: Connection, market: str, new_id: int):
    await conn.execute("""
        INSERT INTO last_market_id (market, last_id)
        VALUES ($1, $2)
        ON CONFLICT (market) DO UPDATE SET last_id = EXCLUDED.last_id;
    """, market, new_id)


async def check_accordance(conn: Connection, collection, character, market):
    row = await conn.fetchrow("""
        SELECT 1 FROM trades
        WHERE collection = $1 AND character = $2 AND market = $3
        LIMIT 1;
    """, collection, character, market)
    return row is not None

# if __name__ == "__main__":
#     import asyncio

#     async def main():
#         conn = await init_db()
#         await clear_trades_table(conn)
#         await conn.close()

#     asyncio.run(main())