#!/usr/bin/env python3

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from icloud.otp import extract_otp_from_text


DEFAULT_DB = Path.home() / "Library" / "Messages" / "chat.db"


def fetch_latest_apple_code(
    db_path: Path,
    *,
    limit: int = 20,
    max_age_minutes: int = 15,
) -> str | None:
    query = """
    select coalesce(m.text, '')
    from message m
    left join handle h on m.handle_id = h.ROWID
    where m.text is not null
      and datetime(m.date/1000000000 + 978307200, 'unixepoch', 'localtime')
          >= datetime('now', 'localtime', ?)
      and (
        coalesce(h.id, '') like '%106801506088001%'
        or m.text like '%Apple Account Code%'
        or m.text like '%APPLE%'
      )
    order by m.date desc
    limit ?
    """

    with sqlite3.connect(db_path) as conn:
        age_clause = f"-{max_age_minutes} minutes"
        for (text,) in conn.execute(query, (age_clause, limit)):
            code = extract_otp_from_text(text)
            if code:
                return code
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Read latest Apple 2FA code from macOS Messages database")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--max-age-minutes", type=int, default=15)
    args = parser.parse_args()

    code = fetch_latest_apple_code(
        Path(args.db),
        limit=args.limit,
        max_age_minutes=args.max_age_minutes,
    )
    if not code:
        return 1

    print(code)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
