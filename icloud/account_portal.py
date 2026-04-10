from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class RouteResponse:
    is_authenticated: bool
    is_json_payload: bool
    should_retry: bool
    requires_relogin: bool


def classify_route_response(
    *,
    status: int,
    location: str | None,
    content_type: str | None,
) -> RouteResponse:
    normalized_location = (location or "").lower()
    normalized_type = (content_type or "").lower()

    is_json_payload = "application/json" in normalized_type
    redirects_to_manage = status in {301, 302, 303, 307, 308} and normalized_location.startswith(
        "/account/manage"
    )
    redirects_to_signout = "signout?401" in normalized_location or "/signout" in normalized_location
    requires_relogin = status in {401, 403} or redirects_to_signout

    return RouteResponse(
        is_authenticated=(status == 200 and is_json_payload) or redirects_to_manage,
        is_json_payload=is_json_payload,
        should_retry=redirects_to_manage and not is_json_payload,
        requires_relogin=requires_relogin,
    )


def extract_aliases_from_privacy_modal(text: str) -> list[str]:
    aliases: list[str] = []
    seen: set[str] = set()

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("转发至"):
            break
        if "@icloud.com" not in line:
            continue
        if " " in line or "（" in line:
            continue
        if line not in seen:
            aliases.append(line)
            seen.add(line)

    return aliases


def extract_forwarding_addresses(payload: dict) -> list[str]:
    options = payload.get("forwardToOptions", {})
    addresses: list[str] = []
    seen: set[str] = set()

    for item in options.get("availableEmails", []):
        address = item.get("address", "").strip()
        if address and address not in seen:
            addresses.append(address)
            seen.add(address)

    return addresses


def is_authenticated_account_url(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.netloc in {"account.apple.com", "appleid.apple.com"}
        and parsed.path.startswith("/account/manage")
        and not is_sign_in_url(url)
    )


def is_sign_in_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.path.startswith("/sign-in")
