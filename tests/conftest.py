"""Where her hands can't work at all (a part for them is missing), the tests that need them are skipped, and Angel herself must be fine without them."""
import os
import sys
import types

import pytest

for name, usual in (("CALL_ME", "Daddy"), ("CHATTY", "on"), ("SPEAK", "on"), ("LISTEN", "on"), ("SIZE", "Medium")):      # not what somebody chose on this computer
    os.environ[name] = usual

try:
    import hands  # noqa: F401
except ImportError:
    class OnlyWindows(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            if os.path.basename(sys._getframe(1).f_code.co_filename).startswith("test_"):
                pytest.skip("no hands here")
            raise ImportError(f"hands.{name} was asked for on a computer without hands")

    sys.modules["hands"] = OnlyWindows("hands")
