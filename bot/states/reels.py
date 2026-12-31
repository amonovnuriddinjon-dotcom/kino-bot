from aiogram.fsm.state import State, StatesGroup


class CommentaryEditState(StatesGroup):
    waiting_segment_text = State()
    waiting_plot_context = State()
