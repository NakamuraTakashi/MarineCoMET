#!/usr/bin/env python3
"""Install Arial so that matplotlib's EPS output can actually embed it.

    python3 bin/install_arial_for_eps.py [--src DIR] [--dest DIR] [--check]

The figure scripts set "ps.fonttype": 42, which embeds the raw TrueType bytes
in the EPS.  Windows Arial ships with a **format 3.0 post table**, meaning it
carries no glyph names, and matplotlib's PostScript backend then names glyphs
two different ways:

    CharStrings  <- fontTools' names, taken from the subsetted font   ("zero")
    glyphshow    <- FreeType's synthetic names, from the original ("uni00000013")

Nothing matches, every glyphshow silently misses, and the EPS opens to a figure
with all of its curves and none of its text -- no error anywhere, and the PNGs
are perfect because Agg never goes through this path.

Rewriting the post table to format 2.0 stores the names fontTools already
derives from the cmap, so both sides agree and the text comes back.  Only the
post table changes; outlines, metrics and kerning are copied through untouched.

Run this once per machine.  make_figures.apply_style() refuses to draw if the
font it resolves is still format 3.0, so a missed run fails loudly.
"""

import argparse
import os
import shutil
import sys

from fontTools.ttLib import TTFont

FACES = ["arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"]

# WSL exposes the Windows font directory here; a plain Linux box needs --src.
DEFAULT_SRC = "/mnt/c/Windows/Fonts"
DEFAULT_DEST = os.path.expanduser("~/.local/share/fonts/arial")


def repair(src, dest):
    """Copy one face across, rewriting its post table to format 2.0."""
    font = TTFont(src)
    font.getGlyphOrder()          # forces the cmap-derived AGL names
    post = font["post"]
    if post.formatType == 2.0:
        shutil.copyfile(src, dest)
        return "already 2.0"
    post.formatType = 2.0
    post.extraNames = []
    post.mapping = {}
    post.glyphOrder = None        # compile() falls back to getGlyphOrder()
    font.save(dest)
    return "3.0 -> 2.0"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=DEFAULT_SRC,
                    help="directory holding the original Arial faces "
                         f"(default: {DEFAULT_SRC})")
    ap.add_argument("--dest", default=DEFAULT_DEST,
                    help=f"where to install them (default: {DEFAULT_DEST})")
    ap.add_argument("--check", action="store_true",
                    help="only report the post format of the installed faces")
    a = ap.parse_args()

    if a.check:
        bad = 0
        for face in FACES:
            path = os.path.join(a.dest, face)
            if not os.path.exists(path):
                print(f"  {face:12s} MISSING")
                bad += 1
                continue
            with TTFont(path, checkChecksums=0, lazy=True) as f:
                fmt = f["post"].formatType
            print(f"  {face:12s} post {fmt}"
                  f"{'' if fmt == 2.0 else '   <-- EPS text will be invisible'}")
            bad += fmt != 2.0
        return 1 if bad else 0

    # Case matters on the Windows side only for the narrow faces; the four we
    # want are lowercase there, but accept either.
    os.makedirs(a.dest, exist_ok=True)
    for face in FACES:
        src = os.path.join(a.src, face)
        if not os.path.exists(src):
            print(f"not found: {src}", file=sys.stderr)
            return 1
        out = os.path.join(a.dest, face)
        if os.path.exists(out):
            os.chmod(out, 0o644)   # a copy off /mnt/c comes over read-only
        print(f"  {face:12s} {repair(src, out)}")
        os.chmod(out, 0o644)

    print(f"\ninstalled into {a.dest}")
    print("now run:  fc-cache -f ~/.local/share/fonts"
          "  &&  rm -f ~/.cache/matplotlib/fontlist-*.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
