"""Build a deterministic allowlisted Skill ZIP, offline. Never stage, commit or publish."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import yaml

ROOT = Path(__file__).resolve().parents[1]
NAME = "engineering-thesis-skill"


def paths(folder, items, suffix):
    return {f"{folder}/{s}.{suffix}" for s in items.split()}


RUNTIME = {"SKILL.md", "agents/openai.yaml", "requirements.txt"}
RUNTIME |= paths(
    "scripts",
    "audit citations evidence innovation materials rules thesis word_patch writing",
    "py",
)
RUNTIME |= paths(
    "schemas",
    "school-rules project metrics research progress decisions ideas writing",
    "schema.json",
)
RUNTIME |= paths(
    "references",
    "project writing review evidence word innovation consistency revision",
    "md",
)
RUNTIME |= paths(
    "references/writing",
    "argument chapter literature methods-results style summary",
    "md",
)
RUNTIME |= paths(
    "references/domains",
    "algorithm engineering-design experimental-research modeling-simulation software-system",
    "md",
)
REPO = RUNTIME | {
    ".gitignore",
    "README.md",
    "tests/test_thesis.py",
    "tests/test_writing.py",
    "tests/test_lightweight.py",
    "tests/writing-evals.md",
    "tools/package.py",
    ".github/workflows/release.yml",
    "examples/research.yaml",
    "examples/metrics.yaml",
    "examples/measurements.csv",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def examine(name, data):
    require(name in REPO, "Unexpected publication path: " + name)
    s = data.decode("utf-8")
    require(0 < len(data) < 350000 and "\0" not in s, "Binary or empty file: " + name)
    require(
        not re.search(
            r"/[U]sers/[^/]+/|[A-Za-z]:\\Users\\[^\\]+\\|-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[a-zA-Z0-9]{20}|github_pat_[A-Za-z0-9_]{15}|AKIA[A-Z0-9]{16}|(?:sk-|xox[baprs]-)[a-zA-Z0-9_-]{20,}",
            s,
        ),
        "Review potential local identifier or credential: " + name,
    )
    if name.endswith(".py"):
        compile(s, name, "exec")
    if name.endswith(".json"):
        json.loads(s)
    if name.endswith((".yaml", ".yml")):
        yaml.safe_load(s)
    if name in RUNTIME and name.endswith(".md"):
        for path in re.findall(r"\]\(([^)\s]+)\)", s):
            if "://" not in path:
                target = (ROOT / name).parent / path
                require(
                    target.resolve().relative_to(ROOT).as_posix() in RUNTIME,
                    "Missing guide " + path,
                )
    if name == "SKILL.md":
        meta = yaml.safe_load(s.split("---", 2)[1])
        require(
            meta["name"] == NAME and meta["description"], "Skill name or description"
        )
    if name == "agents/openai.yaml":
        require(
            "$" + NAME in yaml.safe_load(s)["interface"]["default_prompt"],
            "Invocation example",
        )


def verify():
    blobs = {}
    for name in sorted(REPO):
        p = ROOT / name
        require(
            p.is_file() and p.resolve() == p and p.stat().st_nlink == 1,
            "Missing or linked " + name,
        )
        data = p.read_bytes()
        examine(name, data)
        blobs[name] = data
    if (ROOT / ".git").exists():
        tracked = (
            subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
            .decode()
            .split("\0")
        )
        for name in filter(None, tracked):
            require(name in REPO, "Unapproved file in index: " + name)
            staged = subprocess.check_output(["git", "show", ":" + name], cwd=ROOT)
            examine(name, staged)
            require(staged == blobs[name], "Index and working copy differ: " + name)
    return blobs


def build(dest):
    blobs = verify()
    dest.mkdir(exist_ok=True, parents=True)
    archive = dest / (NAME + ".zip")
    checkfile = dest / "SHA256SUMS"
    require(
        not checkfile.exists() and not checkfile.is_symlink(), "Output already exists"
    )
    with ZipFile(archive, "x") as z:
        for f in sorted(RUNTIME):
            entry = ZipInfo(NAME + "/" + f, (2024, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, blobs[f], compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as z:
        require(
            z.testzip() is None and len(z.infolist()) == len(RUNTIME), "Invalid archive"
        )
        for f in RUNTIME:
            require(z.read(NAME + "/" + f) == blobs[f], f)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    with checkfile.open("x", encoding="ascii", newline="\n") as f:
        f.write(digest + "  " + archive.name + "\n")
    print(
        "Verified",
        len(REPO),
        "source files and",
        len(RUNTIME),
        "package files.",
        digest,
    )


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
