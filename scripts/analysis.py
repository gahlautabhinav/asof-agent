"""The registered analysis. Refuses to score anything until every planned call has a stored answer."""
import csv
import json
from collections import Counter

import numpy as np

import study
from leaks import outcome
from sessions import CAL

DRAWS, SEED = 10_000, 20261222


def day_bootstrap(values, days, draws=DRAWS, seed=SEED):
    """Mean of stock-day values, 95% percentile interval and two-sided p, resampling whole days.

    `days` lists every study day, so a day without usable stock-days still takes part in the draws.
    """
    order = sorted(days)
    index = {d: i for i, d in enumerate(order)}
    total, count = np.zeros(len(order)), np.zeros(len(order))
    for (day, _), v in values.items():
        total[index[day]] += v
        count[index[day]] += 1
    weights = np.random.default_rng(seed).multinomial(len(order), [1 / len(order)] * len(order), size=draws)
    n = weights @ count
    means = np.round((weights @ total)[n > 0] / n[n > 0], 12)  # an exact zero must count on both sides
    low, high = np.percentile(means, [2.5, 97.5])
    tail = min(1 + (means <= 0).sum(), 1 + (means >= 0).sum())
    return {"estimate": total.sum() / count.sum(), "low": low, "high": high,
            "p": min(1.0, 2 * tail / (len(means) + 1)), "stock_days": int(count.sum())}


def holm(p):
    """Holm-adjusted p-values."""
    out, running = {}, 0.0
    for i, name in enumerate(sorted(p, key=p.get)):
        running = max(running, (len(p) - i) * p[name])
        out[name] = min(1.0, running)
    return out


def score(forecasts, outcomes):
    """Share of valid repeats that were right, per (day, ticker). Flat stock-days are dropped.

    `forecasts` maps repeat -> (day, ticker) -> UP or DOWN.
    """
    out = {}
    for k, truth in outcomes.items():
        got = [f[k] == truth for f in forecasts.values() if k in f]
        if truth in ("UP", "DOWN") and got:
            out[k] = sum(got) / len(got)
    return out


def difference(a, b, keep=lambda k: True):
    return {k: a[k] - b[k] for k in a if k in b and keep(k)}


def confidence(forecasts, outcomes):
    """Exploratory: the model's mean stated confidence, overall and when right or wrong. Flat stock-days are dropped.

    `forecasts` maps repeat -> (day, ticker) -> (direction, confidence).
    """
    rows = [(c, d == outcomes[k]) for f in forecasts.values() for k, (d, c) in f.items()
            if outcomes.get(k) in ("UP", "DOWN") and isinstance(c, (int, float)) and 0.5 <= c <= 1]

    def mean(values):
        return float(np.mean(values)) if values else None
    return {"forecasts": len(rows), "mean": mean([c for c, _ in rows]), "when right": mean([c for c, ok in rows if ok]),
            "when wrong": mean([c for c, ok in rows if not ok])}


def analyse(forecasts, outcomes, previous, counts, planned):
    """Score one model.

    `forecasts[arm][repeat][(day, ticker)]` is UP or DOWN. `outcomes` holds UP, DOWN or FLAT per study stock-day,
    and `previous` the same for the session before it. `counts[(day, ticker)]` = (C, U, late) stories shown.
    `planned[arm]` = number of forecasts planned. Sonnet has no arm N or O, so their entries are left out for it.
    """
    days = {d for d, _ in outcomes}
    s = {arm: score(f, outcomes) for arm, f in forecasts.items()}
    missing = {arm: 1 - sum(len(r) for r in f.values()) / planned[arm] for arm, f in forecasts.items()}

    gate = float(np.mean(list(s["O"].values()))) if "O" in s else None
    if gate is not None and gate < 0.95:
        return {"harness_gate_passed": False, "accuracy": {"O": gate}, "missing_share": missing}  # nothing else counts

    def compare(a, b, keep=lambda k: True):
        return {**day_bootstrap(difference(s[a], s[b], keep), days), "reliable": max(missing[a], missing[b]) <= 0.05}

    secondary = {"U-C, late-story stock-days": compare("U", "C", lambda k: counts[k][2] > 0),
                 "T-C": compare("T", "C"), "T-U": compare("T", "U")}
    for name, p in holm({k: v["p"] for k, v in secondary.items()}).items():
        secondary[name]["p_holm"] = p
    decided = {k: v for k, v in outcomes.items() if v in ("UP", "DOWN")}
    baselines = {"always UP": {k: float(v == "UP") for k, v in decided.items()},
                 "previous direction": {k: float(previous[k] == v) for k, v in decided.items() if previous.get(k) in ("UP", "DOWN")},
                 "random guess": {k: 0.5 for k in decided}}
    descriptive = {f"C-{name}": {**day_bootstrap(difference(s["C"], b), days), "reliable": missing["C"] <= 0.05} for name, b in baselines.items()}
    descriptive["U-C, equal story counts"] = compare("U", "C", lambda k: counts[k][0] == counts[k][1])
    if "N" in s:
        descriptive["C-N"] = compare("C", "N")
    out = {"accuracy": {arm: float(np.mean(list(v.values()))) for arm, v in s.items()},
           "accuracy_by_repeat": {arm: {r: float(np.mean(list(score({r: x}, outcomes).values()))) for r, x in f.items()}
                                  for arm, f in forecasts.items()},
           "baseline_accuracy": {name: float(np.mean(list(b.values()))) for name, b in baselines.items()},
           "missing_share": missing,
           "stock_days": len(outcomes), "flat_stock_days_dropped": len(outcomes) - len(decided),
           "U-C": compare("U", "C"), "secondary": secondary, "descriptive": descriptive}
    if gate is not None:
        out["harness_gate_passed"] = True
    return out


