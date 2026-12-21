"""Import the preserved independent R2 analyzer without copying its logic."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / 'contributor-r2-run'))
from p51_decide import analyse  # noqa: E402
