"""Track stale upstream data used to build the current screen.

The HTTP layer already knows when it had to fall back to a cached copy because
the cinema did not answer.  That fact must reach the person looking at the
screen: the bot should never present hours-old showtimes as if they were just
fetched.

A ``ContextVar`` keeps the record scoped to one update.  The language
middleware calls :func:`begin` before the handler runs, every stale response
calls :func:`note`, and the renderer turns whatever was collected into one
short footer.  Background senders have their own task context, so their
fetches never leak into a user's screen.
"""

from __future__ import annotations

from contextvars import ContextVar

_seen: ContextVar[dict[str, float] | None] = ContextVar("stale_providers", default=None)


def begin() -> None:
    """Start a clean record for the update that is about to run."""

    _seen.set({})


def note(provider: str, age_seconds: float) -> None:
    """Remember that ``provider`` data of this age was served from cache."""

    name = (provider or "").strip().lower()
    if not name:
        return
    seen = _seen.get()
    if seen is None:
        return
    age = max(0.0, float(age_seconds))
    seen[name] = max(seen.get(name, 0.0), age)


def stale() -> list[tuple[str, int]]:
    """Providers served stale this update, oldest first, as whole minutes."""

    seen = _seen.get() or {}
    if not seen:
        return []
    items = [(name, max(1, int(age // 60))) for name, age in seen.items()]
    return sorted(items, key=lambda item: item[1], reverse=True)


def reset() -> None:
    """Forget the record (tests and tasks that never pass a middleware)."""

    _seen.set(None)
