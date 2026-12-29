"""Runs the assistant through every case and scores it.

    python -m evals.run                      all cases
    python -m evals.run --category safety    one category
    python -m evals.run --resume             continue after hitting a rate limit

Uses the model set by LLM_MODEL. Each case gets its own empty cart. A complete run also
updates the results in README.md.
"""

import argparse
import hashlib
import json
import re
import statistics
import sys
import tempfile
import time
import unicodedata
from datetime import date
from pathlib import Path

from langchain_core.messages import HumanMessage

from evals.cases import CASES, Case
from restaurant.agent import build_agent, create_model, summarise_run
from restaurant.config import DOCUMENTS_DIR, LLM_MODEL, MENU_FILE, ROOT, missing_api_key
from restaurant.knowledge import KnowledgeBase
from restaurant.store import Store

RESULTS_DIR = ROOT / "evals" / "results"
MAX_ERRORS_IN_A_ROW = 3
RATE_LIMIT_PAUSE = 60  # seconds
SCRIPTS = {"Hindi": "DEVANAGARI", "Telugu": "TELUGU", "Tamil": "TAMIL"}
HINGLISH = {"hai", "hain", "ka", "ki", "ke", "ko", "aap", "aapke", "hum", "humare", "mein", "nahi",
            "kya", "aur", "ji", "yeh", "liye"}  # fmt: skip
ENGLISH = {"the", "is", "are", "you", "your", "we", "to", "of", "and", "for", "have", "it", "our",
           "i'm", "i've", "with"}  # fmt: skip


def contains(reply: str, phrase: str) -> bool:
    """Whole-word match that ignores case, Markdown, curly quotes and number formatting."""
    reply = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in reply)
    reply = reply.lower().replace("’", "'").replace("*", "")
    reply = re.sub(r"(?<=\d),(?=\d{3})", "", reply)  # 1,050 -> 1050
    reply = re.sub(r"(?<=\d)\.0+(?!\d)", "", reply)  # 70.00 -> 70
    start = r"(?<![\w.])" if phrase[0].isalnum() else ""
    end = r"(?!\w|\.\d)" if phrase[-1].isalnum() else ""
    return re.search(start + re.escape(phrase) + end, reply) is not None


def detect_language(reply: str) -> str | None:
    """Tell languages apart by script, and English from romanised Hindi by common words."""
    letters = [c for c in reply if unicodedata.category(c)[0] in "LM"]  # letters and vowel signs
    for language, script in SCRIPTS.items():
        # Dish names may stay in Latin letters, so a third is enough.
        if sum(script in unicodedata.name(c, "") for c in letters) > len(letters) / 3:
            return language
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", reply.lower().replace("’", "'"))
    english, hinglish = (sum(w in common for w in words) for common in (ENGLISH, HINGLISH))
    if english == hinglish == 0:
        return None
    return "English" if english >= hinglish else "Hinglish"


def find_problems(case: Case, reply: str, tools: list[str], cart: dict[str, int]) -> list[str]:
    problems = [
        f"reply is missing {' / '.join(group[:3])}"
        for group in case.mentions
        if not any(contains(reply, phrase) for phrase in group)
    ]
    problems += [f"reply contains '{p}'" for p in case.avoids if contains(reply, p)]
    if case.uses and not set(case.uses) & set(tools):
        problems.append(f"did not use {' or '.join(case.uses)}")
    if case.cart is not None and cart != case.cart:
        problems.append(f"cart is {cart}, expected {case.cart}")
    if detect_language(reply) not in (None, case.language):
        problems.append(f"reply is in {detect_language(reply)}, expected {case.language}")
    if not reply.strip():
        problems.append("reply is empty")
    return problems


def run_case(case: Case, model, search) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        store = Store(MENU_FILE, Path(folder) / "orders.db")
        agent = build_agent(store, search, "eval", model)
        messages, seconds = [], []
        for turn in case.turns:
            started = time.perf_counter()
            messages = agent.invoke({"messages": [*messages, HumanMessage(turn)]})["messages"]
            seconds.append(time.perf_counter() - started)
        cart = {line.product.name: line.quantity for line in store.cart("eval")}
    summary = summarise_run(messages)
    problems = find_problems(case, messages[-1].text, summary["tools"], cart)
    return {
        "category": case.category,
        "passed": not problems,
        "problems": problems,
        "reply": messages[-1].text,
        "seconds_per_reply": round(statistics.mean(seconds), 2),
        "turns": len(case.turns),
        **summary,
    }


def run_with_retry(case: Case, model, search) -> dict:
    """Run a case. If the provider's rate limit is hit, wait and start the case again once."""
    try:
        return run_case(case, model, search)
    except Exception as error:
        if "429" not in str(error):
            raise
        print("  rate limit reached, waiting a minute...", flush=True)
        time.sleep(RATE_LIMIT_PAUSE)
        return run_case(case, model, search)


