"""The one list of what the mod replaces, so the archive and the patch agree.

`build_poc.py` packs these into yw1_a.fa for this machine; `make_bundle.py`
turns the same set into diffs for a .apyw1 that anyone can apply to their own
copy of the game. Two lists would drift, and the one that drifted would be the
one that shipped.

Order matters: the base mod first, then the overlay on top, because a file our
tools regenerate must win over the copy in the base mod.
"""

import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
# ANT's base mod (the sentinel items), where he unpacked it.
USER_MOD = os.environ.get("YW1_BASE_MOD") or os.path.join(
    os.path.expanduser("~"), "Downloads", "BaseWork_Archipelago_mod", "include")
# 2026-12-28: that folder was gone from Downloads. Its own files - the 17 no
# overlay replaces - were rebuilt from the bundle of that morning (each delta
# checked against its sha256) into the project, which keeps them since.
PROJECT_BASE_MOD = os.path.join(ROOT, "research", "base_mod", "include")
if not os.path.isdir(USER_MOD) and os.path.isdir(PROJECT_BASE_MOD):
    USER_MOD = PROJECT_BASE_MOD
OVERLAY = os.path.join(ROOT, "research", "mod_build")


def replacement_files(report=None):
    """Every archive member the mod replaces, as {member name: bytes}."""
    files = {}
    base = 0
    for root, _dirs, names in os.walk(USER_MOD):
        for name in names:
            with open(os.path.join(root, name), "rb") as f:
                files[name] = f.read()
            base += 1
    over = 0
    for name in sorted(os.listdir(OVERLAY)):
        path = os.path.join(OVERLAY, name)
        # Notes about a build are not part of it: yokai_shuffle.json records
        # the shuffle's seed and matches no file in the archive, and the packer
        # refuses a replacement that matches nothing.
        if name.endswith(".json") or not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            files[name] = f.read()
        over += 1
    if not base:
        # a bundle without the base mod would ship a game without its
        # sentinel scripts, and nothing downstream would say so
        raise SystemExit(f"no base mod found in {USER_MOD}")
    if report:
        report(f"{base} file(s) from the base mod, {over} overlaid")
    return files
