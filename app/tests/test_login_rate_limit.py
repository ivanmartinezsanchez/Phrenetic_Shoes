from concurrent.futures import ThreadPoolExecutor

from app.utils.rate_limit import LoginRateLimiter


def test_limiter_uses_sliding_window_and_does_not_extend_it_on_rejection():
    time = [0.0]
    limiter = LoginRateLimiter(clock=lambda: time[0])
    assert limiter.retry_after('first') is None
    time[0] = 10
    for _ in range(4):
        assert limiter.retry_after('first') is None
    assert limiter.retry_after('first') == 50
    time[0] = 60
    assert limiter.retry_after('first') is None
    assert limiter.retry_after('first') == 10
    time[0] = 70
    assert limiter.retry_after('first') is None


def test_limiter_does_not_evict_active_addresses_when_capacity_is_reached():
    time = [0.0]
    limiter = LoginRateLimiter(max_addresses=2, clock=lambda: time[0])
    assert limiter.retry_after('first') is None
    assert limiter.retry_after('second') is None
    assert limiter.retry_after('third') == 60
    assert len(limiter._attempts) == 2
    time[0] = 60
    assert limiter.retry_after('third') is None
    assert len(limiter._attempts) == 1


def test_concurrent_attempts_cannot_exceed_the_limit():
    limiter = LoginRateLimiter(clock=lambda: 100.0)
    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(lambda _: limiter.retry_after('same-address'), range(20)))
    assert results.count(None) == 5
    assert sum(result == 60 for result in results) == 15
