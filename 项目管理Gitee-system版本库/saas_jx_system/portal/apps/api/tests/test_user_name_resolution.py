from __future__ import annotations

import unittest

from app.services.user_name_resolution import (
    UserNameResolutionError,
    normalize_user_name,
    resolve_employee_names,
    resolve_user_names,
)


DIRECTORY = [
    {
        "user_uid": 3,
        "username": "admin",
        "display_name": "超管",
        "employee_name": "钟正洋",
    },
    {
        "user_uid": 9,
        "username": "zzy",
        "display_name": "Zenyth · 钟元",
        "employee_name": None,
    },
    {
        "user_uid": 20,
        "username": "same-a",
        "display_name": "李四",
        "employee_name": None,
    },
    {
        "user_uid": 21,
        "username": "same-b",
        "display_name": "李四",
        "employee_name": None,
    },
]


class UserNameResolutionTests(unittest.TestCase):
    def test_normalizes_width_and_spacing(self) -> None:
        self.assertEqual(normalize_user_name("  Ｚｅｎｙｔｈ   钟元 "), "zenyth 钟元")

    def test_resolves_display_name_username_and_employee_name(self) -> None:
        resolved = resolve_user_names(
            ["Zenyth · 钟元", "zzy", "钟正洋"],
            DIRECTORY,
        )
        self.assertEqual(resolved[0].user_uid, 9)
        self.assertEqual(resolved[0].match_field, "display_name")
        self.assertEqual(resolved[1].user_uid, 9)
        self.assertEqual(resolved[1].match_field, "username")
        self.assertEqual(resolved[2].user_uid, 3)
        self.assertEqual(resolved[2].match_field, "employee_name")

    def test_ambiguous_display_name_is_rejected(self) -> None:
        with self.assertRaises(UserNameResolutionError) as raised:
            resolve_user_names(["李四"], DIRECTORY)
        self.assertEqual(raised.exception.code, "ambiguous_name")

    def test_employee_name_lookup_only_uses_confirmed_employee_field(self) -> None:
        resolved = resolve_employee_names(["钟正洋"], DIRECTORY)
        self.assertEqual(resolved[0].user_uid, 3)
        self.assertEqual(resolved[0].match_field, "employee_name")
        with self.assertRaises(UserNameResolutionError) as raised:
            resolve_employee_names(["超管"], DIRECTORY)
        self.assertEqual(raised.exception.code, "user_not_found")

    def test_missing_name_is_rejected(self) -> None:
        with self.assertRaises(UserNameResolutionError) as raised:
            resolve_user_names(["不存在"], DIRECTORY)
        self.assertEqual(raised.exception.code, "user_not_found")

    def test_normalized_duplicate_names_are_rejected(self) -> None:
        with self.assertRaises(UserNameResolutionError) as raised:
            resolve_user_names([" Zenyth · 钟元 ", "zenyth  ·  钟元"], DIRECTORY)
        self.assertEqual(raised.exception.code, "duplicate_name")


if __name__ == "__main__":
    unittest.main()
