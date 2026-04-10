import argparse
import asyncio
import os
import re
from typing import List, Optional

from rich.console import Console
from rich.prompt import IntPrompt
from rich.text import Text

from icloud import HideMyEmailV2


DEFAULT_LABEL = "rtuna's gen"
HEADERS_FILE = "headers.txt"
ACCOUNTS_FILE = "accounts.txt"
EMAILS_FILE = "emails.txt"
DEFAULT_DELAY = 65
MAX_DELAY = 300
# keep-alive period — token endpoint refreshes every 15 min on Apple's side;
# we call every 12 min to stay comfortably ahead.
KEEPALIVE_INTERVAL = 720


def _read_file_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _non_comment_lines(text: str) -> List[str]:
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("//")
    ]


def _extract_curl_option(text: str, option: str) -> Optional[str]:
    pattern = rf"(?:^|\s){re.escape(option)}\s+(['\"])(.*?)\1"
    match = re.search(pattern, text, flags=re.DOTALL)
    if match:
        return match.group(2).strip()
    return None


def _extract_header_from_curl(text: str, header_name: str) -> Optional[str]:
    for match in re.finditer(r"(?:^|\s)-H\s+(['\"])(.*?)\1", text, flags=re.DOTALL):
        header = match.group(2).strip()
        name, sep, value = header.partition(":")
        if sep and name.strip().lower() == header_name.lower():
            return value.strip()
    return None


def _extract_header_from_lines(text: str, header_name: str) -> Optional[str]:
    pattern = rf"(?im)^\s*{re.escape(header_name)}\s*:\s*(.+?)\s*$"
    match = re.search(pattern, text)
    if match:
        return match.group(1).strip().strip("'\"")
    return None


def _parse_headers_file(path: str) -> dict:
    text = _read_file_text(path)
    lines = _non_comment_lines(text)

    cookie = (
        _extract_curl_option(text, "-b")
        or _extract_header_from_curl(text, "Cookie")
        or _extract_header_from_lines(text, "Cookie")
    )
    scnt = _extract_header_from_curl(text, "scnt") or _extract_header_from_lines(
        text, "scnt"
    )
    fd_client_info = _extract_header_from_curl(
        text, "X-Apple-I-FD-Client-Info"
    ) or _extract_header_from_lines(text, "X-Apple-I-FD-Client-Info")
    api_key = _extract_header_from_curl(
        text, "X-Apple-Api-Key"
    ) or _extract_header_from_lines(text, "X-Apple-Api-Key")

    if not cookie and lines:
        cookie = lines[0]

    return {
        "cookies": (cookie or "").strip(),
        "scnt": (scnt or "").strip(),
        "fd_client_info": (fd_client_info or "").strip(),
        "api_key": (api_key or "").strip(),
    }


