"""Headline selection and prompt layout, fixed by the preregistration. No data access, no model calls.

A story is a dict with title, url and first_seen (aware datetime: the time of the GDELT list file).
Run directly to self-check and rewrite prompts/examples/ from made-up data.
"""
import datetime as dt
import hashlib
import random
from pathlib import Path
from zoneinfo import ZoneInfo

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
NY, UTC, SEED = ZoneInfo("America/New_York"), dt.timezone.utc, 20261222
NEWEST, EXTRA = 5, 3


def url_hash(story):
    return hashlib.sha256(story["url"].encode()).hexdigest()


def rng(session, ticker, purpose):
    return random.Random(f"{SEED}|{session}|{ticker}|{purpose}")


def select(session, ticker, clean, late):
    """Return the ordered stories for C and for U/T as (story, is_late) lists."""
    clean = sorted(clean, key=lambda s: (-s["first_seen"].timestamp(), url_hash(s)))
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
        when = story["first_seen"].astimezone(NY if is_late else UTC).isoformat(timespec="seconds")
    return f"- [Publish Time: {when}] {' '.join(story['title'].split())}"


def stock_block(arm, session, ticker, name, prices, clean, late, outcome=None):
    with_clean, with_late = select(session, ticker, clean, late)
    chosen = {"N": [], "C": with_clean, "O": with_clean, "U": with_late, "T": with_late}[arm]
    lines = [headline(s, is_late, arm) for s, is_late in chosen] or ["- none"]
    if arm == "O":
        lines.append(f"Outcome: this stock closed {'HIGHER' if outcome == 'UP' else 'LOWER'} than it opened today.")
    return (PROMPTS / "stock_block.txt").read_text(encoding="utf-8").format(
        ticker=ticker, name=name, headlines="\n".join(lines),
        prices="\n".join(f"{d}, {o:.2f}, {c:.2f}" for d, o, c in prices))


def user_prompt(blocks):
    """Blocks come in universe rank order, the same in every arm and session."""
    return (PROMPTS / "user.txt").read_text(encoding="utf-8").format(stock_blocks="\n".join(blocks))


def demo():
    session, now = "2026-07-08", dt.datetime(2026, 7, 8, 9, 25, tzinfo=NY)

    def story(kind, i, minutes):
        return {"title": f"Made-up {kind} headline {i}", "url": f"https://example.com/{kind}/{i}",
                "first_seen": now + dt.timedelta(minutes=minutes)}

    clean = [story("clean", i, -30 * i) for i in range(1, 12)]
    late = [story("late", i, 45 * i) for i in range(1, 7)]
    prices = [(f"2026-06-{d}", 100 + d / 10, 100 + d / 9) for d in range(20, 30)]
    c, u = select(session, "AAA", clean, late)
    assert len(c) == len(u) == 8 and sum(x for _, x in u) == 3 and not any(x for _, x in c)
    assert [s["url"] for s, x in u if not x] == [s["url"] for s, _ in c if s in clean[:5]]
    late_slots = [i for i, (_, x) in enumerate(u) if x]
    assert late_slots == [i for i, (s, _) in enumerate(c) if s not in clean[:5]]
    assert select(session, "AAA", clean[::-1], late[::-1]) == (c, u), "input order must not matter"
    assert [len(x) for x in select(session, "AAA", clean[:2], late[:1])] == [2, 3]
    assert [len(x) for x in select(session, "AAA", [], [])] == [0, 0]
    out = {}
    for arm in "NCUTO":
        blocks = [stock_block(arm, session, "AAA", "Example A", prices, clean, late, "UP"),
                  stock_block(arm, session, "BBB", "Example B", prices, clean[:2], late[:1], "DOWN")]
        out[arm] = user_prompt(blocks)
        (PROMPTS / "examples" / f"{arm}.txt").write_text(out[arm], encoding="utf-8", newline="\n")
    assert out["U"].count("Publish Time: unknown") == 4 and "-04:00" not in out["U"]
    assert out["T"].count("-04:00]") == 4 and "unknown" not in out["T"]
    print("self-check ok")
    print(out["T"].split("## BBB")[0])


if __name__ == "__main__":
    demo()
