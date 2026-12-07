"""A stand-in for the Kaggle command line, the GPU cache filler's one external boundary.

A test builds the filler with `cli=(sys.executable, <this file>, <kaggle root>)`, and the filler
appends the Kaggle arguments after that prefix. <kaggle root> is a directory in the test's temporary
directory that plays the Kaggle side:

- invocations.jsonl: every invocation's Kaggle arguments, one JSON list per line, appended before
  anything else happens.
- received/dataset and received/kernel: copies of the directories that `datasets create -p <dir>`
  and `kernels push -p <dir>` named, taken when the call arrives. They hold what reached Kaggle.
- dataset-status: what `datasets status <name>` prints; "ready" when the file is missing.
- kernel-output: the finished kernel's output, which the test writes. `kernels output <name> -p
  <dir>` copies it into <dir>. A pull with no kernel-output exits 1, because the kernel left
  nothing.

Every other invocation is unhandled, as is a scripted one missing its -p directory: the fake
writes the reason to stderr and exits 1. Nothing here reaches the network or reads a Kaggle keys
file.
"""

import json
import shutil
import sys
from pathlib import Path


def path_argument(arguments: list[str]) -> Path | None:
    """The directory the -p flag names, or None when there is no -p flag."""
    if "-p" not in arguments[:-1]:
        return None
    return Path(arguments[arguments.index("-p") + 1])


def unhandled(arguments: list[str]) -> int:
    sys.stderr.write(f"fake Kaggle CLI: no answer scripted for {arguments!r}\n")
    return 1


def receive(root: Path, kind: str, arguments: list[str]) -> int:
    """Keep a copy of the directory a push names, as Kaggle received it."""
    source = path_argument(arguments)
    if source is None or not source.is_dir():
        return unhandled(arguments)
    shutil.copytree(source, root / "received" / kind, dirs_exist_ok=True)
    return 0


def pull(root: Path, arguments: list[str]) -> int:
    """Copy the finished kernel's output into the directory the pull names."""
    destination = path_argument(arguments)
    output = root / "kernel-output"
    if destination is None or not output.is_dir():
        return unhandled(arguments)
    shutil.copytree(output, destination, dirs_exist_ok=True)
    return 0


def main(argv: list[str]) -> int:
    root_argument, *arguments = argv
    root = Path(root_argument)
    with open(root / "invocations.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(arguments) + "\n")
    command = tuple(arguments[:2])
    if command == ("datasets", "create"):
        return receive(root, "dataset", arguments)
    if command == ("datasets", "status"):
        status = root / "dataset-status"
        print(status.read_text(encoding="utf-8").strip() if status.exists() else "ready")
        return 0
    if command == ("kernels", "push"):
        return receive(root, "kernel", arguments)
    if command == ("kernels", "output"):
        return pull(root, arguments)
    return unhandled(arguments)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
