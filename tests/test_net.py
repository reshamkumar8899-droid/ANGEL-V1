"""The tests themselves: they must be harmless for somebody who works on this computer."""
import os

import pytest


@pytest.mark.skipif(os.name != "nt", reason="Windows")
def test_no_test_reaches_the_real_keyboard():
    import ctypes
    import hands_windows
    for do in (lambda: ctypes.windll.user32.keybd_event(0, 0, 0, 0), lambda: ctypes.WinDLL("user32", use_last_error=True).SendInput(0, None, 0), lambda: hands_windows.user32.SetCursorPos(1, 1),
               lambda: ctypes.WinDLL("user32").OpenClipboard(None)):
        with pytest.raises(AssertionError, match="a test asked"):
            do()
    assert ctypes.windll.user32.GetSystemMetrics(0) > 0


def test_no_test_opens_a_page():
    import webbrowser
    with pytest.raises(AssertionError):
        webbrowser.open("http://127.0.0.1")
