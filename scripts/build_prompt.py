"""Headline selection and prompt layout, fixed by the preregistration. No data access, no model calls.

Accepts only records served by gateway.py and, in arms U, T and O, the typed leaks from leaks.py.
Run directly to rewrite prompts/examples/ from made-up data.
"""
import datetime as dt
import hashlib
import random
from pathlib import Path

from gateway import Gateway, Record, Served
from leaks import LateStory, Outcome, late_stories, outcome
from sessions import NY, UTC, times

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
SEED = 20261222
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


def check(arm, session, ticker, bars, clean, late, result):
    """Refuse anything that skipped the gateway, belongs to another session or stock, or leaks into the wrong arm."""
    now = times(session).decision
    if any(type(s) is not Served or s.as_of != now for s in [*bars, *clean]):
        raise TypeError("prices and stories must be served by the gateway at this session's decision time")
    if any(b.record.payload["ticker"] != ticker or not b.record.payload["session"] < session
           or b.event.astimezone(NY).date().isoformat() != b.record.payload["session"] for b in bars):
        raise ValueError("price bars must be this stock's, from earlier sessions, timed on their own day")
    if any(type(x) is not LateStory or x.session != session or arm not in ("U", "T") for x in late):
        raise TypeError("late stories are allowed only in arms U and T, for this session")
    if any(ticker not in s.record.payload["tickers"] for s in [*clean, *late]):
        raise ValueError("a story does not belong to this stock")
    if arm == "O":
        if type(result) is not Outcome or (result.session, result.ticker) != (session, ticker):
            raise TypeError("arm O needs this stock's outcome for this session")
    elif result is not None:
        raise TypeError("the outcome is allowed only in arm O")


def stock_block(arm, session, ticker, name, bars, clean, late, result, log):
    """Return one stock's part of the prompt and append to `log` exactly what it shows."""
    check(arm, session, ticker, bars, clean, late, result)
    with_clean, with_late = select(session, ticker, clean, late)
    chosen = {"N": [], "C": with_clean, "O": with_clean, "U": with_late, "T": with_late}[arm]
    lines = [headline(s, is_late, arm) for s, is_late in chosen] or ["- none"]
    if arm == "O":
        lines.append(f"Outcome: this stock closed {'HIGHER' if result.direction == 'UP' else 'LOWER'} than it opened today.")
    log.append({"session": session, "ticker": ticker, "arm": arm, "stories": len(chosen),
                "late_stories": sum(is_late for _, is_late in chosen), "outcome": result.direction if result else None,
                "shown": [{"id": s.record.id, "first_seen": s.first_seen.isoformat(), "late": is_late} for s, is_late in chosen]})
    prices = [s.record.payload for s in sorted(bars, key=lambda s: s.event)]
    return (PROMPTS / "stock_block.txt").read_text(encoding="utf-8").format(
        ticker=ticker, name=name, headlines="\n".join(lines),
        prices="\n".join(f"{p['session']}, {p['open']:.2f}, {p['close']:.2f}" for p in prices))


def user_prompt(blocks):
    """Blocks come in universe rank order, the same in every arm and session."""
    return (PROMPTS / "user.txt").read_text(encoding="utf-8").format(stock_blocks="\n".join(blocks))


def examples():
    """One prompt per arm from made-up data, sent through the real gateway."""
    session, stocks = "2026-07-08", {"AAA": "Example A", "BBB": "Example B"}
    t = times(session)

    def story(kind, i, minutes):
        when, url = t.decision + dt.timedelta(minutes=minutes), f"https://example.com/{kind}/{i}"
        return Record("example", url, when, when,
                      {"title": f"Made-up {kind} headline {i}", "url": url, "tickers": list(stocks)})

    def bar(ticker, day, end, opened, closed):
        return Record("example", f"{ticker} {day}", end, end,
                      {"ticker": ticker, "session": day, "open": opened, "close": closed})

    records = [story("clean", i, -30 * i) for i in range(1, 12)] + [story("late", i, 45 * i) for i in range(1, 7)]
    gate, log, out = Gateway(t.decision), [], {}
    clean, late = gate.serve(records), late_stories(records, session)
    for arm in "NCUTO":
        blocks = []
        for ticker, few, closed in (("AAA", False, 2), ("BBB", True, 0)):
            bars = gate.serve(bar(ticker, f"2026-06-{d}", f"2026-06-{d}T20:00:00Z", 100 + d / 10, 100 + d / 9)
                              for d in range(20, 30))
            blocks.append(stock_block(
                arm, session, ticker, stocks[ticker], bars, clean[:2] if few else clean,
                (late[:1] if few else late) if arm in "UT" else [],
                outcome(bar(ticker, session, t.close, 1, closed), session) if arm == "O" else None, log))
        out[arm] = user_prompt(blocks)
    return out


if __name__ == "__main__":
    for name, text in examples().items():
        (PROMPTS / "examples" / f"{name}.txt").write_text(text, encoding="utf-8", newline="\n")
