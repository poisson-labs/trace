different  failures come later after the change

# Poisson Trace · compare · agent before (before) and agent after (after)

## Summary

- Compared: before agent before against after agent after, on the same 4 inputs: 160 tries each. A try counts as failed when it ended timeout or violated.
- Question: Step by step, among tries still going, did the after version fail more or less often? You asked to see that rate change 1.5-fold, either way.
- Answer: Failures come later. 41 of 160 tries failed after and 72 of 160 before; if each input failed equally often under both versions, a gap at least this big, either way, would turn up less than once in 1,000 (counting tries as independent); after against before, the per-step failure rate is 0.22 times as high (0.14 to 0.35).
- Next: Compare how often each version fails overall: `poisson-trace fix-check "agent before" "agent after" --store store --event violated --event timeout --inputs all --max-mde X`, choosing X before you look.

## Before you act on this

- They started 2 s apart. Trace can't tell whether they were run side by side, so anything else that changed between them (the provider, the model behind the API, the day) may be part of the difference, in either direction.
- Both runs name the same target (mock-agent); Trace can't tell what differs between them, only what you tell it.
- A try that finished without failing counts as still going up to its last step, so this mixes how often and how early tries fail. Tries of the same input are counted as separate chances; if they are near copies, this is more confident than it should be.
- A 1.89-fold change means the per-step failure rate among tries still going rises 1.89 times, or falls to 0.53 of what it was; it is not the ratio of the failure counts.
- This asks whether failures come sooner or later among tries still going. Whether a version fails more often overall is fix-check's question, and on the same two runs the two can read differently.
- Before putting the difference down to the version, run both versions side by side.

## Run A (before)

- run: agent before (20261104T162926Z-b4d5) · target: mock-agent · t_unit: tool_calls · status: complete · no cap
- Prove's tally: rows 160 · with outcome 160 · no outcome 0 · timed out 0 · infra 0 · other 0
- placement: placed 160 · died 72 · ended 88 · timed out 0 · capped 0 · excluded 0
- events: timeout, violated

## Run B (after)

- run: agent after (20261104T162928Z-1596) · target: mock-agent · t_unit: tool_calls · status: complete · no cap
- Prove's tally: rows 160 · with outcome 160 · no outcome 0 · timed out 0 · infra 0 · other 0
- placement: placed 160 · died 41 · ended 119 · timed out 0 · capped 0 · excluded 0
- events: timeout, violated

## Comparison

log-rank, stratified by config cell over 4 common cells (excluded: 0 in A only, 0 in B only), unpaired, though the runs share a run_salt; α = 0.05.

| arm | placed | died | observed | expected |
|---|---|---|---|---|
| A (before) | 160 | 72 | 72 | 43.075 |
| B (after) | 160 | 41 | 41 | 69.925 |

statistic: χ² = 43.174 on 1 d.f., variance 19.379, p = 5.01e-11
direction: runs die earlier in A (before) than in B (after): runs die later in B
hazard ratio, after against before: 0.22 (0.14 to 0.35, 95%); Peto's one-step estimate from the observed, expected and variance above

The test compares, step by step, the failure rate among tries still going; the rows by step below and the curves `poisson-trace where` draws give the share of tries failed by a step. A version whose tries finish sooner can differ in one and not the other.

### Per kind

cause-specific log-rank, stratified by config cell, deaths of other kinds censored at their step; Benjamini–Hochberg at q = 0.05.

| kind | deaths A | deaths B | χ² | p | q | could not have detected a hazard ratio below |
|---|---|---|---|---|---|---|
| tool | 72 | 41 | 43.174 | 5.01e-11 | 5.01e-11 | 1.890 |

could not have detected a hazard ratio below 1.890 (from the log-rank's own information, its variance 19.379 over the common cells; 80% power, α = 0.05)

**different: runs die later in B (after) than in A (before) (log-rank, stratified by cell, p = 5.01e-11)**

## Failures by kind

Each failed try's kind of failure, by the built-in rules; the same rules classified both runs. Counts, not a test: the verdict above is about all failures together.

| kind | A | A share | B | B share | change |
|---|---|---|---|---|---|
| tool_error | 66 | 41.2% | 21 | 13.1% | -28.1 points |
| loop_detected | 6 | 3.8% | 15 | 9.4% | +5.6 points |
| step_limit | 0 | 0.0% | 5 | 3.1% | +3.1 points |
| all failures | 72 | 45.0% | 41 | 25.6% | -19.4 points |

of 160 tries of A and 160 of B; a try has one kind

Signals seen on tries, failed or not:

| signal | A | A share | B | B share |
|---|---|---|---|---|
| retry_storm | 78 | 48.8% | 50 | 31.2% |
| over_budget | 6 | 3.8% | 23 | 14.4% |

For the share of runs that fail, input by input, and the inputs that changed: poisson-trace fix-check A B --inputs all

## What this cannot say

- The step index is where the run stopped, not why. A run that died at a tool step may have gone wrong three steps earlier.
- Capped runs are censored at their last recorded step. If they would have died soon after, the curve is optimistic by that much. A run that timed out ends where it stopped, counted beside the kinds and not as a death; the header counts both.
- Excluded rows are not on the curve; the header counts them by reason.
- On one run, this is a description. Only a comparison of two stored runs on the same cells says whether anything moved, and only within what it could not have detected.

next: poisson-trace fix-check "agent before" "agent after" --store store --event violated --event timeout --inputs all
