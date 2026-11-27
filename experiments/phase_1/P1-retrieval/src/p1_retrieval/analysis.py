"""The P1 mixed-effects analysis: runs analysis.R over a directory of per-query result tables.

R reads the written tables only and is never imported; this module checks that R can run, passes the
table contract's version and columns, and calls Rscript. Run on its own:
    python -m p1_retrieval.analysis <tables dir> [seed] [timeout in seconds]
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TypedDict

from p1_retrieval.contracts import PerQueryRow

R_SCRIPT = Path(__file__).with_name("analysis.R")
R_PACKAGES = ("lme4", "emmeans")
DEFAULT_SEED = 20261112
# The longest the analysis may run: the card's 720-minute budget; a recorded run passes what remains of it when that is
# less (Addendum 2 F). It only stops the process: no fit, optimizer or decision reads the clock.
DEFAULT_TIMEOUT = 12 * 3600


class RVersions(TypedDict):
    R: str
    lme4: str
    emmeans: str


def find_missing_r() -> list[str]:
    """Names of whichever of Rscript, lme4 and emmeans is absent; empty when the analysis can run."""
    if shutil.which("Rscript") is None:
        return ["Rscript"]
    probe = " ".join(f'if (!requireNamespace("{p}", quietly = TRUE)) cat("{p}\\n");' for p in R_PACKAGES)
    done = subprocess.run(["Rscript", "-e", probe], capture_output=True, text=True, check=True, timeout=120)
    return done.stdout.split()


def read_r_versions() -> RVersions:
    """R's version string and the installed lme4 and emmeans versions, for the run manifest."""
    packages = ", ".join(f'as.character(packageVersion("{p}"))' for p in R_PACKAGES)
    probe = f'cat(R.version.string, {packages}, sep = "\\t")'
    done = subprocess.run(["Rscript", "-e", probe], capture_output=True, text=True, check=True, timeout=120)
    r, lme4, emmeans = done.stdout.split("\t")
    return RVersions(R=r, lme4=lme4, emmeans=emmeans)


def run_analysis(tables: Path, seed: int = DEFAULT_SEED, timeout: float = DEFAULT_TIMEOUT) -> str:
    """Fit models A and B over the tables in the directory, write the outputs beside them, return stdout.
    timeout bounds the whole Rscript run, in seconds. A run that fails or times out raises
    CalledProcessError or TimeoutExpired, each carrying R's output, and leaves no output beside the tables."""
    if missing := find_missing_r():
        raise RuntimeError(f"cannot run the analysis, missing: {', '.join(missing)}")
    version = PerQueryRow.model_fields["schema_version"].default
    staging = Path(tempfile.mkdtemp(prefix=".analysis-", dir=tables))
    try:
        command = ["Rscript", str(R_SCRIPT), str(tables), str(staging), str(seed), version]
        stdout = _run_rscript([*command, ",".join(PerQueryRow.model_fields)], timeout)
        for output in staging.iterdir():
            output.replace(tables / output.name)
    finally:
        shutil.rmtree(staging)
    return stdout


def _run_rscript(command: list[str], timeout: float) -> str:
    """Rscript in its own process group, so that a timeout also ends step 2's forked refits."""
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            os.killpg(process.pid, signal.SIGKILL)
            raise subprocess.TimeoutExpired(command, timeout, *process.communicate()) from error
    if process.returncode != 0:
        raise subprocess.CalledProcessError(process.returncode, command, stdout, stderr)
    return stdout


if __name__ == "__main__":
    seed_and_timeout = sys.argv[2:4]
    tables = Path(sys.argv[1])
    print(run_analysis(tables, *map(int, seed_and_timeout[:1]), *map(float, seed_and_timeout[1:])), end="")
