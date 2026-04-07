import os
import asyncio
from aiogram import Bot, Dispatcher, types, F, BaseMiddleware
from aiogram.filters import Command
from urllib.parse import quote
from bs4 import BeautifulSoup
from database import Database
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

import aiohttp
from fake_useragent import UserAgent

from loguru import logger
from typing import Any

os.makedirs("resources", exist_ok=True)
os.makedirs("logs", exist_ok=True)

logger.add("logs/messages.log", format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}", rotation="10 MB",
           compression="zip")

bot = Bot(token=os.environ['BOT_TOKEN'])
hdrezka_site = 'https://hello-rezka.tv/'
proxy_url = 'http://user288503:ef2bp9@2.56.113.240:8890'
btn_history = KeyboardButton(text='📜 История')
btn_stats = KeyboardButton(text='📊 Статистика')
btn_help = KeyboardButton(text='🆘 Помощь')
main_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [btn_history, btn_stats],
        [btn_help]
    ],
    resize_keyboard=True,
    input_field_placeholder="Напиши название фильма..."
)

dp = Dispatcher()
db = Database('resources/database.db')

ua = UserAgent()

headers = {
    "User-Agent": ua.random,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.google.com/",
}


class LoggingMiddleware(BaseMiddleware):
    async def __call__(
            self,
            handler,
            event,
            data
    ) -> Any:
        user = event.from_user
        user_info = f"ID:{user.id} | @{user.username or 'NoUser'} | {user.full_name}"
        text = event.text or event.caption or f"<{event.content_type}>"
        logger.info(f"👤 {user_info} ➡️ ✉️: {text}")
        return await handler(event, data)


dp.message.middleware(LoggingMiddleware())


def parse_html(html_content):
    soup = BeautifulSoup(html_content, "lxml")
    movie_items = soup.find_all("div", class_="b-content__inline_item")

    results = []
    for item in movie_items:
        link_block = item.find("div", class_="b-content__inline_item-link")
        if not link_block:
            continue

        a_tag = link_block.find("a")
        url = a_tag.get("href")

        results.append(url)
    return results


async def get_html(search_url, session: aiohttp.ClientSession):
    async with session.get(search_url, headers=headers, proxy=proxy_url) as resp:
        resp_text = await resp.text()
        return resp_text


async def get_movies(text, session: aiohttp.ClientSession):
    html = await get_html(hdrezka_site + 'search/?do=search&subaction=search&q=' + quote(text), session)
    possible_movies = parse_html(html)
    return possible_movies[0] if possible_movies else None


def parse_movie_page(html_content):
    soup = BeautifulSoup(html_content, "lxml")
    title_block = soup.find("div", class_="b-post__title")
    title = title_block.find("h1").text.strip()

    poster_block = soup.find("div", class_="b-sidecover")
    poster_url = None
    if poster_block:
        img = poster_block.find("img")
        if img:
            poster_url = img.get("src")

    desc_block = soup.find("div", class_="b-post__description_text")
    description = desc_block.text.strip() if desc_block else "Описание отсутствует"

    ratings = {
        "imdb": None,
        "kp": None
    }

    imdb_span = soup.find("span", class_="b-post__info_rates imdb")
    if imdb_span:
        val = imdb_span.find("span", class_="bold")
        if val:
            ratings["imdb"] = val.text.strip()

    kp_span = soup.find("span", class_="b-post__info_rates kp")
    if kp_span:
        val = kp_span.find("span", class_="bold")
        if val:
            ratings["kp"] = val.text.strip()

    return {
        "title": title,
        "poster": poster_url,
        "ratings": ratings,
        "description": description
    }


async def movie_information(movie_url, session: aiohttp.ClientSession) -> dict[str, str | dict[str, str]]:
    html = await get_html(movie_url, session)
    result = parse_movie_page(html)
    result['url'] = movie_url

    return result


def cut_message(text: str, length: int):
    if len(text) > length - 3:
        return text[:length - 3] + '...'
    return text


@dp.message(Command(commands=['start']))
async def send_welcome(message: types.Message):
    await message.reply("👋 <b>Привет! Я CinemaBot!</b> 🤖\n\n"
                        "🎥 Я помогу тебе найти фильмы и сериалы\n"
                        "ℹ️ Нажми /help, чтобы увидеть список команд", parse_mode="HTML", reply_markup=main_keyboard)
    await message.reply_sticker(sticker='CAACAgIAAxkBAAN9aUF6sVp576paBdNsrLpNdrMnrcUAAtprAALgo4IHhikBTzBSPXE2BA')


