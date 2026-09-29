from pa_sakha_core.settings import Settings

# A live eval request waits this long for a rate-limited key instead of failing its case, so a
# per-minute limit costs a pause, not a suite (pa_sakha_core.llm.keys).
EVAL_KEY_WAIT_S = 90.0


def eval_settings(*, model_trials: bool = False) -> Settings:
    """Settings for live evals. Their cases are synthetic (A-15), so they may use endpoints
    that train on content (free tiers, A-26), which the app never does."""
    return Settings(
        allow_training_endpoints=True, model_key_wait_s=EVAL_KEY_WAIT_S, model_trials=model_trials
    )
