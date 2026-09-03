from app.data.build import get_stats


def get_health(mode: str = "real") -> dict:
    # get_stats(mode) raises ApiProblem(400, ...) if mode=synthetic was
    # requested but the synthetic dataset hasn't been built yet -- same
    # graceful-4xx contract as every other endpoint, rather than reporting
    # a misleadingly-empty "not_ready" 200.
    stats = get_stats(mode)
    ok = bool(stats) and stats.get("districts_loaded", 0) > 0
    return {
        "status": "ok" if ok else "not_ready",
        **stats,
    }
