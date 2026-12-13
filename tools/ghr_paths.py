"""Where things are in this repo, so the tools run from anywhere, on any computer."""
import os
TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
ART = os.path.join(ROOT, 'art')
WORK = os.path.join(ROOT, 'work')          # made on demand: test riff, scratch output (not in the repo)
FONTS = os.path.join(ROOT, 'fonts')        # DejaVu, bundled, so every computer draws the same pictures


def font(name):
    return os.path.join(FONTS, name)
