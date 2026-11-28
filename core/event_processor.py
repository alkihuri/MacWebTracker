"""Privacy-preserving processing for DNS event metadata."""

import ipaddress
import re

from core.storage import Storage

_DOMAIN_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_LOCAL_SUFFIXES = (".local", ".localhost", ".internal", ".lan")


def normalize_domain(domain: str) -> str:
    """Return a lowercase IDNA domain without a trailing dot."""
    if not isinstance(domain, str):
        raise ValueError("domain must be text")

    candidate = domain.rstrip(".").strip()
    if not candidate or len(candidate) > 253:
        raise ValueError("invalid domain")

    try:
        normalized = candidate.encode("idna").decode("ascii").lower()
    except UnicodeError as error:
        raise ValueError("invalid domain") from error

    labels = normalized.split(".")
    if any(not _DOMAIN_LABEL.fullmatch(label) for label in labels):
        raise ValueError("invalid domain")
    return normalized


class EventProcessor:
    """Validate metadata and store events only for explicitly enabled devices."""

    def __init__(
        self,
        storage: Storage,
        *,
        ignored_suffixes: tuple[str, ...] = _LOCAL_SUFFIXES,
    ) -> None:
        self.storage = storage
        self.ignored_suffixes = tuple(
            suffix.lower() for suffix in ignored_suffixes
        )

    def process(
        self,
        client_ip: str,
        domain: str,
        query_type: str,
        response_status: str,
    ) -> int | None:
        """Store a DNS metadata event, or return None for an unapproved client."""
        try:
            normalized_ip = str(ipaddress.ip_address(client_ip))
            normalized_domain = normalize_domain(domain)
        except ValueError:
            return None

        if normalized_domain == "localhost" or normalized_domain.endswith(
            self.ignored_suffixes
        ):
            return None

        normalized_type = query_type.strip().upper()
        normalized_status = response_status.strip().lower()
        if (
            not normalized_type
            or len(normalized_type) > 16
            or not normalized_status
            or len(normalized_status) > 32
        ):
            return None

        return self.storage.record_event(
            normalized_ip,
            normalized_domain,
            normalized_type,
            normalized_status,
        )
