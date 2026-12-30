from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

def add_movie_series_mode():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎬 Yakka kino", callback_data="addmovie:single")],
        [InlineKeyboardButton(text="📺 Serial", callback_data="addmovie:series")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="addmovie:cancel")]])

def rights_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌍 Public domain", callback_data="addmovie:rights:public_domain")],
        [InlineKeyboardButton(text="📄 Litsenziya", callback_data="addmovie:rights:licensed")],
        [InlineKeyboardButton(text="✍️ O'z kontentim", callback_data="addmovie:rights:own_content")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="addmovie:cancel")]])

def poster_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Rasm o'tkazib yuborish", callback_data="addmovie:no_poster")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="addmovie:cancel")]])

def preview_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Tasdiqlash va joylash", callback_data="addmovie:confirm")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="addmovie:cancel")]])

def movie_post_keyboard(bot_username: str, code: int):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="▶️ Kinoni ko'rish", url=f"https://t.me/{bot_username}?start={code}")]])

def delete_keyboard(code: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Ha, o'chirilsin", callback_data=f"delmovie:confirm:{code}")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="addmovie:cancel")]])

def next_episode_keyboard(code: int):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="▶️ Keyingi qism", callback_data=f"movie:next:{code}")]])


def cancel_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Bekor qilish", callback_data="addmovie:cancel")
    ]])
