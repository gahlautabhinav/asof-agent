"""Plumbing pilot on June 2026 sessions, outside the study. Measures time and usage; never scores forecasts.

Headlines are real. Prices and outcomes are made up, so no accuracy could be computed from this run.
"""
import csv
import datetime as dt
import json
import random

import build_prompt as bp
import claude_cli as cli
import coverage_check as cov
import runner

CAP = 60
PLAN = [("2026-06-10", "claude-haiku-5-5", "NCUTO"), ("2026-06-17", "claude-haiku-5-5", "NCUTO"),
        ("2026-06-17", "claude-sonnet-5-5", "CUT")]


def stock_inputs(session):
    clean, late = cov.split(*cov.session_rows(session))
    days = [d.strftime("%Y-%m-%d") for d in cov.CAL.sessions_window(cov.CAL.previous_session(session), -10)]
    with (cli.ROOT / "universe/universe.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            t, rng = row["ticker"], random.Random(f"pilot|{session}|{row['ticker']}")
            level, prices = rng.uniform(80, 400), []
            for d in days:
                opened, level = level * rng.uniform(0.99, 1.01), level * rng.uniform(0.98, 1.02)
                prices.append((d, opened, level))
            pick = [[{**r, "first_seen": dt.datetime.fromisoformat(r["file_time"])} for r in rows if t in r["tickers"]]
                    for rows in (clean, late)]
            yield t, row["name"], prices, *pick, rng.choice(["UP", "DOWN"])


def main():
    system_template = (bp.PROMPTS / "system.txt").read_text(encoding="utf-8")
    schema = json.loads((bp.PROMPTS / "forecast_schema.json").read_text(encoding="utf-8"))
    for session, model, arms in PLAN:
        stocks = list(stock_inputs(session))
        system = system_template.format(now=f"{session} 09:25")
        for arm in arms:
            prompt = bp.user_prompt([bp.stock_block(arm, session, t, n, p, c, l, o) for t, n, p, c, l, o in stocks])
            label = f"pilot {session} {model.split('-')[1]} {arm}"
            rec = runner.ask(cli.ROOT / "evidence/pilot", "p0_pilot", CAP, label, system, schema, prompt, model,
                             [s[0] for s in stocks], cli.ROOT / "data/raw/pilot")
            u = rec["usage"]
            tokens_in = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            print(f"{label}: {rec['ms'] / 1000:.1f}s in {tokens_in} out {u['output_tokens']} turns {rec['turns']} "
                  f"valid {len(rec['forecasts'])}/20 ${rec['list_price_usd']:.4f} {rec['models']}", flush=True)
    print("calls used:", cli.calls_used("p0_pilot"), "of", CAP)


if __name__ == "__main__":
    main()
