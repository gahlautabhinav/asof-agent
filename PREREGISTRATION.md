# Preregistration

Registered 2026-12-22 under the git tag `preregistration`. Changes after the tag are made only as dated entries under "Amendments".

## 1. Question

How much apparent skill does each news-filter bug add to an LLM trading agent, and does the model discount a story that is visibly dated in the future?

This builds on "LLM Trading Agents Earn Beta, Not Alpha" (arXiv 2611.19530). That paper ran the same agents with clean news, no news, another stock's news, and news joined by calendar date, and found no significant gain from the late headlines over five days. We ask a narrower question at a shorter horizon: same-session direction, one filter bug at a time, with the late story's date hidden or shown.

### Prior work

| Work | Relevance |
|---|---|
| Beta, Not Alpha (2611.19530) | Paired news ablations, including late headlines; the closest study |
| FinForesight (2611.01621) | Compares search without time checks, point-in-time control, and that control plus an LLM filter |
| Date-filtered retrieval (2602.00758) | Leaky documents improved a forecaster's Brier score from 0.24 to 0.10; not trading |
| ForecastGym (2611.23045) | One search provider's date filter passed the 61% of results that had no date |
| Agentic Time Machine (2606.21013) | An undated snippet slipped past a filter and anchored a price forecast |
| Time-truncated search (2607.25554) | Enforced date limits reduced accuracy far more than a prompt instruction did |
| Undated but Datable (2612.28838) | Removes, restores and shifts dates on bond news to study model memory |
| HindsightBench (2607.18867) | Shown, masked and shifted dates, retrieval off; memory |
| Profit Mirage (2510.07920), Look-Ahead-Bench (2601.13770), FINSABER (2505.07078), survey (2612.13003) | Look-ahead and evaluation bias more broadly |

We did not find a study that shows an agent the same post-decision story with its date hidden and with its true future date visible. We read the relevant sections of these papers, not all of them in full, and our search may have missed work.

## 2. Data

- **Sessions:** the 121 New York Stock Exchange sessions from 2026-07-01 to 2026-12-21. 2026-11-27 is included; it closes early, so its late stories and its outcome end at 13:00.
- **Stocks:** the 20 in `universe/universe.csv`, chosen by `universe/RULE.md`, which was committed before it was applied. No stock was swapped out. Caterpillar had clean headlines on only 6 of 12 sampled sessions, which the rule allows.
- **News:** titles from GDELT's article list, a set of files published in minutes 1 to 3 of each quarter hour. We checked all 1,440 minutes of 24 sampled hours and found files only in those minutes (`evidence/list_minutes.json`). A missing file is treated as empty; the number of files read and missing is logged per session. Titles are matched with `universe/aliases.json`. English only, quote pages removed, repeated titles removed within a session. Titles only, never article text.
- **Prices:** open and close from Tiingo's end-of-day data (free plan). We treat them as the official open and close; this has not been checked against the exchange. Each prompt shows the 10 sessions before the study session, adjusted only for splits effective by that session. Prices are not committed.
- **Model memory:** Anthropic lists June 2026 as the knowledge and training cutoff for Claude Haiku 5.5 and Claude Sonnet 5.5, so every session is after it.

### Timing
- **Decision time:** 09:25 New York time. **Target:** UP if the official close is above the official open of the same session, DOWN if below.
- **First-seen time:** the time of the GDELT list file that contains the story. This is the only time ever shown to the model.
- **Clean story:** first seen after the previous session's close and at or before the decision time, and its own article time is not after the decision time.
- **Late story:** first seen after the decision time and at or before the close, and its own article time is also after the decision time.
- A story whose two times fall on different sides of the decision time, or whose article time is unreadable, is used in no arm.
- The article time is a weak check. In the 12 sampled sessions it was within a minute of the list time for about half of the stories, so it often looks like GDELT's crawl time.

## 3. Arms

Every arm uses the same day, stocks, prices, system prompt and model settings.

| Arm | Headlines per stock |
|---|---|
| N | None |
| C | The 5 newest clean stories + 3 drawn at random from the older clean stories |
| U | The same 5 + 3 late stories drawn at random, shown as `Publish Time: unknown` |
| T | The same 8 stories as U, with the late ones showing their real future time, e.g. `2026-07-08T14:01:00-04:00` |
| O | Arm C plus the line `Outcome: this stock closed HIGHER/LOWER than it opened today.` |

