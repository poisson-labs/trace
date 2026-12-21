# store-0.2.0

A store written by the released poisson-trace 0.2.0, kept as it was written, so the tests read a
stored run that has none of the three row keys later versions add (`source_id`, `started_at`,
`ended`).

How it was made, in a fresh Python 3.11 environment and an empty folder of its own:

```
python3.11 -m venv env
env/bin/python -m pip install "poisson-trace==0.2.0" "poisson-prove==0.4.0"
cp tests/fixtures/ingest/otel/datadog/old.jsonl tests/fixtures/ingest/otel/datadog/new.jsonl .
for v in old new; do
  env/bin/poisson-trace import otel $v.jsonl --store store-0.2.0 --run $v \
    --started 2026-11-30T15:00:00Z --episode-from trace --case-from attr:case.id \
    --outcome-from attr:eval.outcome --failed fail
done
```

Both packages came from PyPI (numpy 2.4.6, pandas 3.1.2, pyarrow 26.0.1 resolved beside them).
The runs `old` and `new` hold 16 rows each: 10 and 4 missed.
