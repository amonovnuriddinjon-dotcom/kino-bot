from aiogram.fsm.state import State, StatesGroup


class AdPurchase(StatesGroup):
    material = State()
    confirm = State()
    receipt = State()
