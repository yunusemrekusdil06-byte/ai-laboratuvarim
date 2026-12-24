"""Offline runtime inventory; never grants live worker authorization."""
import os
import shutil
import subprocess
from pathlib import Path


def inspect_runtime():
    result = {}
    for name in ('codex', 'node', 'bwrap'):
        path = shutil.which(name)
        result[name] = 'PRESENT' if path and Path(path).is_file() and os.access(path, os.X_OK) else 'UNAVAILABLE'
    result['python'] = 'PRESENT' if os.access('/usr/bin/python3', os.X_OK) else 'UNAVAILABLE'
    result['live_model_authorized'] = False
    return result
