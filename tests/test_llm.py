import json

import pandas as pd
import pytest

from src.days import half_hours
from src.llm import build_prompt, choose_schedule, parse_reply, remember


def reply(charge, discharge):
    return json.dumps({"charge": charge, "discharge": discharge, "reason": "cheap then expensive"})


def test_reads_a_good_reply():
    # Slots are numbered from 1, so slot 1 is the first half-hour.
    assert parse_reply(reply([1, 2], [5, 6]), 6) == [1, 1, 0, 0, -1, -1]


def test_choosing_not_to_trade_is_allowed():
    assert parse_reply(reply([], []), 6) == [0] * 6


@pytest.mark.parametrize(
    "bad_reply",
    [
        "Sure! I would charge overnight.",
        "",
        "[1, 2]",
        '{"charge": [1]}',
        '{"charge": 1, "discharge": 5}',
        reply(["02:00"], ["17:00"]),
        reply([0], [5]),  # slot 0 does not exist
        reply([1], [7]),  # nor does slot 7 of 6
        reply([1, 1], [5, 6]),  # same slot twice
        reply([1], [1]),  # both at once
        reply([5], [1]),  # sells before it buys
        reply([1, 2], [5]),  # ends the day with energy left
        reply([1, 2, 3, 4, 5], [6]),  # more than the battery holds
    ],
)
def test_rejects_a_bad_reply(bad_reply):
    with pytest.raises(ValueError):
        parse_reply(bad_reply, 6)


class FakeLLM:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def test_a_good_reply_needs_only_one_question():
    llm = FakeLLM(reply([1], [6]))
    assert choose_schedule(llm, "prompt", 6) == ([1, 0, 0, 0, 0, -1], False)
    assert len(llm.prompts) == 1


def test_after_a_bad_reply_it_says_why_and_asks_once_more():
    llm = FakeLLM(reply([5], [1]), reply([1], [6]))
    assert choose_schedule(llm, "prompt", 6) == ([1, 0, 0, 0, 0, -1], False)
    assert "empty" in llm.prompts[1]


def test_two_bad_replies_mean_no_trade_and_a_failure():
    llm = FakeLLM("nonsense", "more nonsense")
    assert choose_schedule(llm, "prompt", 6) == ([0] * 6, True)


def test_a_broken_connection_is_not_counted_as_a_bad_reply():
    def offline(prompt):
        raise ConnectionError

    with pytest.raises(ConnectionError):
        choose_schedule(offline, "prompt", 6)


def test_saved_replies_are_reused(tmp_path):
    path = tmp_path / "replies.jsonl"
    first = remember(FakeLLM("one", "two"), path, "model-a")
    assert [first("p1"), first("p2"), first("p1")] == ["one", "two", "one"]

    # Later runs use the file, but a different model must be asked again.
    assert remember(FakeLLM(), path, "model-a")("p2") == "two"
    assert remember(FakeLLM("three"), path, "model-b")("p1") == "three"


def test_prompt_has_every_half_hour_but_not_the_date_or_actual_price():
    times = half_hours("2026-12-07")
    inputs = pd.DataFrame(
        {name: 11.0 for name in ["demand", "wind", "solar", "auction", "latest_price", "week_average", "ml_forecast"]},
        index=times,
    )
    inputs["price"] = 98765.0

    prompt = build_prompt(inputs)

    assert "Monday in December" in prompt
    assert "\n1,00:00," in prompt
    assert "\n48,23:30," in prompt
    assert "2026" not in prompt
    assert "98765" not in prompt


def test_asks_the_local_model_for_a_reply_in_the_right_format(monkeypatch):
    import requests

    from src import llm

    sent = {}

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": '{"charge": [], "discharge": [], "reason": "flat"}'}}

    def post(url, json, timeout):
        sent.update(url=url, body=json)
        return Reply()

    monkeypatch.setattr(requests, "post", post)

    assert llm.ask_ollama("gemma4:12b", "prompt") == '{"charge": [], "discharge": [], "reason": "flat"}'
    assert sent["url"] == "http://localhost:11434/api/chat"
    assert sent["body"]["model"] == "gemma4:12b"
    assert sent["body"]["format"] == llm.REPLY_FORMAT
    assert sent["body"]["messages"] == [{"role": "user", "content": "prompt"}]
    assert sent["body"]["think"] is False  # otherwise it thinks until it runs out of room


def test_each_model_is_only_tested_after_its_training_data_ends():
    from src.llm import LLMS

    assert LLMS["gemma"]["first_day"] == "2025-12-16"  # training data ends January 2025
    assert LLMS["gemini"]["first_day"] == "2026-04-01"  # training data ends March 2026


def test_run_records_each_half_hour_and_whether_it_needed_a_retry():
    from src import db
    from src.llm import run

    conn = db.connect(":memory:")
    days = {
        "2026-12-07": pd.Series(80.0, index=half_hours("2026-12-07")),
        "2026-12-08": pd.Series(80.0, index=half_hours("2026-12-08")),
    }
    llm = FakeLLM(reply([1], [48]), reply([48], [1]), reply([2], [3]))

    table = run(conn, days, llm)

    assert len(table) == 96
    assert list(table.columns) == ["start_time", "day", "action", "retried", "failed"]
    first, second = table.groupby("day")
    assert list(first[1]["action"][[0, 47]]) == [1, -1]
    assert list(second[1]["action"][1:3]) == [1, -1]
    assert list(table.groupby("day")["retried"].first()) == [False, True]
    assert not table["failed"].any()
