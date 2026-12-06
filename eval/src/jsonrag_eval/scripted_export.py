"""The scripted CycloneDX, SARIF and CRD questions as `ScriptedRecord` rows, the form `question_sets.from_scripted` takes.

The questions and their answers are those of `computed_gold` (a copy of tests/retriever/computed_answer_gold.py, whose
answers are computed from the raw files without the product). Each is given its text, the pointers its answer rests on
and the answer. The documents are written under the corpus data directory, where the build reads them by name:
`cyclonedx/<file>` and `sarif/<file>` (the log with a driver rule per ruleId, as the scripted SARIF questions are asked
of it) and `crd/<file>--<plural>.json`, each CustomResourceDefinition of the three Kubernetes files as one document.

    uv run python -m jsonrag_eval.scripted_export PROBE_DIRECTORY CRD_DIRECTORY ROOT OUTPUT

`PROBE_DIRECTORY` holds cdx_keycloak.json, cdx_juice.json, sarif_tslint.json and sarif_cwe.json; `CRD_DIRECTORY` holds
argocd_install.yaml, certmanager_install.yaml and prometheuses_crd.yaml; `OUTPUT` is a JSON Lines file of `Candidate`s.
"""

import argparse
import json
import re
from collections.abc import Iterator
from pathlib import Path

import yaml
from jsonpath_rfc9535 import finditer
from pydantic import JsonValue

from jsonrag.pointers import escape, resolve
from jsonrag_eval.computed_gold import (
    DRIVER_RULES,
    QUESTIONS_PER_FORMAT,
    RESULTS,
    Grouping,
    Listed,
    Pointers,
    Question,
    Statistics,
    Units,
    crd_questions,
    sarif_set_questions,
    sbom_questions,
    with_driver_rules,
)
from jsonrag_eval.question_gold import Place
from jsonrag_eval.question_sets import Candidate, Format, ScriptedRecord, from_scripted

SBOMS = ("cdx_keycloak.json", "cdx_juice.json")
SARIF_LOGS = ("sarif_tslint.json", "sarif_cwe.json")
CRD_FILES = ("argocd_install.yaml", "certmanager_install.yaml", "prometheuses_crd.yaml")
SBOM_QUESTIONS = 50


def _pointer(location: tuple[str | int, ...]) -> str:
    return "/" + "/".join(escape(str(part)) for part in location) if location else ""


def _select(document: JsonValue, path: str) -> list[tuple[str, JsonValue]]:
    return [(_pointer(node.location), node.value) for node in finditer(path, document)]


def _occurrences(node: JsonValue, key: str, base: str = "") -> Iterator[str]:
    """The pointer of every scalar value of `key` anywhere in the node."""
    if isinstance(node, dict):
        for name, child in node.items():
            here = f"{base}/{escape(name)}"
            if name == key and isinstance(child, str | int | float | bool):
                yield here
            yield from _occurrences(child, key, here)
    elif isinstance(node, list):
        for position, child in enumerate(node):
            yield from _occurrences(child, key, f"{base}/{position}")


def _answer(question: Question) -> JsonValue:
    gold = question.gold
    if isinstance(gold, Units):
        return gold.units
    if isinstance(gold, Pointers):
        return list(gold.pointers)
    if isinstance(gold, Statistics):
        return {"values": gold.values, "percentiles": {str(rank): value for rank, value in gold.percentiles}}
    if isinstance(gold, Grouping):
        return dict(sorted(gold.counts.items()))
    assert isinstance(gold, Listed)
    return dict(sorted(gold.counts.items()))


def _units(document: JsonValue, arguments: dict[str, JsonValue]) -> list[str]:
    """The pointers of the units an aggregation counts: the nodes its JSONPath selects (results, when it has none), kept
    by its filters, which name a key of the unit (a component's own `type` is `component.type`)."""
    path = arguments.get("jsonpath", RESULTS)
    units = _select(document, str(path))
    for each in arguments.get("filters", []):
        assert isinstance(each, dict)
        key = str(each["key"]).rpartition(".")[2]
        units = [
            (pointer, node) for pointer, node in units if isinstance(node, dict) and node.get(key) == each["equals"]
        ]
    return [pointer for pointer, _ in units]


