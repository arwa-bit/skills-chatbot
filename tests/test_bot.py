"""Check the chatbot's own logic without calling Gemini."""
from types import SimpleNamespace

import pytest
from google.genai import errors, types

import bot


class FakeClient:
    """Replies with prepared contents and remembers what it was sent."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []
        self.models = SimpleNamespace(generate_content=self.generate)

    def generate(self, model, contents, config):
        self.sent.append(list(contents))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(candidates=[SimpleNamespace(content=reply)])


def says(text):
    return types.Content(role="model", parts=[types.Part(text=text)])


def calls(name, **args):
    return types.Content(role="model", parts=[
        types.Part(function_call=types.FunctionCall(id="1", name=name, args=args))])


def test_runs_the_function_then_answers():
    request = calls("skill_stats", skill="Python")
    client = FakeClient(request, says("383 offres, 48 $ (n = 186)."))
    answer = bot.ask(client, "Python ?")
    assert answer.calls[0]["result"]["postings"] == 383
    assert answer.unsupported == []
    assert client.sent[1][1] is request  # the model's message goes back unchanged
    assert client.sent[1][2].parts[0].function_response.response["postings"] == 383


def test_flags_an_invented_number():
    client = FakeClient(calls("skill_stats", skill="Python"), says("Python pays $95."))
    assert bot.ask(client, "Python?").unsupported == [95]


@pytest.mark.parametrize("text", ["1,772 postings", "1 772 offres", "1\u202f772 offres", "1772"])
def test_reads_thousands(text):
    assert bot.numbers_in(text) == {1772}


def test_reads_decimals():
    assert bot.numbers_in("24,5 % et $27.00") == {24.5, 27}


def test_bad_requests_become_messages():
    assert "error" in bot.run_function("delete_everything", {})
    assert "error" in bot.run_function("skill_stats", {"wrong": 1})
    assert len(bot.run_function("top_skills", {"limit": 500})["skills"]) == 15


@pytest.mark.parametrize("code, kind", [(429, "quota"), (403, "key"), (503, "busy"), (404, "unknown")])
def test_api_errors_have_a_kind(code, kind):
    client = FakeClient(errors.APIError(code, {"error": {"message": "x", "status": "y"}}))
    with pytest.raises(bot.BotError) as error:
        bot.ask(client, "Python?")
    assert error.value.kind == kind


def test_endless_function_calls_stop():
    client = FakeClient(*[calls("top_skills")] * bot.MAX_ROUNDS)
    with pytest.raises(bot.BotError):
        bot.ask(client, "Python?")


def test_every_function_is_declared_with_its_real_arguments():
    import inspect
    for declaration in bot.DECLARATIONS:
        real = set(inspect.signature(bot.FUNCTIONS[declaration.name]).parameters)
        assert set(declaration.parameters.properties) == real, declaration.name


def test_charts_and_follow_ups_exist_for_every_function():
    import charts
    examples = {
        "skill_stats": {"skill": "Python"}, "pair_stats": {"skill_a": "Sales", "skill_b": "Cold Calling"},
        "related_skills": {"skill": "Python"}, "top_skills": {"level": "entry"},
        "best_paid": {"what": "pairs"}, "compare_skills": {"names": ["Python", "SQL"]},
        "find_opportunities": {"min_entry_pct": 15}, "category_overview": {"category": "Legal"},
        "market_trend": {}, "client_countries": {"category": "Web, Mobile & Software Dev"},
        "job_conditions": {},
    }
    assert set(examples) == set(bot.FUNCTIONS)
    for name, args in examples.items():
        call = {"name": name, "args": args, "result": bot.run_function(name, args)}
        assert charts.charts_for(call), name
        assert charts.follow_ups([call]), name


def test_connection_problem_is_reported():
    with pytest.raises(bot.BotError) as error:
        bot.ask(FakeClient(ConnectionError("no internet")), "Python?")
    assert error.value.kind == "busy"
