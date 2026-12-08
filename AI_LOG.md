# AI use log

Course rule: for every AI-assisted task, write which tool, for what task,
what we changed ourselves, and one mistake the AI made.
Each member adds their own rows. Newest at the bottom.

| Date | Member | Tool | Task | What we changed / checked | One mistake the AI made |
|---|---|---|---|---|---|
| 2026-12-05 | Member 1 | Claude Code (Claude Opus) | Find and fix the VibeHub image-scan vulnerabilities (old OpenSSL, old setuptools inside pip) | Reviewed the Dockerfile change, uploaded it to GitHub, rebuilt and deployed on VibeHub, confirmed the vulnerability list was empty | Its first local check of the Dockerfile commands failed because its own helper script garbled the backslashes; it had to rewrite the check |
| 2026-12-05 | Member 1 | Claude Code (Claude Opus) | Stop secrets from reaching GitHub (`.gitignore`, `.dockerignore`) after a `.env.local.` file with a token was pushed | Deleted the leaked file on GitHub, revoked the old token and created a new one ourselves (the AI never saw the new value) | It did not catch the file name with a trailing dot (`.env.local.`) until we showed it a screenshot of the repo |
| 2026-12-06 | Member 1 | Claude Code (Claude Opus) | Read the project slides and write a step-by-step guide and team split | Checked the plan against the slides; asked the teacher for the official FR-01 to FR-24 list | It labelled a diagram box as "green" when it was blue; we fixed the caption |
| 2026-12-06 | Member 1 | Claude Code (Claude Opus) | Projects, epics, requirements (FR-01 to FR-08) in `devtrack/plans.py`, `models.py`, templates, tests, pipeline | Tested creating a project, epic and requirement on the live site; checked the GitHub pipeline was green | It did not add Bootstrap even though our team chose it |
| 2026-12-08 | Member 1 | Claude Code (Claude Opus) | Link PostgreSQL on VibeHub, build, deploy, pin `setuptools` to an exact version | Linked the database ourselves in the VibeHub UI (the AI cannot), tested creating a project, epic and requirement on the live site | It started the build before checking that our first database link had actually saved; the link had not saved, so we had to redo it before deploying |
