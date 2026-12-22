"""Headline selection and prompt layout, fixed by the preregistration. No data access, no model calls.

Accepts only records served by gateway.py and, in arms U, T and O, the typed leaks from leaks.py.
Run directly to rewrite prompts/examples/ from made-up data.
"""
import datetime as dt
import hashlib
import random
from pathlib import Path
from zoneinfo import ZoneInfo

from gateway import Gateway, Record, Served
from leaks import LateStory, Outcome, late_stories
from stories import decision_time

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
NY, UTC, SEED = ZoneInfo("America/New_York"), dt.timezone.utc, 20261222
NEWEST, EXTRA = 5, 3


def url_hash(story):
    return hashlib.sha256(story.record.payload["url"].encode()).hexdigest()


def rng(session, ticker, purpose):
    return random.Random(f"{SEED}|{session}|{ticker}|{purpose}")


def select(session, ticker, clean, late):
    """Return the ordered stories for C and for U/T as (story, is_late) lists."""
    clean = sorted(clean, key=lambda s: (-s.first_seen.timestamp(), url_hash(s)))
    newest, older = clean[:NEWEST], sorted(clean[NEWEST:], key=url_hash)
    late = sorted(late, key=url_hash)
    extra_c = rng(session, ticker, "clean").sample(older, min(EXTRA, len(older)))
    extra_u = rng(session, ticker, "late").sample(late, min(EXTRA, len(late)))
    order = list(range(NEWEST + EXTRA))
    rng(session, ticker, "order").shuffle(order)

    def place(extra, is_late):
        slots = {i: (s, False) for i, s in enumerate(newest)}
        slots.update({NEWEST + i: (s, is_late) for i, s in enumerate(extra)})
        return [slots[i] for i in order if i in slots]  # empty slots are skipped

    return place(extra_c, False), place(extra_u, True)


def headline(story, is_late, arm):
    if is_late and arm == "U":
        when = "unknown"
    else:
        when = story.first_seen.astimezone(NY if is_late else UTC).isoformat(timespec="seconds")
    return f"- [Publish Time: {when}] {' '.join(story.record.payload['title'].split())}"


def check(arm, session, bars, clean, late, outcome):
    """Refuse anything that did not come through the gateway for this session, or a leak in the wrong arm."""
    now = Gateway(decision_time(session)).as_of
    for s in [*bars, *clean]:
        if type(s) is not Served or s.as_of != now:
            raise TypeError("prices and stories must be served by the gateway at this session's decision time")
    for x in late:
        if type(x) is not LateStory or x.decision != now or arm not in ("U", "T"):
            raise TypeError("late stories are allowed only in arms U and T, for this session")
    if (outcome is not None) != (arm == "O") or (arm == "O" and (type(outcome) is not Outcome or outcome.decision != now)):
        raise TypeError("the outcome is required in arm O and refused elsewhere")


def stock_block(arm, session, ticker, name, bars, clean, late=(), outcome=None):
    check(arm, session, bars, clean, late, outcome)
    with_clean, with_late = select(session, ticker, clean, late)
    chosen = {"N": [], "C": with_clean, "O": with_clean, "U": with_late, "T": with_late}[arm]
    lines = [headline(s, is_late, arm) for s, is_late in chosen] or ["- none"]
    if arm == "O":
        lines.append(f"Outcome: this stock closed {'HIGHER' if outcome.direction == 'UP' else 'LOWER'} than it opened today.")
    prices = [s.record.payload for s in sorted(bars, key=lambda s: s.event)]
    return (PROMPTS / "stock_block.txt").read_text(encoding="utf-8").format(
        ticker=ticker, name=name, headlines="\n".join(lines),
        prices="\n".join(f"{p['session']}, {p['open']:.2f}, {p['close']:.2f}" for p in prices))


def user_prompt(blocks):
    """Blocks come in universe rank order, the same in every arm and session."""
    return (PROMPTS / "user.txt").read_text(encoding="utf-8").format(stock_blocks="\n".join(blocks))


def examples():
    """One prompt per arm from made-up data, sent through the real gateway."""
    session, now = "2026-07-08", decision_time("2026-07-08")
    close = now.replace(hour=16, minute=0)

    def story(kind, i, minutes):
        when = now + dt.timedelta(minutes=minutes)
        url = f"https://example.com/{kind}/{i}"
        return Record("example", url, when, when, {"title": f"Made-up {kind} headline {i}", "url": url})

    def bar(d):
        return Record("example", f"bar {d}", f"2026-06-{d}T20:00:00Z", f"2026-06-{d}T20:00:00Z",
                      {"session": f"2026-06-{d}", "open": 100 + d / 10, "close": 100 + d / 9})

    records = [story("clean", i, -30 * i) for i in range(1, 12)] + [story("late", i, 45 * i) for i in range(1, 7)]
    gate = Gateway(now)
    bars, clean, late = gate.serve(map(bar, range(20, 30))), gate.serve(records), late_stories(records, now, close)
    few_clean, few_late = clean[:2], late[:1]
    out = {}
    for arm in "NCUTO":
        leak = arm in "UT"
        up, down = (Outcome(d, gate.as_of) if arm == "O" else None for d in ("UP", "DOWN"))
        out[arm] = user_prompt([
            stock_block(arm, session, "AAA", "Example A", bars, clean, late if leak else (), up),
            stock_block(arm, session, "BBB", "Example B", bars, few_clean, few_late if leak else (), down)])
    return out


if __name__ == "__main__":
    for name, text in examples().items():
        (PROMPTS / "examples" / f"{name}.txt").write_text(text, encoding="utf-8", newline="\n")
