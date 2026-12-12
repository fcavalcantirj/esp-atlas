#!/usr/bin/env python3
"""The import closure of Jr's trusted gates (Jr autonomy slice 4, 2026-11-30).

Every gate that decides a merge or a verdict runs its code, and everything that code imports, from the `jr-trusted`
tag (DEPLOY.md "Moving jr-trusted"). This module says what "everything that code imports"
is: an AST walk over every `import` / `from` at any depth (function-local imports too) and every
`importlib.import_module("literal")`, resolved against the roots the gates put on sys.path. Stdlib and third-party
names resolve to nothing and drop out. A non-literal dynamic import is reported, never guessed.

Uses: `scripts/test_trusted_closure.py` keeps `code_canary.HUMAN_ONLY` + `code_canary.TAG_PINNED` equal to the
closure (no drift either way); `check_claims` and `data_merge` compare the closure they run (the tag's) with main's
and say INCONCLUSIVE, never FAIL, while the two differ (`skew`); `scripts/trusted_tag.py` (the mover) and a person
moving the tag by hand read the same diff (`--diff`) before the tag moves.

    python3 scripts/trusted_closure.py                                # the union closure, one path per line
    python3 scripts/trusted_closure.py --diff jr-trusted origin/main  # closure modules that differ, then the diff
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOTS = ("scripts", "jr", "apps/core/src", "apps/api/src")
# Every Python entry point in .github/workflows/*.yml that decides a merge or a verdict (measured 2026-11-30).
GATES = ("scripts/check_claims.py", "scripts/check_quotes.py", "scripts/demand_guard.py", "scripts/demand_canary.py",
         "scripts/receipt_guard.py", "scripts/tick_canary.py", "scripts/g2_guard.py", "scripts/ledger_guard.py",
         "scripts/jr_pr_guard.py", "scripts/validate_main.py", "scripts/code_canary.py", "scripts/data_merge.py",
         "jr/agent_review.py", "scripts/monetization_guard.py",
         "scripts/funding_check.py", "scripts/check_lab.py", "scripts/trusted_tag.py")


def _resolve(root: Path, name: str) -> Path | None:
    parts = name.split(".")
    for r in ROOTS:
        p = root.joinpath(r, *parts)
        if p.with_suffix(".py").is_file():
            return p.with_suffix(".py")
        if (p / "__init__.py").is_file():
            return p / "__init__.py"
    return None


def _imports(root: Path, path: Path) -> tuple[set, list]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set = set()
    dynamic: list = []
    roots = [root / r for r in ROOTS]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:                       # relative: against the file's package directory
                base = path.parent
                for _ in range(node.level - 1):
                    base = base.parent
                rel_root = next((r for r in roots if base == r or r in base.parents), None)
                if rel_root is not None:
                    mod = ".".join(base.relative_to(rel_root).parts + ((node.module,) if node.module else ()))
                    if mod:
                        names.add(mod)
                    names |= {f"{mod}.{a.name}" if mod else a.name for a in node.names}
            elif node.module:
                names.add(node.module)
                names |= {f"{node.module}.{a.name}" for a in node.names}
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in (
                "import_module", "__import__"):
            arg = node.args[0] if node.args else None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                names.add(arg.value)
            else:
                dynamic.append(f"{path.relative_to(root)}:{node.lineno}")
    return names, dynamic


def closure(root: Path, entry: str) -> tuple[list[str], list[str]]:
    """(sorted repo-relative module paths reachable from `entry`, non-literal dynamic imports found on the way)."""
    root = Path(root)
    seen: set = set()
    todo = [root / entry]
    dynamic: list = []
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        names, dyn = _imports(root, p)
        dynamic += dyn
        for name in names:
            parts = name.split(".")
            for i in range(1, len(parts) + 1):       # a dotted name pulls in each package __init__ on the way
                q = _resolve(root, ".".join(parts[:i]))
                if q is not None and q not in seen:
                    todo.append(q)
    return sorted(str(p.relative_to(root)) for p in seen), sorted(set(dynamic))


def gate_closure(root: Path = REPO, gates=GATES) -> list[str]:
    """The union closure of every trusted gate."""
    out: set = set()
    for gate in gates:
        out |= set(closure(root, gate)[0])
    return sorted(out)


def closure_hash(files: list[str], read) -> str:
    """sha256 over (path, sha256 of its bytes) for each file; a missing file hashes as absent. `read(rel) -> bytes|None`."""
    h = hashlib.sha256()
    for rel in sorted(files):
        data = read(rel)
        h.update(rel.encode() + b"\0" + (hashlib.sha256(data).hexdigest().encode() if data is not None else b"absent") + b"\n")
    return h.hexdigest()[:16]


def read_dir(root: Path):
    def read(rel: str) -> bytes | None:
        p = Path(root) / rel
        return p.read_bytes() if p.is_file() else None
    return read


def read_ref(repo: Path, ref: str):
    def read(rel: str) -> bytes | None:
        p = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=repo, capture_output=True)
        return p.stdout if p.returncode == 0 else None
    return read


def skew(files: list[str], read_own, read_other) -> list[str]:
    """The files whose bytes differ between the code that runs (the tag) and main; [] when they match."""
    return [rel for rel in sorted(files) if read_own(rel) != read_other(rel)]


def verdict_skew(entry: str, own_root: Path, read_main) -> dict:
    """What a checker's verdict depends on, compared with main: {files, differ, own, main} (hashes of the closure)."""
    files = closure(own_root, entry)[0]
    own = read_dir(own_root)
    return {"files": files, "differ": skew(files, own, read_main),
            "own": closure_hash(files, own), "main": closure_hash(files, read_main)}


def _closure_at(repo: Path, ref: str, gates=GATES) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        present = [r for r in ROOTS if subprocess.run(["git", "cat-file", "-e", f"{ref}:{r}"], cwd=repo,
                                                      capture_output=True).returncode == 0]
        archive = subprocess.run(["git", "archive", ref, *present], cwd=repo, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=archive, check=True)
        return gate_closure(Path(tmp), [g for g in gates if (Path(tmp) / g).is_file()])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--diff", nargs=2, metavar=("FROM", "TO"),
                    help="closure modules that differ between two refs (e.g. jr-trusted origin/main), then their diff")
    a = ap.parse_args(argv)
    if not a.diff:
        files = gate_closure()
        dyn = sorted({d for g in GATES for d in closure(REPO, g)[1]})
        print("\n".join(files))
        print(f"# {len(files)} modules in the closure of {len(GATES)} gates; dynamic imports: {dyn or 'none'}",
              file=sys.stderr)
        return 0
    old, new = a.diff
    files = sorted(set(_closure_at(REPO, old)) | set(_closure_at(REPO, new)))
    differ = skew(files, read_ref(REPO, old), read_ref(REPO, new))
    print(f"closure {old} {closure_hash(files, read_ref(REPO, old))} -> {new} {closure_hash(files, read_ref(REPO, new))}: "
          f"{len(differ)} of {len(files)} module(s) differ")
    for rel in differ:
        print(f"  {rel}")
    if differ:
        sys.stdout.flush()
        subprocess.run(["git", "--no-pager", "diff", old, new, "--", *differ], cwd=REPO)
    return 0


if __name__ == "__main__":
    sys.exit(main())
