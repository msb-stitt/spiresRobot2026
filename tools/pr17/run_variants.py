"""Runs this robot's tests on PyKit with each part of PyKit's pull request 17 taken out.

Status: illustrative. A probe for `pkpr.spires` in ftc-claude's plan for pull request 17.

Each variant is this repository's own `pykit/`, which is the pull request's head `78c73d5` with two
changes of its own, with one part of the change undone; and two whole copies from a PyKit clone,
the pull request's head and its base, release 1.0.5 at `5d70664`. For each, `pykit/` is replaced,
`pyLogs/` is cleared of logs, and `robotpy test` is run as this repository's CLAUDE.md runs it.
`pykit/` is put back from git at the end.

    .venv/bin/python tools/pr17/run_variants.py <a PyKit clone> <a folder for the logs> [name...]
"""

import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PYKIT = ROOT / "pykit"
FILES = ("loggedrobot.py", "logger.py", "wpilog/wpilogwriter.py")

PRE_INIT_CYCLE = """
        startCompetitionTime = RobotController.getFPGATime()
        Logger.periodicAfterUser(startCompetitionTime, 0)
        stop = Logger.periodicBeforeUser()
        if stop:
            Logger.end()
            return
"""
REPLAY_END_FLAG = """                        )
                    stop = True
"""
REPLAY_END_EXIT = """                        )
                    else:
                        cls.end()
                    raise SystemExit(0)
"""
TIMESTAMP_ENTRY = """        :return: The current timestamp in microseconds.
        \"\"\"
        return cls.entry.getTimestamp()
"""
TIMESTAMP_CLOCK = """        :return: The current timestamp in microseconds.
        \"\"\"
        if cls.isReplay():
            return cls.entry.getTimestamp()
        # RobotController.getFPGATime may be untyped; ensure int
        return int(RobotController.getFPGATime())
"""

# Each variant: the file it changes, and the text replaced, which must occur once.
VARIANTS: dict[str, list[tuple[str, str, str]]] = {
    "own": [],
    "no_receiver_move": [
        (
            "loggedrobot.py",
            "\n        Logger.startReciever()\n        startCompetitionTime",
            "\n        startCompetitionTime",
        ),
        (
            "loggedrobot.py",
            "        hal.observeUserProgramStarting()\n",
            "        hal.observeUserProgramStarting()\n\n        Logger.startReciever()\n",
        ),
    ],
    "no_pre_init_cycle": [("loggedrobot.py", PRE_INIT_CYCLE, "\n")],
    "exit_at_replay_end": [("logger.py", REPLAY_END_FLAG, REPLAY_END_EXIT)],
    "break_before_user_code": [
        (
            "loggedrobot.py",
            "            stop = Logger.periodicBeforeUser()\n\n",
            "            stop = Logger.periodicBeforeUser()\n            if stop:\n"
            "                break\n\n",
        )
    ],
    "no_end_after_loop": [
        (
            "loggedrobot.py",
            "                break\n\n        Logger.end()\n",
            "                break\n",
        )
    ],
    "clock_timestamp": [("logger.py", TIMESTAMP_ENTRY, TIMESTAMP_CLOCK)],
    "int_ds_attached_time": [
        (
            "wpilog/wpilogwriter.py",
            "dsAttachedTime: float = 0.0",
            "dsAttachedTime: int = 0",
        ),
        (
            "wpilog/wpilogwriter.py",
            "self.dsAttachedTime = 0.0",
            "self.dsAttachedTime = 0",
        ),
    ],
}
# Whole copies of PyKit's src/pykit at a commit.
COMMITS = {"pr_head": "78c73d5", "release_1_0_5": "5d70664"}


def git_files(repo: pathlib.Path, commit: str, folder: str) -> dict[str, str]:
    names = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit, folder],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    return {
        name[len(folder) + 1 :]: subprocess.run(
            ["git", "-C", str(repo), "show", f"{commit}:{name}"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        for name in names
    }


def variant_files(
    name: str, own: dict[str, str], pykit_repo: pathlib.Path
) -> dict[str, str]:
    if name in COMMITS:
        return git_files(pykit_repo, COMMITS[name], "src/pykit")
    files = dict(own)
    for path, old, new in VARIANTS[name]:
        assert path in FILES and files[path].count(old) == 1, (name, path, old)
        files[path] = files[path].replace(old, new)
    return files


def put(files: dict[str, str]) -> None:
    shutil.rmtree(PYKIT)
    for name, text in files.items():
        target = PYKIT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)


def run(name: str, logs: pathlib.Path) -> str:
    for old in (ROOT / "pyLogs").glob("*.wpilog"):
        old.unlink()
    result = subprocess.run(
        [str(ROOT / ".venv/bin/robotpy"), "test", "--", "--no-header", "-v", "-rA"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=900,
    )
    (logs / f"{name}.log").write_text(result.stdout + result.stderr)
    lines = [
        line
        for line in result.stdout.splitlines()
        if line.startswith(("PASSED", "FAILED", "ERROR"))
        or " in " in line
        and "==" in line
    ]
    return f"{name}: exit {result.returncode}\n  " + "\n  ".join(lines)


def main() -> None:
    pykit_repo, logs = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    logs.mkdir(parents=True, exist_ok=True)
    names = sys.argv[3:] or [*VARIANTS, *COMMITS]
    own = git_files(ROOT, "HEAD", "pykit")
    try:
        for name in names:
            put(variant_files(name, own, pykit_repo))
            print(run(name, logs), flush=True)
    finally:
        put(own)


if __name__ == "__main__":
    main()
