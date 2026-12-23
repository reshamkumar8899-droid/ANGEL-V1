"""hands.py is about Windows. On a Mac and on Linux the tests that need it are skipped, and Angel herself must never ask for it."""
import os
import sys
import types

import pytest

if os.name != "nt":
    class OnlyWindows(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            if os.path.basename(sys._getframe(1).f_code.co_filename).startswith("test_"):
                pytest.skip("Windows only")
            raise ImportError(f"hands.{name} was asked for on a computer without Windows")

    sys.modules["hands"] = OnlyWindows("hands")
