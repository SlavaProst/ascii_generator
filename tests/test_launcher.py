from __future__ import annotations

import unittest
from unittest import mock

from ascii_gen import launcher


class LauncherTests(unittest.TestCase):
    def test_no_args_opens_studio(self) -> None:
        with mock.patch.object(launcher, "_studio", return_value=0) as studio:
            self.assertEqual(launcher.main([]), 0)
        studio.assert_called_once_with()

    def test_menu_command_opens_menu(self) -> None:
        with mock.patch.object(launcher, "menu", return_value=0) as menu:
            self.assertEqual(launcher.main(["menu"]), 0)
        menu.assert_called_once_with()

    def test_regular_args_go_to_cli(self) -> None:
        with mock.patch.object(
            launcher, "cli_main", return_value=0
        ) as cli:
            self.assertEqual(launcher.main(["image", "photo.png"]), 0)
        cli.assert_called_once_with(["image", "photo.png"])


if __name__ == "__main__":
    unittest.main()
