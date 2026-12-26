"""Why did the positive control fail? June 2026 sessions, made-up outcomes, a separate budget. See PROTOCOL.md.

`--check` builds every prompt without calling a model and writes the prompt hashes and example prompts.
`--run` makes the calls. It needs Abhinav's explicit go. `--report` counts followed lines once every call is done.
"""
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import build_prompt as bp  # noqa: E402
import claude_cli as cli  # noqa: E402
import coverage_check as cov  # noqa: E402
import runner  # noqa: E402
import stories  # noqa: E402
import study  # noqa: E402
from arm_o_diagnosis import answers, outcome_lines  # noqa: E402
from gateway import Record  # noqa: E402
from leaks import outcome  # noqa: E402
from sessions import CAL, times  # noqa: E402

BUDGET, CAP, SEED, PASS = "v1_diagnostic", 112, 20261226, 0.95
MORE_LINES, BETTER_DAYS = 16, 6  # what a condition must beat a by before a cause is suggested
DAYS = ["2026-06-15", "2026-06-16", "2026-06-17", "2026-06-18", "2026-06-22", "2026-06-23", "2026-06-24", "2026-06-25"]
# name: (model, clock in the system prompt, stocks per call)
CONDITIONS = {"a": (study.HAIKU, "09:25", 20), "b": (study.HAIKU, "16:30", 20), "c": (study.HAIKU, "09:25", 5),
              "d": (study.HAIKU, "16:30", 5), "e": (study.SONNET, "09:25", 20)}
STOCKS = study.universe()
RESULTS, RAW = HERE / "results", cli.ROOT / "data/raw/diagnostic"


def made_up(day):
    """Ten stocks HIGHER and ten LOWER, in a random order. The same in every condition."""
    said = ["UP", "DOWN"] * 10
    random.Random(f"{SEED}|{day}|outcomes").shuffle(said)
    return dict(zip([t for t, _ in STOCKS], said))


def blocks(day, prices, arm="O"):
    """Arm O's text per stock, built by the study's own code. The session's real price is never read."""
    clean, _, gate = stories.split(cov.session_rows(day), day)
    window = [d.strftime("%Y-%m-%d") for d in CAL.sessions_window(CAL.previous_session(day), -10)]
    close, out = times(day).close, {}
    for ticker, name in STOCKS:
        past = [prices[ticker][d] for d in window]
        assert all(p.payload["split"] == 1 for p in past)
        fake = Record("made-up", f"{ticker} {day}", close, close, {
            "ticker": ticker, "session": day, "open": 1.0, "close": 2.0 if made_up(day)[ticker] == "UP" else 0.5})
        out[ticker] = bp.stock_block(arm, day, ticker, name, gate.serve(past), stories.for_ticker(clean, ticker), [],
                                     outcome(fake, day) if arm == "O" else None, [])
    return out


def calls():
    """Every planned call in order: label, model, system prompt, user prompt, tickers."""
    prices = study.price_records()
    for day in DAYS:
        text, order = blocks(day, prices), list(CONDITIONS)
        random.Random(f"{SEED}|{day}|order").shuffle(order)
        for name in order:
            model, clock, size = CONDITIONS[name]
            system = (bp.PROMPTS / "system.txt").read_text(encoding="utf-8").format(now=f"{day} {clock}")
            tickers = [t for t, _ in STOCKS]
            for i in range(0, 20, size):
                part = tickers[i:i + size]
                yield f"{day} {name} {i // size + 1}", model, system, bp.user_prompt([text[t] for t in part]), part


