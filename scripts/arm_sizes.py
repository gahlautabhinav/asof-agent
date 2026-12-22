"""Story counts per arm in the 12 sampled sessions, under the preregistered rules. Prints counts only."""
import json

import coverage_check as cov
import stories

days = sorted(p.stem for p in cov.RAW.glob("*.jsonl") if cov.START <= p.stem <= cov.END)
out = dict(sessions=len(days), stock_days=0, equal=0, u_more=0, u_fewer=0, with_late=0)
for day in days:
    clean, late, _ = stories.split(cov.session_rows(day), day)
    for t in cov.ALIASES:
        n_clean, n_late = (len(stories.for_ticker(x, t)) for x in (clean, late))
        c, u = min(8, n_clean), min(5, n_clean) + min(3, n_late)
        out["stock_days"] += 1
        out["equal"] += c == u
        out["u_more"] += u > c
        out["u_fewer"] += u < c
        out["with_late"] += n_late > 0
(cov.ROOT / "evidence/arm_sizes.json").write_text(json.dumps(out, indent=1) + "\n")
print(out)
