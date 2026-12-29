# V0.4.1 intent routing evaluation

The nine prompts in [evaluate_intents.py](../scripts/evaluate_intents.py) are fictional. They test exact ordered intents, role-filtered tool selection, multi-intent requests, unrelated chat, Tamil emergency screening, and Hindi, Tamil and Tanglish appointment paraphrases. Expected intents were fixed before the live pass.

| Check | Result |
| --- | ---: |
| Deterministic baseline | 5/9 exact ordered intent lists |
| Initial hybrid pass | 8/9 exact ordered intent lists |
| Final hybrid pass | 9/9 exact ordered intent lists |
| Planner invocations | 4 |
| Correct final intents on planner invocations | 4/4 |
| Final first planner call | 20.2 s |
| Final subsequent planner calls | 9.2–10.9 s |

The initial pass classified “When am I due back at the clinic?” as a report request. After the planner prompt described return-visit timing as an appointment read, the same prompt passed. Both runs use the same small fictional suite. The local model can still misunderstand intent or exceed its time budget.

The offline checks verify ordered plans, per-role allowlists, Tamil emergency handling, unavailable fields, and rejection of a proposed clinical identifier. Proposed actions supply intent hints to the existing cards. The backend resolves identifiers, rechecks access and stages consequential actions for confirmation.

Run the current suite with `.\.venv\Scripts\python.exe -m scripts.evaluate_intents --live --output data/intent-routing.json`. Omit `--live` for the deterministic comparison.
