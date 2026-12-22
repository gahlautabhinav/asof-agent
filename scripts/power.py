"""Smallest detectable difference in directional accuracy between two paired arms.

Each stock-day gives +1 (only the leaky arm is right), -1 (only the clean arm) or 0 (same).
d = share of stock-days that are not 0; rho = within-day correlation of that value.
Formula: MDE = (z.975 + z.80) * sqrt(d * (1 + (m - 1) * rho) / (days * m)).
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DAYS, STOCKS = 121, 20


def mde(d, rho, m=STOCKS, days=DAYS, alpha=0.05):
    z = NormalDist().inv_cdf(1 - alpha / 2) + NormalDist().inv_cdf(0.80)
    return z * (d * (1 + (m - 1) * rho) / (days * m)) ** 0.5


def simulated_power(effect, d, rho, sims=2000, draws=1000, seed=20261222):
    """Power of the planned test (95% day-bootstrap interval excludes zero)."""
    rng = np.random.default_rng(seed)
    day_mean = np.clip(rng.normal(effect, (rho * d) ** 0.5, (sims, DAYS, 1)), -d, d)
    u = rng.random((sims, DAYS, STOCKS))
    up = (d + day_mean) / 2
    diff = np.where(u < up, 1, np.where(u < d, -1, 0)).mean(axis=2)
    weights = rng.multinomial(DAYS, [1 / DAYS] * DAYS, size=draws) / DAYS
    low, high = np.percentile(diff @ weights.T, [2.5, 97.5], axis=1)
    return float(((low > 0) | (high < 0)).mean())


def main():
    ds, rhos = (0.1, 0.2, 0.3, 0.4), (0.0, 0.05, 0.1, 0.2)
    print(f"Smallest detectable difference, points (80% power, 5% two-sided), {DAYS} days x {STOCKS} stocks")
    print("d \\ rho " + "".join(f"{r:>8}" for r in rhos))
    for d in ds:
        print(f"{d:<8}" + "".join(f"{100 * mde(d, r):8.1f}" for r in rhos))
    base = mde(0.3, 0.1)
    print(f"Planning case d=0.3 rho=0.1: {100 * base:.1f} points; simulated power there "
          f"{simulated_power(base, 0.3, 0.1):.2f}; false-positive rate {simulated_power(0, 0.3, 0.1):.3f}")
    path = ROOT / "evidence/coverage.csv"
    if path.exists():
        late = defaultdict(list)
        for row in csv.DictReader(path.open(encoding="utf-8")):
            late[row["session"]].append(int(row["late"]) > 0)
        share = np.mean([np.mean(v) for v in late.values()])
        m = share * STOCKS
        print(f"Late-story share in the sample: {share:.2f} ({m:.1f} stocks a day). Late-story endpoint: "
              f"{100 * mde(0.3, 0.1, m):.1f} points at d=0.3 rho=0.1, "
              f"or {100 * mde(0.3, 0.1, m, alpha=0.05 / 3):.1f} at the strictest Holm step")
        print(f"An effect only on late-story stock-days must be {100 * base / share:.1f} points there to give {100 * base:.1f} overall")


if __name__ == "__main__":
    sys.exit(main())
