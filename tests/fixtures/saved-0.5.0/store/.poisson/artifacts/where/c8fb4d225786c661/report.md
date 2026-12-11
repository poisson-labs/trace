ok  41 of 160 tries failed; each one's last step was a tool call (not necessarily the cause)

# Poisson Trace · where runs die · agent after

## Summary

- Read: agent after (mock-agent): 160 tries, each placed at the step where it stopped.
- Question: At which step do failing tries stop?
- Answer: 41 of 160 failed. Each failure's last step was a tool call (not necessarily the cause), between step 3 and step 20.
- Next: See whether a change moved this: `poisson-trace compare "agent before" "agent after" --store store --event violated --event timeout --max-mde-hr X`, choosing X before you look.

## Before you act on this

- The step is where a try stopped, not where it went wrong; the kind of step is that of its last step, not the cause. Check what passing tries end on before reading it as one part's fault.
- One run shows where tries stop, not whether a change moved anything.

## Run

- run: agent after (20261104T162928Z-1596) · target: mock-agent · t_unit: tool_calls · status: complete · no cap
- Prove's tally: rows 160 · with outcome 160 · no outcome 0 · timed out 0 · infra 0 · other 0
- placement: placed 160 · died 41 · ended 119 · timed out 0 · capped 0 · excluded 0
- events: timeout, violated

## Share not yet failed, by step

Aalen–Johansen over leaf-span index: finishing without failing and timing out are ends of their own, and only capped tries are censored; band: bootstrap 95%, resampling inputs, B = 1,000, seed = 0.

| step | at risk | failed | not yet failed | 95% band |
|---|---|---|---|---|
| 3 | 160 | 2 | 0.988 | 0.975 – 1.000 |
| 4 | 158 | 3 | 0.969 | 0.938 – 1.000 |
| 5 | 155 | 1 | 0.963 | 0.925 – 1.000 |
| 6 | 154 | 2 | 0.950 | 0.900 – 1.000 |
| 7 | 152 | 5 | 0.919 | 0.837 – 1.000 |
| 8 | 147 | 1 | 0.912 | 0.825 – 1.000 |
| 9 | 101 | 1 | 0.906 | 0.812 – 1.000 |
| 10 | 94 | 1 | 0.900 | 0.800 – 1.000 |
| 11 | 89 | 1 | 0.894 | 0.787 – 1.000 |
| 13 | 76 | 2 | 0.881 | 0.762 – 1.000 |
| 14 | 71 | 1 | 0.875 | 0.750 – 1.000 |
| 18 | 29 | 1 | 0.869 | 0.737 – 1.000 |
| 20 | 23 | 20 | 0.744 | 0.419 – 1.000 |

median step of the failed tries: 18
the share failed stayed under one half: 0.256 by the last failure
not yet failed by step 3: 0.988 (0.975 – 1.000)

## Where they die, by kind of step

Aalen–Johansen: each kind's share of tries failed by step 20, and the share that timed out; band: bootstrap 95%, resampling inputs, B = 1,000, seed = 0.

| kind | tries | share by step 20 | 95% band |
|---|---|---|---|
| tool | 41 | 0.256 | 0.000 – 0.581 |
| timed out | 0 | 0.000 | 0.000 – 0.000 |

the kinds' shares add to the share failed, 1 − not yet failed = 0.256 (1 − 0.744); timed out is an end of its own and not among them

## What this cannot say

- The step index is where the run stopped, not why. A run that died at a tool step may have gone wrong three steps earlier.
- Capped runs are censored at their last recorded step. If they would have died soon after, the curve is optimistic by that much. A run that timed out ends where it stopped, counted beside the kinds and not as a death; the header counts both.
- Excluded rows are not on the curve; the header counts them by reason.
- On one run, this is a description. Only a comparison of two stored runs on the same cells says whether anything moved, and only within what it could not have detected.

next: poisson-trace compare "agent before" "agent after" --store store --event violated --event timeout
