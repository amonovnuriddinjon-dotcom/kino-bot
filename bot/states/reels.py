from aiogram.fsm.state import State, StatesGroup


class CommentaryEditState(StatesGroup):
    waiting_segment_text = State()
    waiting_plot_context = State()
    waiting_quality_comment = State()
