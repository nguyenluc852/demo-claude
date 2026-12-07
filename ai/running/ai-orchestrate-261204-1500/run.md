# Run: homepage-additions
Contract: thực hiện plan docs/superpowers/plans/2026-12-04-homepage-additions.md. Allowed effects: local commits only (no push, no PR, no merge). Base: develop @ daae416.
Non-goals: ngoài plan; không dọn nợ kỹ thuật lẻ.
Acceptance: make check xanh trên nhánh tích hợp; Review Focus của plan có test.

| id | intent | unit | ownership | deps | checks | risk | tier/effort | status |
|---|---|---|---|---|---|---|---|---|
| backend | Task 1+2 | subagent worktree | backend/**, .claude/rules/domain-invariants.md | - | pytest, ruff, mypy | R2 (shared schema/API) | t3 opus / medium | queued |
| frontend | Task 3+4+5 | subagent worktree | frontend/** | - (stub fetch, song song) | npm test/typecheck/lint | R1 | t2 sonnet / medium | done (90548e8, diff confined to frontend; FE npm checks self-reported, re-verify at integration) |
Arbiter: t4 fable? writer max t3 -> arbiter t4 high (ceiling t4).
Decisions: BE và FE song song vì ownership rời nhau; FE tasks 3-5 chung strings.ts/config.ts/ContactForm nên một job.
