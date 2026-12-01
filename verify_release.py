"""Check that release/yokai_watch_1.apworld is exactly the apworld/ folder.

The .apworld Archipelago installs is a zip of apworld/yokai_watch_1. This
compares the two file by file, byte for byte, so anyone can confirm the
release contains nothing that is not readable here.

    python verify_release.py           compare, exit 1 on any difference
    python verify_release.py --build   write the .apworld from the folder

Standard library only.
"""

import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "apworld")
RELEASE = os.path.join(HERE, "release", "yokai_watch_1.apworld")


def folder_files():
    out = {}
    for root, _dirs, files in os.walk(FOLDER):
        for name in files:
            path = os.path.join(root, name)
            rel = os.path.relpath(path, FOLDER).replace(os.sep, "/")
            if "__pycache__" in rel or rel.endswith(".pyc"):
                continue
            with open(path, "rb") as f:
                out[rel] = f.read()
    return out


def compare():
    here = folder_files()
    with zipfile.ZipFile(RELEASE) as z:
        packed = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    only_zip = sorted(set(packed) - set(here))
    only_folder = sorted(set(here) - set(packed))
    differ = sorted(n for n in set(here) & set(packed) if here[n] != packed[n])
    for label, names in (("only in the .apworld", only_zip),
                         ("only in apworld/", only_folder),
                         ("different", differ)):
        for name in names:
            print(f"{label}: {name}")
    if only_zip or only_folder or differ:
        print("the release and the source folder DIFFER")
        return 1
    print(f"{len(packed)} files: the release is exactly apworld/")
    return 0


def build():
    with zipfile.ZipFile(RELEASE, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, data in sorted(folder_files().items()):
            z.writestr(rel, data)
    print(f"-> {RELEASE}")
    return 0


if __name__ == "__main__":
    sys.exit(build() if "--build" in sys.argv[1:] else compare())
