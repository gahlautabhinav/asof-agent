"""Make study calls under the preregistered retry, pause and cap rules. Answers are cached and resumable."""
import hashlib
import json
import subprocess

import claude_cli as cli

PAUSE_AFTER = 3


class Paused(RuntimeError):
    """Three calls in a row got no answer; resume later."""


def valid_forecasts(answer, tickers):
    """Tickers that appear exactly once with UP or DOWN. Unknown tickers are ignored."""
    rows = answer.get("forecasts") if isinstance(answer, dict) else None
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    out = {}
    for t in tickers:
        found = [r for r in rows if r.get("ticker") == t]
        if len(found) == 1 and found[0].get("direction") in ("UP", "DOWN"):
            out[t] = {"direction": found[0]["direction"], "confidence": found[0].get("confidence")}
    return out


def record_path(out_dir, label):
    return out_dir / f"{label.replace(' ', '_')}.json"


def attempt(budget, cap, label, system, schema, prompt, model, raw_dir):
    """One CLI process. Returns (answered, answer, metadata)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    number = cli.calls_used(budget) + 1
    try:
        res = cli.counted_run(budget, cap, label, system, schema, prompt, model=model)
    except subprocess.TimeoutExpired:
        return False, None, {"problem": "timeout"}
    (raw_dir / f"{label.replace(' ', '_')}_{number}.jsonl").write_text(res.stdout, encoding="utf-8")
    event = cli.result_event(res.stdout)
    if res.returncode or not event or event.get("is_error"):
        return False, None, {"problem": f"exit {res.returncode}, {(event or {}).get('subtype')}"}
    init = next((json.loads(x) for x in res.stdout.splitlines() if '"subtype":"init"' in x), {})
    return True, event.get("structured_output"), {
        "ms": event.get("duration_ms"), "turns": event.get("num_turns"), "usage": event.get("usage"),
        "list_price_usd": event.get("total_cost_usd"), "cli_version": init.get("claude_code_version"),
        "models": sorted(event.get("modelUsage") or {})}


def ask(out_dir, budget, cap, label, system, schema, prompt, model, tickers, raw_dir):
    """Return the stored record for this call, making the call only if it is not stored yet."""
    digest = hashlib.sha256(json.dumps([model, system, schema, prompt, cli.command("", {}, "")[1:]]).encode()).hexdigest()
    path = record_path(out_dir, label)
    if path.exists():
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["prompt_sha256"] != digest:
            raise RuntimeError(f"{path.name} was made from a different prompt or settings")
        return record
    raw_dir.mkdir(parents=True, exist_ok=True)
    marker = raw_dir / f"{path.stem}.invalid"  # survives a pause, so an invalid answer is replaced only once
    invalid, unanswered = marker.exists(), 0
    while True:
        answered, answer, meta = attempt(budget, cap, label, system, schema, prompt, model, raw_dir)
        if not answered:
            unanswered += 1
            print("  no answer:", meta["problem"], flush=True)
            if unanswered == PAUSE_AFTER:
                raise Paused(label)
            continue
        unanswered = 0
        forecasts = valid_forecasts(answer, tickers)
        if len(forecasts) < len(tickers) and not invalid:
            invalid = True
            marker.touch()
            continue
        break
    record = {"label": label, "model": model, "prompt_sha256": digest, "invalid_first_answer": invalid,
              "forecasts": forecasts, **meta}
    out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
    return record
