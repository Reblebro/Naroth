"""Lightweight shared paths, deliberately independent of the neural runtime."""
import os
from pathlib import Path
HOME=Path(os.environ.get('SETH_NATIVE_HOME',Path.home()/'.local/share/seth-native'))
