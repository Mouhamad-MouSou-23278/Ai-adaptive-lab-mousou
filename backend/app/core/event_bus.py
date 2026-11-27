"""
Internal async DomainEventBus (Observer / Pub-Sub pattern) enabling decoupled
domain-driven communication between lab execution, diagnostics, event tracking,
BKT knowledge tracing, and adaptive rules updates.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Dict, List

logger = logging.getLogger(__name__)

EventHandler = Callable[["DomainEvent"], Coroutine[Any, Any, None]]


@dataclass(frozen=True)
class DomainEvent:
    event_type: str
    payload: Dict[str, Any]
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class DomainEventBus:
    """In-process async event bus preserving strict modularity across bounded contexts."""

    def __init__(self) -> None:
        self._subscribers: Dict[str, List[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        if handler not in self._subscribers[event_type]:
            self._subscribers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: EventHandler) -> None:
        if handler in self._subscribers[event_type]:
            self._subscribers[event_type].remove(handler)

    async def publish(self, event_type: str, payload: Dict[str, Any]) -> None:
        evt = DomainEvent(event_type=event_type, payload=payload)
        for handler in list(self._subscribers.get(event_type, [])):
            try:
                await handler(evt)
            except Exception as exc:  # noqa: BLE001
                logger.warning("DomainEvent handler failed for '%s': %s", event_type, exc)


event_bus = DomainEventBus()
