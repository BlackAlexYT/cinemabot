import aiosqlite


class Database:
    def __init__(self, path="database.db"):
        self.path = path

    async def init_db(self):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                             CREATE TABLE IF NOT EXISTS history
                             (
                                 id
                                 INTEGER
                                 PRIMARY
                                 KEY
                                 AUTOINCREMENT,
                                 user_id
                                 INTEGER,
                                 title
                                 TEXT,
                                 url
                                 TEXT
                             )
                             """)
            await db.execute("""
                             CREATE TABLE IF NOT EXISTS stats
                             (
                                 user_id
                                 INTEGER,
                                 title
                                 TEXT,
                                 url
                                 TEXT,
                                 count
                                 INTEGER
                                 DEFAULT
                                 1,
                                 UNIQUE
                             (
                                 user_id,
                                 title
                             )
                                 )
                             """)
            await db.commit()

    async def add_history(self, user_id: int, title: str, url: str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO history (user_id, title, url) VALUES (?, ?, ?)",
                (user_id, title, url)
            )
            await db.commit()

    async def get_history(self, user_id: int):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                    "SELECT title, url FROM history WHERE user_id = ? ORDER BY id DESC",
                    (user_id,)
            ) as cursor:
                return await cursor.fetchall()

    async def increment_stat(self, user_id: int, title: str, url: str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                             INSERT INTO stats (user_id, title, url, count)
                             VALUES (?, ?, ?, 1) ON CONFLICT(user_id, title) DO
                             UPDATE SET count = count + 1
                             """, (user_id, title, url))
            await db.commit()

    async def get_stats(self, user_id: int):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                    "SELECT title, url, count FROM stats WHERE user_id = ? ORDER BY count DESC",
                    (user_id,)
            ) as cursor:
                return await cursor.fetchall()