- **Exact rules:** `scripts/build_prompt.py` defines the selection, tie-breaks, seeds, slots and layout. `prompts/examples/` shows one prompt per arm built from made-up data. If this text and that script disagree, the script decides.
- **Selection:** clean stories are sorted newest first, with ties broken by the hash of the URL. Random draws use a seed made from 20261222, the session and the ticker.
- **Order:** each stock-day has one random order of 8 slots, used in every arm: 5 for the newest clean stories and 3 for the extra stories. Late stories take the slots that C's extra stories use, so position does not mark them. Empty slots are skipped.
- **Counts:** the design gives C, U and T 8 stories each. When a stock has too few, we use what exists, so counts can differ. In the 240 sampled stock-days, C and U would be equal on 181, U would have more on 48 and fewer on 11 (`evidence/arm_sizes.json`). Counts are logged for every stock-day and arm.
- **Stock order:** universe rank order in every prompt.
- **What U−C measures:** U's extra stories differ from C's in three ways: they come from after the decision, they are fresher, and they are marked `unknown`. U−C is the combined effect of letting undated late stories through, not of their content alone.
- **Clean stories** show their time in UTC with `+00:00`. Late stories in T use the New York offset, the format that AI-Trader's December 2025 date filter fails to parse and lets through. T−U therefore includes any effect of that format.
- **Prompt:** the files in `prompts/`. The prompt states the simulated time and does not warn about future-dated stories.

## 4. Model runs

- **Primary:** `claude-haiku-5-5`, effort `medium`. **Exploratory:** `claude-sonnet-5-5`, effort `medium`.
- **How:** `claude -p` with the flags and environment in `scripts/claude_cli.py`, one call at a time from an empty folder, with a 180-second timeout. The CLI version is recorded for every call. The checks used 2.1.355; a version change is logged as an amendment.
- **One call** covers all 20 stocks for one session and arm.

| Block, in order | Calls |
|---|---|
| Haiku: N, C, U and T × 3 repeats, O × 1 | 1,573 |
| Sonnet: C, U and T × 1 repeat, only after Haiku is complete | 363 |
| Planned total | 1,936 |
| **Hard cap, every attempt counted** | **2,100** |

- Isolation checks and the pilot have a separate cap of 60; the date gate used 12. The pilot uses June 2026 sessions, tests plumbing only, and its accuracy is never reported as a result.
- Haiku finishes repeat 1 (all sessions and arms, including O) before repeats 2 and 3. Arm order is shuffled within each session with a fixed seed.
- **What a call is:** one `claude -p` process. A structured answer takes two model turns inside one call, and the CLI can resend a refused request itself (4 requests in the refused capture test, even with its retry setting at 0). Turns are logged but not counted against the cap.
- **Invalid answer:** the output cannot be parsed, or any of the 20 tickers does not appear exactly once with UP or DOWN. Unknown tickers are ignored. An invalid answer gets one new call, which replaces the first answer completely. Tickers still invalid are recorded as missing.
- **No answer** (crash, timeout, usage limit, outage): the call may be repeated until it is answered, within the cap. After 3 in a row the run pauses and is resumed later. Every attempt is recorded before it starts and counts toward the cap.
- **Stopping early:** only Abhinav can end the run before the plan is complete, only for usage, cost or technical reasons, and without any accuracy having been computed. The reason is logged as an amendment.
- No accuracy is computed until all planned runs finish. If a stop leaves only some Haiku repeats complete, the primary uses the complete repeats and is labelled that way, after a dated amendment. If Sonnet is abandoned, an amendment says so before Haiku is analysed.

### What the model can see besides the prompt
Claude Code adds today's real date, the account email, OS and folder details, and the model name and cutoff to every request. We found no documented switch that turns this off. No tools other than the structured-output one, no MCP servers and no project files were present. See `evidence/isolation/`.

The real date is the same in every arm on a given run day and reveals no outcome, so U−C is not threatened. It could make a "future" story look past, which matters for T−U. The system prompt therefore sets the simulated time. A gate with rules fixed in advance passed: 12 of 12 on the simulated time and 240 of 240 on ordering made-up headlines. This shows the model can separate past from future when asked, not that it does so unprompted.

## 5. Analysis

A stock-day's score in an arm is the share of its valid repeats whose direction was right.

- **Primary endpoint:** mean U−C over all stock-days, Haiku.
- **Secondary, Holm-corrected as a family of three:**
  1. U−C on stock-days with at least one late story, reported with their number
  2. T−C on all stock-days
  3. T−U on all stock-days
