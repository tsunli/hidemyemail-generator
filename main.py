import argparse
import asyncio
import os
import re
from typing import List, Optional

from rich.console import Console
from rich.prompt import IntPrompt
from rich.text import Text

from icloud import HideMyEmailV2


MAX_CONCURRENT_TASKS = 10
DEFAULT_LABEL = "rtuna's gen"
HEADERS_FILE = "headers.txt"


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
    api_key = _extract_header_from_curl(text, "X-Apple-Api-Key") or _extract_header_from_lines(
        text, "X-Apple-Api-Key"
    )

    if not cookie and lines:
        cookie = lines[0]

    return {
        "cookies": (cookie or "").strip(),
        "scnt": (scnt or "").strip(),
        "fd_client_info": (fd_client_info or "").strip(),
        "api_key": (api_key or "").strip(),
    }


class RichHideMyEmail:
    def __init__(self, label: str = DEFAULT_LABEL):
        self.label = label
        self.console = Console()
        self.client = self._build_client()

    def _build_client(self) -> HideMyEmailV2:
        config = {
            "cookies": "",
            "scnt": "",
            "fd_client_info": "",
            "api_key": "",
        }

        if os.path.exists(HEADERS_FILE):
            config = _parse_headers_file(HEADERS_FILE)
        else:
            self.console.log(
                f'[bold yellow][WARN][/] No "{HEADERS_FILE}" file found! hidemyemail requests will fail.'
            )

        missing = [
            name
            for name, value in (
                ("Cookie", config["cookies"]),
                ("scnt", config["scnt"]),
                ("X-Apple-I-FD-Client-Info", config["fd_client_info"]),
            )
            if not value
        ]
        if missing:
            self.console.log(
                "[bold yellow][WARN][/] Missing request data in "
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
        return self

    async def __aexit__(self, exc_t, exc_v, exc_tb):
        await self.client.__aexit__(exc_t, exc_v, exc_tb)

    async def _generate_one(self) -> Optional[str]:
        gen_res = await self.client.generate_email()

        if not gen_res:
            return None
        if "success" not in gen_res or not gen_res["success"]:
            error = gen_res["error"] if "error" in gen_res else {}
            err_msg = "Unknown"
            if isinstance(error, int) and "reason" in gen_res:
                err_msg = gen_res["reason"]
            elif isinstance(error, dict) and "errorMessage" in error:
                err_msg = error["errorMessage"]
            self.console.log(
                f"[bold red][ERR][/] - Failed to generate email. Reason: {err_msg}"
            )
            return None

        email = gen_res["result"]["hme"]
        self.console.log(f'[50%] "{email}" - Successfully generated')

        reserve_res = await self.client.reserve_email(email)

        if not reserve_res:
            return None
        if "success" not in reserve_res or not reserve_res["success"]:
            error = reserve_res["error"] if "error" in reserve_res else {}
            err_msg = "Unknown"
            if isinstance(error, int) and "reason" in reserve_res:
                err_msg = reserve_res["reason"]
            elif isinstance(error, dict) and "errorMessage" in error:
                err_msg = error["errorMessage"]
            self.console.log(
                f'[bold red][ERR][/] "{email}" - Failed to reserve email. Reason: {err_msg}'
            )
            return None

        self.console.log(f'[100%] "{email}" - Successfully reserved')
        return email

    async def _generate(self, num: int):
        tasks = []
        for _ in range(num):
            tasks.append(asyncio.ensure_future(self._generate_one()))

        return filter(lambda e: e is not None, await asyncio.gather(*tasks))

    async def generate(self, count: Optional[int]) -> List[str]:
        try:
            emails = []
            self.console.rule()
            if count is None:
                count = IntPrompt.ask(
                    Text.assemble(("How many iCloud emails you want to generate?")),
                    console=self.console,
                )

            self.console.log(
                f'Generating {count} email(s) with v2 (label: {self.label})...'
            )
            self.console.rule()

            with self.console.status("[bold green]Generating iCloud email(s)..."):
                while count > 0:
                    batch = await self._generate(
                        count if count < MAX_CONCURRENT_TASKS else MAX_CONCURRENT_TASKS
                    )
                    count -= MAX_CONCURRENT_TASKS
                    emails += batch

            if len(emails) > 0:
                with open("emails.txt", "a+", encoding="utf-8") as f:
                    f.write(os.linesep.join(emails) + os.linesep)

                self.console.rule()
                self.console.log(
                    ':star: Emails have been saved into the "emails.txt" file'
                )
                self.console.log(
                    f"[bold green]All done![/] Successfully generated [bold green]{len(emails)}[/] email(s)"
                )

            return emails
        except KeyboardInterrupt:
            return []


async def generate(count: Optional[int], label: str = DEFAULT_LABEL) -> None:
    async with RichHideMyEmail(label=label) as hme:
        await hme.generate(count)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HideMyEmail generator (v2)")
    parser.add_argument(
        "--count",
        type=int,
        default=None,
        help="How many emails to generate. If omitted, asks interactively.",
    )
    parser.add_argument(
        "--label",
        default=DEFAULT_LABEL,
        help="Label used when activating emails.",
    )
    return parser


if __name__ == "__main__":
    parser = _build_arg_parser()
    args = parser.parse_args()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(generate(args.count, label=args.label))
    except KeyboardInterrupt:
        pass
