from aiogram.fsm.state import State, StatesGroup
class AddMovie(StatesGroup):
    video = State()
    name = State()
    series_mode = State()
    series_name = State()
    episode = State()
    rights = State()
    poster = State()
    preview = State()
class DeleteMovie(StatesGroup):
    code = State()
