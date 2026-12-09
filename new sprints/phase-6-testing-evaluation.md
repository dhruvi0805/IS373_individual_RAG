# Phase 6 — Testing and evaluation

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-6-testing-and-evaluation).

## Prerequisite check

- [x] Phases 1–5 run locally in Docker. Expected activity IDs were defined in [the evaluation runner](../evaluate_prototype.py) before the first run.

## Scope

Evaluate retrieval, constraint handling, top picks, explanations, stage timing, and whether feedback can affect later ranking.

## Acceptance checks

- [x] Six local scenarios covered differing moods, budgets, energy and social preferences, missing limits, and zero eligible matches.
- [x] Every scenario with eligible matches surfaced at least one expected activity in the shortlist and final picks. Explanations passed the catalog fact check.
- [x] Saved candidate IDs, final picks, explanations, stage timings, and check outcomes in the [local evaluation report](../evidence/phase-6-local-evaluation.json). All 14 Python tests passed.

## Definition of done

Run the following from the repository root in PowerShell with Docker running:

```powershell
$env:DOPAMENU_PORT = '8001'
docker compose -p dopamenu-sprint1 up -d --build --wait
Get-Content -Raw evaluate_prototype.py | docker compose -p dopamenu-sprint1 exec -T app python -
```

The runner times the backend stages inside the container. The vector lookup figure includes SQLite setup and result assembly. The feedback check uses a temporary session and removes its test vote afterward.

## Adjustments from testing

- Clear indoor or outdoor requests now constrain candidate eligibility. The first indoor challenge test had included New-turn walk, an outdoor activity.
- The latest feedback from a session adjusts the recorded activity’s rank score by +0.06 for helpful or −0.12 for not for me. Hard limits still apply first. A fresh session starts with no feedback adjustments.

## Final run

- The indoor challenge selected ACT-20 and ACT-13, both indoor activities.
- Voting “Not for me” on ACT-32 moved ACT-01 to first in the same session. A fresh session retained the original order. The edited-limit and signed-receipt checks also passed.
- The five requests with picks took 1.86–6.31 seconds. Vector lookup and result assembly took 3.68–9.57 milliseconds across all six requests. Explanation generation accounted for the largest measured delay on the slowest request.
