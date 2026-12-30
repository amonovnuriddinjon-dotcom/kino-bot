from aiogram.fsm.state import State, StatesGroup
class SubscriptionPurchase(StatesGroup):
    receipt = State()
