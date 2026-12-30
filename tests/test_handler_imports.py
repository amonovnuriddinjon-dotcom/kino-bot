def test_payment_and_bot_handlers_import():
    from bot.handlers import channels, movies, payments, start
    assert movies.router is not None
    assert payments.router is not None
    assert start.router is not None
    assert channels.router is not None
