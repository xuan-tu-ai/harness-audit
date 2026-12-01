# SkillsBench experiment

Does Claude Code do better with each task's curated Skills? Ten tasks from
[SkillsBench](https://github.com/benchflow-ai/skillsbench) (Li et al., NeurIPS 2026; Apache License 2.0),
run as container tasks: harness A is Claude Code as shipped, harness B adds the task's own `skills/`
(`task_skills: true`). How the ten were chosen is in `selection.yaml`.

The task files are not in this repository (about 80 MB of data). To fetch them:

```bash
git clone https://github.com/benchflow-ai/skillsbench /tmp/skillsbench
git -C /tmp/skillsbench checkout 2adce5ab404c
python scripts/import_skillsbench.py /tmp/skillsbench examples/skillsbench/tasks --list examples/skillsbench/selection.yaml
python scripts/check_container_tasks.py examples/skillsbench/tasks   # reference solutions score 1, start states 0
harness-audit run examples/skillsbench/experiment.opus.yaml --dry-run
```

Needs a running Docker daemon, the `claude` CLI on the host (mounted into each container) and the API key in
the variable named by `adapter_options.api_key_env`.