def machine_check(forecasts, outcomes, last_laptop_day="2026-08-20"):
    """Amendment 6, descriptive: U-C on the laptop's days in repeat 1 (laptop) and repeat 2 (GitHub)."""
    early = {k: v for k, v in outcomes.items() if k[0] <= last_laptop_day}
    days = {d for d, _ in early}
    laptop, github = (difference(*(score({r: forecasts[arm][r]}, early) for arm in "UC")) for r in (1, 2))
    return {"sessions": len(days), "U-C repeat 1, laptop": day_bootstrap(laptop, days),
            "U-C repeat 2, GitHub": day_bootstrap(github, days),
            "repeat 2 minus repeat 1": day_bootstrap(difference(github, laptop), days)}


def direction(bar, session):
    result = outcome(bar, session)
    return result.direction if result else "FLAT"


def load():
    """Read stored answers. Raises unless every planned call is present."""
    study.verify_inputs()
    plan = list(study.plan())
    paths = {p: study.runner.record_path(study.RESULTS, study.label(*p)) for p in plan}
    absent = sum(not path.exists() for path in paths.values())
    if absent:
        raise SystemExit(f"{absent} of {len(plan)} planned calls are not finished; nothing is scored before that")
    forecasts, stated, planned = {}, {}, {}
    for (model, repeat, session, arm), path in paths.items():
        record = json.loads(path.read_text(encoding="utf-8"))
        for t, f in record["forecasts"].items():
            forecasts.setdefault(model, {}).setdefault(arm, {}).setdefault(repeat, {})[session, t] = f["direction"]
            stated.setdefault(model, {}).setdefault(arm, {}).setdefault(repeat, {})[session, t] = f["direction"], f["confidence"]
        planned.setdefault(model, Counter())[arm] += len(study.universe())
    outcomes, previous = {}, {}
    for t, bars in study.price_records().items():
        for day in study.SESSIONS:
            before = CAL.previous_session(day).strftime("%Y-%m-%d")
            outcomes[day, t] = direction(bars[day], day)
            previous[day, t] = direction(bars[before], before)
    with (study.cli.ROOT / "evidence/story_counts.csv").open(encoding="utf-8") as f:
        counts = {(r["session"], r["ticker"]): (int(r["c_stories"]), int(r["u_stories"]), int(r["late_stories"]))
                  for r in csv.DictReader(f)}
    return forecasts, stated, outcomes, previous, counts, planned


def main():
    forecasts, stated, outcomes, previous, counts, planned = load()
    results = {}
    for model, role in ((study.HAIKU, "primary"), (study.SONNET, "exploratory")):
        results[model] = {"role": role, **analyse(forecasts[model], outcomes, previous, counts, planned[model])}
        if results[model].get("harness_gate_passed") is False:
            break  # no other result counts
        if model == study.HAIKU:
            results[model]["machine check"] = machine_check(forecasts[model], outcomes)
        results[model]["exploratory confidence"] = {arm: confidence(f, outcomes) for arm, f in stated[model].items()}
    study.cli.write_atomic(study.cli.ROOT / "results/analysis.json", json.dumps(results, indent=1) + "\n")
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
