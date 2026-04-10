import unittest
from unittest import mock

from icloud.account_portal import (
    classify_route_response,
    extract_aliases_from_privacy_modal,
    extract_forwarding_addresses,
    is_authenticated_account_url,
    is_sign_in_url,
)
from icloud.otp import (
    extract_otp_from_text,
    has_configured_otp_source,
    otp_entry_mode,
    resolve_otp_code,
    wait_for_otp_code,
)


PRIVACY_MODAL_TEXT = """
隐藏邮件地址
51 个使用中
rtuna's gen
noons_scars8m@icloud.com
来自“设置”
rtuna's gen
nib-success-4e@icloud.com
来自“设置”
test
vim-barker-77@icloud.com
来自“设置”
转发至：
503257403@qq.com （Apple 账户）
tsun.li.hn@icloud.com
toloskygarwood743@gmail.com
要添加更多电子邮件地址，请前往电子邮件和电话号码
"""


FORWARD_PAYLOAD = {
    "forwardToOptions": {
        "availableEmails": [
            {"address": "503257403@qq.com"},
            {"address": "tsun.li.hn@icloud.com"},
            {"address": "toloskygarwood743@gmail.com"},
        ],
        "forwardToEmail": {"address": "toloskygarwood743@gmail.com"},
    }
}


class PortalSessionTests(unittest.TestCase):
    def test_extract_aliases_from_privacy_modal(self) -> None:
        aliases = extract_aliases_from_privacy_modal(PRIVACY_MODAL_TEXT)
        self.assertEqual(
            aliases,
            [
                "noons_scars8m@icloud.com",
                "nib-success-4e@icloud.com",
                "vim-barker-77@icloud.com",
            ],
        )

    def test_extract_forwarding_addresses(self) -> None:
        addresses = extract_forwarding_addresses(FORWARD_PAYLOAD)
        self.assertEqual(
            addresses,
            [
                "503257403@qq.com",
                "tsun.li.hn@icloud.com",
                "toloskygarwood743@gmail.com",
            ],
        )

    def test_classify_route_response_accepts_json(self) -> None:
        result = classify_route_response(
            status=200,
            location=None,
            content_type="application/json;charset=UTF-8",
        )
        self.assertTrue(result.is_authenticated)
        self.assertTrue(result.is_json_payload)

    def test_classify_route_response_treats_manage_redirect_as_retryable(self) -> None:
        result = classify_route_response(
            status=302,
            location="/account/manage",
            content_type="text/html;charset=UTF-8",
        )
        self.assertTrue(result.is_authenticated)
        self.assertTrue(result.should_retry)
        self.assertFalse(result.requires_relogin)

    def test_classify_route_response_treats_signout_redirect_as_invalid(self) -> None:
        result = classify_route_response(
            status=302,
            location="/signout?401&signoutSource=SERVER",
            content_type="text/html;charset=UTF-8",
        )
        self.assertFalse(result.is_authenticated)
        self.assertTrue(result.requires_relogin)

    def test_resolve_otp_code_prefers_direct_env_value(self) -> None:
        with mock.patch.dict(
            "os.environ",
            {
                "APPLE_2FA_CODE": "123456",
                "APPLE_2FA_CODE_CMD": "printf 999999",
            },
            clear=False,
        ):
            self.assertEqual(resolve_otp_code(), "123456")

    def test_resolve_otp_code_uses_command_when_direct_value_missing(self) -> None:
        with mock.patch.dict(
            "os.environ",
            {"APPLE_2FA_CODE_CMD": "printf 654321"},
            clear=True,
        ):
            self.assertEqual(resolve_otp_code(), "654321")

    def test_has_configured_otp_source_reports_when_manual_only(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertFalse(has_configured_otp_source())
            self.assertEqual(otp_entry_mode(), "browser")
        with mock.patch.dict("os.environ", {"APPLE_2FA_CODE_FILE": "/tmp/otp.txt"}, clear=True):
            self.assertTrue(has_configured_otp_source())
            self.assertEqual(otp_entry_mode(), "auto")

    def test_wait_for_otp_code_retries_until_value_appears(self) -> None:
        responses = iter([None, None, "246810"])
        with mock.patch("icloud.otp.resolve_otp_code", side_effect=lambda: next(responses)):
            with mock.patch("icloud.otp.time.sleep") as sleep:
                self.assertEqual(wait_for_otp_code(timeout_seconds=5, interval_seconds=1), "246810")
                self.assertEqual(sleep.call_count, 2)

    def test_is_authenticated_account_url_accepts_manage_sections(self) -> None:
        self.assertTrue(is_authenticated_account_url("https://account.apple.com/account/manage"))
        self.assertTrue(is_authenticated_account_url("https://account.apple.com/account/manage/section/privacy"))
        self.assertTrue(is_authenticated_account_url("https://appleid.apple.com/account/manage"))
        self.assertFalse(is_authenticated_account_url("https://appleid.apple.com/sign-in"))
        self.assertFalse(
            is_authenticated_account_url(
                "https://account.apple.com/sign-in?returnUrl=https%3A%2F%2Faccount.apple.com%2Faccount%2Fmanage%2Fsection%2Fprivacy"
            )
        )

    def test_is_sign_in_url_detects_account_portal_sign_in_shell(self) -> None:
        self.assertTrue(is_sign_in_url("https://appleid.apple.com/sign-in"))
        self.assertTrue(
            is_sign_in_url(
                "https://account.apple.com/sign-in?returnUrl=https%3A%2F%2Faccount.apple.com%2Faccount%2Fmanage"
            )
        )
        self.assertFalse(is_sign_in_url("https://account.apple.com/account/manage/section/privacy"))

    def test_extract_otp_from_text_handles_apple_sms(self) -> None:
        text = "【APPLE】Your Apple Account Code is: 917918. Don't share it with anyone."
        self.assertEqual(extract_otp_from_text(text), "917918")


if __name__ == "__main__":
    unittest.main()
