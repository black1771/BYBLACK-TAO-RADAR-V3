import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atomic_file import atomic_write_text


class TestAtomicFile(unittest.TestCase):
    def test_writes_complete_content_and_replaces_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text("old", encoding="utf-8")
            atomic_write_text(path, '{"ok":true}\n')
            self.assertEqual(path.read_text(encoding="utf-8"), '{"ok":true}\n')
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_preserves_old_file_and_cleans_temp_when_replace_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text("old", encoding="utf-8")
            with patch("atomic_file.os.replace", side_effect=OSError("simulated failure")):
                with self.assertRaises(OSError):
                    atomic_write_text(path, "new")
            self.assertEqual(path.read_text(encoding="utf-8"), "old")
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
