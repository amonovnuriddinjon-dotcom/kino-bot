import io
import json

from reels.story import (
    contains_banned_phrase,
    parse_story_analysis,
    pick_best_candidate,
)
from reels.wikipedia import extract_plot_section, fetch_plot_synopsis


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_wikipedia_plot_section_extraction():
    wikitext = (
        "Intro\n== Plot ==\n"
        "A father raises seven children because the world allows only one child per family. "
        "He hides them from the government and the danger grows every day as inspectors arrive.\n"
        "== Cast ==\nSomeone\n"
    )
    plot = extract_plot_section(wikitext)
    assert "seven children" in plot
    assert "Cast" not in plot
    assert extract_plot_section("== Syujet ==\n" + ("Ota bolalarni yashiradi. " * 8) + "\n== Rollar ==\n")


def test_wikipedia_fetch_uses_mocked_http():
    calls = []

    def opener(request, timeout=20):
        calls.append(request.full_url)
        if "list=search" in request.full_url:
            return _FakeResponse({"query": {"search": [{"title": "What Happened to Monday"}]}})
        return _FakeResponse({
            "parse": {
                "wikitext": {
                    "*": "== Plot ==\n"
                    "A father raises seven children, but the government allows only one child per family, "
                        "so he has to hide them from inspectors who come to the house. 2017 film.\n== Cast ==\nA\n"
                }
            }
        })

    found = fetch_plot_synopsis("What Happened to Monday 2017", opener=opener)
    assert found["page"] == "What Happened to Monday"
    assert "seven children" in found["plot"]
    assert calls


def test_story_json_parsing_and_validation():
    data = {
        "premise": "Har oilaga faqat bitta bola ruxsat.",
        "protagonists": [{"name": "Terrence", "identity": "yetti egizakning otasi"}],
        "goal": "Bolalarni yashirish",
        "obstacle": "Hukumat nazorati",
        "stakes": "Bolalar olib ketiladi",
        "beats": [
            {"summary": "Ota qoidani biladi", "scenes": [{"start": 10, "end": 14}]},
            {"summary": "Bolalar yashirinadi", "scenes": [{"start": 20, "end": 24}]},
            {"summary": "Nazorat kuchayadi", "scenes": [{"start": 40, "end": 44}]},
            {"summary": "Sir ochiladi", "scenes": [{"start": 70, "end": 74}]},
        ],
    }
    parsed = parse_story_analysis(data, 120)
    assert parsed["premise"].startswith("Har oilaga")
    assert len(parsed["beats"]) == 4
    try:
        parse_story_analysis({"premise": "x"}, 120)
        raise AssertionError("validation should fail")
    except ValueError:
        pass


def test_banned_phrase_filter():
    assert contains_banned_phrase("Kadrda qahramon yuguradi")
    assert contains_banned_phrase("Biz ko'ramiz, u qo'rqadi")
    assert not contains_banned_phrase("Ota bolalarni yashirishga majbur bo'ldi.")


def test_candidate_selection_picks_highest_score():
    winner = pick_best_candidate([
        {"matn": "bir", "score": 6.5},
        {"matn": "ikki", "score": 8.4},
        {"matn": "uch", "score": 7.1},
    ])
    assert winner["matn"] == "ikki"
