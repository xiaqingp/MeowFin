import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import runtime


class RuntimeTests(unittest.TestCase):
    def test_configure_utf8_stdout_uses_reconfigure_when_available(self):
        class Stream:
            def __init__(self): self.kwargs = None
            def reconfigure(self, **kwargs): self.kwargs = kwargs
        stream = Stream()
        runtime.configure_utf8_stdout(stream)
        self.assertEqual(stream.kwargs, {"encoding": "utf-8", "errors": "replace"})


if __name__ == "__main__":
    unittest.main()
