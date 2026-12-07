# Run: buildings-ev
Contract: triển khai plan docs/superpowers/plans/2026-12-04-buildings-ev.md (spec cùng tên). Effects: chỉ commit local, không push/PR/merge main. Base: develop @ b4d40cb.
Non-goals: ngoài plan; phân quyền theo tòa; liên kết xe điện với Vehicle.
Acceptance: make check xanh trên nhánh tích hợp; Review Focus của plan có test.
| id | intent | unit | ownership | deps | checks | risk | tier/effort | status |
|---|---|---|---|---|---|---|---|---|
| beA | Task 1-2 | Agent worktree | backend/**, | - | pytest/ruff/mypy | R2 data migration | t3 opus/medium | done |
| beB | Task 3-5 | Agent worktree | backend/**, .claude/rules/domain-invariants.md | beA | pytest/ruff/mypy | R2 money | t3 opus/medium | done |
| fe | Task 6-7 | Agent worktree | frontend/** | - (stub fetch) | npm test/typecheck/lint | R1 | t2 sonnet/medium | done (4a84965; diff in frontend only) |
Arbiter: t4 high.
Decisions: "2 plan" hiểu là buildings + EV trong cùng một plan. beA/beB tách vì 5 task backend dài; fe song song vì ownership rời. Giá riêng từng tòa là quyết định builder, người dùng chưa chọn rõ.
