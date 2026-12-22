"""Apply universe/RULE.md to the two archived pages and write universe/universe.csv."""
import csv
import hashlib
import html
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/universe"
SECTOR_CAP, SIZE = 3, 20


def text(cell):
    return html.unescape(re.sub(r"<[^>]+>", "", cell)).strip()


def sectors():
    page = (RAW / "sp500.html").read_text(encoding="utf-8")
    table = page.split('id="constituents"', 1)[1].split("</table>", 1)[0]
    rows = (re.findall(r"<td[^>]*>(.*?)</td>", r, re.S) for r in table.split("<tr")[1:])
    return {text(c[0]).replace(".", "-"): text(c[2]) for c in rows if len(c) > 3}


def ranked():
    page = (RAW / "cap.html").read_text(encoding="utf-8")
    for row in page.split("<tr")[1:]:
        code = re.search(r'class="company-code">(?:<span[^>]*></span>)?([^<]+)<', row)
        name = re.search(r'class="company-name">([^<]+)<', row)
        cap = re.search(r'data-sort="(\d{9,})"', row)
        if code and name and cap:
            yield text(code[1]).replace(".", "-"), text(name[1]), int(cap[1])


def pick():
    sector, used, chosen, order = sectors(), Counter(), [], list(ranked())
    assert [c for *_, c in order] == sorted((c for *_, c in order), reverse=True), "list is not in market-cap order"
    for ticker, name, cap in order:
        if ticker in sector and used[sector[ticker]] < SECTOR_CAP:
            used[sector[ticker]] += 1
            chosen.append((len(chosen) + 1, ticker, name, sector[ticker], cap))
    return chosen


if __name__ == "__main__":
    for f in ("cap.html", "sp500.html"):
        print(f, hashlib.sha256((RAW / f).read_bytes()).hexdigest())
    chosen = pick()
    assert len(chosen) >= SIZE
    with (ROOT / "universe/universe.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["rank", "ticker", "name", "sector", "market_cap_usd"])
        w.writerows(chosen[:SIZE])
    for row in chosen[:SIZE + 5]:
        print(*row, "" if row[0] <= SIZE else "(reserve)")
