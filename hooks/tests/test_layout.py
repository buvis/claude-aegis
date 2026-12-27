"""The test folder must stay a plain folder, not a package.

Test modules import their neighbours by bare name. pytest puts this folder on
sys.path only when it has no `__init__.py`. With one, the pytest command of
`.github/workflows/test.yml` stops at the first such import, while unittest
(`dev/bin/release-checks`) still passes and hides the fault.
"""

import unittest
from pathlib import Path


class TestFolderIsNoPackage(unittest.TestCase):
    def test_test_folder_has_no_init_file(self) -> None:
        self.assertFalse((Path(__file__).resolve().parent / "__init__.py").exists())


if __name__ == "__main__":
    unittest.main()
