# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Git Workflow

This repo is connected to `https://github.com/HadouK3nn/ai-lead-pipeline` (private).

**Commit and push regularly throughout all work** — after completing any meaningful unit of work (a feature, a fix, a refactor, a config change), commit and push immediately. Never leave significant progress uncommitted. This ensures work is never lost and the project can be reverted to any prior state.

```bash
git add <files>
git commit -m "type: short description"
git push
```

Conventional types: `feat`, `fix`, `chore`, `refactor`, `docs`, `test`.

Commit at logical checkpoints, not just at the end of a session. When in doubt, commit more often rather than less.
