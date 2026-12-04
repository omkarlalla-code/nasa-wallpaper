"""Linux (sway) helpers shared by the NASA wallpaper scripts."""

import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

# Stable symlink that sway's config points at, so the last wallpaper
# is restored after a sway restart or reboot.
CURRENT_LINK = Path.home() / "Pictures" / "wallpapers" / "current"

ALLOWED_EXTENSIONS = (".jpg", ".jpeg", ".png")


def safe_extension(url, default=".jpg"):
    """File extension taken from a URL, restricted to known image types.

    Never trust the remote URL for the filename: the result is used to build a
    path on disk.
    """
    ext = os.path.splitext(urlparse(url).path)[1].lower()
    return ext if ext in ALLOWED_EXTENSIONS else default


def set_wallpaper(image_path):
    """Set the wallpaper on sway and remember it for the next sway start."""
    image_path = Path(image_path).resolve()

    # Update the "current" symlink atomically.
    CURRENT_LINK.parent.mkdir(parents=True, exist_ok=True)
    tmp = CURRENT_LINK.with_name("current.tmp")
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(image_path)
    os.replace(tmp, CURRENT_LINK)

    # No shell involved: arguments are passed as a list.
    try:
        subprocess.run(
            ["swaymsg", "output", "*", "bg", str(image_path), "fill"],
            check=True, capture_output=True, text=True,
        )
        return True
    except FileNotFoundError:
        print("swaymsg not found; is sway installed?", file=sys.stderr)
    except subprocess.CalledProcessError as e:
        print(f"swaymsg failed: {e.stderr.strip()}", file=sys.stderr)
    return False
