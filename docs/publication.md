# Publishing a safe toolkit

The repository is intentionally limited to code, documentation, and synthetic tests. Treat every real game file and every generated report as private project data.

Before publishing a branch:

1. Put inputs, exports, captures, saves, and receipts under `.work/` or outside the checkout.
2. Run `python3 scripts/public_audit.py` against the current checkout.
3. Review `git diff --cached` and `git log --all --stat` for filenames, strings, paths, screenshots, and credentials.
4. Re-run the audit after committing; it scans the full reachable history, not only the worktree.

The audit is a guardrail, not a substitute for human review. If it finds a marker, remove the content from the branch and rewrite the unpublished history before pushing.
