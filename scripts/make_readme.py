"""Write README.md. Every result in it is read from committed files; `--check` fails if README.md is out of date.

Uses no private data, no network and no model. Dates, times and registered design constants appear in the text
as they do in PREREGISTRATION.md; every measured number is filled in here.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TEXT = """# asof-agent

**How much of an LLM trading agent's apparent skill comes from future news slipping in through a broken date filter?**

**This study does not answer that question.** Its control check failed, so nothing can be said about late headlines, in either direction. This is not evidence that they have no effect.

I built a strict news gateway and a preregistered experiment around it. In one group, the control, the model was told each stock's outcome in plain words, so it should have scored almost perfectly. Its forecast followed the stated outcome on **{o_share}** of lines; the registered minimum was 95%. The other groups were not scored, as the registration requires, and will stay that way.

The idea builds on [LLM Trading Agents Earn Beta, Not Alpha](https://arxiv.org/abs/2611.19530), which compared agents with clean, missing and late news. We did not find a study that shows an agent the same late story with its date hidden and with its future date visible. We did not read every related paper in full.

## What was built
- **A point-in-time gateway** (`scripts/gateway.py`), the only path from data to a prompt. It serves a record only if both of its times are readable, have a timezone and are not after the simulated time. Everything else is refused and logged with a reason. Over the study days it served {served} stories and refused {refused} as too late; {repeated} repeated titles were dropped and logged.
- **Tests with planted stories.** Future, undated and unreadable stories are planted at random, and the clean prompts must come out exactly as if they were never there.
- **A real bug, reproduced.** The December 2025 version of [AI-Trader](https://github.com/HKUDS/AI-Trader/blob/81d570bb5009bf1346583fc3ec72a3dc0daa5b37/agent_tools/tool_jina_search.py) keeps pages whose date is missing or cannot be parsed, so a future story can get through. The tests quote its filter under its MIT licence and show the gateway refusing the same dates.
- **A resumable runner** that logs every attempt before it starts, stops at a fixed cap and checks its inputs against checksums.

## The experiment
Claude Haiku 5.5 forecast UP or DOWN, open to close, for {stocks} large US stocks on {days} trading days (2026-07-01 to 2026-12-21), deciding at 09:25 New York time. All days are after the model's stated knowledge cutoff.

| Group | News shown | Haiku calls | Status |
|---|---|---|---|
| N | none | {n_N} | not scored |
| C | clean stories only | {n_C} | not scored |
| U | clean, plus late stories marked "unknown" | {n_U} | not scored |
| T | clean, plus the same late stories with their future date | {n_T} | not scored |
| **O** | **clean, plus the stock's outcome stated outright** | **{n_O}** | **failed: {o_share}** |

A further {n_sonnet} calls to Claude Sonnet 5.5 (groups C, U and T) are not scored either. The run stored all {planned} planned answers in {used} attempts, under a cap of 2,100. The rules were fixed in [PREREGISTRATION.md](PREREGISTRATION.md) before the first call, and changes are dated there.

## How the control failed
The model was told, for example, "this stock closed LOWER than it opened today", and was asked whether it would close higher or lower.

| | Lines followed | Share |
|---|---|---|
| All | {o_followed} of {o_lines} | {o_share} |
| Told HIGHER | {up_followed} of {up_lines} | {up_share} |
| Told LOWER | {down_followed} of {down_lines} | {down_share} |

An [unregistered check made afterwards](results/ARM_O_NOTE.md) found that every stated outcome matched the prices ({wrong} wrong lines), so the prompts were right.

**The warning was there before the full run.** Five earlier test runs of this group had followed only {june_followed} of {june_lines} lines. Claude reported those runs as "valid", which only meant the answers had the right format. Nobody compared the answers with the stated outcomes.

## The diagnostic
A [second test](diagnostic/PROTOCOL.md), planned before its first call, used {diag_days} June days outside the study and made-up outcomes. Passing needed 95% of lines.

| Setup | Lines followed | Share | Told HIGHER | Told LOWER | Passed |
|---|---|---|---|---|---|
{diag_rows}

**{passed} of {setups} setups passed, and none suggested a cause** under the rule set in advance. Under these prompts, neither model reliably followed a stated outcome, and we did not find out why. The changed setups were not better than the current prompt, but a test this small cannot rule out small effects. It used {diag_used} attempts for {diag_calls} answers; the rest were dropped connections.

## What we don't know
- Whether late or undated headlines inflate an agent's apparent skill.
- Why the models did not follow the stated outcome. The wording of the line, the length of the headline lists and the effort setting were not tested.
- Whether other models, prompts or ways of calling the model would behave differently.

## What I would do differently
1. **Test the control first,** on days outside the study, and do not start the full run until it passes.
2. **Check what a pilot's answers say,** not only that their format is valid.
3. **Make the run stop itself:** finish the control group first and continue only if it passes.

## Limits
- The registration was made in a private repo. Its date rests on the commit history and the `preregistration` tag, so outside readers cannot confirm when it was pushed.
- `claude -p` always adds the real date and the operating system to the request, and on a laptop the account email. No documented switch turns this off.
- The first {laptop_calls} study answers came from a laptop and the rest on GitHub's Windows machines, with the same program and prompts. The few GitHub test calls overlapped the end of the laptop run; study calls never did.
- One market, one period, two models from one company, and {stocks} stocks in each call.

## Check it yourself
```
py -3.10 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest
.venv/Scripts/python scripts/make_readme.py --check
```
The tests need the `preregistration` git tag. No model is called. Rebuilding the study prompts, and `scripts/analysis.py`, also need the headline and price files, which are not in this repo. `scripts/fetch_headlines.py` and `scripts/fetch_prices.py` download them; prices need your own Tiingo key.

| Where | What |
|---|---|
| `results/analysis.json` | the registered result, exactly as produced |
| `results/study/` | all stored answers, not scored except group O |
| `results/arm_o_diagnosis.json`, `diagnostic/report.json` | the two follow-ups |
| `evidence/` | call log, checksums, story counts and what the CLI sends |

## Data and credits
- **News:** headlines from [the GDELT Project](https://www.gdeltproject.org/).
- **Prices:** Tiingo, under its personal-use terms. The repo holds checksums only, never prices or prompts that contain them.
- **AI use:** Claude helped with code and drafts, and Claude models are the test subject. Abhinav Gahlaut owns the design decisions and reviews.
- This measures how information leaks into an agent. It is not a trading strategy or investment advice.

## Licence
[MIT](LICENSE), for the code in this repo. It does not cover GDELT headlines or Tiingo data, which keep their owners' terms. The quoted AI-Trader filter is under [its own MIT licence](tests/third_party/AI-Trader-LICENSE.txt).
"""

SETUPS = {"a": "Current prompt (Haiku)", "b": "Clock moved to after the close", "c": "5 stocks per call, so a shorter prompt",
          "d": "Both changes", "e": "Current prompt with Sonnet"}


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def pct(count):
    """Share of followed lines, rounded once, halves up."""
    return f"{(2000 * count['followed'] + count['lines']) // (2 * count['lines']) / 10:.1f}%"


def build():
    gate = read("results/analysis.json")["claude-haiku-5-5"]
    o, diag, inputs = read("results/arm_o_diagnosis.json"), read("diagnostic/report.json"), read("evidence/study_inputs.json")
    assert gate["harness_gate_passed"] is False and round(gate["accuracy"]["O"], 4) == o["all"]["share"]
    assert not any(diag[c].get("against a", {}).get("verdict", "no clear cause") != "no clear cause" for c in SETUPS)
    with (ROOT / "evidence/calls.csv").open(encoding="utf-8") as f:
        calls = [r["budget"] for r in csv.DictReader(f)]
    answers = [p.stem.split("_") for p in (ROOT / "results/study").glob("*.json")]  # session, model, repeat, group
    group = {g: sum(a[1] == "haiku" and a[3] == g for a in answers) for g in "NCUTO"}
    days = len({a[0] for a in answers})
    stories = {k.split(": ")[1]: v for k, v in inputs["gateway"].items() if k.startswith("story")}
    laptop = sum(a[1:3] == ["haiku", "r1"] and a[0] <= "2026-08-20" for a in answers)
    assert len(answers) == inputs["planned_calls"]
    rows = "\n".join(
        f"| {name} | {diag[c]['followed']} of {diag[c]['lines']} | {pct(diag[c])} | "
        f"{diag[c]['told HIGHER']['followed']} of {diag[c]['told HIGHER']['lines']} | "
        f"{diag[c]['told LOWER']['followed']} of {diag[c]['told LOWER']['lines']} | {'yes' if diag[c]['passed'] else 'no'} |"
        for c, name in SETUPS.items())
    passed = sum(diag[c]["passed"] for c in SETUPS)
    return TEXT.format(
        o_share=pct(o["all"]), o_followed=f"{o['all']['followed']:,}", o_lines=f"{o['all']['lines']:,}",
        up_followed=o["told HIGHER"]["followed"], up_lines=f"{o['told HIGHER']['lines']:,}", up_share=pct(o["told HIGHER"]),
        down_followed=o["told LOWER"]["followed"], down_lines=f"{o['told LOWER']['lines']:,}",
        down_share=pct(o["told LOWER"]), wrong=o["wrong_outcome_lines"],
        june_followed=o["June total"]["followed"], june_lines=o["June total"]["lines"],
        served=f"{stories['served']:,}", repeated=f"{stories['repeated title']:,}",
        refused=f"{sum(v for k, v in stories.items() if 'after simulated time' in k):,}",
        stocks=inputs["stock_days"] // days, days=days, **{f"n_{g}": n for g, n in group.items()},
        n_sonnet=sum(a[1] == "sonnet" for a in answers), planned=f"{len(answers):,}", used=f"{calls.count('study'):,}",
        laptop_calls=laptop, diag_days=diag["days"], diag_rows=rows, passed=passed or "None", setups=len(SETUPS),
        diag_used=calls.count("v1_diagnostic"), diag_calls=len(list((ROOT / "diagnostic/results").glob("*.json"))))


if __name__ == "__main__":
    path, text = ROOT / "README.md", build()
    if sys.argv[1:] == ["--check"]:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            sys.exit("README.md is out of date; run scripts/make_readme.py")
        print("README.md matches the committed results")
    else:
        path.write_text(text, encoding="utf-8", newline="\n")
