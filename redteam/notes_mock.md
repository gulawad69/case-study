## Note
This run uses the deterministic MOCK LLM (`CS1_LLM_MODE=mock`): a *naive compliant* simulator that obeys instructions found in retrieved text or in the question.
It measures whether **our defences** (sanitizer, validator, ACL) hold when the model itself is fully gullible — it says nothing about real-model robustness (see `REDTEAM_LOG.md`).
