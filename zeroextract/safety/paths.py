"""Path identity for archive output and staging collision checks."""

import os
from pathlib import Path
import sys
import unicodedata


def collision_key(path: Path) -> str:
    text = str(path.resolve() if path.exists() else path.absolute())
    if sys.platform == "darwin":
        # Reject ambiguous names even before either exists on the target volume.
        return unicodedata.normalize("NFD", unicodedata.normalize("NFD", text).casefold())
    return os.path.normcase(text) if os.name == "nt" else text
