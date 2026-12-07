# Run ai-orchestrate (in hợp đồng ra Word)
Plan: docs/superpowers/plans/2026-12-07-contract-docx-export.md · Spec: docs/superpowers/specs/2026-12-07-contract-docx-export-design.md
Base: develop @ 0842844. Effects allowed: local commits only (no push, no PR, no merge to develop).
Boundaries: BE job owns backend/** + .claude/rules/api-contract.md; FE job owns frontend/**. Non-goals per spec.
Arbiter: fable/high (fresh context, subagent).

| id | intent | unit | ownership | deps | tier/effort | status |
| be | implement T1-T3 | Agent worktree | backend/**, .claude/rules/api-contract.md | - | opus/high | done (3e33ea9,cbf9053,101341a; verified) |
| fe | implement T4 | Agent worktree | frontend/** | - | opus/medium | done (27e6600, verified) |

Integration: ai-orchestrate-261207-1103-integration @ 6f0041b (worktree /tmp/claude-501/integ3). Checks green: BE 281p/1s, ruff, mypy, FE 162 tests.
Arbiter round 1: dispatched (agent a82d3239dfb40ba98, fable/high).
BE deviation to surface: Wifi + Phi dich vu chung left blank by default (unit mismatch / no service code).

Arbiter round 1: PASS, 4 in-scope findings -> fix1 (agent a6af7b52acab7f293, opus) for #1 zone-limited Ben B labels, #2 control chars, #3 rounding; #4 filename (FE ignores Content-Disposition) -> decision: keep room-based name, fix spec wording.
Git note: spec/plan commits had landed on main (user had switched to main); cherry-picked to develop (9fbcc82,20eb5c9,c379988) and reset local main to 6ab1e61 (= origin/main).

fix1 done (fb07861,ff24b24,d480dfa,f083523), ff-merged into integration; BE 292 passed (incl. template-vs-original test), ruff, mypy clean. Spec wording fixed on develop. Awaiting user merge instruction.

Merged into develop as b78a714 (spec add/add conflict resolved by keeping develop version). make check green. Worktrees removed.
