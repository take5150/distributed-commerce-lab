from collections.abc import Callable
from threading import BoundedSemaphore
from time import monotonic
from typing import TypeVar

from prometheus_client import Counter
from requests import RequestException
from shared.http import Unavailable

OPTIONAL_TIMEOUT = 1.5
optional_slots = {name: BoundedSemaphore(2) for name in ("inventory", "shipping")}
degraded = Counter(
    "lab_gateway_dependency_degraded",
    "Optional downstream reads that failed or exceeded the concurrency limit",
    ["service", "reason"],
)
Result = TypeVar("Result")


def optional_read(service: str, fetch: Callable[[float], Result]) -> Result | None:
    slots = optional_slots[service]
    if not slots.acquire(blocking=False):
        degraded.labels(service, "busy").inc()
        return None
    try:
        return fetch(monotonic() + OPTIONAL_TIMEOUT)
    except (Unavailable, RequestException):
        degraded.labels(service, "unavailable").inc()
        return None
    finally:
        slots.release()


def remaining_time(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise Unavailable()
    return remaining
