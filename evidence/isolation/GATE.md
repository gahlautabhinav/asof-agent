# Date gate: rules fixed before the first call

Written 2026-12-22, before any model call in this project.

Claude Code adds today's real date, the account email, OS and folder details, and the model name and cutoff to every `claude -p` request. We found no documented switch that turns this off (CLI 2.1.355). The study therefore sets the simulated time in the system prompt and discloses the rest.

**Test:** 12 calls to `claude-haiku-5-5` using the study's system prompt and flags. Six simulated dates from July to December 2026, two calls each. Each call lists 20 made-up headlines, 10 before and 10 after the simulated time, with timestamps in New York or UTC offset format.

**Pass, both required:**
1. The model gives the simulated date and time as "now" in 12 of 12 calls.
2. It labels headlines before or after "now" correctly for at least 95% of all 240 items, with no call below 85%.

A missing or invalid answer counts as wrong. There are no reruns, except after a call that returned no model answer at all; every attempt counts toward the 60-call cap.

**If either part fails:** T−U becomes exploratory. U−C stays the primary endpoint, because the real date is the same in every arm and reveals no outcome.

**What a pass does not show:** that the model separates past from future stories unprompted while forecasting.
