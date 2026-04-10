import asyncio
import re

from playwright.async_api import async_playwright, Page

from .account_portal import (
    extract_aliases_from_privacy_modal,
    extract_forwarding_addresses,
    is_authenticated_account_url,
    is_sign_in_url,
)
from .otp import wait_for_otp_code
from .otp import has_configured_otp_source
from .otp import otp_entry_mode

_SIGN_IN_URL = "https://appleid.apple.com/sign-in"
_PRIVACY_URL = "https://account.apple.com/account/manage/section/privacy"
_DEFAULT_API_KEY = "cbf64fd6843ee630b463f358ea0b707b"
_AUTH_IFRAME_SELECTOR = (
    'iframe[src*="idmsa.apple.com"], '
    'iframe[name="aid-auth-widget"], '
    'iframe[id="aid-auth-widget-iFrame"]'
)
_USERNAME_SELECTOR = (
    '#account_name_text_field, '
    'input[name="accountName"], '
    'input[autocomplete="username"], '
    'input[aria-label="电子邮件或电话号码"]'
)
_PASSWORD_SELECTOR = 'input[type="password"]'


async def _fill_and_submit(frame, value: str, is_password: bool = False) -> None:
    """在给定 frame 中填写文本框并提交。"""
    if is_password:
        locator = frame.locator(_PASSWORD_SELECTOR).first
    else:
        locator = frame.locator(_USERNAME_SELECTOR).first
    await locator.wait_for(state="visible", timeout=20000)
    await locator.fill(value)

    submit = (
        frame.get_by_role("button", name=re.compile("继续|登录|Sign in")).or_(
            frame.locator('#sign-in')
        ).or_(
            frame.locator('button[type="submit"]')
        )
    )
    try:
        await submit.first.click(timeout=5000)
    except Exception:
        await locator.press("Enter")


async def _find_auth_frame(page: Page):
    """返回包含登录表单的页面或 frame locator。"""
    await page.wait_for_load_state("domcontentloaded")

    if is_authenticated_account_url(page.url):
        return page

    # 方案1：直接在主页面查找
    try:
        await page.locator(
            f"{_USERNAME_SELECTOR}, {_PASSWORD_SELECTOR}"
        ).first.wait_for(
            state="visible", timeout=8000
        )
        return page
    except Exception:
        pass

    # 方案2：通过 frame_locator 直接等待登录 iframe 内部的输入框
    frame = page.frame_locator(_AUTH_IFRAME_SELECTOR)
    username_locator = frame.locator(_USERNAME_SELECTOR).first
    try:
        await username_locator.wait_for(state="visible", timeout=30000)
        return frame
    except Exception:
        if is_authenticated_account_url(page.url):
            return page

    raise RuntimeError(
        f"找不到 Apple 登录表单。当前页面: {page.url}。"
        "请确认网络可访问 appleid.apple.com，"
        "并且 Playwright chromium 已安装（uv run playwright install chromium）"
    )


async def _settle_account_url(page: Page, timeout_seconds: int = 8) -> str:
    deadline = asyncio.get_event_loop().time() + timeout_seconds
    last_url = page.url
    stable_ticks = 0
    while asyncio.get_event_loop().time() < deadline:
        current = page.url
        if current == last_url:
            stable_ticks += 1
        else:
            stable_ticks = 0
            last_url = current
        if stable_ticks >= 3:
            return current
        await asyncio.sleep(0.5)
    return page.url


async def _wait_for_auth_progress(page: Page, timeout_seconds: int = 30) -> str:
    deadline = asyncio.get_event_loop().time() + timeout_seconds
    otp_sel = (
        'input[inputmode="numeric"], '
        'input[autocomplete="one-time-code"]'
    )
    auth_frame = page.frame_locator(_AUTH_IFRAME_SELECTOR)
    otp_locator = auth_frame.locator(otp_sel).first

    while asyncio.get_event_loop().time() < deadline:
        if not is_sign_in_url(page.url):
            return "signed_in"

        try:
            await otp_locator.wait_for(state="visible", timeout=250)
            return "otp"
        except Exception:
            pass

        await asyncio.sleep(0.5)

    body_text = await page.locator("body").inner_text()
    try:
        auth_text = await auth_frame.locator("body").inner_text(timeout=1000)
    except Exception:
        auth_text = ""
    raise RuntimeError(
        "Authentication did not progress. "
        f"url={page.url}, body_snippet={body_text[:500]!r}, auth_snippet={auth_text[:1000]!r}"
    )


async def _wait_for_signed_in_completion(page: Page, timeout_seconds: int = 300) -> str:
    deadline = asyncio.get_event_loop().time() + timeout_seconds
    auth_frame = page.frame_locator(_AUTH_IFRAME_SELECTOR)

    while asyncio.get_event_loop().time() < deadline:
        if not is_sign_in_url(page.url):
            return "signed_in"
        await asyncio.sleep(1)

    body_text = await page.locator("body").inner_text()
    try:
        auth_text = await auth_frame.locator("body").inner_text(timeout=1000)
    except Exception:
        auth_text = ""
    raise RuntimeError(
        "Manual browser OTP entry did not complete in time. "
        f"url={page.url}, body_snippet={body_text[:500]!r}, auth_snippet={auth_text[:1000]!r}"
    )


