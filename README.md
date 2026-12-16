# agent-skills

Agent skills for Claude Code, Codex and other coding agents, installed with the [skills CLI](https://github.com/vercel-labs/skills).

| Skill | What it does |
|---|---|
| [`milestone`](skills/milestone/SKILL.md) | Runs multi-session, multi-repo work from one set of project docs split into milestones, with Orca workers doing the implementation |
| [`task-flow`](skills/task-flow/SKILL.md) | Creates Project Hub tasks and moves them through their states, so each person's weekly report reads straight from the task board |

## milestone

For work too big for one session: a new project, a feature that spans repos, or a refactor. `init` turns a design doc into project docs — `PRODUCT.md` as the single source of truth, plus `WORKING.md`, `DECISIONS.md` and `BLOCKED.md` — and cuts the work into milestones. For each milestone, a coordinator session writes briefs, runs one Orca worker per repo, and has a separate worker verify the result before anything is merged.

### Requirements

- [Orca](https://orca.dev).
- Optional: [Codex](https://github.com/openai/codex), used as the verification worker. Without it, a fresh worker verifies instead.

### Install

```bash
npx skills add serile/agent-skills --skill milestone -g
```

Then run `/milestone setup` once per machine. It checks each item and asks before changing anything:

- Installs Orca's `orca-cli` and `orchestration` skills, which the coordinator uses to run workers.
- For Claude Code, adds two settings that keep workers from filling their context: `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=50`, so sessions compact at about half their context, and the `scripts/orca-send-guard.py` hook, which blocks `orca orchestration send` to a worker whose context is 50% or more full. `CONTEXT_GUARD_PERCENT` changes that limit; a worker it cannot measure (a Codex worker, an Orca error) is let through.
- Optionally writes the Orca task delegation guideline — when agents hand everyday, non-milestone work to Orca worktrees, and how they clean up after a merge — into your global `CLAUDE.md` or `AGENTS.md`, or into one project's `CLAUDE.local.md`.
- Reports Orca repos whose worktree base is a local branch, or whose setup script in the Orca app hides the repo's `orca.yaml`.

Update with `npx skills update milestone -g`, then rerun `/milestone setup` to bring the guideline up to date. Do not edit the installed copy; updates overwrite it.

### Usage

```text
/milestone setup                                 set up this machine: Orca skills, worker context settings, delegation guideline
/milestone init <project> [design doc path …]   create the project docs and milestones, then wait for approval
/milestone start <project> <n>                   start milestone n
/milestone end <project> <n>                     close milestone n after you have checked the results
/milestone resume <project>                      take over a milestone after the coordinator session broke off or was cleared
/milestone <project>                             read the project docs (worker briefs start with this)
```

While a milestone runs, the coordinator keeps a one-page state board, `STATE.md`, in the milestone's output folder: the Orca Run ID, where the milestone is, which brief each worker runs and what it is waiting for, and the next step. It is overwritten, never appended, and deleted at `end`. `resume` rebinds the Run, rereads worker status and mail from Orca, and carries on from there.

Orca closes a worker's terminal when it finishes, but a Codex worker's conversation stays in the list of your Codex app (ChatGPT, Codex desktop). Once the coordinator has read a Codex worker's report, it deletes that conversation permanently with `scripts/close-codex-worker.py`, and `end` deletes any the milestone left behind. The report itself stays in the report file. Pass `--archive` to archive instead (`codex unarchive <id>` brings one back). A conversation you have already opened in the app is held by the app; delete it there.

### What stays on your machine

- `~/.agents/milestone/projects.md` — your project registry. Created on first run; `init` adds a row per project, including Extra permissions: what the agent may do without asking in that project.
- What `setup` added, in the files you chose: the delegation guideline block (between `milestone-orca` markers) and the Claude Code settings.
- Output folder — worker reports, verification results, baselines and each running milestone's `STATE.md`. `~/.gstack/projects/<workspace>/` if you use gstack, otherwise `~/.agents/milestone/artifacts/<workspace>/`.

### Language

The skill is written in English. Project docs and briefs are written in the language you work in.

### Default permissions

Without asking, the agent commits and pushes on the project's feature branch once the done criteria pass, and commits the project docs. When you close a milestone with `end`, it removes that milestone's merged worktrees and their local branches (including the starting branches Orca creates with each worktree); remote branches stay. It asks before merging into default branches, opening PRs, deploying to production, creating repos or changing external services. See section 4 of [SKILL.md](skills/milestone/SKILL.md).

## task-flow

For teams that run their weekly report from Project Hub tasks: what each person finished last week and what they take on this week. The skill creates tasks and moves them through their states; the rules for a task (states, size, assignee, title, body) live in Hub's task writing guide, which the skill reads on every run. Change the rules there, not in the skill.

### Requirements

- The Project Hub MCP server (`mph`) connected to your agent.

### Install

```bash
npx skills add serile/agent-skills --skill task-flow -g
```

Update with `npx skills update task-flow -g`.

### Usage

Ask in your own words, or run `/task-flow`:

```text
리뷰 위젯에 별점 필터 넣는 작업 만들어줘     create a task: checks for duplicates, asks whether it is for this week, shows a draft
RVA-8 시작할게                            started → processing
RVA-8 끝났어                              finished → done if a production deploy is still to come, otherwise complete
CCC-25 운영 반영됐어                       live in production → complete
지난주에 한 일 정리해서 태스크 작성하고 이번 주 할 일 정하자
                                          weekly review: proposes state changes and new tasks from your Hub tasks
                                          and last week's commits, plans this week, then sums up both weeks
                                          in a few plain lines to read out at the weekly report
```

The weekly review reads your commits in the repo you start the agent in, the git repos inside it, and repos its `CLAUDE.md`, `AGENTS.md` or `CLAUDE.local.md` point to. Work without commits (design, meetings, research) shows up only if it is already a task or you name it.

### Default permissions

Without asking, the agent changes a task's state when your words settle it. It asks before creating a task or adding a checklist item to an existing one, and when a state change takes judgment, such as whether a production deploy is still to come. The weekly review shows the whole plan and changes nothing until you say yes; it only reads git history. It assigns each task it creates to you, since Hub can leave the assignee empty or fill in someone else, and never assigns anyone else.

### Language

The skill is written in English. It talks to you, and writes task titles and bodies, in the language you work in.

## License

[MIT](LICENSE)