def _name_of(document: JsonValue, pointer: str) -> str:
    node = resolve(document, pointer)
    if isinstance(node, dict):
        return str(node.get("name") or node.get("id") or node.get("ruleId") or (node.get("message") or {}).get("text"))
    return pointer


def _sbom_text(question: Question, document: JsonValue) -> str:
    arguments, call = question.arguments, question.call
    if call == "list_values":
        return f'How often does the key "{arguments["key"]}" occur in the SBOM, and with which values?'
    if call == "search":
        (each,) = arguments["filters"]
        return f'Which component has the {each["key"]} "{each["equals"]}"?'
    if "links_to" in arguments:
        return f"How many components depend on {_name_of(document, str(arguments['links_to']))}?"
    if "linked_from" in arguments:
        return f"How many components does {_name_of(document, str(arguments['linked_from']))} depend on?"
    if "group" in arguments:
        return "How many components are there of each type?"
    if "percentiles" in arguments:
        return "What are the lowest, the median and the highest component version, in sorted order?"
    if "filters" in arguments:
        return f'How many components are of type "{arguments["filters"][0]["equals"]}"?'  # type: ignore[index]
    return "How many components does the SBOM list?"


def _sarif_text(question: Question, document: JsonValue) -> str:
    arguments, call = question.arguments, question.call
    if call == "list_values":
        return f'How often does the key "{arguments["key"]}" occur in the log, and with which values?'
    if call == "search" and "linked_from" in arguments:
        return f"Which rule does the result {_name_of(document, str(arguments['linked_from']))!r} report?"
    if call == "search":
        (each,) = arguments["filters"]
        what = "result with the message" if each["key"] == "text" else "descriptor with the id"
        return f'Which {what} "{each["equals"]}"?'
    if "links_to" in arguments:
        return f"How many results report the rule {_name_of(document, str(arguments['links_to']))}?"
    if "group" in arguments:
        return f"How many results are there for each {arguments['group']}?"
    if "percentiles" in arguments:
        return "What are the first, the middle and the last rule id of the results, in sorted order?"
    if arguments.get("jsonpath") == DRIVER_RULES:
        return "How many rules does the tool driver declare?"
    if "filters" in arguments:
        each = arguments["filters"][0]  # type: ignore[index]
        return f'How many results have the {each["key"]} "{each["equals"]}"?'
    return "How many results does the log hold?"


def _crd_text(question: Question, kinds: dict[str, str]) -> str:
    arguments, call = question.arguments, question.call
    if call == "list_values":
        return f'How often does the key "{arguments["key"]}" occur across the definitions, and with which values?'
    if call == "search":
        names = re.findall(r"\['((?:[^'\\]|\\.)*)'\]", str(arguments["jsonpath"]))
        field = ".".join(name for name in names if name not in ("properties", "spec", "versions", "schema"))
        return f"Where in the {kinds[question.document]} schema is the field {field!r} declared?"
    kind = kinds[question.document]
    if "group" in arguments:
        return f"How many fields of the {kind} schema are there of each type?"
    if "percentiles" in arguments:
        return f"What are the first, the middle and the last field format of the {kind} schema, in sorted order?"
    if "filters" in arguments:
        return f'How many fields of the {kind} schema have the type "{arguments["filters"][0]["equals"]}"?'  # type: ignore[index]
    version = re.search(r"/versions/(\d+)/", str(arguments["within"]))
    return f"How many fields does version {version.group(1) if version else 0} of the {kind} schema declare?"


def _record(question: Question, document: JsonValue, name: str, text: str) -> ScriptedRecord:
    gold, arguments = question.gold, question.arguments
    if isinstance(gold, Pointers):
        pointers = list(gold.pointers)
    elif question.call == "list_values":
        pointers = list(_occurrences(document, str(arguments["key"])))
    elif "links_to" in arguments or "linked_from" in arguments:
        pointers = [str(arguments.get("links_to") or arguments["linked_from"])]
    elif "within" in arguments:
        pointers = [str(arguments["within"]).partition("#")[2]]
    else:
        pointers = _units(document, arguments)
    places = tuple(Place(document=name, pointer=pointer) for pointer in dict.fromkeys(pointers)) or (
        Place(document=name, pointer=""),
    )
    return ScriptedRecord(kind=question.kind, document=name, text=text, places=places, answer=_answer(question))


