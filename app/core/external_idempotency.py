from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderIdempotencyCapability:
    """A provider contract verified by an adapter, not inferred by Oleg."""

    provider: str
    header_name: str
    max_key_length: int = 255


# Populate only from provider documentation and adapter-level contract tests.
VERIFIED_PROVIDER_CAPABILITIES: dict[str, ProviderIdempotencyCapability] = {}


def stable_external_idempotency_key(operation_id: str, *, namespace: str = "oleg") -> str:
    """Create a deterministic, non-secret key scoped to one durable operation."""
    operation_id = str(operation_id).strip()
    namespace = str(namespace).strip()
    if not operation_id or not namespace:
        raise ValueError("operation_id and namespace are required")
    digest = hashlib.sha256(f"{namespace}:{operation_id}".encode("utf-8")).hexdigest()
    return f"{namespace}_{digest}"


def build_provider_idempotency_header(
    provider: str,
    operation_id: str,
    *,
    capabilities: dict[str, ProviderIdempotencyCapability] | None = None,
) -> tuple[str, str] | None:
    """Return a header only for an explicitly verified provider capability.

    Unknown providers deliberately receive no header. Local deduplication does
    not imply remote exactly-once execution.
    """
    registry = VERIFIED_PROVIDER_CAPABILITIES if capabilities is None else capabilities
    capability = registry.get(str(provider).strip().lower())
    if capability is None:
        return None
    if not re.fullmatch(r"[A-Za-z0-9-]{1,80}", capability.header_name):
        raise ValueError("Invalid provider idempotency header name")
    if capability.max_key_length < 16:
        raise ValueError("Provider idempotency key limit is too small")
    key = stable_external_idempotency_key(operation_id, namespace=capability.provider.lower())
    if len(key) > capability.max_key_length:
        key = hashlib.sha256(key.encode("utf-8")).hexdigest()[:capability.max_key_length]
    return capability.header_name, key
