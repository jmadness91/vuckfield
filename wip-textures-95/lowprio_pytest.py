"""pytest at below-normal priority (an Unreal check shares the PC): python lowprio_pytest.py [pytest args] from pipeline/."""
import ctypes
import sys

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
import pytest  # noqa: E402

sys.exit(pytest.main(sys.argv[1:]))
