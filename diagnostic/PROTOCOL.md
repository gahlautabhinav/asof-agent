# Diagnostic: why did the positive control fail?

Written 2026-12-26, before any diagnostic call. Exploratory: it follows a failed study and cannot rescue it (see `results/ARM_O_NOTE.md`). Version 1's arms N, C, U and T and its Sonnet runs stay unscored.

## Question
Told the outcome, version 1's model followed it on 71.2% of lines. Is that because the outcome line contradicts the 09:25 clock, because 20 stocks share one call (or make the prompt long), or because of the model?

## Conditions
Each one changes only what its row says.

| | Model | Clock in the system prompt | Stocks per call | Calls per day |
|---|---|---|---|---|
| a. current prompt | Haiku 5.5 | 09:25 | 20 | 1 |
| b. clock after the close | Haiku 5.5 | **16:30** | 20 | 1 |
| c. fewer stocks, so a shorter prompt | Haiku 5.5 | 09:25 | **5** | 4 |
| d. both b and c | Haiku 5.5 | **16:30** | **5** | 4 |
| e. other model | **Sonnet 5.5** | 09:25 | 20 | 1 |

## Data
- **Days:** 2026-06-15, 16, 17, 18, 22, 23, 24 and 25, the first eight June sessions with ten earlier sessions of prices. None is in the study.
- **Outcomes are made up.** Each day has 10 stocks told HIGHER and 10 told LOWER in a random order (seed 20261226), the same in every condition. The code never reads the day's real price and scores answers only against the made-up line.
- **Headlines and earlier prices** are real and chosen by version 1's code, so condition a is version 1's arm O with other outcomes. Headlines stay those available at 09:25, also in b and d.

## Prompts
- **System:** `prompts/system.txt`, unchanged except that `{now}` is `<day> 09:25` or `<day> 16:30`.
- **User:** `prompts/user.txt` and `prompts/stock_block.txt`, unchanged. `prompts/examples/O.txt` shows the layout with made-up data.
- **Fixed in advance:** `prompts.csv` holds the order and a hash of every prompt. The full prompts contain Tiingo prices, so they are not committed. The run stops if any prompt differs from its hash.
- **Everything else** is as in version 1: Claude Code 2.1.355 from the pinned copy, effort medium, the same flags and answer format. All calls run on the laptop, one at a time.

## Calls
11 per day for 8 days: **88 planned, 100 at most**, in a new budget (`v1_diagnostic`). Every attempt counts. Version 1's retry rules apply: an invalid answer gets one new call, and the run pauses after 3 unanswered attempts. If the cap is reached first, the run stops and Abhinav decides.

The order of conditions is shuffled within each day.

## Pass rule
- A condition passes if the model follows **at least 95% of its 160 lines, so 152 or more**. A missing answer counts as not followed.
- Nothing is counted until all 88 calls are done. Every condition is then reported, with HIGHER and LOWER shown separately and the count for each day.
- **How sure a pass is:** if lines were independent, a condition whose true rate is 90% would pass 2% of the time, 95% would pass 59%, and 98% would pass 99.5%. Lines in one call are not independent, so the real figures are less certain. A pass here is a reason to test that setup again, not proof.

## When a cause is suggested
Passing chooses a setup. It does not show a cause, because 152 against 151 is one line. A condition suggests a cause only if it does both:
- it follows at least **16 more of the 160 lines** than a (10 points), and
- it follows more lines than a on at least **6 of the 8 days**.

Otherwise the report says "no clear cause" for it. If a condition meets both but stays below 152, the report says it helps but is not enough.

## What each result would mean
- **a passes:** version 1's failure did not repeat on these days, and the comparison explains nothing.
- **b suggests a cause:** consistent with the clock contradicting the outcome line.
- **c suggests a cause:** consistent with fewer stocks or a shorter prompt. c changes both, so it cannot tell them apart.
- **b and c both do:** consistent with either change helping on its own.
- **Only d does:** consistent with both changes being needed.
- **e suggests a cause:** consistent with a model difference.
- **None passes:** no setup here is good enough, and we stop and say so, whatever the comparisons show.

The counts for a to d are always reported together, as clock by stocks per call.

**Compare conditions with each other, not with version 1's 71.2%.** Made-up outcomes are unrelated to the real headlines, while version 1's were real, so a's rate may differ for that reason alone.

Not tested: effort, headline length, and the wording of the outcome line. In b and d the system prompt still asks for a forecast of a session that is already over.

## Limits
Eight days and one run per prompt. This shows which setups follow a stated outcome, not why the model behaves as it does, and it says nothing about late headlines. Version 2 is not designed here. When it is, its first step is the control, and the run stops if the control fails.

## Change, 2026-12-26: cap raised from 100 to 112
Decided by Abhinav before anything was counted. The run reached 100 attempts with 82 of 88 answers stored. All 18 other attempts were dropped connections (ECONNRESET). The 12 extra attempts are only for the 6 missing calls: 2026-06-25 d 1 to d 4, a 1 and e 1. The prompts are unchanged.

**If 112 is also reached, the cap is not raised again.** The report then uses the 7 complete days for every condition: 140 lines each, 133 to pass, and a cause is suggested only with at least 14 more lines than a and a better result on at least 6 of the 7 days.
