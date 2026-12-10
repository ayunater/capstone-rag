"""Settings must not be written next to the executable: that folder is read-only
after installation. These tests pin the location rules before the UI depends on them."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import paths


class PathsTest(unittest.TestCase):
    def test_home_override_wins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {paths.HOME_ENV: tmp}, clear=True):
                self.assertEqual(paths.data_dir(), Path(tmp))
                self.assertEqual(paths.settings_file(), Path(tmp) / "settings.json")

    def test_windows_uses_local_appdata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp}, clear=True):
                with mock.patch.object(sys, "platform", "win32"):
                    self.assertEqual(paths.data_dir(), Path(tmp) / "capstone-rag")

    def test_linux_uses_xdg_data_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}, clear=True):
                with mock.patch.object(sys, "platform", "linux"):
                    self.assertEqual(paths.data_dir(), Path(tmp) / "capstone-rag")

    def test_index_lives_inside_the_project(self) -> None:
        self.assertEqual(paths.chunks_dir(), paths.index_dir() / "chunks")
        self.assertTrue((paths.project_root() / "src" / "loader.py").is_file())
        self.assertTrue(
            paths.sources_file().is_file(), "the corpus manifest should ship with the code"
        )

    def test_frozen_index_is_seeded_once_from_the_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "bundle"
            seed = bundle / "index" / "vectors"
            seed.mkdir(parents=True)
            (seed / "abc.npz").write_bytes(b"seed")
            home = Path(tmp) / "home"

            with mock.patch.dict(os.environ, {paths.HOME_ENV: str(home)}, clear=True):
                with mock.patch.object(paths, "is_frozen", return_value=True):
                    with mock.patch.object(paths, "resource_root", return_value=bundle):
                        index = paths.index_dir()
                        self.assertEqual(index, home / "index")
                        self.assertEqual(
                            (index / "vectors" / "abc.npz").read_bytes(), b"seed"
                        )

                        # A user import must survive the next launch, so a
                        # non-empty index is never reseeded.
                        (index / "vectors" / "abc.npz").write_bytes(b"edited")
                        (index / "vectors" / "mine.npz").write_bytes(b"mine")
                        again = paths.index_dir()
                        self.assertEqual(
                            (again / "vectors" / "abc.npz").read_bytes(), b"edited"
                        )
                        self.assertTrue((again / "vectors" / "mine.npz").is_file())

    def test_web_dist_ships_with_the_assets(self) -> None:
        self.assertEqual(
            paths.web_dist(), paths.resource_root() / "web" / "dist"
        )

    def test_ensure_creates_nested_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "one" / "two"
            self.assertEqual(paths.ensure(target), target)
            self.assertTrue(target.is_dir())


if __name__ == "__main__":
    unittest.main()