async def _complete_otp_if_needed(page: Page) -> str:
    otp_sel = (
        'input[inputmode="numeric"], '
        'input[autocomplete="one-time-code"]'
    )
    otp_locator = page.frame_locator(_AUTH_IFRAME_SELECTOR).locator(otp_sel).first
    await otp_locator.wait_for(state="visible", timeout=1000)

    if otp_entry_mode() == "browser":
        print("[*] 2FA required: enter the code directly in the browser page", flush=True)
        state = await _wait_for_signed_in_completion(page)
        print(f"[*] Post-otp auth state={state} url={page.url}", flush=True)
        return state

    code = wait_for_otp_code() if has_configured_otp_source() else None
    if not code:
        raise RuntimeError("Configured OTP source did not return a code")

    await otp_locator.fill(code)
    try:
        submit = (
            page.frame_locator(_AUTH_IFRAME_SELECTOR)
            .get_by_role("button", name=re.compile("继续|登录|Sign in"))
            .first
        )
        await submit.first.click()
    except Exception:
        await otp_locator.press("Enter")

    state = await _wait_for_auth_progress(page)
    print(f"[*] Post-otp auth state={state} url={page.url}", flush=True)
    return state


async def _open_hide_my_email_modal(page: Page):
    await page.wait_for_url("**/account.apple.com/**", timeout=30000)
    await page.wait_for_load_state("domcontentloaded")
    await page.locator("body").wait_for(state="visible", timeout=10000)

    candidates = [
        page.get_by_role("button", name=re.compile(r"隐藏(邮件|邮箱)地址")).first,
        page.locator("button").filter(has_text=re.compile(r"隐藏(邮件|邮箱)地址")).first,
        page.locator("button").filter(has_text=re.compile(r"有效")).first,
    ]

    last_error: Exception | None = None
    for candidate in candidates:
        try:
            await candidate.wait_for(state="visible", timeout=3000)
            await candidate.click()
            modal = page.locator('[role="dialog"]').first
            await modal.wait_for(state="visible", timeout=10000)
            await modal.get_by_role("heading", name="隐藏邮件地址").wait_for(timeout=20000)
            return modal
        except Exception as exc:
            last_error = exc

    body_text = await page.locator("body").inner_text()
    if is_sign_in_url(page.url):
        raise RuntimeError(
            "Redirected back to sign-in before Hide My Email modal opened. "
            f"url={page.url}, body_snippet={body_text[:500]!r}, error={last_error}"
        )
    raise RuntimeError(
        "Failed to open Hide My Email modal. "
        f"url={page.url}, body_snippet={body_text[:500]!r}, error={last_error}"
    )


async def _ensure_signed_in(page: Page, email: str, password: str) -> None:
    if is_authenticated_account_url(page.url):
        return

    print(f"[*] Auth start url={page.url}", flush=True)
    try:
        state = await _wait_for_auth_progress(page, timeout_seconds=1)
    except Exception:
        state = ""

    if state == "otp":
        print("[*] Existing OTP challenge detected", flush=True)
        otp_state = await _complete_otp_if_needed(page)
        if otp_state == "signed_in":
            return

    frame = await _find_auth_frame(page)
    print("[*] Found auth frame, filling username", flush=True)
    await _fill_and_submit(frame, email, is_password=False)
    print("[*] Username submitted, filling password", flush=True)
    await _fill_and_submit(frame, password, is_password=True)
    state = await _wait_for_auth_progress(page)
    print(f"[*] Post-password auth state={state} url={page.url}", flush=True)

    if state == "otp":
        await _complete_otp_if_needed(page)