@dp.message(F.text.in_({'/help', '🆘 Помощь'}))
async def send_help(message: types.Message):
    await message.reply(
        "🆘 <b>Помощь:</b>\n\n"
        "🔎 <b>Поиск:</b> Просто отправь мне название фильма.\n"
        "📜 /history — история твоих запросов\n"
        "📊 /stats — статистика поиска",
        parse_mode="HTML",
        reply_markup=main_keyboard
    )
    await message.reply_sticker(sticker='CAACAgIAAxkBAAOIaUF7AAEDptvn8vfnGW0L59AdVvSNAAIzFAACRWCQSsmtiWmbUzGaNgQ')


@dp.message(F.text.in_({'/history', '📜 История'}))
async def send_history(message: types.Message):
    user_id: int = message.from_user.id  # pyrefly: ignore
    result = await db.get_history(user_id)
    if result:
        answer = '📜 <b>История поиска:</b>\n\n'
        for number, movie_info in enumerate(result):
            answer += f"{number + 1}. 🎬 {movie_info[0]} — {movie_info[1]}\n"

        await message.reply(cut_message(answer, 4096), parse_mode="HTML")
    else:
        await message.reply(text='🕸 История пуста (пока?)')
        await message.reply_sticker(sticker='CAACAgIAAxkBAAOpaUF8vhDeLKazaK9-ZM3bwDnTDwEAApFEAAKdpclLIIJRxgzANLQ2BA')


@dp.message(F.text.in_({'/stats', '📊 Статистика'}))
async def send_stats(message: types.Message):
    user_id: int = message.from_user.id  # pyrefly: ignore
    result = await db.get_stats(user_id)
    if result:
        result = sorted(result, key=lambda x: x[2], reverse=True)
        answer = '🏆 <b>Топ фильмов по поиску:</b>\n\n'
        for movie, link, count in result:
            answer += f"🔥 {movie} — {count} раз(а)\n"

        await message.reply(cut_message(answer, 4096), parse_mode="HTML")
    else:
        await message.reply(text='📉 Статистика пуста (пока?)')
        await message.reply_sticker(sticker='CAACAgIAAxkBAAOpaUF8vhDeLKazaK9-ZM3bwDnTDwEAApFEAAKdpclLIIJRxgzANLQ2BA')


@dp.message()
async def response(message: types.Message, session: aiohttp.ClientSession):
    user_id: int = message.from_user.id  # pyrefly: ignore
    result = await get_movies(message.text, session)
    if result:
        result: dict[str, str | dict[str, str]] = await movie_information(result, session)
        if result:
            answer = (f"🎬 Фильм: {result['title']}\n"
                      f"🔗 Ссылка: {result['url']}\n"
                      f"📊 Рейтинги: IMDb: {result['ratings']['imdb']}, "  # pyrefly: ignore
                      f"KP: {result['ratings']['kp']}\n"  # pyrefly: ignore
                      f"Описание: {result['description']}...")
            if 'poster' in result:
                await message.reply_photo(
                    photo=result['poster'],  # pyrefly: ignore
                    caption=cut_message(answer, 1024),
                    parse_mode='HTML'
                )
            else:
                await message.reply(cut_message(answer, 4096), parse_mode='HTML')

            await db.add_history(user_id, result['title'], result['url'])  # pyrefly: ignore
            await db.increment_stat(user_id, result['title'], result['url'])  # pyrefly: ignore
        else:
            await message.reply("🤷‍♂️ Фильм вроде найден, но информацию загрузить не удалось...")
            await message.reply_sticker(
                sticker='CAACAgIAAxkBAAOlaUF8Y1aTw7PCzDFqjKFLnREHPd4AAt1fAAIC9FlLWRlMcnTGUsI2BA')

    else:
        await message.reply("😔 Фильм не найден, пупупу...")
        await message.reply_sticker(sticker='CAACAgIAAxkBAAOlaUF8Y1aTw7PCzDFqjKFLnREHPd4AAt1fAAIC9FlLWRlMcnTGUsI2BA')


async def main():
    await db.init_db()

    async with aiohttp.ClientSession() as session:
        await dp.start_polling(bot, session=session)


if __name__ == '__main__':
    asyncio.run(main())
