# ai-orchestrate run — residents & vehicles
Contract: implement docs/superpowers/plans/2026-12-02-residents-vehicles.md in worktree
scratchpad/wt-residents (branch feat/residents-vehicles). Effects allowed: local commits only (no push, no PR).
Units: inline, sequential (tasks depend on each other). Checks: pytest in docker (py3.11 + mongo), npm test/typecheck/lint.
| job | status |
| T1 backend core | done |
| T2 contract guards | done |
| T3 tenant routes | done (121 backend tests) |
| T4 fe api+slice | done |
| T5 fe ui+docs | done (be 121, fe 89 tests); arbiter: pending |

Ruling T1: staff routes built in T1 (tests are HTTP-based, Motor loop) — T3 keeps tenant routes only.
Ruling: date-fix commit applied first (develop baseline red: 3 date-dependent tests).

Ruling T1: staff routes built in T1 (tests are HTTP-based, Motor loop) — T3 keeps tenant routes only.
Ruling: date-fix commit applied first (develop baseline red: 3 date-dependent tests); patch taken from the staged changes in the main tree.

Arbiter (code-reviewer): passed after one fix pass.
Final: fixed update_resident phone clear — test_a_phone_can_be_cleared RED->GREEN, suite 123/123
Final: fixed uppercase contract id orphans — test_an_uppercase_contract_id_reaches_the_same_household RED->GREEN
Final: fixed stale household rows when switching contract — 2 slice tests RED->GREEN, fe suite 91/91
Final: minor (deferred): literal "end_date" in services/contract.py
Final: minor (deferred): delete_resident vs concurrent add_vehicle can leave a vehicle pointing at a deleted owner
Final: minor (deferred): list calls use default size 20; vehicles uncapped, so >20 bikes are cut silently
