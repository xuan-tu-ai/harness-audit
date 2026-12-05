# Published results

Each folder here is the data behind one experiment reported in `docs/results/`: `runs.jsonl` (every scored
run, with its trace and the scorer's output), `manifest.yaml`, `experiment.yaml` and `report/audit.json`.
Workspaces and caches are not included. `harness-audit ui`, started from this checkout, lists these folders
as **Published**, and `harness-audit audit results/<name>/runs.jsonl -m results/<name>/manifest.yaml`
re-checks them.

The four experiments run before this convention existed (Opus 5.5 on Polyglot and SkillsBench, Haiku 5.5 on
10 and 40 SkillsBench tasks) lost their run data with the machine they ran on; only their write-ups in
`docs/results/` remain.
