from collections.abc import Iterator

from django.db.models import Min
from django.utils import timezone
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector

from .models import Order
from .saga import ORCHESTRATION_ACTIVE_STATES

MONITORED_STATES = {
    "orchestration": (*ORCHESTRATION_ACTIVE_STATES, "CONFIRMED"),
    "choreography": ("CREATED", "CONFIRMED"),
}


class OrderProgress(Collector):
    def describe(self) -> Iterator[GaugeMetricFamily]:
        yield GaugeMetricFamily(
            "lab_order_oldest_state_seconds",
            "Time since the oldest order entered its current automated state",
            labels=["mode", "state"],
        )

    def collect(self) -> Iterator[GaugeMetricFamily]:
        (metric,) = self.describe()
        rows = (
            Order.objects.filter(state__in=MONITORED_STATES["orchestration"])
            .values("mode", "state")
            .annotate(oldest=Min("updated"))
        )
        oldest = {(row["mode"], row["state"]): row["oldest"] for row in rows}
        now = timezone.now()
        for mode, states in MONITORED_STATES.items():
            for state in states:
                updated = oldest.get((mode, state))
                age = max(0, (now - updated).total_seconds()) if updated else 0
                metric.add_metric([mode, state], age)
        yield metric
