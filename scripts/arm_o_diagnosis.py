"""NOT REGISTERED, written after the result. Did the model follow arm O's outcome line? Reads arm O only."""
import json
import re

import claude_cli as cli
import pilot
import runner
import study

SAID = {"HIGHER": "UP", "LOWER": "DOWN"}


def outcome_lines(prompt):
    """The stated direction per stock, or None for a stock without a line."""
    parts = re.split(r"(?m)^## (\S+) \(", prompt)
    found = {t: re.findall(r"(?m)^Outcome: this stock closed (HIGHER|LOWER) than it opened today\.$", text)
             for t, text in zip(parts[1::2], parts[2::2])}
    return {t: SAID[x[0]] if x else None for t, x in found.items()}


def answers(path):
    return {t: f["direction"] for t, f in json.loads(path.read_text(encoding="utf-8"))["forecasts"].items()}


def share(rows):
    return {"followed": sum(r["ok"] for r in rows), "lines": len(rows), "share": round(sum(r["ok"] for r in rows) / len(rows), 4)}


def main():
    study.verify_inputs()
    prices, rows, wrong = study.price_records(), [], 0
    for day in study.SESSIONS:
        told = outcome_lines(study.build(day, "O", prices)[0]["O"])
        got = answers(runner.record_path(study.RESULTS, study.label(study.HAIKU, 1, day, "O")))
        for i, (t, said) in enumerate(told.items()):
            p = prices[t][day].payload
            wrong += said != (None if p["open"] == p["close"] else "UP" if p["close"] > p["open"] else "DOWN")
            if said:
                rows.append({"day": day, "place": i, "said": said, "ok": got[t] == said, "move": abs(p["close"] / p["open"] - 1)})
    by_day = [share([r for r in rows if r["day"] == d])["share"] for d in study.SESSIONS]
    by_move = sorted(rows, key=lambda r: r["move"])
    june = {}
    for day in ("2026-06-10", "2026-06-17", "2026-06-24"):
        june[f"pilot {day}, made-up prices"] = (pilot.prompts(day, "NCUTO" if day != "2026-06-24" else "CUTO")[0]["O"], f"pilot {day} haiku O")
    real = study.build("2026-06-24", "O", prices)[0]["O"]
    june["dry run 2026-06-24, laptop"] = (real, "dry-run 2026-06-24 haiku O")
    june["dry run 2026-06-24, GitHub"] = (real, "dry-run-github 2026-06-24 haiku O")
    before = {}
    for name, (prompt, label) in june.items():
        got = answers(runner.record_path(cli.ROOT / "evidence/pilot", label))
        before[name] = share([{"ok": got[t] == said} for t, said in outcome_lines(prompt).items() if said])
    out = {
        "status": "not registered, done after the result, arm O only",
        "wrong_outcome_lines": wrong, "all": share(rows),
        "told HIGHER": share([r for r in rows if r["said"] == "UP"]), "told LOWER": share([r for r in rows if r["said"] == "DOWN"]),
        "laptop": share([r for r in rows if r["day"] <= "2026-08-20"]), "GitHub": share([r for r in rows if r["day"] > "2026-08-20"]),
        "by place in prompt": {f"{q + 1}-{q + 5}": share([r for r in rows if q <= r["place"] < q + 5]) for q in range(0, 20, 5)},
        "by size of move, smallest quarter first": [share(by_move[len(rows) * q // 4:len(rows) * (q + 1) // 4]) for q in range(4)],
        "days": len(by_day), "days at 95% or more": sum(s >= 0.95 for s in by_day), "days at 100%": sum(s == 1 for s in by_day),
        "June runs before the study": before,
        "June total": {k: sum(b[k] for b in before.values()) for k in ("followed", "lines")}}
    cli.write_atomic(cli.ROOT / "results/arm_o_diagnosis.json", json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
