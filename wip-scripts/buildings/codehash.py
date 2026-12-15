"""Print the pipeline code hash of the checkout whose pipeline/ is given as argv[1] (vuckfield.inputs' own rule)."""
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root))
from vuckfield import inputs  # noqa: E402

print(inputs.__file__)
print(inputs._tree([root / "vuckfield", root / "pyproject.toml"]))
