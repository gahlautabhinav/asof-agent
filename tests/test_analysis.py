"""The registered statistics on synthetic data with a known answer. No study data."""
import random

import analysis
import numpy as np
import pytest

DAYS = [f"2026-{m:02}-{d:02}" for m in range(1, 7) for d in range(1, 21)]
TICKERS = [f"T{i}" for i in range(20)]
KEYS = [(d, t) for d in DAYS for t in TICKERS]


def world(accuracy, seed=1, repeats=3):
    rng = random.Random(seed)
    outcomes = {k: rng.choice(["UP", "DOWN"]) for k in KEYS}
    flip = {"UP": "DOWN", "DOWN": "UP"}
    forecasts = {arm: {r: {k: v if rng.random() < a else flip[v] for k, v in outcomes.items()} for r in range(repeats)}
                 for arm, a in accuracy.items()}
    return forecasts, outcomes


def previous_of(outcomes):
    """Pretend every previous session went the same way, so that baseline must be 100% right."""
    return dict(outcomes)


def run(accuracy, **kw):
    f, o = world(accuracy, **kw)
    return analysis.analyse(f, o, previous_of(o), {k: (8, 8, 3 if k[1] != "T0" else 0) for k in KEYS}, {a: 3 * len(KEYS) for a in f})


def test_known_effect_is_found_and_no_effect_is_not():
    r = run({"N": 0.5, "C": 0.5, "U": 0.6, "T": 0.6, "O": 1.0})
    p = r["U-C"]
    assert 0.07 < p["estimate"] < 0.13 and p["low"] > 0 and p["p"] < 0.001 and p["stock_days"] == len(KEYS)
    assert r["secondary"]["T-U"]["low"] < 0 < r["secondary"]["T-U"]["high"]
    assert r["secondary"]["U-C, late-story stock-days"]["stock_days"] == len(DAYS) * 19
    assert r["harness_gate_passed"] and p["reliable"]


def test_harness_gate_fails_when_arm_o_is_weak():
    r = run({"N": 0.5, "C": 0.5, "U": 0.5, "T": 0.5, "O": 0.9})
    assert not r["harness_gate_passed"] and "U-C" not in r and set(r["accuracy"]) == {"O"}


def test_interval_covers_zero_about_95_percent_of_the_time_with_day_shocks():
    rng, hits = np.random.default_rng(0), 0
    for _ in range(300):
        shock = rng.normal(0, 0.15, len(DAYS))
        values = {(d, t): shock[i] + e for i, d in enumerate(DAYS) for t, e in zip(TICKERS, rng.normal(0, 0.5, 20))}
        r = analysis.day_bootstrap(values, DAYS, draws=1000)
        hits += r["low"] <= 0 <= r["high"]
    assert 0.90 <= hits / 300 <= 0.98


def test_bootstrap_resamples_days_not_stocks():
    same_day = {(d, t): (1.0 if i % 2 else -1.0) for i, d in enumerate(DAYS) for t in TICKERS}
    r = analysis.day_bootstrap(same_day, DAYS)
    assert (r["high"] - r["low"]) / 2 == pytest.approx(1.96 / len(DAYS) ** 0.5, rel=0.1)


def test_p_value_formula():
    r = analysis.day_bootstrap({(d, "T0"): 1.0 for d in DAYS}, DAYS)
    assert r["p"] == pytest.approx(2 / 10001) and r["low"] == r["high"] == 1.0
    assert analysis.day_bootstrap({(d, "T0"): 0.0 for d in DAYS}, DAYS)["p"] == 1.0


def test_holm():
    assert analysis.holm({"a": 0.01, "b": 0.04, "c": 0.03}) == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


def test_flat_and_missing_handling():
    outcomes = {("d", "A"): "UP", ("d", "B"): "FLAT", ("d", "C"): "DOWN", ("d", "D"): "UP"}
    forecasts = {1: {("d", "A"): "UP", ("d", "B"): "UP", ("d", "C"): "UP"}, 2: {("d", "A"): "DOWN"}}
    assert analysis.score(forecasts, outcomes) == {("d", "A"): 0.5, ("d", "C"): 0.0}
    assert analysis.difference({"x": 1, "y": 1}, {"x": 0.5}) == {"x": 0.5}


def test_missing_share():
    f, o = world({"N": 0.5, "C": 0.5, "U": 0.5, "T": 0.5, "O": 1.0})
    for k in KEYS[:200]:
        del f["U"][0][k], f["U"][1][k]
    r = analysis.analyse(f, o, previous_of(o), {k: (8, 8, 3) for k in KEYS}, {a: 3 * len(KEYS) for a in f})
    assert r["missing_share"]["U"] == pytest.approx(400 / 7200) and not r["U-C"]["reliable"] and not r["secondary"]["T-U"]["reliable"]
    assert r["secondary"]["T-C"]["reliable"] and r["descriptive"]["C-N"]["reliable"]


def test_baselines_and_a_model_without_arms_n_and_o():
    r = run({"C": 0.5, "U": 0.5, "T": 0.5})
    assert "harness_gate_passed" not in r and "C-N" not in r["descriptive"]
    assert r["baseline_accuracy"]["previous direction"] == 1.0 and r["baseline_accuracy"]["random guess"] == 0.5
    assert 0.45 < r["baseline_accuracy"]["always UP"] < 0.55
    assert r["descriptive"]["C-previous direction"]["high"] < -0.4


def test_exact_zero_draws_count_on_both_sides():
    values = {(d, t): (1 if i % 2 else -1) * (1 / 3 if t == "T0" else 2 / 3) for i, d in enumerate(DAYS[:4]) for t in ("T0", "T1")}
    ints = {k: round(v * 3) for k, v in values.items()}
    assert analysis.day_bootstrap(values, DAYS[:4])["p"] == analysis.day_bootstrap(ints, DAYS[:4])["p"]


def test_confidence():
    outcomes = {("d", "A"): "UP", ("d", "B"): "DOWN", ("d", "C"): "FLAT", ("d", "D"): "UP"}
    f = {1: {("d", "A"): ("UP", 0.8), ("d", "B"): ("UP", 0.6), ("d", "C"): ("UP", 0.9), ("d", "D"): ("UP", None)}}
    assert analysis.confidence(f, outcomes) == {"forecasts": 2, "mean": pytest.approx(0.7), "when right": 0.8, "when wrong": 0.6}


def test_machine_check():
    """Repeat 2 is always right in arm U on the early days; later days must not count."""
    outcomes = {(d, t): "UP" for d in ("2026-08-19", "2026-08-20", "2026-08-21") for t in ("A", "B")}
    right, wrong = dict(outcomes), {k: "DOWN" for k in outcomes}
    late_wrong = {k: "DOWN" if k[0] == "2026-08-21" else "UP" for k in outcomes}
    r = analysis.machine_check({"C": {1: wrong, 2: wrong, 3: right}, "U": {1: wrong, 2: late_wrong, 3: wrong}}, outcomes)
    assert r["sessions"] == 2 and r["U-C repeat 1, laptop"]["estimate"] == 0
    assert r["U-C repeat 2, GitHub"]["estimate"] == 1 == r["repeat 2 minus repeat 1"]["estimate"]
    assert r["U-C repeat 2, GitHub"]["stock_days"] == 4
