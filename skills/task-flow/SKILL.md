---
name: task-flow
description: Create Project Hub tasks and move them through their states with the mph MCP server, so each person's weekly report (done last week, doing this week) reads straight from the task board. Use when the user asks to create a task ("작업 만들어", "태스크 만들어줘", "create a task"), or says a task is planned for this week, started, finished, tested on the dev server, live in production or dropped ("RVA-8 시작할게", "CCC-25 끝났어", "운영 반영됐어", "이건 안 하기로 했어"), or asks to turn last week's work into tasks and plan this week ("지난주에 한 일 정리해서 태스크 작성하고 이번 주 할 일 정하자"). Not for other Hub documents such as research, meeting notes or decision records.
---

# Task flow

Project Hub (the `mph` MCP server) holds the team's tasks, and the weekly report is read from their states. The rules for a task (states, size, assignee, title, body) live in Hub's task writing guide; this skill holds only the procedure. If the `mph` tools are missing, stop and tell the user to connect the mph MCP server.

## Language

This skill is written in English. Talk to the user, and write task titles and bodies, in the language the user works in.

## 1. Before anything else

1. Pick the project. A task key settles it. Otherwise, if the conversation or the repo points to one, go on with that guess and show it in the draft so the user can correct it there. If nothing points to one, show `list_projects` and ask. Pass `project` to every call.
2. Read the guide with `writing_guide(kind: "task", project)` and follow it over anything here.

Dates are Seoul time.

## 2. Create a task

Create tasks only when the user asks for them.

1. Get what to create. If the request is missing, ask and wait.
2. Look for overlap with `list_tasks(stage: "all")` and `search_docs`.
   - The same task exists: show its key and title, and ask whether to edit it or create a new one.
   - The guide's size rule makes it a checklist item and an unfinished task (backlog, todo or processing) covers it: offer to add it there (section 4).
   - The size rule makes it too big: suggest a split. Create a parent and child tasks only when the user says so.
3. Set the state from the user's words with the guide's state rules. If the words do not settle it, ask one question: is this for this week?
4. Draft the title, body (the guide's template), type, priority, state and parent. Do not ask for an assignee: the task goes to the user (step 6).
5. Show the draft as a table (project, title, type, priority, state, parent) with the body below it, and wait for a yes.
6. Call `create_task(title, body, type, priority, state, requestKey: title)`. Always pass `state`: without it Hub files the task as intake, which its board hides. Then call `update_task(task, assignees: ["me"])`, adding `parent` for a child task: `create_task` can leave the assignee empty or fill in someone else, and the weekly report reads tasks by assignee. If its reply shows a state other than the one you passed, set the state with `update_task` too. If Hub refuses `"me"`, find the user in `members` as in section 5, step 1, and pass that id. Reply with each key, title and URL.

## 3. Change a task's state

Change a state only when the user says so, never on your own reading of the work. That is how the guide's rule that a person changes the state holds when the user asks you to make the change.

1. Find the task by key, or by title in `list_tasks`. If several match, ask which.
2. Map the user's words to a state with the guide's state rules:

   | The user says the task is | New state |
   |---|---|
   | for this week | todo |
   | started | processing |
   | finished | done if a production deploy is still to come, otherwise complete |
   | tested on the dev server | release |
   | live in production | complete |
   | not going ahead | drop |

3. When the words settle the state, call `update_task(task, state)` without asking and reply with one line, `KEY: old → new`. Ask one question only when it takes judgment, usually whether a production deploy is still to come for a finished task.

## 4. Add a checklist item to an existing task

1. Show the task and the line you will add, and wait for a yes.
2. Call `doc_blocks(docId, section)` with the to-do heading of the guide's body template. Then call `add_text_block(type: "list", style: "todo", text, after: <the section's last item>)`. If the section holds only the template's empty item, fill that item with `update_block` instead.

## 5. Sort out last week and plan this week

Last week runs from last Monday 00:00 to this Monday 00:00, Seoul time (+0900). `members` and `writing_guide` return the same for every project, so pass any project key; the projects for tasks come from the evidence below.

1. Find the user in `members` by the git user name or email of the repo you run in. If no single member matches, ask.
2. Gather the evidence:
   - Every task: `list_tasks(stage: "all")` with no `project`. Use the user's tasks for state changes and everyone's for overlap.
   - The user's commits last week: the repo you run in, the git repos inside it, and repos its instruction files (`CLAUDE.md`, `AGENTS.md`, `CLAUDE.local.md`) point to. In each repo, run `git log --all --author=<that repo's git user.email> --since="<last Monday> 00:00 +0900" --until="<this Monday> 00:00 +0900"`; repos can use different accounts.
3. Propose one table, grouped by project:
   - An unfinished task of the user's (todo, processing, done or release) with evidence: its new state under the guide's state rules, with the commits as reason.
   - Committed work no task covers: a new task, grouped by the guide's size rule, never one per commit, in the state the work reached. Check it against everyone's tasks as in section 2, step 2, and show any overlap with someone else's task in its row.
   - Work no project fits: ask where it goes or whether to leave it out.
   Below the table, list the repos you read and ask whether the user also worked elsewhere. Say once that work without commits (design, meetings, research) shows up only if it is in a task or the user names it.
4. Ask what this week holds. Map each item to an existing task (backlog or intake moves to todo; todo and processing stay) or to a new task in todo.
5. Show the whole plan and wait for a yes; that yes is the user saying so for every state change in it. Apply it with `update_task` and `create_task` (section 2, step 6), then list each task you changed or created with its key, title and URL.
6. End the reply with a summary the user can read out at the weekly report: two short lists, last week and this week. Group by project and give each piece of work one line, in plain words a teammate outside the work follows: what it does and where it stands (live in production, on the dev server, in progress, starting). Leave out task keys, commit and PR details, milestone numbers and internal names, and fold small items into their project's line. Give it in the reply only; do not post it anywhere.
