import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from application import get_application

application = get_application()