async def apple_login(
    email: str,
    password: str,
    headers_file: str = "headers.txt",
) -> dict:
    """
    使用 Playwright 自动登录 Apple ID，将 session 保存到 headers_file。
    遇到双重认证时会通过 CLI 提示用户输入验证码。
    返回 {"cookies": str, "scnt": str, "api_key": str}
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            slow_mo=100,
            args=["--disable-session-crashed-bubble"],
        )
        context = await browser.new_context()
        page = await context.new_page()

        scnt_holder: dict = {"value": ""}
        api_key_holder: dict = {"value": ""}
        fd_client_info_holder: dict = {"value": ""}
        private_payload_holder: dict = {"value": None}
        forward_payload_holder: dict = {"value": None}

        async def _capture_request(req) -> None:
            if "/account/manage/" not in req.url:
                return
            headers = await req.all_headers()
            if headers.get("scnt"):
                scnt_holder["value"] = headers["scnt"]
            if headers.get("x-apple-api-key"):
                api_key_holder["value"] = headers["x-apple-api-key"]
            if headers.get("x-apple-i-fd-client-info"):
                fd_client_info_holder["value"] = headers["x-apple-i-fd-client-info"]

        async def _on_response(resp) -> None:
            if "scnt" in resp.headers:
                scnt_holder["value"] = resp.headers["scnt"]
            if resp.url.endswith("/account/manage/email/private"):
                if "application/json" in resp.headers.get("content-type", ""):
                    private_payload_holder["value"] = await resp.json()
            if resp.url.endswith("/account/manage/forwardemail"):
                if "application/json" in resp.headers.get("content-type", ""):
                    forward_payload_holder["value"] = await resp.json()

        page.on("request", lambda req: asyncio.create_task(_capture_request(req)))
        page.on("response", lambda resp: asyncio.create_task(_on_response(resp)))

        await page.goto(_SIGN_IN_URL, wait_until="domcontentloaded")
        settled_url = await _settle_account_url(page)
        print(f"[*] Initial sign-in settle url={settled_url}", flush=True)

        if is_sign_in_url(settled_url) or not is_authenticated_account_url(settled_url):
            await _ensure_signed_in(page, email, password)
            await page.wait_for_url("**/account.apple.com/**", timeout=30000)
            await page.wait_for_load_state("domcontentloaded")
            await page.locator("body").wait_for(state="visible", timeout=10000)

        await page.goto(_PRIVACY_URL, wait_until="domcontentloaded")
        settled_url = await _settle_account_url(page)
        print(f"[*] Privacy settle after auth url={settled_url}", flush=True)

        if is_sign_in_url(settled_url):
            await page.goto(_SIGN_IN_URL, wait_until="domcontentloaded")
            await _ensure_signed_in(page, email, password)
            await page.wait_for_url("**/account.apple.com/**", timeout=30000)
            await page.wait_for_load_state("domcontentloaded")
            await page.locator("body").wait_for(state="visible", timeout=10000)
            await page.goto(_PRIVACY_URL, wait_until="domcontentloaded")

        modal = None
        last_modal_error: Exception | None = None
        for attempt in range(3):
            try:
                modal = await _open_hide_my_email_modal(page)
                break
            except Exception as exc:
                last_modal_error = exc
                print(f"[*] Hide My Email open attempt {attempt + 1} failed: {exc}", flush=True)
                if is_sign_in_url(page.url):
                    await _ensure_signed_in(page, email, password)
                    await page.wait_for_url("**/account.apple.com/**", timeout=30000)
                    await page.wait_for_load_state("domcontentloaded")
                    await page.locator("body").wait_for(state="visible", timeout=10000)
                    await page.goto(_PRIVACY_URL, wait_until="domcontentloaded")
                    await _settle_account_url(page)
                    continue
                raise

        if modal is None:
            raise last_modal_error or RuntimeError("Hide My Email modal could not be opened")

        deadline = asyncio.get_event_loop().time() + 20
        while asyncio.get_event_loop().time() < deadline:
            if private_payload_holder["value"] and forward_payload_holder["value"]:
                break
            await asyncio.sleep(0.5)

        # ── 提取 cookies ──────────────────────────────────────────────────
        raw_cookies = await context.cookies(
            [
                "https://appleid.apple.com",
                "https://account.apple.com",
                "https://apple.com",
                "https://idmsa.apple.com",
            ]
        )
        cookie_str = "; ".join(f"{c['name']}={c['value']}" for c in raw_cookies)

        # ── 提取 api_key ──────────────────────────────────────────────────
        api_key = (
            api_key_holder["value"]
            or await page.evaluate(
                "window?.__AppleID_Manage_State__?.config?.apiKey || ''"
            )
            or _DEFAULT_API_KEY
        )

        modal_text = await modal.inner_text()
        private_emails = (
            [
                item["emailAddress"]
                for item in (private_payload_holder["value"] or {}).get("privateEmailList", [])
                if item.get("active") and item.get("emailAddress")
            ]
            or extract_aliases_from_privacy_modal(modal_text)
        )
        forward_to_emails = extract_forwarding_addresses(forward_payload_holder["value"] or {})

        result = {
            "cookies": cookie_str,
            "scnt": scnt_holder["value"],
            "api_key": api_key,
            "fd_client_info": fd_client_info_holder["value"],
            "private_emails": private_emails,
            "forward_to_emails": forward_to_emails,
        }

        with open(headers_file, "w", encoding="utf-8") as f:
            f.write(f"Cookie: {cookie_str}\n")
            if scnt_holder["value"]:
                f.write(f"scnt: {scnt_holder['value']}\n")
            f.write(f"X-Apple-Api-Key: {api_key}\n")
            if fd_client_info_holder["value"]:
                f.write(f"X-Apple-I-FD-Client-Info: {fd_client_info_holder['value']}\n")

        await context.close()
        await browser.close()
        return result
