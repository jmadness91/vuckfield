"""Wait in the foreground for a line in a check's log (the unreal lane's runs, lanes/unreal.md).

    pipeline\\.venv\\Scripts\\python.exe -I unreal\\Scripts\\waitfor.py LOG REGEX MAX_SECONDS

Returns (exit 0, printing the line) as soon as a line of LOG matches REGEX, or after MAX_SECONDS (exit 1). Wait for the
run's end with REGEX `^AUTOMATION` on unreal\\Saved\\Vuckfield\\run-<sha>.log. Reads the whole file every 10 s: fine for
a check's log (a few hundred lines), not for the editor's.
"""
import re
import sys
import time

log, pat, limit = sys.argv[1], re.compile(sys.argv[2]), float(sys.argv[3])
t0 = time.time()
while time.time() - t0 < limit:
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            for line in f:
                if pat.search(line):
                    print(line.rstrip()[:240])
                    sys.exit(0)
    except OSError:
        pass
    time.sleep(10)
print(f"(not yet after {limit:.0f} s)")
sys.exit(1)
