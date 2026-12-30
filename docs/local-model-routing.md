# Local AUTO routing

Orion's Decision Engine and hybrid planner dispatch supported calculations to CRE.
Language tasks use the existing deterministic classifier. AUTO selects from the
loopback Ollama inventory, never a cloud provider. No classifier model is loaded.

| Task preference | Initial local model |
| --- | --- |
| Short factual definition | gemma3:1b |
| General conversation, explanations, creative writing | llama3.2:3b |
| Summaries, structured output | granite3.3:2b |
| Code and debugging | granite-code:3b |

These are editable preferences, not benchmark results. In Settings, sign in as
administrator, enable Developer Mode, and open **Local AUTO routing**. Refresh the
catalog after installing a model yourself. Assign it a task and explicitly allow
visitor access if appropriate. Unassigned new models are not automatically trusted.
The size limit checks reported model file size, not predicted working memory.
Missing capabilities are unknown. Tasks requiring unsupported modalities are declined.

The policy is stored in `local_model_policy.json` beside the runtime provider
configuration. Until first save, the existing visitor model supplies the fallback.
Fallback must itself be installed, within the size budget and (for visitors) approved.
After a generation failure Orion does not retry with a second model. MANUAL uses
the existing provider settings. AUTO decisions do not change them.

To verify, send `2+2`, `Define inertia`, and `Debug this traceback`. Open Decision
Process for each. Inspect the reported execution, model, elapsed time and available
Ollama token counts. Remove visitor eligibility for a preferred model and repeat:
the visitor should get the approved local fallback or an unavailable explanation.
