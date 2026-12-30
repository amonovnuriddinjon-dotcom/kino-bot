from aiogram.fsm.state import State, StatesGroup

class ChannelPurchase(StatesGroup):
    chat = State()
    confirm_admin = State()
    receipt = State()
