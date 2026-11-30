import sys
from pathlib import Path

# make `import intent` / `import eval.intent_eval` work when pytest runs from anywhere
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
