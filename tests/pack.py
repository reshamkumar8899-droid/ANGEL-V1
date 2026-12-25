"""Makes the files of a release from the last commit: python tests/pack.py <folder> gives angel.zip, angel.tar.gz (for Mac and Linux), SHA256SUMS.txt and Install-Angel.bat.
Only what a user needs goes in: no tests, no workflows, no pictures of the README."""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WITHOUT = ("tests", ".github", ".lab", "docs", ".gitattributes", ".gitignore", "Install-Angel.bat")


def pack(to: str) -> dict:
    to = os.path.abspath(to)
    os.makedirs(to, exist_ok=True)
    for name, kind in (("angel.zip", "zip"), ("angel.tar.gz", "tar.gz")):
        subprocess.run(["git", "archive", f"--format={kind}", "--prefix=Angel/", "-o", os.path.join(to, name), "HEAD", "--", ".", *(f":(exclude){w}" for w in WITHOUT)], cwd=HERE, check=True)
    with open(os.path.join(HERE, "Install-Angel.bat"), "rb") as f, open(os.path.join(to, "Install-Angel.bat"), "wb") as g:
        g.write(f.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    sums = {}
    for name in ("angel.zip", "angel.tar.gz", "Install-Angel.bat"):
        with open(os.path.join(to, name), "rb") as f:
            sums[name] = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(to, "SHA256SUMS.txt"), "w", encoding="ascii", newline="\n") as f:
        f.writelines(f"{s}  {n}\n" for n, s in sums.items())
    return sums


if __name__ == "__main__":
    for file, sha in pack(sys.argv[1]).items():
        print(sha, file, f"{os.path.getsize(os.path.join(sys.argv[1], file)) / 1e6:.1f} MB")
