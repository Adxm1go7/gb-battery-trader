"""Ask an LLM to choose each day's schedule.

Run with: python -m src.llm gemma    or    python -m src.llm gemini
Add a number to ask about only that many days, such as: python -m src.llm gemma 3

Every reply is saved, so it can be stopped at any time and never asks the same question twice.
"""

import json
import os
import sys
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
import requests
from google import genai

from src import db, load
from src.battery import CHARGE, DISCHARGE, IDLE, Battery, simulate
from src.forecast import model_inputs

SECONDS_BETWEEN_QUESTIONS = 6  # Gemini's free tier limits questions per minute
OLLAMA_URL = "http://localhost:11434/api/chat"
REPLIES = Path("results/llm_replies.jsonl")
SCHEDULES = Path("results/schedules.csv")

INSTRUCTIONS = """You control a battery that trades electricity in Great Britain.
Choose when it charges and discharges tomorrow, to make as much profit as possible.

Rules:
- The day is split into half-hour slots, numbered in the table below.
- Charging for one slot buys 25 MWh. Discharging for one slot sells 21.25 MWh, because 15% is lost.
- So a sale only makes a profit if its price is more than 1.18 times the purchase price.
- The battery starts empty and holds 4 slots of charge. It must end the day empty.
- Use the same number of charge and discharge slots, from 0 to 4 of each.
- Every charge slot must come before every discharge slot.
- If no trade looks profitable, return two empty lists.

You are paid the actual market price in each slot, which nobody knows yet. The table shows what is
known this evening. Prices are in GBP/MWh. Demand, wind and solar are forecasts in MW.
- auction: price set in this morning's day-ahead auction
- ml_forecast: price predicted by a machine learning model
- latest_price: most recent known actual price at this time of day
- week_average: average actual price at this time of day over the last week

Reply with the slot numbers to charge in, the slot numbers to discharge in, and a one-sentence reason.
"""

COLUMNS = ["auction", "ml_forecast", "latest_price", "week_average", "demand", "wind", "solar"]

REPLY_FORMAT = {
    "type": "object",
    "properties": {
        "charge": {"type": "array", "items": {"type": "integer"}},
        "discharge": {"type": "array", "items": {"type": "integer"}},
        "reason": {"type": "string"},
    },
    "required": ["charge", "discharge", "reason"],
}


def build_prompt(inputs):
    """Describe one day to the LLM. Leave out the year, so it can't recall what happened."""
    uk_time = inputs.index.tz_convert("Europe/London")
    table = inputs[COLUMNS].round(0)
    table.insert(0, "time", uk_time.strftime("%H:%M"))
    table.insert(0, "slot", range(1, len(table) + 1))
    day = uk_time[0].strftime("%A in %B")
    rows = table.to_csv(index=False, float_format="%.0f", na_rep="unknown", lineterminator="\n")
    return f"{INSTRUCTIONS}\nTomorrow is a {day}.\n\n{rows}"


def parse_reply(text, slots):
    """Turn a reply into a schedule. Raise ValueError if it breaks any rule."""
    reply = json.loads(text)  # its error is a kind of ValueError
    if not isinstance(reply, dict):
        raise ValueError("The reply must be a JSON object")

    schedule = [IDLE] * slots
    for name, action in [("charge", CHARGE), ("discharge", DISCHARGE)]:
        chosen = reply.get(name)
        if not isinstance(chosen, list):
            raise ValueError(f"'{name}' must be a list of slot numbers")
        for slot in chosen:
            if type(slot) is not int or not 1 <= slot <= slots:
                raise ValueError(f"{slot!r} is not a slot number from 1 to {slots}")
            if schedule[slot - 1] != IDLE:
                raise ValueError(f"Slot {slot} is used more than once")
            schedule[slot - 1] = action

    simulate([0] * slots, schedule, Battery())  # raises an error if the battery can't do it
    return schedule


def choose_schedule(ask, prompt, slots):
    """Return the LLM's schedule and whether it failed. After two bad replies, don't trade."""
    question = prompt
    for _ in range(2):
        reply = ask(question)
        try:
            return parse_reply(reply, slots), False
        except ValueError as problem:
            question = (
                f"{prompt}\nYour last reply was:\n{reply}\n"
                f"It was rejected: {problem}. Reply again, following every rule."
            )
    return [IDLE] * slots, True