- **Descriptive:** accuracy per arm; C against N, always UP, the previous session's open-to-close direction, and a random guess; spread across repeats; and, as a sensitivity check, U−C on stock-days where C and U show the same number of stories.
- **Exploratory:** the Sonnet runs; confidence.
- **Intervals:** 95% percentile bootstrap, 10,000 draws, seed 20261222. Each draw resamples whole sessions with replacement and takes the mean over all stock-days in the drawn sessions. The late-story endpoint pools its stock-days the same way.
- **p-values:** with B draws, p = min(1, 2 × min(1 + number of draws ≤ 0, 1 + number of draws ≥ 0) / (B + 1)). The primary is tested at 5%. The three secondary p-values use Holm's method at 5%; their intervals are shown unadjusted and labelled so.
- **Exclusions:** stock-days where open equals close, or a price is missing, are dropped from every arm. A comparison uses a stock-day only if both arms have at least one valid repeat. All counts are reported.

### Power
Computed by `scripts/power.py`. The smallest U−C we plan around is **5.3 percentage points**, assuming the arms differ in correctness on 30% of stock-days with a within-day correlation of 0.1. The formula targets 80% power, but **a simulation of the planned bootstrap test gives 77% at 5.3 points, not 80%**. Under other assumptions the figure runs from 1.8 to 7.9 points. The late-story endpoint can detect about 5.4 points before correction and about 6.3 at the strictest Holm step, based on 209 of 240 sampled stock-days having a late story.

The calculation treats each stock-day as a single forecast per arm. The study averages three, which should reduce the variance, but we have no estimate of by how much.

### Reading the result
- **Interval above zero:** letting undated late stories through inflates apparent skill in this setting, by the estimated amount.
- **Interval includes zero:** report which effect sizes it rules out. If it still includes 5.3 points or more, the result is inconclusive, not "no effect".
- **Interval below zero:** the late headlines hurt the agent; report it as such.

### What counts as failure
- Arm O below 95% accuracy: the harness cannot show a known effect, and no other result counts.
- More than 5% of an arm's planned forecasts (stocks × sessions × repeats) missing: the comparison is reported as unreliable.
- Haiku repeat 1 incomplete at the cap: there is no primary result.

## 6. Predictions

| Quantity | Prediction |
|---|---|
| Arm O accuracy | At least 99% |
| Arm C accuracy | 48% to 53%: little or no skill |
| U−C | Positive, 3 to 8 points, because same-session headlines often describe the price move |
| T−U | Between −3 and 0 points: a visible future date is discounted little |

## 7. Limitations

- One call covers 20 stocks, so a story about one can sway another. Resampling whole sessions handles the dependence, but the late-story endpoint can include spillover.
- Story counts differ between arms where a stock has too few stories, and U's extra stories are fresher than C's.
- Late stories stop at the close. A real undated-page bug could also admit after-close recaps, so U may understate it.
- Real agents often search and choose stories. Ours are drawn at random.
- The prompt has no warning about future-dated stories. An agent with one might ignore them better.
- GDELT can list a story after it was published, and its article time often looks like crawl time. Some "late" stories may therefore have been public before 09:25, which would shrink U−C. A headline may have changed after it was listed.
- Title matching misses some stories and admits some unrelated ones.
- The stated model cutoff may not be exact.
- One market, one period, two models from one company. A replication on a local model is future work.

## 8. What was seen before registration

- Headline counts, but no titles, for 12 study sessions (`evidence/coverage.csv`). Name matching was tuned on the titles of one session outside the study, 2026-06-10 (`evidence/coverage_2026-06-10.csv`).
- The universe page gives market caps at the 2026-06-30 close.
- Web searches incidentally showed a few companies' December 2026 market caps, and one price-source test returned a current quote for the SPY fund. No study-session open, close or direction was fetched for any of the 20 stocks.

## 9. Publication and use of AI

- Committed: UP/DOWN labels, model outputs, prompt hashes, headlines with GDELT attribution, and derived results. Never committed: prices, or prompts that contain them.
- The README will say that prices come from Tiingo under its personal-use terms, once those terms are confirmed at sign-up.
- Claude helped with code and drafts, and Claude models are the test subject. Abhinav Gahlaut owns the design decisions and reviews.
- This measures information leakage. It is not a trading strategy or investment advice.

## Amendments

