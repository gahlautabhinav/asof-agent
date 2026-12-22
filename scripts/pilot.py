"""Plumbing pilot on June 2026 sessions, outside the study. Measures time and usage; never scores forecasts.

Headlines are real. Prices and outcomes are made up, so no accuracy could be computed from this run.
Everything reaches the prompt through gateway.py. `--check` rebuilds the prompts without calling a model.
"""
import csv
import json
import random
import sys
from collections import Counter

import build_prompt as bp
import claude_cli as cli
import coverage_check as cov
import runner
import stories
from gateway import Record, write_log
from leaks import outcome
from sessions import CAL, times

CAP = 60
PLAN = [("2026-06-10", "claude-haiku-5-5", "NCUTO"), ("2026-06-17", "claude-haiku-5-5", "NCUTO"),
        ("2026-06-17", "claude-sonnet-5-5", "CUT"),
        ("2026-06-24", "claude-haiku-5-5", "CUTO")]  # added after P1, first run through the gateway


def price_bar(ticker, day, opened, closed):
    end = times(day).close
    return Record("made-up prices", f"{ticker} {day}", end, end,
                  {"ticker": ticker, "session": day, "open": opened, "close": closed})


def prompts(session, arms):
    """Build one prompt per arm; return them, the tickers, the audit log and the log of what each arm showed."""
    clean, late, gate = stories.split(cov.session_rows(session), session)
    days, shown = CAL.sessions_window(CAL.previous_session(session), -10), []
    blocks, tickers = {arm: [] for arm in arms}, []
    with (cli.ROOT / "universe/universe.csv").open(encoding="utf-8") as f:
        universe = list(csv.DictReader(f))
    for stock in universe:
        t, rng = stock["ticker"], random.Random(f"pilot|{session}|{stock['ticker']}")
        level, bars = rng.uniform(80, 400), []
        for d in days:
            opened, level = level * rng.uniform(0.99, 1.01), level * rng.uniform(0.98, 1.02)
            day = d.strftime("%Y-%m-%d")
            bars.append(price_bar(t, day, opened, level))
        bars, closed = gate.serve(bars), rng.choice([2.0, 0.0])  # made-up outcome: opens at 1
        tickers.append(t)
        for arm in arms:
            blocks[arm].append(bp.stock_block(
                arm, session, t, stock["name"], bars, stories.for_ticker(clean, t),
                stories.for_ticker(late, t) if arm in "UT" else [],
                outcome(price_bar(t, session, 1.0, closed), session) if arm == "O" else None, shown))
    return {arm: bp.user_prompt(b) for arm, b in blocks.items()}, tickers, gate.audit, shown


def main(check):
    system_template = (bp.PROMPTS / "system.txt").read_text(encoding="utf-8")
    schema = json.loads((bp.PROMPTS / "forecast_schema.json").read_text(encoding="utf-8"))
    for session, model, arms in PLAN:
        built, tickers, audit, shown = prompts(session, arms)
        write_log(cli.ROOT / f"data/raw/audit/{session}.jsonl", audit)
        write_log(cli.ROOT / f"data/raw/audit/{session}_{model.split('-')[1]}_shown.jsonl", shown)
        print(f"{session}:", dict(Counter(a["reason"] or "served" for a in audit)), flush=True)
        system = system_template.format(now=f"{session} 09:25")
        for arm, prompt in built.items():
            label = f"pilot {session} {model.split('-')[1]} {arm}"
            args = (cli.ROOT / "evidence/pilot", "p0_pilot", CAP, label, system, schema, prompt, model, tickers,
                    cli.ROOT / "data/raw/pilot")
            if check and not runner.record_path(args[0], label).exists():
                print(f"{label}: not run yet")
                continue
            rec = runner.ask(*args)  # a stored answer is returned only if the prompt and settings match exactly
            u = rec["usage"]
            tokens_in = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            print(f"{label}: {rec['ms'] / 1000:.1f}s in {tokens_in} out {u['output_tokens']} turns {rec['turns']} "
                  f"valid {len(rec['forecasts'])}/20", flush=True)
    print("calls used:", cli.calls_used("p0_pilot"), "of", CAP)


if __name__ == "__main__":
    main("--check" in sys.argv)