def _write(root: Path, name: str, document: JsonValue) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")


def sbom_records(probe: Path, root: Path) -> list[ScriptedRecord]:
    records = []
    for file in SBOMS:
        document = json.loads((probe / file).read_text(encoding="utf-8"))
        name = f"cyclonedx/{file}"
        _write(root, name, document)
        records += [
            _record(question, document, name, _sbom_text(question, document))
            for question in sbom_questions(file, document, SBOM_QUESTIONS)
        ]
    return records


def sarif_records(probe: Path, root: Path) -> list[ScriptedRecord]:
    logs = []
    for file in SARIF_LOGS:
        document = with_driver_rules(json.loads((probe / file).read_text(encoding="utf-8")))
        _write(root, f"sarif/{file}", document)
        logs.append((file, document))
    return [
        _record(question, logs[position][1], f"sarif/{logs[position][0]}", _sarif_text(question, logs[position][1]))
        for position, question in sarif_set_questions(logs, QUESTIONS_PER_FORMAT)
    ]


def crd_records(crd_directory: Path, root: Path) -> list[ScriptedRecord]:
    named, documents, kinds = [], {}, {}
    for file in CRD_FILES:
        stream = yaml.safe_load_all((crd_directory / file).read_text(encoding="utf-8"))
        for definition in stream:
            if isinstance(definition, dict) and definition.get("kind") == "CustomResourceDefinition":
                name = f"crd/{Path(file).stem}--{definition['spec']['names']['plural']}.json"
                _write(root, name, definition)
                named.append((name, definition))
                documents[name] = definition
                kinds[name] = definition["spec"]["names"]["kind"]
    records = []
    for question in crd_questions(named, QUESTIONS_PER_FORMAT):
        if question.call == "list_values":
            pointers = [
                Place(document=name, pointer=pointer)
                for name, definition in named
                for pointer in _occurrences(definition, str(question.arguments["key"]))
            ]
            records.append(
                ScriptedRecord(
                    kind=question.kind,
                    document="crd",
                    text=_crd_text(question, kinds),
                    places=tuple(pointers) or (Place(document=named[0][0], pointer=""),),
                    answer=_answer(question),
                )
            )
            continue
        if question.call == "search":
            (target,) = question.gold.pointers  # type: ignore[union-attr]
            name, _, pointer = target.partition("#")
            records.append(
                ScriptedRecord(
                    kind=question.kind,
                    document=name,
                    text=_crd_text(question, kinds),
                    places=(Place(document=name, pointer=pointer),),
                    answer=[pointer],
                )
            )
            continue
        within = str(question.arguments["within"])
        question_text = _crd_text(question, kinds)
        records.append(_record(question, documents[question.document], question.document, question_text))
        records[-1] = records[-1].model_copy(
            update={"places": (Place(document=question.document, pointer=within.partition("#")[2]),)}
        )
    return records


def candidates(probe: Path, crd_directory: Path, root: Path) -> list[Candidate]:
    formats: tuple[tuple[Format, list[ScriptedRecord]], ...] = (
        ("cyclonedx", sbom_records(probe, root)),
        ("sarif", sarif_records(probe, root)),
        ("crd", crd_records(crd_directory, root)),
    )
    return [candidate for fmt, records in formats for candidate in from_scripted(fmt, records)]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.scripted_export")
    parser.add_argument("probe", type=Path)
    parser.add_argument("crd_directory", type=Path)
    parser.add_argument("root", type=Path, help="the corpus data directory the documents are written under")
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    found = candidates(arguments.probe, arguments.crd_directory, arguments.root)
    arguments.output.write_text("".join(each.model_dump_json() + "\n" for each in found), encoding="utf-8")
    print(f"{len(found)} scripted candidates")


if __name__ == "__main__":
    main()