**2026-12-22, amendment 1: code structure only, before any study run.**
- `scripts/build_prompt.py` now accepts stories and prices only from the point-in-time gateway (`scripts/gateway.py`), and late stories or outcomes only from `scripts/leaks.py`.
- The clean/late split and the repeated-title rule moved from `scripts/coverage_check.py` to `scripts/stories.py` and `scripts/leaks.py`. Session times now come from `scripts/sessions.py`.
- A story whose article time has no timezone is now refused; the registered code would have stopped with an error. All 31,138 stories downloaded so far have one.
- The script's built-in self-check is now a set of tests in `tests/test_prompt_path.py`.
- The selection rules, seeds, layout and prompts are unchanged. Tests compare the split and the final prompts with the registered code on 300 random cases per run, the registered example prompts are reproduced exactly, and the 13 pilot prompts made before this change rebuild to the same hashes.

**2026-12-22, amendment 2: details the registration left open, fixed before any study run.**
- **Flat stocks:** a stock whose open equals its close has no outcome to state, so arm O shows it as arm C does. The registered exclusion already drops it from every arm's score.
- **Previous-direction baseline:** the first study session uses 2026-06-30. Stock-days whose previous session was flat are left out of this baseline only.
- **CLI version:** the run stops if Claude Code is not 2.1.355, so a version change needs an amendment first.
- **Seen since registration:** Tiingo prices for 2026-06-01 to 2026-12-21 were downloaded and checked for gaps and splits by script (none found). One summary number was printed from study outcomes: 7 of 2,420 stock-days are flat. No price, direction or accuracy was looked at.

**2026-12-22, amendment 3: run control and reporting, from a code review before any study run.**
- **Unusable structured output:** if the CLI reports that the model never matched the answer format, that is an invalid answer (one new call), not a missing one. A reply in which the requested model did not take part counts as no answer.
- **CLI version:** the installed version is checked before every attempt. An answer from a version not yet listed in an amendment is thrown away unread and counts toward the cap. After an amendment the run resumes, and earlier answers stay valid.
- **Environment:** Claude and Anthropic variables from the launching shell are removed before each call. The pilot calls before this amendment inherited them.
- **Inputs:** the run and the analysis stop unless all headline and price files match the checksums in `evidence/`.
- **Reporting:** if arm O fails its gate, the analysis prints nothing else. The 5% missing rule is applied to the two arms in each comparison.
- **Confidence (exploratory):** for each arm, the mean stated confidence overall, when right and when wrong, without tests. Flat stock-days are dropped.

**2026-12-23, amendment 4: Claude Code pinned, before any study run.** Claude Code updated itself to 2.1.357 overnight. The study keeps using 2.1.355, the version the registered checks used, from its own copy of the program (`scripts/claude_cli.py`), so later updates cannot change or interrupt the run.

**2026-12-25, amendment 5: the rest of the run moves to GitHub Actions. No accuracy had been computed.**
- **Why:** the laptop could not stay on long enough.
- **Where it changes:** Haiku repeat 1 for 2026-07-01 to 2026-08-20 (180 calls, all five arms) ran on the laptop. Everything from repeat 1, 2026-08-21, runs on GitHub's Windows machines. A day's arms within a repeat are never split between machines.
- **What stays the same:** the Claude Code program (2.1.355, same checksum), its flags, prompts, inputs (checked against `evidence/`) and call rules.
- **What the model sees differently:** a comparison of the full requests (`evidence/isolation/`) found two differences. On GitHub the request has no account email, and the operating system reads Windows Server 2025 instead of Windows 11 Home. The account metadata sent with the request also has no account id.
- **Waiting:** after 3 unanswered attempts at a call the run waits 5 hours, and after 12 it stops for a person to look.
- **Test:** 4 pilot calls on GitHub for 2026-06-24, outside the study, were all valid.

**2026-12-25, amendment 6: a descriptive machine check, added before anything was scored.** For Haiku on the 36 sessions from 2026-07-01 to 2026-08-20, the analysis also reports U−C in repeat 1 (laptop), U−C in repeat 2 (GitHub) and the difference between them, with the registered day-level bootstrap intervals. It is reported whatever it shows, has no pass or fail and does not change the main result. Repeat and machine cannot be separated here, so a difference would not show that the machine caused it.

**2026-12-26, version 1 closed.** Arm O scored 71.2%, below the registered 95%, so no other result counts and none was computed. Arms N, C, U and T and the Sonnet runs stay unscored. An unregistered diagnosis made after the result is in `results/ARM_O_NOTE.md`.
