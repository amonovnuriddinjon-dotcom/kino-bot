from aiogram.fsm.state import State, StatesGroup


class UserBroadcast(StatesGroup):
    preview = State()
