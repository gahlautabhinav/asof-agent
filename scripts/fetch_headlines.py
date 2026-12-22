"""Download matched headlines for every study session. Resumable; prints counts only, never titles.

Sessions saved before file counts were kept are downloaded again and compared with the saved copy.
"""
import ctypes
import hashlib
import json
import sys

import coverage_check as cov
from sessions import CAL


def keep_awake():
    """Ask Windows not to sleep while this process runs. Ends with the process; changes no settings."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)


def main():
    keep_awake()
    log_path = cov.ROOT / "evidence/headlines.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    days = [d.strftime("%Y-%m-%d") for d in CAL.sessions_in_range(cov.START, cov.END)]
    cov.RAW.mkdir(parents=True, exist_ok=True)
    for i, day in enumerate(days, 1):
        path = cov.RAW / f"{day}.jsonl"
        if day in log and path.exists():
            continue
        text, counts = cov.download(day)
        if path.exists():
            counts["same_as_first_download"] = path.read_text(encoding="utf-8") == text
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
        saved = path.read_text(encoding="utf-8")
        log[day] = {**counts, "rows": saved.count("\n"), "sha256": hashlib.sha256(saved.encode()).hexdigest()}
        log_path.write_text(json.dumps(dict(sorted(log.items())), indent=1) + "\n", encoding="utf-8", newline="\n")
        print(i, day, log[day]["rows"], counts, flush=True)
    print("done", len(log), "of", len(days))


if __name__ == "__main__":
    main()