def _load_existing_emails() -> set:
    """Load emails already recorded in emails.txt."""
    if not os.path.exists(EMAILS_FILE):
        return set()
    with open(EMAILS_FILE, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def _append_emails(emails: List[str]) -> None:
    with open(EMAILS_FILE, "a", encoding="utf-8") as f:
        f.write(os.linesep.join(emails) + os.linesep)


def _merge_emails(emails: List[str]) -> List[str]:
    existing = _load_existing_emails()
    new_emails = [email for email in emails if email and email not in existing]
    if new_emails:
        _append_emails(new_emails)
    return new_emails


def _load_account() -> tuple:
    """从 accounts.txt 读取第一个有效账号，返回 (email, password)。"""
    if not os.path.exists(ACCOUNTS_FILE):
        return "", ""
    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("//"):
                parts = line.split(maxsplit=1)
                if len(parts) == 2:
                    return parts[0], parts[1]
    return "", ""


async def _do_login(headers_file: str = HEADERS_FILE) -> Optional[dict]:
    """用 accounts.txt 里的凭证启动 Playwright 登录，成功后写入 headers_file。"""
    email, password = _load_account()
    if not email:
        return None
    from icloud.apple_login import apple_login
    login_data = await apple_login(email, password, headers_file)
    _merge_emails(login_data.get("private_emails", []))
    return login_data


class RichHideMyEmail:
    def __init__(self, label: str = DEFAULT_LABEL):
        self.label = label
        self.console = Console()
        self.client = self._build_client()
        self._current_delay = DEFAULT_DELAY
        self._consecutive_errors = 0
        self._keepalive_task: Optional[asyncio.Task] = None

    def _build_client(self) -> HideMyEmailV2:
        config = {"cookies": "", "scnt": "", "fd_client_info": "", "api_key": ""}

        if os.path.exists(HEADERS_FILE):
            config = _parse_headers_file(HEADERS_FILE)
        else:
            self.console.log(
                f'[bold yellow][WARN][/] No "{HEADERS_FILE}" file found.'
            )

        missing = [
            name
            for name, value in (
                ("Cookie", config["cookies"]),
                ("scnt", config["scnt"]),
            )
            if not value
        ]
        if missing:
            self.console.log(
                "[bold yellow][WARN][/] Missing headers in "
                + f'"{HEADERS_FILE}": '
                + ", ".join(missing)
            )

        return HideMyEmailV2(
            label=self.label,
            cookies=config["cookies"],
            scnt=config["scnt"],
            fd_client_info=config["fd_client_info"],
            api_key=config["api_key"],
        )

    async def __aenter__(self):
        await self.client.__aenter__()

        # 检查 session 有效性，失效则自动重登录
        if not await self.client.check_session():
            self.console.log(
                "[bold yellow][WARN][/] Session 无效，尝试自动登录..."
            )
            login_data = await _do_login()
            if login_data:
                await self.client.__aexit__(None, None, None)
                self.client = self._build_client()
                await self.client.__aenter__()
                self._save_headers()
                self.console.log("[bold green][OK][/] 自动登录成功")
            else:
                self.console.log(
                    "[bold red][ERR][/] 自动登录失败：请检查 accounts.txt 并确保 Playwright 已安装"
                )

        self._keepalive_task = asyncio.ensure_future(self._keepalive_loop())
        return self

    async def __aexit__(self, exc_t, exc_v, exc_tb):
        if self._keepalive_task:
            self._keepalive_task.cancel()
            try:
                await self._keepalive_task
            except asyncio.CancelledError:
                pass
        await self.client.__aexit__(exc_t, exc_v, exc_tb)

    async def _keepalive_loop(self) -> None:
        """Background task: refresh Apple session every KEEPALIVE_INTERVAL seconds."""
        while True:
            await asyncio.sleep(KEEPALIVE_INTERVAL)
            ok = await self.client.keep_alive()
            if ok:
                self.console.log("[dim][KA] Session refreshed.[/]")
                self._save_headers()
            else:
                self.console.log(
                    "[bold yellow][WARN][KA] Session refresh 失败，尝试重登录...[/]"
                )
                await self._relogin()

    async def _relogin(self) -> bool:
        """Playwright 重登录并重建 client。"""
        try:
            login_data = await _do_login()
            if not login_data:
                self.console.log("[bold red][ERR][/] 重登录失败：accounts.txt 未配置")
                return False
            await self.client.__aexit__(None, None, None)
            self.client = self._build_client()
            await self.client.__aenter__()
            self._save_headers()
            self.console.log("[bold green][OK][/] 重登录成功")
            return True
        except Exception as e:
            self.console.log(f"[bold red][ERR][/] 重登录异常: {e}")
            return False

    def _save_headers(self):
        """Save current session state back to headers.txt."""
        try:
            with open(HEADERS_FILE, "w", encoding="utf-8") as f:
                f.write(f"Cookie: {self.client.cookies}\n")
                f.write(f"scnt: {self.client.scnt}\n")
                f.write(f"X-Apple-Api-Key: {self.client.api_key}\n")
                f.write(f"X-Apple-I-FD-Client-Info: {self.client.fd_client_info}\n")
        except Exception as e:
            self.console.log(f"[bold red][ERR][/] Failed to save headers: {e}")

    # ── email generation ───────────────────────────────────────────────────────

    async def _generate_one(self) -> Optional[str]:
        for attempt in range(2):
            gen_res = await self.client.generate_email()

            if gen_res and gen_res.get("success"):
                break

            if attempt == 0 and await self._retry_after_relogin("generate", gen_res):
                continue

            err_msg = self._extract_error(gen_res)
            self.console.log(f"[bold red][ERR][/] Failed to generate. Reason: {err_msg}")
            self._check_rate_limit(gen_res or {})
            return None
        else:
            return None

        email = gen_res["result"]["hme"]
        self.console.log(f'[50%] "{email}" - Generated')

        for attempt in range(2):
            reserve_res = await self.client.reserve_email(email)

            if reserve_res and reserve_res.get("success"):
                self.console.log(f'[100%] "{email}" - Reserved')
                self._save_headers()
                return email

            if attempt == 0 and await self._retry_after_relogin(
                f'reserve "{email}"',
                reserve_res,
            ):
                continue

            err_msg = self._extract_error(reserve_res)
            self.console.log(f'[bold red][ERR][/] "{email}" - Failed to reserve. Reason: {err_msg}')
            self._check_rate_limit(reserve_res or {})
            return None

        return None

    @staticmethod
    def _extract_error(res: Optional[dict]) -> str:
        if not res:
            return "No response"
        if "reason" in res:
            return res["reason"]
        error = res.get("error", {})
        if isinstance(error, dict):
            return error.get("errorMessage", "Unknown")
        return "Unknown"

    def _check_rate_limit(self, response: dict) -> None:
        reason = response.get("reason", "")
        if any(code in reason for code in ("HTTP 403", "HTTP 429")):
            self._consecutive_errors += 1
            self._current_delay = min(self._current_delay * 2, MAX_DELAY)
            self.console.log(
                f"[bold yellow][WARN][/] Rate limit (attempt {self._consecutive_errors}). "
                f"Delay now {self._current_delay}s."
            )
        else:
            self._consecutive_errors = 0

    async def _retry_after_relogin(self, stage: str, response: Optional[dict]) -> bool:
        if not response or not response.get("session_expired"):
            return False
        self.console.log(
            f"[bold yellow][WARN][/] Session expired during {stage}，尝试重登录后重试一次..."
        )
        return await self._relogin()

    # ── public commands ────────────────────────────────────────────────────────

    async def sync(self) -> List[str]:
        """Fetch all HME addresses from Apple and merge into emails.txt."""
        self.console.rule()
        self.console.log("Fetching existing HME addresses from Apple...")

        res = await self.client.list_email()
        if "error" in res:
            self.console.log(f"[bold red][ERR][/] {res['reason']}")
            return []

        remote: List[str] = res["result"]["emails"]
        existing = _load_existing_emails()
        new_emails = [e for e in remote if e not in existing]

        self.console.log(
            f"Remote: [bold]{len(remote)}[/]  Local: [bold]{len(existing)}[/]  "
            f"New: [bold green]{len(new_emails)}[/]"
        )

        if new_emails:
            _append_emails(new_emails)
            for e in new_emails:
                self.console.log(f"  [green]+[/] {e}")
            self.console.log(f'[bold green]Synced {len(new_emails)} new address(es) → "{EMAILS_FILE}"[/]')
        else:
            self.console.log("[dim]Nothing new to sync.[/]")

        self.console.rule()
        return new_emails

    async def generate(self, count: Optional[int]) -> List[str]:
        try:
            self.console.rule()
            if count is None:
                count = IntPrompt.ask(
                    Text.assemble(("How many iCloud emails to generate?")),
                    console=self.console,
                )

            self.console.log(f"Generating {count} email(s) (label: {self.label})...")
            self.console.rule()

            all_emails: List[str] = []
            attempts = 0
            max_attempts = max(count * 5, count + 5)

            with self.console.status("[bold green]Generating iCloud email(s)..."):
                while len(all_emails) < count and attempts < max_attempts:
                    attempts += 1
                    self.console.log(
                        f"[dim]Attempt {attempts}/{max_attempts} "
                        f"(progress: {len(all_emails)}/{count})[/]"
                    )
                    email = await self._generate_one()
                    if email is not None:
                        all_emails.append(email)
                        _append_emails([email])
                    if len(all_emails) < count and self._current_delay > 0:
                        await asyncio.sleep(self._current_delay)

            self.console.rule()
            self.console.log(f':star: Saved to "{EMAILS_FILE}"')
            if len(all_emails) == count:
                self.console.log(
                    f"[bold green]Done![/] Generated [bold green]{len(all_emails)}[/] / {count} email(s)"
                )
            else:
                self.console.log(
                    f"[bold red][ERR][/] Generated [bold green]{len(all_emails)}[/] / {count} "
                    f"email(s) after {attempts} attempts"
                )
            return all_emails
        except KeyboardInterrupt:
            return []


# ── entry points ───────────────────────────────────────────────────────────────

async def cmd_generate(args: argparse.Namespace) -> None:
    async with RichHideMyEmail(label=args.label) as hme:
        await hme.generate(args.count)


async def cmd_sync(args: argparse.Namespace) -> None:
    async with RichHideMyEmail() as hme:
        await hme.sync()


async def cmd_sync_and_generate(args: argparse.Namespace) -> None:
    async with RichHideMyEmail(label=args.label) as hme:
        await hme.sync()
        await hme.generate(args.count)


async def cmd_login(_args: argparse.Namespace) -> None:
    console = Console()
    console.log("启动 Playwright 登录...")
    login_data = await _do_login()
    if login_data:
        synced = _merge_emails(login_data.get("private_emails", []))
        console.log(f'[bold green][OK][/] 登录成功，session 已保存到 "{HEADERS_FILE}"')
        if synced:
            console.log(f'[bold green][OK][/] 已补充 {len(synced)} 个邮箱到 "{EMAILS_FILE}"')
    else:
        console.log("[bold red][ERR][/] 登录失败：请检查 accounts.txt")


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HideMyEmail generator (v2)")
    sub = parser.add_subparsers(dest="cmd")

    # generate
    gen = sub.add_parser("generate", help="Generate new HME addresses (default)")
    gen.add_argument("--count", type=int, default=None)
    gen.add_argument("--label", default=DEFAULT_LABEL)
    gen.add_argument("--sync-first", action="store_true",
                     help="Sync existing addresses before generating")

    # sync only
    sub.add_parser("sync", help="Sync existing HME addresses into emails.txt")

    # login only
    sub.add_parser("login", help="Login to Apple ID via Playwright and save session")

    # legacy top-level flags (no subcommand)
    parser.add_argument("--count", type=int, default=None,
                        help="How many emails to generate (omit to ask interactively).")
    parser.add_argument("--label", default=DEFAULT_LABEL,
                        help="Label used when reserving emails.")
    parser.add_argument("--sync-first", action="store_true",
                        help="Fetch existing addresses before generating.")
    return parser


if __name__ == "__main__":
    parser = _build_arg_parser()
    args = parser.parse_args()

    loop = asyncio.new_event_loop()
    try:
        if args.cmd == "login":
            loop.run_until_complete(cmd_login(args))
        elif args.cmd == "sync":
            loop.run_until_complete(cmd_sync(args))
        elif args.cmd == "generate":
            if args.sync_first:
                loop.run_until_complete(cmd_sync_and_generate(args))
            else:
                loop.run_until_complete(cmd_generate(args))
        else:
            # no subcommand — legacy behaviour
            if args.sync_first:
                loop.run_until_complete(cmd_sync_and_generate(args))
            else:
                loop.run_until_complete(cmd_generate(args))
    except KeyboardInterrupt:
        pass
