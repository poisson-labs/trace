# store-0.6.0

A store written by the released poisson-trace 0.6.0, kept as it was written, so the tests read a
stored run whose rows have none of the six keys a later version adds (`service_name`,
`service_namespace`, `service_version`, `deployment_environment`, `memory_call_count`,
`memory_calls`) and whose spans hold no service.

How it was made, in a fresh Python 3.11 environment and an empty folder of its own:

```
python3.11 -m venv env
env/bin/python -m pip install "poisson-trace==0.6.0" "poisson-prove==0.7.4"
cp tests/fixtures/ingest/otel/datadog/old.jsonl tests/fixtures/ingest/otel/datadog/new.jsonl .
for v in old new; do
  env/bin/poisson-trace import otel $v.jsonl --store store-0.6.0 --run $v \
    --started 2026-11-30T15:00:00Z --episode-from trace --case-from attr:case.id \
    --outcome-from attr:eval.outcome --failed fail
done
```

Both packages came from PyPI (numpy 2.4.6, pandas 3.1.2, pyarrow 27.0.0 resolved beside them).
The runs `old` and `new` hold 16 rows each: 10 and 4 missed.

# main-pins.json

What main printed and stored before an import recorded a service or a memory call, taken by
`make_main_pins.py` beside it with main's package at the commit the file names. The script says what
each part is, and refuses a checkout whose `src/` is not that commit's.
