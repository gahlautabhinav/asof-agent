"""Build every study prompt from real data through the gateway, and make the registered calls in order.

`--check` builds all prompts and logs story counts without calling a model.
`--dry-run` makes two calls on a June session outside the study.
`--run` makes the calls. It needs Abhinav's explicit yes, resumes where it stopped and never scores anything.
"""
import csv
import json
import random
import subprocess
import sys
from collections import Counter

import build_prompt as bp
import claude_cli as cli
import coverage_check as cov
import runner
import stories
from fetch_headlines import keep_awake
from gateway import Record, write_log
from leaks import outcome
from sessions import CAL, times

CAP = 2100
CLI_VERSION = "2.1.355"  # the registered checks used this one; changing it needs an amendment
HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
SESSIONS = [d.strftime("%Y-%m-%d") for d in CAL.sessions_in_range(cov.START, cov.END)]
RESULTS = cli.ROOT / "results/study"


def plan():
    """Every planned call in the registered order: (model, repeat, session, arm)."""
    for model, repeat, arms in [(HAIKU, 1, "NCUTO"), (HAIKU, 2, "NCUT"), (HAIKU, 3, "NCUT"), (SONNET, 1, "CUT")]:
        for session in SESSIONS:
            order = list(arms)
            random.Random(f"{bp.SEED}|{session}|{model}|{repeat}|arms").shuffle(order)
            for arm in order:
                yield model, repeat, session, arm


def label(model, repeat, session, arm):
    return f"{session} {model.split('-')[1]} r{repeat} {arm}"


def universe():
    with (cli.ROOT / "universe/universe.csv").open(encoding="utf-8") as f:
        return [(r["ticker"], r["name"]) for r in csv.DictReader(f)]


def price_records():
    """One record per stock and session, timed at that session's close, raw prices plus the split factor."""
    out = {}
    for ticker, _ in universe():
        rows = json.loads((cli.ROOT / f"data/raw/prices/{ticker}.json").read_text(encoding="utf-8"))
        out[ticker] = {}
        for r in rows:
            day = r["date"][:10]
            end = times(day).close
            out[ticker][day] = Record("tiingo", f"{ticker} {day}", end, end, {
                "ticker": ticker, "session": day, "open": r["open"], "close": r["close"], "split": r["splitFactor"]})
    return out


def split_adjusted(records):
    """Express earlier prices in the units of the last one, using only splits inside the window."""
    out, factor = [], 1.0
    for r in reversed(records):
        p = r.payload
        out.append(Record(r.source, r.id, r.first_seen_time, r.event_time,
                          {**p, "open": p["open"] / factor, "close": p["close"] / factor}))
        factor *= p["split"]
    return out[::-1]


def build(session, arms, prices):
    """Return prompts per arm, the audit log and the log of what each arm showed."""
    clean, late, gate = stories.split(cov.session_rows(session), session)
    window = [d.strftime("%Y-%m-%d") for d in CAL.sessions_window(CAL.previous_session(session), -10)]
    blocks, shown = {arm: [] for arm in arms}, []
    for ticker, name in universe():
        past = [prices[ticker][d] for d in window]
        # A split on the study day itself is already effective before the open.
        today_split = prices[ticker][session].payload["split"]
        bars = gate.serve(split_adjusted([*past, Record("split", ticker, past[-1].first_seen_time, past[-1].event_time, {
            **past[-1].payload, "split": today_split})])[:-1])
        result = outcome(prices[ticker][session], session) if "O" in arms else None
        for arm in arms:
            # A flat stock has no direction, so arm O shows it as arm C does; the analysis drops it from every arm.
            shown_as = "C" if arm == "O" and result is None else arm
            blocks[arm].append(bp.stock_block(
                shown_as, session, ticker, name, bars, stories.for_ticker(clean, ticker),
                stories.for_ticker(late, ticker) if arm in "UT" else [], result if shown_as == "O" else None, shown))
            shown[-1]["arm"] = arm
    return {arm: bp.user_prompt(b) for arm, b in blocks.items()}, gate.audit, shown


