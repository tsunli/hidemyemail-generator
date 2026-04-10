import contextlib
import unittest
from unittest import mock

import main


class GenerateFlowTests(unittest.IsolatedAsyncioTestCase):
    def _build_hme(self) -> main.RichHideMyEmail:
        hme = main.RichHideMyEmail(label="test")
        hme.console = mock.Mock()
        hme.console.status.return_value = contextlib.nullcontext()
        hme.client = mock.Mock()
        hme._current_delay = 0
        return hme

    async def test_generate_counts_successes_not_attempts(self) -> None:
        hme = self._build_hme()
        hme._generate_one = mock.AsyncMock(
            side_effect=[None, "alpha@icloud.com", None, "beta@icloud.com"]
        )

        with mock.patch.object(main, "_append_emails") as append_emails:
            emails = await hme.generate(2)

        self.assertEqual(emails, ["alpha@icloud.com", "beta@icloud.com"])
        self.assertEqual(hme._generate_one.await_count, 4)
        append_emails.assert_has_calls(
            [
                mock.call(["alpha@icloud.com"]),
                mock.call(["beta@icloud.com"]),
            ]
        )

    async def test_generate_email_retries_once_after_session_expiry(self) -> None:
        hme = self._build_hme()
        hme._relogin = mock.AsyncMock(return_value=True)
        hme._save_headers = mock.Mock()
        hme.client.generate_email = mock.AsyncMock(
            side_effect=[
                {"error": 1, "reason": "expired", "session_expired": True},
                {"success": True, "result": {"hme": "alpha@icloud.com"}},
            ]
        )
        hme.client.reserve_email = mock.AsyncMock(
            return_value={"success": True, "result": {"hme": "alpha@icloud.com"}}
        )

        email = await hme._generate_one()

        self.assertEqual(email, "alpha@icloud.com")
        hme._relogin.assert_awaited_once()
        self.assertEqual(hme.client.generate_email.await_count, 2)
        hme.client.reserve_email.assert_awaited_once_with("alpha@icloud.com")


if __name__ == "__main__":
    unittest.main()
