"""Named branch groups shared by the watch and settings pickers.

VOX Egypt currently runs three cinemas.  The two Cairo ones are offered as a
one-tap shortcut in both pickers, so the group lives here instead of being
duplicated in handlers and keyboards.
"""

from __future__ import annotations

from collections.abc import Iterable

VOX = "vox"

#: City Centre Almaza and Mall of Egypt.  Alexandria is intentionally absent.
CAIRO_BRANCH_IDS: tuple[str, ...] = ("city-centre-almaza", "mall-of-egypt")

#: Same branches in the ``provider:branch`` form stored by branch pickers.
CAIRO_BRANCH_KEYS: tuple[str, ...] = tuple(f"{VOX}:{branch_id}" for branch_id in CAIRO_BRANCH_IDS)


def in_cairo(provider: str | None, branch_id: str | None) -> bool:
    return (provider or VOX).lower() == VOX and (branch_id or "") in CAIRO_BRANCH_IDS


def branch_in_scope(provider: str | None, branch_id: str | None, scope: str | None) -> bool:
    """``None``/``all`` accepts every branch; ``cairo`` only the Cairo pair."""

    if scope == "cairo":
        return in_cairo(provider, branch_id)
    return True


def key_in_scope(key: str, scope: str | None) -> bool:
    if scope != "cairo":
        return True
    provider, _, branch_id = key.partition(":")
    return in_cairo(provider, branch_id)


def cairo_keys(branches: Iterable[object]) -> list[str]:
    """The Cairo keys that actually exist in ``branches`` (dicts or models)."""

    keys: list[str] = []
    for branch in branches:
        if isinstance(branch, dict):
            provider = branch.get("provider")
            branch_id = branch.get("id")
        else:
            provider = getattr(branch, "provider", None)
            branch_id = getattr(branch, "id", None)
        if in_cairo(provider, branch_id):
            keys.append(f"{provider or VOX}:{branch_id}")
    return keys


__all__ = [
    "CAIRO_BRANCH_IDS",
    "CAIRO_BRANCH_KEYS",
    "VOX",
    "branch_in_scope",
    "cairo_keys",
    "in_cairo",
    "key_in_scope",
]
