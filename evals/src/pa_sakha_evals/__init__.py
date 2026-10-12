from pa_sakha_core.settings import Settings

# A live eval request waits this long for a rate-limited key instead of failing its case, so a
# per-minute limit costs a pause, not a suite (pa_sakha_core.llm.keys).
EVAL_KEY_WAIT_S = 90.0


def eval_settings(*, model_trials: bool = False, training: bool = True) -> Settings:
    """Settings for live evals. Their cases are synthetic (A-15), so they may use endpoints
    that train on content (free tiers, A-26), which the app never does; `training=False`
    routes as the app does. Groq runs on the eval keys when `.env` names some, so an eval
    never spends the daily token cap the founder's own use needs."""
    settings = Settings(
        allow_training_endpoints=training, model_key_wait_s=EVAL_KEY_WAIT_S,
        model_trials=model_trials,
    )  # fmt: skip
    if settings.eval_groq_api_keys:
        settings = settings.model_copy(update={"groq_api_keys": settings.eval_groq_api_keys})
    # The billed Gemini project joins the evals (A-71, superseding the evals clause of A-30 and
    # A-31): it sits behind the free endpoints in each chain, so it takes the overflow when a
    # free key is out for the day, and it does not train on what it gets.
    return settings
