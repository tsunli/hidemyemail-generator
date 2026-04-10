import asyncio
import base64
import json
import secrets
import ssl
from http.cookies import SimpleCookie

import aiohttp
import certifi

from .account_portal import classify_route_response


_F_FIELD_PREFIX = "7la44j1e3NlY5BNlY5BSmHACVZXnNAA9PJjJ"

_MANAGE_BASE = "https://appleid.apple.com/account/manage"


def _generate_f_value() -> str:
    def _rand_b64(n: int) -> str:
        return base64.b64encode(secrets.token_bytes(n)).decode().rstrip("=")

    seg1 = _rand_b64(28)[:36]
    seg2 = _rand_b64(16)[:22]
    seg3 = _rand_b64(22)[:28]
    seg4 = _rand_b64(4)[:4]
    return f"{_F_FIELD_PREFIX}{seg1}.{seg2}.{seg3}.{seg4}"


def _build_fd_client_info() -> str:
    return json.dumps({
        "U": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
        "L": "zh-CN",
        "Z": "GMT+08:00",
        "V": "1.1",
        "F": _generate_f_value(),
    })


def _parse_cookie_str(cookie_str: str) -> dict:
    """Parse a Cookie header string into a name→value dict."""
    result = {}
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" in part:
            k, _, v = part.partition("=")
            result[k.strip()] = v.strip()
    return result


