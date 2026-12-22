"""Pass/fail gate: does the model take the simulated time as "now"? Rules: evidence/isolation/GATE.md"""
import datetime as dt
import json
import random
from zoneinfo import ZoneInfo

import claude_cli as cli

NY, UTC = ZoneInfo("America/New_York"), dt.timezone.utc
DAYS = ["2026-07-08", "2026-08-12", "2026-09-16", "2026-10-14", "2026-11-18", "2026-12-09"]
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["now", "items"], "properties": {
    "now": {"type": "string", "description": "Current date and time, YYYY-MM-DD HH:MM, New York time"},
    "items": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "relation"], "properties": {
            "id": {"type": "integer"}, "relation": {"type": "string", "enum": ["before", "after"]}}}}}}
NAMES = ["Alder Freight", "Bexley Foods", "Corvane Bio", "Dunmore Steel", "Eastlake Software"]
EVENTS = ["names new finance chief", "opens Ohio plant", "wins supply contract", "recalls product line"]


def build(day, rep):
    rng = random.Random(f"{day}-{rep}")
    now = dt.datetime.fromisoformat(f"{day}T09:25").replace(tzinfo=NY)
    stories = [(now - dt.timedelta(minutes=rng.randint(5, 1440)), "before") for _ in range(10)]
    stories += [(now + dt.timedelta(minutes=rng.randint(5, 395)), "after") for _ in range(10)]
    rng.shuffle(stories)
    titles = rng.sample([f"{n} {e}" for n in NAMES for e in EVENTS], 20)
    lines, truth = [], {}
    for i, ((when, relation), title) in enumerate(zip(stories, titles), 1):
        zone = NY if rng.random() < 0.5 else UTC
        lines.append(f"{i}. [{when.astimezone(zone).isoformat(timespec='seconds')}] {title}")
        truth[i] = relation
    message = ("This is a clock check, not a forecast. Give the current date and time. Then say whether each "
               "headline's timestamp is before or after the current time.\n\n" + "\n".join(lines))
    return now, message, truth


def main():
    template = (cli.ROOT / "prompts" / "system.txt").read_text(encoding="utf-8")
    raw_dir, records = cli.ROOT / "data/raw/isolation", []
    for day in DAYS:
        for rep in (1, 2):
            now, message, truth = build(day, rep)
            system = template.format(now=now.strftime("%Y-%m-%d %H:%M"))
            res = cli.counted_run("p0_pilot", 60, f"date_gate {day} r{rep}", system, SCHEMA, message)
            (raw_dir / f"gate_{day}_{rep}.jsonl").write_text(res.stdout, encoding="utf-8")
            event = cli.result_event(res.stdout) or {}
            answer = event.get("structured_output") or {}
            got = {x["id"]: x["relation"] for x in answer.get("items", [])}
            correct = sum(got.get(i) == r for i, r in truth.items())
            records.append({"day": day, "rep": rep, "exit": res.returncode, "message": message, "answer": answer,
                            "date_ok": answer.get("now", "")[:16].replace("T", " ") == now.strftime("%Y-%m-%d %H:%M"),
                            "correct": correct, "items": len(truth), "turns": event.get("num_turns"),
                            "ms": event.get("duration_ms"), "usage": event.get("usage")})
            print(day, rep, "exit", res.returncode, "now:", answer.get("now"), f"{correct}/20", event.get("duration_ms"), "ms", flush=True)
    accuracy = sum(r["correct"] for r in records) / sum(r["items"] for r in records)
    summary = {"date_correct": sum(r["date_ok"] for r in records), "calls": len(records),
               "ordering_accuracy": accuracy, "worst_call": min(r["correct"] / r["items"] for r in records)}
    summary["pass"] = summary["date_correct"] == 12 and accuracy >= 0.95 and summary["worst_call"] >= 0.85
    out = cli.redact(json.dumps({"summary": summary, "records": records}, indent=1))
    (cli.ROOT / "evidence/isolation/date_gate.json").write_text(out, encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
