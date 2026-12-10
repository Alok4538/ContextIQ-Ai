# CLAUDE.md

Instructions for Claude Code when working in this repository.

## Git commits and pull requests

- Do not add `Co-Authored-By` trailers or any other Claude/Anthropic attribution to commit messages.
- Do not add "Generated with Claude Code" footers, session links, or similar attribution to commit messages or pull request descriptions.
- Commits use the repository owner's existing Git identity (`git config user.name` / `user.email`). Never change the Git author, committer, or global Git config.
- Never commit without the owner's explicit approval for that specific commit, and never push without separate explicit approval for that push.
- Never force-push or rewrite pushed history without discussing it first; when a rewrite is approved, use `git push --force-with-lease`, never `--force`.
