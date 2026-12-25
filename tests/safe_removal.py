"""On a computer for tests only: do the uninstaller, the installer and the updater really leave everything alone that isn't Angel's?
python tests/safe_removal.py <a release: angel.zip or angel.tar.gz>
Every try has files of a user around and inside her folder, and all of them are compared before and after."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

NT, MAC = os.name == "nt", sys.platform == "darwin"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = ["Angel", "Sam & Sara's [Angel] 100% देव", "-x [a-z] (1)"] + ([] if NT else ["a$HOME `id` \"q\" *", "back\\slash"])
HOME = os.path.expanduser("~")
wrong = []


def expect(what, good, more=""):
    print("ok   " if good else "WRONG", what, "" if good else more, flush=True)
    if not good:
        wrong.append(what)


def write(path, text="Sam's"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def link(at, to):
    if NT:
        import _winapi
        _winapi.CreateJunction(to, at)
    else:
        os.symlink(to, at)


def is_link(path):
    return os.path.islink(path) or NT and os.path.isdir(path) and bool(os.lstat(path).st_file_attributes & 0x400)


def seen(top):
    """{name: what is in it} of everything below, without going through links"""
    found = {}
    for at, folders, files in os.walk(top):
        for n in list(folders):
            path = os.path.join(at, n)
            found[os.path.relpath(path, top).replace(os.sep, "/")] = "link" if is_link(path) else "folder"
            if is_link(path):
                folders.remove(n)
        for n in files:
            path = os.path.join(at, n)
            with open(path, "rb") as f:
                found[os.path.relpath(path, top).replace(os.sep, "/")] = "link" if os.path.islink(path) else hashlib.sha256(f.read()).hexdigest()
    return found


def run(command, **env):
    env = {**os.environ, **env}
    env.pop("PYTHONPATH", None)
    done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, cwd=HOME, env=env, timeout=100)
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


def uninstall(folder, *more):
    if NT:
        return run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(folder, "uninstall.ps1"), "-Quiet", *["-" + m for m in more]])
    return run(["sh", os.path.join(folder, "uninstall.sh"), "--quiet", *["--" + m.lower() for m in more]])


def install(folder):
    more = {"ANGEL_HOME": folder, "ANGEL_ZIP": RELEASE, "ANGEL_BRAIN": "no", "ANGEL_NO_START": "1"}
    if NT:
        return run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(ROOT, "install.ps1")], **more)
    return run(["sh", os.path.join(ROOT, "install.sh")], **more)


def put(folder):
    return run([sys.executable, os.path.join(NEW, "update.py"), "put", NEW, folder])


def world(name):
    """A place with her folder in it, and with things of the user everywhere"""
    top = os.path.realpath(tempfile.mkdtemp())
    folder, away = os.path.join(top, name), os.path.join(top, "away")
    os.mkdir(folder)
    code, said = put(folder)
    assert not code, said
    hers = set(seen(folder))
    for n in ("photo.jpg", "code/__pycache__/x.pyc", "code/x.py", "web/angel.vrm", "same.txt"):
        write(os.path.join(away, *n.split("/")))
    os.makedirs(os.path.join(away, "empty", "deeper"))
    write(os.path.join(top, name + "2", "angel.py"))               # a neighbour whose name begins in the same way
    write(os.path.join(top, "angel.log"))
    for n in (".venv/lib/x.py", ".venv/lib/__pycache__/x.pyc", ".update/state.json", "overlay/node_modules/electron/x.js", "__pycache__/angel.pyc", "web/__pycache__/x.pyc", "angel.log"):
        write(os.path.join(folder, *n.split("/")), "made by her")
    for n in (".env", "angel_memory.db", "my_languages.json"):
        write(os.path.join(folder, n), "chats")
    for n in ("notes.txt", "avatars/mine.vrm", "my project/app.py", "my project/__pycache__/app.pyc", "web/my.css", "FILES.txt.old", "tests/mine/__pycache__/t.pyc"):
        write(os.path.join(folder, *n.split("/")))
    write(os.path.join(folder, "soul.py"), "changed by Sam")
    os.makedirs(os.path.join(folder, "my project", "empty"))
    link(os.path.join(folder, "my photos"), away)
    link(os.path.join(folder, ".venv", "lib", "linked"), away)
    link(os.path.join(folder, "overlay", "node_modules", "linked"), away)
    link(os.path.join(folder, "web", "linked"), away)
    os.rename(os.path.join(folder, "art"), os.path.join(top, "art of Sam"))      # her own unchanged files, but in another place now
    link(os.path.join(folder, "art"), os.path.join(top, "art of Sam"))
    with open(os.path.join(away, "same.txt"), "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(folder, "FILES.txt"), "a", encoding="utf-8", newline="\n") as f:                    # a damaged list, with the right checksums
        f.writelines(f"{sha}  {n}\n" for n in ("../away/same.txt", "..\\away\\same.txt", "web/../../away/same.txt", "web/linked/same.txt", "my photos/same.txt", "my photos/empty/deeper/x", os.path.join(away, "same.txt"), "/", "", ".", "..", "../away"))
    return top, folder, hers


def removal(name, *more):
    top, folder, hers = world(name)
    before = seen(top)
    code, said = uninstall(folder, *more)
    after = seen(top)
    part = lambda all_, own: {k: v for k, v in all_.items() if (k == name or k.startswith(name + "/")) == own}  # noqa: E731
    expect(f"{name} {more}: it says that it is done", code == 0 and "Angel is gone" in said, (code, said))
    expect(f"{name} {more}: outside nothing changed", part(before, False) == part(after, False), set(before.items()) ^ set(after.items()))
    stays = {"notes.txt", "avatars", "avatars/mine.vrm", "my project", "my project/app.py", "my project/__pycache__", "my project/__pycache__/app.pyc", "my project/empty", "web", "web/my.css", "web/linked", "FILES.txt.old",
             "tests", "tests/mine", "tests/mine/__pycache__", "tests/mine/__pycache__/t.pyc", "soul.py", "my photos", "art"}
    if not more:
        stays |= {".env", "angel_memory.db", "my_languages.json"}
    left = {k[len(name) + 1:]: v for k, v in part(after, True).items() if k != name}
    expect(f"{name} {more}: exactly the user's things stay", set(left) == stays, (sorted(set(left) - stays), sorted(stays - set(left))))
    expect(f"{name} {more}: and they are as before", all(before[f"{name}/{k}"] == v for k, v in left.items()))


def refused(what, folder, do, top=""):
    before = seen(top or folder)
    code, said = do(folder)
    expect(f"{what}: refused, nothing changed", (code or "Angel needs a folder" in said or "developer copy" in said or "other files" in said) and "Done!" not in said and "is gone" not in said and seen(top or folder) == before, (code, said[-600:]))


def main():
    for name in NAMES:
        removal(name)
        removal(name, "Everything")

    for kind in ("folder", "file"):                                 # a clone, and a worktree or submodule
        top, folder, _ = world("git copy")
        write(os.path.join(folder, ".git", "HEAD") if kind == "folder" else os.path.join(folder, ".git"), "x")
        for do in (uninstall, install, put):
            refused(f"git copy (.git is a {kind}), {do.__name__}", folder, do, top)

    top, folder, _ = world("with a link")
    refused("a folder of hers is a link, put", folder, put, top)

    top = tempfile.mkdtemp()                                        # somebody's own project
    for n in (".env", "README.md", "package.json", "avatars/x.png"):
        write(os.path.join(top, *n.split("/")))
    refused("a project with .env, install", top, install)

    if NT:                                                          # a whole drive
        top, folder, _ = world("drive")
        subprocess.run(["subst", "X:", folder], check=True)
        try:
            for do in (uninstall, install):
                refused(f"drive root, {do.__name__}", "X:\\", do, top)
        finally:
            subprocess.run(["subst", "X:", "/d"])
    else:
        # The whole disk is too much to compare: the names at the top, and the folder her tries are in
        top, folder, _ = world("root")
        write(os.path.join(top, "names.txt"), " ".join(sorted(os.listdir("/"))))
        refused("the root of the disk, install", "/", install, top)
        expect("the root of the disk: nothing new", open(os.path.join(top, "names.txt")).read() == " ".join(sorted(os.listdir("/"))))
        done = subprocess.run(["sudo", "-n", "sh", "-c", f"cp '{NEW}/uninstall.sh' '{NEW}/angel.py' /"], capture_output=True)
        if not done.returncode:                                     # a Mac doesn't allow it at all
            names = sorted(os.listdir("/"))
            refused("the root of the disk, uninstall", "/", uninstall, top)
            expect("the root of the disk: all is there", names == sorted(os.listdir("/")))
            subprocess.run(["sudo", "-n", "rm", "/uninstall.sh", "/angel.py"])
        else:
            print("skip  the root of the disk, uninstall:", done.stderr[:100])
    home = tempfile.mkdtemp()                                       # the home folder, a pretended one
    write(os.path.join(home, "Documents", "x.txt"))
    for n in ("angel.py", "uninstall.sh", "uninstall.ps1", "FILES.txt"):
        write(os.path.join(home, n), "" if n == "FILES.txt" else open(os.path.join(NEW, n), encoding="utf-8").read())
    if not NT:
        os.environ["HOME"], old = home, os.environ["HOME"]
        for do in (uninstall, install):
            refused(f"home folder, {do.__name__}", home, do)
        os.environ["HOME"] = old
    else:
        before = sorted(os.listdir(HOME))
        code, said = install(HOME)
        expect("home folder, install: refused", "Angel needs a folder" in said and sorted(os.listdir(HOME)) == before, said)

    if NT:                                                          # another program with a shortcut called Angel
        shortcut = os.path.join(subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Programs')"], capture_output=True, text=True).stdout.strip(), "Angel.lnk")
        kept = shortcut + ".kept" if os.path.exists(shortcut) else ""
        if kept:
            os.replace(shortcut, kept)
        subprocess.run(["powershell", "-NoProfile", "-Command", "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:AT); $s.TargetPath = \"$env:SystemRoot\\notepad.exe\"; $s.Save()"], env={**os.environ, "AT": shortcut}, check=True)
    else:
        shortcut, kept = os.path.join(HOME, "Applications", "Angel.app", "x") if MAC else os.path.join(HOME, ".local", "share", "applications", "angel.desktop"), ""
        if os.path.exists(shortcut) or MAC and os.path.exists(os.path.dirname(shortcut)):       # she is installed here: it must stay hers
            before = seen(os.path.dirname(shortcut))
            uninstall(world("another Angel")[1])
            expect("the app or menu entry of an Angel in another folder stays", seen(os.path.dirname(shortcut)) == before)
            shortcut = ""
        else:
            write(shortcut, "[Desktop Entry]\nExec=game\n")
    if shortcut:
        with open(shortcut, "rb") as f:
            before = f.read()
        top, folder, _ = world("other program")
        uninstall(folder)
        with open(shortcut, "rb") as f:
            expect("the shortcut of another program called Angel stays", f.read() == before)
        shutil.rmtree(os.path.dirname(shortcut)) if MAC else os.remove(shortcut)
        if kept:
            os.replace(kept, shortcut)


if __name__ == "__main__":
    if len(sys.argv) < 2 or not (os.getenv("GITHUB_ACTIONS") or os.getenv("ANGEL_TEST_COMPUTER")):
        sys.exit(__doc__)
    RELEASE = os.path.abspath(sys.argv[1])
    unpacked = os.path.realpath(tempfile.mkdtemp())
    if RELEASE.endswith(".zip"):
        with zipfile.ZipFile(RELEASE) as z:
            z.extractall(unpacked)
    else:
        subprocess.run(["tar", "-xzf", RELEASE, "-C", unpacked], check=True)
    NEW = os.path.join(unpacked, os.listdir(unpacked)[0])
    main()
    print(f"{len(wrong)} wrong" if wrong else "Everything of the user is safe.")
    sys.exit(bool(wrong))
