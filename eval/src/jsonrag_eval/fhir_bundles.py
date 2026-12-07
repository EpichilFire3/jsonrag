"""The FHIR documents of the final comparison: each patient of the MIMIC-IV-on-FHIR demo as one Bundle, `fhir/<patient>.json`
under the corpus root, the name the FHIR-AgentBench candidates and the restricted question writing give a FHIR document.

    uv run python -m jsonrag_eval.fhir_bundles DEMO_ZIP WORK ROOT

`DEMO_ZIP` is the demo's archive (ODbL, a download, never committed); `WORK` receives one file of lines per patient;
`ROOT` is the directory the documents are named from (eval/corpus/data, gitignored). FHIR is restricted data: nothing
here prints or sends what a Bundle holds.
"""

import argparse
from pathlib import Path

from jsonrag_eval.fhir_transfer import bundle, read_resources, split_demo


def write_bundles(demo: Path, work: Path, root: Path) -> list[Path]:
    """One Bundle per patient of the demo under `root / "fhir"`, in patient order."""
    work.mkdir(parents=True, exist_ok=True)
    split_demo(demo, work)
    target = root / "fhir"
    target.mkdir(parents=True, exist_ok=True)
    return [bundle(read_resources(lines), target / f"{lines.stem}.json") for lines in sorted(work.glob("*.ndjson"))]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.fhir_bundles")
    parser.add_argument("demo", type=Path, help="the MIMIC-IV-on-FHIR demo archive")
    parser.add_argument("work", type=Path, help="where each patient's resources are split to")
    parser.add_argument("root", type=Path, help="the directory the documents are named from")
    arguments = parser.parse_args()
    written = write_bundles(arguments.demo, arguments.work, arguments.root)
    print(f"{len(written)} patient bundles under {arguments.root / 'fhir'}")


if __name__ == "__main__":
    main()
