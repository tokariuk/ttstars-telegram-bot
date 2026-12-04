from __future__ import annotations

import unittest

from app.utils.secure import secure_equals


class SecureEqualsTests(unittest.TestCase):
    def test_equal_values_match(self) -> None:
        self.assertTrue(secure_equals("token", "token"))

    def test_different_values_do_not_match(self) -> None:
        self.assertFalse(secure_equals("token", "other"))

    def test_non_ascii_value_returns_false_instead_of_raising(self) -> None:
        self.assertFalse(secure_equals("tok\u00ffn", "token"))

    def test_non_string_returns_false_instead_of_raising(self) -> None:
        self.assertFalse(secure_equals(None, "token"))  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
