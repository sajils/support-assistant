# functools.wraps keeps the original function's name on the wrapper
import functools
# random adds jitter (randomness) to retry delays
import random
# time gives us a clock and sleep
import time
# defaultdict creates missing keys automatically; deque is a fast queue
from collections import defaultdict, deque

from .audit import audit


# ===================== RETRY WITH BACKOFF AND JITTER =====================
# A decorator with settings has three layers (Lesson 8):
#   retry(...)       receives the settings
#   decorator(func)  receives the function being decorated
#   wrapper(...)     runs every time that function is called
def retry(times: int = 3, base_delay: float = 0.2, max_delay: float = 2.0,
          retry_on: tuple = (ConnectionError, TimeoutError)):

    def decorator(function):

        @functools.wraps(function)
        def wrapper(*args, **kwargs):
            # Attempt 1, 2, 3...
            for attempt in range(1, times + 1):
                try:
                    # Success: return immediately
                    return function(*args, **kwargs)

                # Only the listed error types are retried; others fail straight away
                except retry_on as error:
                    # No attempts left: pass the error upwards
                    if attempt == times:
                        raise

                    # Exponential backoff: 0.2s, 0.4s, 0.8s..., never more than max_delay
                    backoff = min(max_delay, base_delay * 2 ** (attempt - 1))

                    # Full jitter: a random wait between 0 and the backoff
                    delay = random.uniform(0, backoff)

                    audit("retry", function=function.__name__, attempt=attempt,
                          error=repr(error), delay_seconds=round(delay, 3))

                    # Blocking sleep is fine: tools run in a worker thread (Day 5)
                    time.sleep(delay)

        return wrapper
    return decorator


# ===================== CIRCUIT BREAKER =====================
class CircuitBreaker:
    """Stops calling a failing service for a while, so requests fail fast."""

    def __init__(self, name: str, failure_threshold: int = 5, reset_seconds: float = 30.0):
        self.name = name                            # shown in audit records
        self.failure_threshold = failure_threshold  # failures in a row before opening
        self.reset_seconds = reset_seconds          # how long to stay open
        self.failures = 0                           # consecutive failures so far
        self.opened_at: float | None = None         # when it opened; None means closed

    # @property: read it like an attribute, breaker.state
    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        # time.monotonic() is a clock that never jumps backwards
        if time.monotonic() - self.opened_at >= self.reset_seconds:
            return "half-open"   # cooled down: allow a trial call
        return "open"            # still cooling down: block calls

    def allow_request(self) -> bool:
        return self.state != "open"

    def record_success(self) -> None:
        if self.state != "closed":
            audit("circuit_closed", circuit=self.name)
        self.failures = 0
        self.opened_at = None

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            if self.state != "open":
                audit("circuit_opened", circuit=self.name, failures=self.failures)
            # Open now (or re-open, if a half-open trial call failed)
            self.opened_at = time.monotonic()


# ===================== RATE LIMITER (SLIDING WINDOW) =====================
class RateLimiter:
    """Allows at most max_requests per key in any rolling window."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        # For each customer: a queue of request times.
        # defaultdict(deque) creates an empty queue the first time a customer appears.
        self.history: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> float | None:
        """None if allowed; otherwise the seconds to wait."""
        now = time.monotonic()
        timestamps = self.history[key]

        # Remove request times older than the window from the front
        while timestamps and now - timestamps[0] >= self.window_seconds:
            timestamps.popleft()

        # Limit reached: wait until the oldest request leaves the window
        if len(timestamps) >= self.max_requests:
            return self.window_seconds - (now - timestamps[0])

        # Allowed: record this request
        timestamps.append(now)
        return None