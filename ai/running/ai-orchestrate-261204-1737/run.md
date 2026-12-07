# Run: final-invoice-move-out
Contract: triển khai plan docs/superpowers/plans/2026-12-05-final-invoice-move-out.md (spec cùng tên). Effects: chỉ commit local, không push/PR/merge. Base: develop @ 5998cd3.
Non-goals: ngoài plan. Lưu ý: frontend/src/constants/strings.ts ở main checkout có sửa đổi chưa commit của người dùng (đổi tên An Cư Home, FAQ thú cưng) — không đụng, không stage.
Acceptance: make check xanh trên nhánh tích hợp; Review Focus của plan có test.
| id | intent | unit | ownership | deps | checks | risk | tier/effort | status |
|---|---|---|---|---|---|---|---|---|
| be | Task 1-2 | Agent worktree | backend/**, .claude/rules/domain-invariants.md | - | pytest/ruff/mypy | R2 money | t3 opus/medium | queued |
| fe | Task 3-4 | Agent worktree | frontend/** | - (stub fetch) | npm test/typecheck/lint | R1 | t2 sonnet/medium | done (b571b72, diff only frontend, strings only additions) |
Arbiter: t4 high.
Decisions: "2 plan" = hai tính năng trong một plan. Task 1-2 một job vì chung constants/messages/router; fe song song vì ownership rời.
