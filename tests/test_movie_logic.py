from bot.services.movies import parse_movie_code


def test_parse_movie_code_accepts_integer_and_leading_zeroes():
    assert parse_movie_code("7") == 7
    assert parse_movie_code("007") == 7
    assert parse_movie_code(" 42 ") == 42


def test_parse_movie_code_rejects_non_numeric_values():
    assert parse_movie_code("abc") is None
    assert parse_movie_code("7.2") is None
    assert parse_movie_code("-1") is None
    assert parse_movie_code("") is None
