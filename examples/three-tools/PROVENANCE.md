# Where the tasks came from

`tasks/depth-d1.jsonl` and `tasks/depth-d3.jsonl` were written by Poisson Tasks 0.5.0 (the
`poisson-tasks` package, from PyPI), with no model and no network, by this command, run in this
folder:

```text
poisson-tasks generate --knob depth --levels 1,3 --tasks-per-level 10 --out tasks/
```

Nothing in either file was edited afterwards. Tasks writes the same bytes on every run of that
command, so running it again and comparing is the check that these are its own. Their SHA-256:

```text
356f303974c51c25b1170106f9259ece948a05532b6792c836e832ca7580636c  tasks/depth-d1.jsonl
9f5c94c8fd47b2399eb8915ced13a498bf304d5ad7d2c893c1a01ffb841c1af6  tasks/depth-d3.jsonl
```

Each file holds 10 tasks, one a line. The two levels use the same 10 seeds, so a task at depth 3
is its depth 1 twin with two more steps.
