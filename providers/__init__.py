"""Cinema provider implementations and their registry."""

from __future__ import annotations

from providers.base import (
    NO_SEAT_PROVIDERS,
    PROVIDER_DISPLAY,
    CinemaProvider,
    ProviderRegistry,
    UpstreamFormatError,
    provider_supports_seat_counts,
    provider_supports_seats,
)
from providers.premiere import PremiereProvider
from providers.renaissance import RenaissanceProvider
from providers.scene import SceneProvider
from providers.vox import VoxProvider

__all__ = [
    "NO_SEAT_PROVIDERS",
    "PROVIDER_DISPLAY",
    "CinemaProvider",
    "PremiereProvider",
    "ProviderRegistry",
    "RenaissanceProvider",
    "SceneProvider",
    "UpstreamFormatError",
    "VoxProvider",
    "provider_supports_seat_counts",
    "provider_supports_seats",
]
