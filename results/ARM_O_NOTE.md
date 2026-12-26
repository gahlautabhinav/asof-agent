# Arm O diagnosis, 2026-12-26

**Not registered. Done after the result was committed (`9c2df81`). Arm O only.** Numbers: `results/arm_o_diagnosis.json`, from `scripts/arm_o_diagnosis.py`.

## Result
The model was told each stock's outcome and followed it on 1,719 of 2,413 lines (71.2%). The registered gate was 95%, so version 1 failed its positive control. It cannot say whether late headlines inflate apparent skill. This is not evidence of no effect.

Arms N, C, U and T and all Sonnet runs stay unscored.

## What the diagnosis shows
- **The lines were right.** All 2,420 stock-days agree with the prices. The 7 flat stock-days have no line.
- **The direction mattered.** Told HIGHER, the model answered UP on 82.8% of lines. Told LOWER, it answered DOWN on 60.0%.
- **The move to GitHub did not matter visibly.** Laptop 71.0%, GitHub 71.3%.
- **The size of the price move did not matter visibly.** 71.0%, 71.5%, 72.6% and 69.9% from the smallest to the largest quarter.
- **Earlier stocks did worse.** 64.7% for the first five in the prompt, 74.3% for the last five.
- **It was widespread.** The model followed at least 95% of the lines on 5 of 121 days, and all of them on none.

## We missed the warning
All five June runs of arm O, made before the study, already showed this: 14, 13 and 13 of 20 in the pilots, 12 and 16 of 20 in the dry runs, 68 of 100 in total. Claude reported only that the answers were valid, and the coordinator checked validity and hashes. Neither compared the answers with the outcome lines. Doing so would have stopped the full run.

## Possible causes, not tested
- The system prompt says it is 09:25 and to treat that as the present, while the line says the stock already closed today. The model may distrust the line.
- 20 stocks in one call, long headline blocks, or the effort setting.
