import asyncio
import json
import ssl

import aiohttp
import certifi


class HideMyEmailV2:
    base_url = "https://appleid.apple.com/account/manage/email/private"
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
        self.cookies = cookies
        self.scnt = scnt
        self.fd_client_info = fd_client_info
        self.api_key = api_key or self.default_api_key
        self.timezone = timezone
        self.language = language

    async def __aenter__(self):
        connector = aiohttp.TCPConnector(
            ssl_context=ssl.create_default_context(cafile=certifi.where())
        )

        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": self.language,
            "Connection": "keep-alive",
            "Content-Type": "application/json",
            "Cookie": self.cookies.strip(),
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

        if self.fd_client_info:
            headers["X-Apple-I-FD-Client-Info"] = self.fd_client_info
        if self.scnt:
            headers["scnt"] = self.scnt

        self.s = aiohttp.ClientSession(
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=15),
            connector=connector,
        )
        return self

    async def __aexit__(self, exc_t, exc_v, exc_tb):
        await self.s.close()

    @property
    def cookies(self) -> str:
        return self.__cookies

    @cookies.setter
    def cookies(self, cookies: str):
        self.__cookies = cookies.strip()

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

        if resp.status >= 400:
            reason = payload.get("reason") or payload.get("errorMessage") or str(payload)
            return {"error": 1, "reason": f"HTTP {resp.status}: {reason}"}

        return payload

    async def generate_email(self) -> dict:
        try:
            async with self.s.post(f"{self.base_url}/add", json={}) as resp:
                res = await self._decode_response(resp)

            email = res.get("emailAddress")
            if not email:
                return res if "error" in res else {"error": 1, "reason": str(res)}

            return {
                "success": True,
                "result": {
                    "hme": email,
                    "raw": res,
                },
            }
        except asyncio.TimeoutError:
            return {"error": 1, "reason": "Request timed out"}
        except Exception as e:
            return {"error": 1, "reason": str(e)}

    async def reserve_email(self, email: str) -> dict:
        try:
            payload = {
                "emailAddress": email,
                "label": self.label,
                "note": self.note,
            }
            async with self.s.put(f"{self.base_url}/add/complete", json=payload) as resp:
                res = await self._decode_response(resp)

            if res.get("emailAddress") != email:
                return res if "error" in res else {"error": 1, "reason": str(res)}

            return {
                "success": True,
                "result": {
                    "hme": email,
                    "raw": res,
                },
            }
        except asyncio.TimeoutError:
            return {"error": 1, "reason": "Request timed out"}
        except Exception as e:
            return {"error": 1, "reason": str(e)}

    async def list_email(self) -> dict:
        return {
            "error": 1,
            "reason": "Listing emails is not implemented for hidemyemail v2",
        }
