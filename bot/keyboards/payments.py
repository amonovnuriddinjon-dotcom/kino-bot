from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

def subscription_plans():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="1 hafta — 20 000 so'm", callback_data="sub:plan:week")],
        [InlineKeyboardButton(text="1 oy — 30 000 so'm", callback_data="sub:plan:month")],
    ])

def payment_review(payment_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"payment:approve:{payment_id}")],
        [InlineKeyboardButton(text="❌ Rad etish", callback_data=f"payment:reject:{payment_id}")],
    ])

def admin_contact(username: str):
    if username:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👤 Admin bilan bog'lanish", url=f"https://t.me/{username.lstrip('@')}")]
        ])
    return None
