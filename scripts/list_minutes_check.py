"""Which minutes does GDELT's article list publish? Checks every minute of sampled hours."""
import datetime as dt
import json
import random
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "https://data.gdeltproject.org/gdeltv3/gal/{:%Y%m%d%H%M}00.gal.json.gz"


def status(t):
    for _ in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(t), method="HEAD"), timeout=20) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404
        except OSError:
            pass
    return "error"


rng = random.Random(20261222)
start = dt.datetime(2026, 7, 1)
hours = sorted(start + dt.timedelta(hours=h) for h in rng.sample(range(174 * 24), 24))
minutes = [h + dt.timedelta(minutes=m) for h in hours for m in range(60)]
with ThreadPoolExecutor(12) as pool:
    codes = list(pool.map(status, minutes))
found = Counter(t.minute % 15 for t, c in zip(minutes, codes) if c == 200)
result = {"hours_sampled": [h.isoformat() for h in hours], "minutes_checked": len(minutes),
          "files_by_minute_of_quarter_hour": dict(sorted(found.items())), "errors": codes.count("error")}
(Path(__file__).resolve().parent.parent / "evidence/list_minutes.json").write_text(json.dumps(result, indent=1) + "\n")
print(result["files_by_minute_of_quarter_hour"], "errors", result["errors"], "of", len(minutes))
