from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

def channel_continue() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Ha, davom etaman", callback_data="channel:begin")],
        [InlineKeyboardButton(text="❌ Yo'q", callback_data="channel:cancel")],
    ])

def bot_admin_ready() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Botni admin qildim", callback_data="channel:verify")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="channel:cancel")],
    ])

def channel_payment_admin(username: str) -> InlineKeyboardMarkup | None:
    if not username:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Admin bilan bog'lanish", url=f"https://t.me/{username.lstrip('@')}")]
    ])

def channel_admin_review(request_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"payment:approve:{request_id}")],
        [InlineKeyboardButton(text="❌ Rad etish", callback_data=f"payment:reject:{request_id}")],
    ])

def channel_stop(channel_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏹ To'xtatish", callback_data=f"channels:stop:{channel_id}")]
    ])

 
def channel_receipt_cancel() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="channel:cancel")]
    ])