def remember(ask, path, model):
    """Wrap ask so that every reply is saved to a file and reused."""
    saved = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            saved[record["model"], record["prompt"]] = record["reply"]

    def ask_once(prompt):
        if (model, prompt) not in saved:
            reply = ask(prompt)
            with path.open("a", encoding="utf-8") as file:
                file.write(json.dumps({"model": model, "prompt": prompt, "reply": reply}) + "\n")
            saved[model, prompt] = reply
        return saved[model, prompt]

    return ask_once


def ask_ollama(model, prompt):
    """Send one question to a model running on this computer with Ollama."""
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "format": REPLY_FORMAT,
            "stream": False,
            # With thinking on, Gemma reasons for thousands of words and runs out of room
            # before it answers. Off, it answers directly in about 9 seconds.
            "think": False,
            "options": {"temperature": 0},  # the same question always gets the same answer
        },
        timeout=600,
    )
    response.raise_for_status()
    return response.json()["message"]["content"]


def ask_gemini(model, prompt):
    """Send one question to Gemini online and return its reply as text."""
    time.sleep(SECONDS_BETWEEN_QUESTIONS)
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    interaction = client.interactions.create(
        model=model,
        input=prompt,
        response_format={"type": "text", "mime_type": "application/json", "schema": REPLY_FORMAT},
    )
    return interaction.output_text or ""


# Each model is tested only on days after its training data ends, so it can't remember them.
LLMS = {
    "gemma": {
        "name": "LLM (Gemma 4 12B)", "model": "gemma4:12b", "ask": ask_ollama, "first_day": "2025-12-16",
    },
    "gemini": {
        "name": "LLM (Gemini 3.8 Flash)", "model": "gemini-3.8-flash", "ask": ask_gemini,
        "first_day": "2026-04-01",
    },
}


def schedules_file(key):
    return Path(f"results/llm_{key}.csv")


def llm_days(first_day):
    """Return the ML forecasts for every test day from first_day."""
    results = pd.read_csv(SCHEDULES, parse_dates=["start_time"], index_col="start_time")
    results = results[results["day"] >= first_day]
    return {day: table["Optimiser (ML) forecast"] for day, table in results.groupby("day")}


def run(conn, days, ask):
    """Ask about every day and return one row per half-hour, noting retries and failures.

    days maps each day to its ML forecast.
    """
    tables = []
    for number, (day, ml_forecast) in enumerate(days.items(), start=1):
        inputs = model_inputs(conn, day)
        inputs["ml_forecast"] = ml_forecast

        questions = []
        def counted(prompt):
            questions.append(prompt)
            return ask(prompt)

        schedule, failed = choose_schedule(counted, build_prompt(inputs), len(inputs))
        tables.append(pd.DataFrame({
            "start_time": inputs.index, "day": day, "action": schedule,
            "retried": len(questions) > 1, "failed": failed,
        }))
        note = " (failed, no trade)" if failed else " (needed a retry)" if len(questions) > 1 else ""
        print(f"{number}/{len(days)} {day}{note}")
    return pd.concat(tables, ignore_index=True)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in LLMS:
        sys.exit(f"Choose a model: python -m src.llm {' or '.join(LLMS)}")
    llm = LLMS[sys.argv[1]]

    load_dotenv()
    if llm["ask"] is ask_gemini and not os.environ.get("GEMINI_API_KEY"):
        sys.exit("Add a line to the .env file first: GEMINI_API_KEY=your-key")

    conn = db.connect(load.DATABASE)
    ask = remember(lambda prompt: llm["ask"](llm["model"], prompt), REPLIES, llm["model"])
    days = llm_days(llm["first_day"])
    if len(sys.argv) > 2:
        days = dict(list(days.items())[: int(sys.argv[2])])

    table = run(conn, days, ask)
    table.to_csv(schedules_file(sys.argv[1]), index=False)

    per_day = table.groupby("day")[["retried", "failed"]].first().sum()
    print(f"Finished. {per_day['retried']} needed a retry and {per_day['failed']} failed, "
          f"out of {len(days)} days. Saved to {schedules_file(sys.argv[1])}")