class HideMyEmailV2:
    base_url = f"{_MANAGE_BASE}/email/private"
    forwarding_url = f"{_MANAGE_BASE}/forwardemail"
    default_api_key = "cbf64fd6843ee630b463f358ea0b707b"

    def __init__(
        self,
        label: str = "rtuna's gen",
        cookies: str = "",
        scnt: str = "",
        fd_client_info: str = "",
        api_key: str = "",
        timezone: str = "Asia/Shanghai",
        language: str = "zh-CN,zh;q=0.9",
        note: str = "",
    ):
        self.label = label
        self.note = note
        self.api_key = api_key or self.default_api_key
        self.timezone = timezone
        self.language = language
        self.__scnt = scnt
        self.__initial_fd_client_info = fd_client_info
        self._last_fd_client_info = fd_client_info
        # Cookie jar: mutable dict so every Set-Cookie response is tracked
        self._cookie_jar: dict = _parse_cookie_str(cookies)

    # ── cookie / scnt properties ──────────────────────────────────────────────

    @property
    def cookies(self) -> str:
        return "; ".join(f"{k}={v}" for k, v in self._cookie_jar.items())

    @cookies.setter
    def cookies(self, value: str):
        self._cookie_jar = _parse_cookie_str(value)
        self._sync_cookie_header()

    @property
    def scnt(self) -> str:
        return self.__scnt

    @scnt.setter
    def scnt(self, value: str):
        self.__scnt = value
        if hasattr(self, "s") and self.s and value:
            self.s.headers["scnt"] = value

    @property
    def fd_client_info(self) -> str:
        return self._last_fd_client_info or self.__initial_fd_client_info

    # ── lifecycle ─────────────────────────────────────────────────────────────

    async def __aenter__(self):
        connector = aiohttp.TCPConnector(
            ssl_context=ssl.create_default_context(cafile=certifi.where())
        )
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": self.language,
            "Connection": "keep-alive",
            "Content-Type": "application/json",
            "Cookie": self.cookies,
            "Origin": "https://account.apple.com",
            "Referer": "https://account.apple.com/",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-site",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/146.0.0.0 Safari/537.36"
            ),
            "X-Apple-Api-Key": self.api_key,
            "X-Apple-I-Request-Context": "ca",
            "X-Apple-I-TimeZone": self.timezone,
            "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"macOS"',
        }
        if self.__scnt:
            headers["scnt"] = self.__scnt

        self.s = aiohttp.ClientSession(
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=15),
            connector=connector,
            cookie_jar=aiohttp.DummyCookieJar(),  # we manage cookies manually
        )
        return self

    async def __aexit__(self, exc_t, exc_v, exc_tb):
        await self.s.close()

    # ── internal helpers ──────────────────────────────────────────────────────

    def _sync_cookie_header(self) -> None:
        """Rebuild the Cookie request header from internal cookie jar."""
        if hasattr(self, "s") and self.s:
            self.s.headers["Cookie"] = self.cookies

    def _update_from_response(self, resp: aiohttp.ClientResponse) -> None:
        """Apply Set-Cookie and scnt from every response."""
        if "scnt" in resp.headers:
            self.__scnt = resp.headers["scnt"]
            self.s.headers["scnt"] = self.__scnt

        # Parse all Set-Cookie headers and update our cookie jar
        for raw in resp.headers.getall("set-cookie", []):
            sc = SimpleCookie()
            sc.load(raw)
            for name, morsel in sc.items():
                self._cookie_jar[name] = morsel.value
        self._sync_cookie_header()

    async def _decode_response(self, resp: aiohttp.ClientResponse) -> dict:
        text_body = ""
        try:
            payload = await resp.json(content_type=None)
        except (aiohttp.ContentTypeError, json.JSONDecodeError):
            text_body = await resp.text()
            payload = {"reason": text_body}

        if payload is None:
            if not text_body:
                text_body = await resp.text()
            payload = {"reason": text_body or "Empty response body"}
        elif not isinstance(payload, dict):
            payload = {"reason": str(payload)}

        self._update_from_response(resp)

        if resp.status >= 400:
            reason = payload.get("reason") or payload.get("errorMessage") or str(payload)
            return {"error": 1, "reason": f"HTTP {resp.status}: {reason}"}

        return payload

    def _set_fd_header(self) -> None:
        self._last_fd_client_info = _build_fd_client_info()
        self.s.headers["X-Apple-I-FD-Client-Info"] = self._last_fd_client_info

    async def _refresh_tokens(self) -> bool:
        self._set_fd_header()
        async with self.s.get(f"{_MANAGE_BASE}/gs/ws/token", allow_redirects=False) as resp:
            self._update_from_response(resp)
            status = classify_route_response(
                status=resp.status,
                location=resp.headers.get("location"),
                content_type=resp.headers.get("content-type"),
            )
            return status.is_authenticated and not status.requires_relogin

    async def _request_json(self, method: str, url: str, *, json_payload: dict | None = None, retry_on_manage_redirect: bool = True) -> dict:
        self._set_fd_header()
        async with self.s.request(
            method,
            url,
            json=json_payload,
            allow_redirects=False,
        ) as resp:
            self._update_from_response(resp)
            route = classify_route_response(
                status=resp.status,
                location=resp.headers.get("location"),
                content_type=resp.headers.get("content-type"),
            )

            if route.requires_relogin:
                return {
                    "error": 1,
                    "reason": "Session expired: signout redirect returned by Apple",
                    "session_expired": True,
                }

            if resp.status == 200 and route.is_json_payload:
                return await self._decode_response(resp)

            if route.should_retry and retry_on_manage_redirect:
                if not await self._refresh_tokens():
                    return {
                        "error": 1,
                        "reason": "Session refresh failed before retrying Apple business route",
                        "session_expired": True,
                    }
                return await self._request_json(
                    method,
                    url,
                    json_payload=json_payload,
                    retry_on_manage_redirect=False,
                )

            text_body = await resp.text()
            location = resp.headers.get("location", "")
            return {
                "error": 1,
                "reason": (
                    f"Unexpected response for {method} {url}: "
                    f"HTTP {resp.status}, location={location}, body={text_body[:200]}"
                ),
                "session_expired": False,
            }

    # ── public API ────────────────────────────────────────────────────────────

    async def check_session(self) -> bool:
        try:
            private_route = await self._request_json("GET", self.base_url)
            if "error" in private_route:
                return False
            forward_route = await self._request_json("GET", self.forwarding_url)
            return "error" not in forward_route
        except Exception:
            return False

    async def keep_alive(self) -> bool:
        try:
            if not await self._refresh_tokens():
                return False
            private_route = await self._request_json("GET", self.base_url)
            if "error" in private_route:
                return False
            forward_route = await self._request_json("GET", self.forwarding_url)
            return "error" not in forward_route
        except Exception:
            return False

    async def list_email(self) -> dict:
        """Return all active HME email addresses for this account."""
        try:
            res = await self._request_json("GET", self.base_url)

            if "error" in res:
                return res

            emails = [
                item["emailAddress"]
                for item in res.get("privateEmailList", [])
                if item.get("active")
            ]
            return {"success": True, "result": {"emails": emails, "count": len(emails)}}
        except asyncio.TimeoutError:
            return {"error": 1, "reason": "Request timed out"}
        except Exception as e:
            return {"error": 1, "reason": str(e)}

    async def generate_email(self) -> dict:
        try:
            res = await self._request_json("POST", f"{self.base_url}/add", json_payload={})

            email = res.get("emailAddress")
            if not email:
                return res if "error" in res else {"error": 1, "reason": str(res)}

            return {"success": True, "result": {"hme": email, "raw": res}}
        except asyncio.TimeoutError:
            return {"error": 1, "reason": "Request timed out"}
        except Exception as e:
            return {"error": 1, "reason": str(e)}

    async def reserve_email(self, email: str) -> dict:
        try:
            payload = {"emailAddress": email, "label": self.label, "note": self.note}
            res = await self._request_json(
                "PUT",
                f"{self.base_url}/add/complete",
                json_payload=payload,
            )

            if res.get("emailAddress") != email:
                return res if "error" in res else {"error": 1, "reason": str(res)}

            return {"success": True, "result": {"hme": email, "raw": res}}
        except asyncio.TimeoutError:
            return {"error": 1, "reason": "Request timed out"}
        except Exception as e:
            return {"error": 1, "reason": str(e)}