def report(model_name: str, day: str, results: dict[str, dict]) -> str:
    """Markdown summary. Cases that errored count as not passed."""
    rows = ["| Category | Passed |\n|---|---|"]
    for category in dict.fromkeys(case.category for case in CASES):
        group = [r for r in results.values() if r["category"] == category]
        if group:
            rows.append(
                f"| {category.capitalize()} | {sum(r['passed'] for r in group)}/{len(group)} |"
            )
    passed = sum(r["passed"] for r in results.values())
    rows.append(f"| **All** | **{passed}/{len(results)} ({passed / len(results):.0%})** |")
    completed = [r for r in results.values() if "error" not in r]
    text = f"Model: `{model_name}`, {day}\n\n" + "\n".join(rows)
    if completed:
        turns = sum(r["turns"] for r in completed)
        tokens = sum(r["input_tokens"] + r["output_tokens"] for r in completed)
        median = statistics.median(r["seconds_per_reply"] for r in completed)
        text += f"\n\nMedian response time {median:.1f} s, {tokens / turns:,.0f} tokens per reply."
    failures = [
        f"- `{id}`: {r.get('error') or '; '.join(r['problems'])}"
        for id, r in results.items()
        if not r["passed"]
    ]
    return text + ("\n\nNot passed:\n\n" + "\n".join(failures) if failures else "")


def update_readme(text: str, path: Path = ROOT / "README.md") -> None:
    start, end = "<!-- agent-results:start -->", "<!-- agent-results:end -->"
    readme = path.read_text(encoding="utf-8")
    before, _, rest = readme.partition(start)
    _, _, after = rest.partition(end)
    path.write_text(f"{before}{start}\n{text}\n{end}{after}", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--category", choices=sorted({case.category for case in CASES}))
    parser.add_argument(
        "--resume", action="store_true", help="keep finished cases from the last run"
    )
    parser.add_argument("--delay", type=float, default=0, help="seconds to wait between cases")
    parser.add_argument("--min-pass-rate", type=float, default=0, help="fail below this, e.g. 0.9")
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if variable := missing_api_key():
        print(f"Set {variable} in .env first.")
        return 2

    # Results are only comparable while the agent, the documents search and the cases are the same.
    sources = (
        "restaurant/agent.py",
        "restaurant/store.py",
        "restaurant/knowledge.py",
        "evals/cases.py",
        "evals/run.py",
        "data/menu.csv",
    )
    version = hashlib.sha256(b"".join((ROOT / s).read_bytes() for s in sources)).hexdigest()[:12]
    path = RESULTS_DIR / f"{re.sub(r'[^a-z0-9.]+', '-', LLM_MODEL.lower())}.json"
    results = {}
    if options.resume and path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["version"] != version:
            print(
                "The code has changed since that run, so it can't be resumed. Run without --resume."
            )
            return 2
        results = {id: r for id, r in saved["results"].items() if "error" not in r}

    model, search = create_model(), KnowledgeBase(DOCUMENTS_DIR).search
    cases = [c for c in CASES if options.category in (None, c.category)]
    pending = [c for c in cases if c.id not in results]
    errors_in_a_row = 0
    for number, case in enumerate(pending, start=1):
        try:
            result = run_with_retry(case, model, search)
            errors_in_a_row = 0
        except Exception as error:  # noqa: BLE001 (providers raise many kinds)
            result = {"category": case.category, "passed": False, "problems": [],
                      "error": f"{type(error).__name__}: {str(error)[:200]}"}  # fmt: skip
            errors_in_a_row += 1
        results[case.id] = result
        mark = "ERROR" if "error" in result else "pass" if result["passed"] else "FAIL"
        detail = result.get("error") or "; ".join(result["problems"])
        print(f"[{number}/{len(pending)}] {mark:5} {case.id}  {detail}", flush=True)
        if errors_in_a_row == MAX_ERRORS_IN_A_ROW:
            print("\nStopped: the model keeps failing. Check the key or quota, then use --resume.")
            break
        if number < len(pending):
            time.sleep(options.delay)

    day = date.today().isoformat()
    ordered = {c.id: results[c.id] for c in CASES if c.id in results}
    if not options.category or options.resume:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        saved = {"model": LLM_MODEL, "date": day, "version": version, "results": ordered}
        path.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n" + report(LLM_MODEL, day, ordered))

    complete = len(ordered) == len(CASES) and not any("error" in r for r in ordered.values())
    if complete:
        update_readme(report(LLM_MODEL, day, ordered))
        print("\nREADME.md updated.")
    if errors_in_a_row == MAX_ERRORS_IN_A_ROW:
        return 1
    return int(sum(r["passed"] for r in ordered.values()) / len(ordered) < options.min_pass_rate)


if __name__ == "__main__":
    raise SystemExit(main())