def settings(session):
    system = (bp.PROMPTS / "system.txt").read_text(encoding="utf-8").format(now=f"{session} 09:25")
    return system, json.loads((bp.PROMPTS / "forecast_schema.json").read_text(encoding="utf-8"))


def check():
    prices, rows, reasons = price_records(), [], Counter()
    for session in SESSIONS:
        prompts, audit, shown = build(session, "NCUTO", prices)
        write_log(cli.ROOT / f"data/raw/audit/{session}.jsonl", audit)
        reasons.update(f"{'price' if a['source'] == 'tiingo' else 'story'}: {a['reason'] or 'served'}" for a in audit)
        by = {(s["ticker"], s["arm"]): s for s in shown}
        assert len(prompts) == 5 and prompts["U"].count("Publish Time: unknown") == sum(
            by[t, "U"]["late_stories"] for t, _ in universe())
        rows += [(session, t, *(by[t, a]["stories"] for a in "CUT"), by[t, "U"]["late_stories"]) for t, _ in universe()]
    with (cli.ROOT / "evidence/story_counts.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["session", "ticker", "c_stories", "u_stories", "t_stories", "late_stories"])
        w.writerows(rows)
    summary = {"stock_days": len(rows), "c_equals_u": sum(r[2] == r[3] for r in rows), "u_more": sum(r[3] > r[2] for r in rows),
               "u_fewer": sum(r[3] < r[2] for r in rows), "with_late_story": sum(r[5] > 0 for r in rows),
               "gateway": dict(sorted(reasons.items())), "planned_calls": sum(1 for _ in plan())}
    (cli.ROOT / "evidence/study_inputs.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=1))


def dry_run():
    """The whole path with real prices on a June session outside the study, from the pilot budget. Never scored."""
    session, prices = "2026-06-24", price_records()
    prompts, audit, shown = build(session, "NCUTO", prices)
    write_log(cli.ROOT / f"data/raw/audit/{session}_dry_run.jsonl", audit)
    write_log(cli.ROOT / f"data/raw/audit/{session}_dry_run_shown.jsonl", shown)
    for arm in "UO":
        record = runner.ask(cli.ROOT / "evidence/pilot", "p0_pilot", 60, f"dry-run {session} haiku {arm}", *settings(session),
                            prompts[arm], HAIKU, [t for t, _ in universe()], cli.ROOT / "data/raw/study")
        print(arm, f"{record['ms'] / 1000:.1f}s valid {len(record['forecasts'])}/20 CLI {record['cli_version']}", flush=True)


def run():
    keep_awake()
    installed = subprocess.run([cli.shutil.which("claude"), "--version"], capture_output=True, text=True, timeout=60).stdout.split()
    if installed[:1] != [CLI_VERSION]:
        print(f"stopped: Claude Code is {installed[:1]}, not {CLI_VERSION}. Log an amendment before continuing.")
        return 1
    prices, tickers, cache = price_records(), [t for t, _ in universe()], {}
    for model, repeat, session, arm in plan():
        name = label(model, repeat, session, arm)
        if session not in cache:
            cache = {session: build(session, "NCUTO", prices)[0]}  # keep only the current session
        try:
            record = runner.ask(RESULTS, "study", CAP, name, *settings(session), cache[session][arm], model, tickers,
                                cli.ROOT / "data/raw/study")
        except runner.Paused:
            print(f"paused at {name}: 3 calls in a row got no answer. Run again to resume.")
            return 1
        if record["cli_version"] != CLI_VERSION:
            print(f"stopped at {name}: Claude Code changed to {record['cli_version']}. Log an amendment before continuing.")
            return 1
        print(name, f"{record['ms'] / 1000:.1f}s valid {len(record['forecasts'])}/20 used {cli.calls_used('study')}/{CAP}", flush=True)
    print("all planned calls finished")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        check()
    elif sys.argv[1:] == ["--dry-run"]:
        dry_run()
    elif sys.argv[1:] == ["--run"]:
        sys.exit(run())
    else:
        sys.exit("usage: study.py --check | --dry-run | --run")
