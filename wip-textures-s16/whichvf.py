"""Exit 0 if the vuckfield this python imports lives under the folder given.  python whichvf.py <folder>"""
import sys
from pathlib import Path

import vuckfield

where = Path(vuckfield.__file__).resolve()
print(where)
sys.exit(0 if where.is_relative_to(Path(sys.argv[1]).resolve()) else 1)