def check():
    prices, planned = study.price_records(), list(calls())
    assert len(planned) == len({c[0] for c in planned}) == 88 <= CAP
    for day in DAYS:
        mine = {c[0].split(" ", 1)[1]: c for c in planned if c[0].startswith(day)}
        plain = study.build(day, "C", prices)[0]["C"]
        for name in "abe":
            without = "\n".join(x for x in mine[f"{name} 1"][3].split("\n") if not x.startswith("Outcome: "))
            assert without == plain, "condition a must be the study's prompt plus the outcome lines"
        assert mine["a 1"][2] == study.settings(day)[0] and mine["a 1"][3] == mine["b 1"][3] == mine["e 1"][3]
        for name in CONDITIONS:
            told = {}
            for label, call in mine.items():
                if label.startswith(name):
                    told |= outcome_lines(call[3])
            assert told == made_up(day) and list(told.values()).count("UP") == 10
    with (HERE / "prompts.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["order", "call", "model", "stocks", "sha256_of_system_and_user_prompt"])
        for i, (label, model, system, prompt, part) in enumerate(planned, 1):
            w.writerow([i, label, model, len(part), hashlib.sha256(json.dumps([system, prompt]).encode()).hexdigest()])
    inputs = {d: hashlib.sha256((cov.RAW / f"{d}.jsonl").read_text(encoding="utf-8").encode()).hexdigest() for d in DAYS}
    cli.write_atomic(HERE / "headlines_sha256.json", json.dumps(inputs, indent=1) + "\n")
    print(len(planned), "calls planned; prompts checked; used", cli.calls_used(BUDGET), "of", CAP)


def run():
    lock = study.single_run()  # noqa: F841 - released when the process ends
    study.verify_inputs()
    with (HERE / "prompts.csv").open(encoding="utf-8") as f:
        fixed = {r["call"]: r["sha256_of_system_and_user_prompt"] for r in csv.DictReader(f)}
    schema = json.loads((bp.PROMPTS / "forecast_schema.json").read_text(encoding="utf-8"))
    planned = list(calls())
    if {c[0]: hashlib.sha256(json.dumps([c[2], c[3]]).encode()).hexdigest() for c in planned} != fixed:
        print("stopped: a prompt differs from the committed plan")
        return 1
    for label, model, system, prompt, part in planned:
        try:
            r = runner.ask(RESULTS, BUDGET, CAP, label, system, schema, prompt, model, part, RAW, study.CLI_VERSIONS)
        except (runner.Paused, runner.VersionChanged, cli.CapReached) as e:
            print(f"stopped at {label}: {type(e).__name__} {e}")
            return 1
        print(label, f"{r['ms'] / 1000:.1f}s valid {len(r['forecasts'])}/{len(part)} used {cli.calls_used(BUDGET)}/{CAP}", flush=True)
    return 0


def report():
    planned, days, more_lines = list(calls()), DAYS, MORE_LINES
    missing = [c[0] for c in planned if not runner.record_path(RESULTS, c[0]).exists()]
    if missing and cli.calls_used(BUDGET) >= CAP and all(m.startswith(DAYS[-1]) for m in missing):
        days, more_lines = DAYS[:-1], 14  # the 7-day rule, fixed before anything was counted
        planned = [c for c in planned if c[0][:10] in days]
    elif missing:
        raise SystemExit(f"{len(missing)} of {len(planned)} calls are not finished; nothing is counted before that")
    rows = [(label.split(" ")[1], label.split(" ")[0], said, answers(runner.record_path(RESULTS, label)).get(t) == said)
            for label, _, _, prompt, _ in planned for t, said in outcome_lines(prompt).items()]

    def count(keep):
        got = [r[3] for r in rows if keep(r)]
        return {"followed": sum(got), "lines": len(got), "share": round(sum(got) / len(got), 4)}
    out = {}
    for c in CONDITIONS:
        total = count(lambda r: r[0] == c)
        out[c] = {**total, "passed": total["followed"] >= PASS * total["lines"],
                  "told HIGHER": count(lambda r: r[0] == c and r[2] == "UP"),
                  "told LOWER": count(lambda r: r[0] == c and r[2] == "DOWN"),
                  "by day": {d: count(lambda r: r[0] == c and r[1] == d)["followed"] for d in days}}
    for c in "bcde":
        more = out[c]["followed"] - out["a"]["followed"]
        better = sum(out[c]["by day"][d] > out["a"]["by day"][d] for d in days)
        clear = more >= more_lines and better >= BETTER_DAYS
        out[c]["against a"] = {"more lines": more, "better days": better, "verdict": "no clear cause" if not clear else
                               "suggests a cause" if out[c]["passed"] else "helps but is not enough"}
    out["days"] = len(days)
    out[f"clock by stocks per call, lines followed of {20 * len(days)}"] = {
        "09:25": {"20 stocks": out["a"]["followed"], "5 stocks": out["c"]["followed"]},
        "16:30": {"20 stocks": out["b"]["followed"], "5 stocks": out["d"]["followed"]}}
    cli.write_atomic(HERE / "report.json", json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    commands = {"--check": check, "--run": run, "--report": report}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit("usage: control.py --check | --run | --report")
    sys.exit(commands[sys.argv[1]]())
