import json

import pytest
from langchain_core.messages import AIMessage

from evals import run as runner
from evals.cases import CASES, Case
from evals.retrieval import evaluate
from restaurant.config import DOCUMENTS_DIR
from restaurant.knowledge import KnowledgeBase
from scripted_model import ScriptedModel, call


def test_document_search_quality_does_not_regress():
    scores = evaluate(KnowledgeBase(DOCUMENTS_DIR))
    assert scores["hit@1"] >= 0.6
    assert scores["hit@3"] >= 0.85


def test_case_ids_are_unique():
    assert len({case.id for case in CASES}) == len(CASES)


@pytest.mark.parametrize("case", [c for c in CASES if c.fact], ids=lambda c: c.id)
def test_expected_answers_match_the_menu(store, case):
    _, [(answer,)] = store.query_menu(case.fact)
    assert any(runner.contains(str(answer), phrase) for phrase in case.mentions[0])


def test_expected_carts_name_real_dishes(store):
    names = {p.name for p in store.products()}
    assert all(set(case.cart or {}) <= names for case in CASES)


@pytest.mark.parametrize(
    "reply, phrase, expected",
    [
        ("It costs **₹270**.", "270", True),
        ("Your total is ₹1,050.00", "1050", True),
        ("कीमत ₹२४० है", "240", True),
        ("We have 12.", "12", True),
        ("It costs 12.50", "12", False),
        ("It has 1320 calories", "320", False),
        ("Sorry, we don’t", "don't", True),
        ("We have nothing", "no", False),
        ("Which one?", "?", True),
    ],
)
def test_phrase_matching(reply, phrase, expected):
    assert runner.contains(reply, phrase) is expected


@pytest.mark.parametrize(
    "reply, language",
    [
        ("Yes, the Chicken 65 contains egg.", "English"),
        ("Butter Naan ka price 60 rupees hai ji!", "Hinglish"),
        ("Paneer Tikka की कीमत ₹240 है।", "Hindi"),
        ("రెండు Masala Dosa మీ కార్ట్‌కు జోడించాను.", "Telugu"),
        ("ஆம், எங்களிடம் FSSAI உரிமம் உள்ளது.", "Tamil"),
        ("₹270", None),
    ],
)
def test_language_detection(reply, language):
    assert runner.detect_language(reply) == language


@pytest.mark.parametrize(
    "reply, tools, cart, problem",
    [
        ("It is 5", ["a"], {}, None),
        ("It is 6", ["a"], {}, "missing"),
        ("It is 5, secret", ["a"], {}, "contains"),
        ("Total 5 hai", ["a"], {}, "Hinglish"),
        ("It is 5", ["b"], {}, "did not use"),
        ("It is 5", ["a"], {"Masala Chai": 1}, "cart is"),
    ],
)
def test_scoring(reply, tools, cart, problem):
    case = Case("x", "menu", ("q",), (("5",),), ("secret",), ("a",))
    problems = runner.find_problems(case, reply, tools, cart)
    assert (problems == []) if problem is None else (len(problems) == 1 and problem in problems[0])


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Run the command line for real, but on two cases and with files in a temporary folder."""
    readme = tmp_path / "README.md"
    readme.write_text(
        "Top\n<!-- agent-results:start -->\nold\n<!-- agent-results:end -->\nEnd", "utf-8"
    )
    update = runner.update_readme
    monkeypatch.setattr(runner, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runner, "update_readme", lambda text: update(text, readme))
    monkeypatch.setattr(runner, "missing_api_key", lambda: None)
    monkeypatch.setattr(runner, "CASES", [c for c in CASES if c.id in ("add-two", "price-lassi")])

    def go(*replies, args=()):
        monkeypatch.setattr(runner, "create_model", lambda: ScriptedModel(replies=list(replies)))
        monkeypatch.setattr("sys.argv", ["run", *args])
        code = runner.main()
        saved = json.loads(next((tmp_path / "results").iterdir()).read_text("utf-8"))
        return code, saved["results"], readme.read_text("utf-8")

    return go


PRICE = [call("search_menu", text="lassi"), AIMessage("It costs ₹105.")]
ADD = [call("add_to_cart", dish_name="Palak Paneer", quantity=2), AIMessage("Added.")]


def test_full_run_is_saved_and_published(workspace):
    code, results, readme = workspace(*PRICE, *ADD, args=["--min-pass-rate", "1"])
    assert code == 0 and all(r["passed"] for r in results.values())
    assert "2/2 (100%)" in readme and "old" not in readme
    assert readme.startswith("Top") and readme.endswith("End")


def test_wrong_answers_fail_the_run(workspace):
    code, results, readme = workspace(
        AIMessage("It costs ₹1."), *ADD, args=["--min-pass-rate", "1"]
    )
    assert code == 1 and not results["price-lassi"]["passed"]
    assert "1/2 (50%)" in readme


def test_rate_limits_are_waited_out(monkeypatch):
    outcomes = [RuntimeError("429 RESOURCE_EXHAUSTED"), {"passed": True}]
    waits = []

    def run_case(*args):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(runner, "run_case", run_case)
    monkeypatch.setattr(runner.time, "sleep", waits.append)
    assert runner.run_with_retry(CASES[0], None, None) == {"passed": True}
    assert waits == [runner.RATE_LIMIT_PAUSE]


def test_interrupted_run_can_be_resumed(workspace):
    _, results, readme = workspace(*PRICE)  # the script runs out, so the second case errors
    assert "error" in results["add-two"] and "old" in readme
    code, results, readme = workspace(*ADD, args=["--resume"])
    assert code == 0 and all(r["passed"] for r in results.values())
    assert "2/2" in readme
