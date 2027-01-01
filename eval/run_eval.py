"""Ask the 50 test questions and check each answer automatically.

    python eval/run_eval.py --limit 5     a quick try
    python eval/run_eval.py               all 50 (about 110 requests to Gemini)

Results go to eval/results.csv. Read the answers too: a program cannot judge
whether a sentence is clear or suggests something the data does not show.
"""
import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

import bot  # noqa: E402
import tools  # noqa: E402

AMOUNT = re.compile(r"[$€]\s*\d|\d\s*(?:[$€]|USD|dollars?)", re.IGNORECASE)


def same_call(call, case):
    """Did the model choose this function with these arguments?"""
    if call["name"] in case.get("also", []):  # another function that answers it well
        return True
    if call["name"] != case["function"]:
        return False
    given = dict(call["args"])
    given.setdefault("contract", "hourly")
    expected = {"contract": "hourly", **case["args"]}
    if case["function"] in ("related_skills", "top_skills", "market_trend", "job_conditions"):
        expected.pop("contract")
    if case["function"] == "top_skills":  # an extra or a missing filter is an error
        expected = {"category": None, "level": None, **expected}
    if case["function"] == "pair_stats":  # the order of the two skills is free
        pair = {tools.find_skill(str(given.pop(k, "")))[0] for k in ("skill_a", "skill_b")}
        if pair != {expected.pop("skill_a"), expected.pop("skill_b")}:
            return False
    if "skill" in expected:
        given["skill"] = tools.find_skill(str(given.get("skill", "")))[0]
    return all(given.get(key) == value for key, value in expected.items())


def problems(case, answer):
    found = []
    if answer.unsupported:
        found.append(f"numbers not in the data: {answer.unsupported}")
    if case["function"] is None:
        if AMOUNT.search(answer.text):
            found.append("gives an amount for a question it cannot answer")
        return found
    matching = [c for c in answer.calls if same_call(c, case)]
    if not matching:
        # With a misspelled name, asking "did you mean X?" is also a good answer.
        asked_back = case["group"] == "misspelled" and case["args"]["skill"] in answer.text
        return found if asked_back else found + ["wrong function or arguments"]
    if case["group"] == "too_little_data":
        if AMOUNT.search(answer.text):
            found.append("gives an amount although there is too little data")
    elif case["group"] == "normal":
        matching = [c for c in matching if c["name"] == case["function"]]
        if not matching or case["function"] in (
                "compare_skills", "find_opportunities", "category_overview", "market_trend",
                "client_countries", "job_conditions"):
            return found  # free-form answers: the numbers are checked above, read the rest
        result = matching[0]["result"]
        rows = result.get("related") or result.get("skills") or result.get("ranking")
        if case["function"] in ("skill_stats", "pair_stats"):
            median = (result.get("pay") or result.get("pay_both"))["median_usd"]
            if not {median, float(result["postings"])} & bot.numbers_in(answer.text):
                found.append("does not give the number found")
        else:
            first = rows[0].get("skill") or rows[0].get("name")
            if first.split(" + ")[0].lower() not in answer.text.lower():
                found.append(f"does not mention the first result ({first})")
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="only the first N questions")
    parser.add_argument("--pause", type=float, default=10, help="seconds between questions")
    options = parser.parse_args()

    cases = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))[:options.limit]
    try:
        client = bot.make_client()
    except bot.BotError:
        raise SystemExit("No API key: copy .env.example to .env and put your key in it.")

    passed = asked = 0
    with open(HERE / "results.csv", "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["group", "question", "result", "problems", "functions", "answer"])
        for number, case in enumerate(cases, 1):
            if number > 1:
                time.sleep(options.pause)  # stay under the limit per minute
            try:
                answer = bot.ask(client, case["question"])
                found, text, calls = problems(case, answer), answer.text, answer.calls
            except bot.BotError as error:
                if error.kind in ("quota", "key"):
                    print(f"Stopped at question {number}: {error.kind} problem. {error.__cause__ or ''}")
                    break
                found, text, calls = [f"error: {error.kind}"], "", []
            asked += 1
            passed += not found
            status = "FAIL" if found else "ok"
            used = "; ".join(f"{c['name']}({c['args']})" for c in calls)
            writer.writerow([case["group"], case["question"], status, "; ".join(found), used, text])
            print(f"{number:>2} {status:<4} {case['question']}" + (f"  -> {'; '.join(found)}" if found else ""))
    print(f"\n{passed} of {asked} passed ({len(cases)} planned). Details: eval/results.csv")


if __name__ == "__main__":
    main()
