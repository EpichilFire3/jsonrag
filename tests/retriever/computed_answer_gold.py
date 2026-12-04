"""The gold of the computed-answer questions (generalization spec, Behaviour 30: "A script that does not use the product
computes the gold from the raw files"), for SBOM, SARIF and CRD documents.

This module imports nothing of the product: it reads the raw documents as parsed JSON or YAML and states each question
as the public call that asks it (search, aggregate or list_values), its arguments and the answer the raw file gives.

Rulings the gold rests on (each is in the ledger with its cost):
- A value belongs to the innermost unit around it (Behaviour 26); a CycloneDX component and a SARIF result or rule of
  `tool.driver.rules` is one unit each, so a question asked over `$.components[*]` or `$.runs[*].results[*]` counts the
  units at those places and the values of their own keys.
- A place is written `<definition>.<key>` (Behaviour 20), the CycloneDX 1.5 definition of a component being `component`.
- `list_values` counts every scalar occurrence of a bare key in the whole document (Behaviour 20, as the typed-places
  tests read it).
- A CRD field is a unit by the three cases of Behaviour 22, a field of the first level being level 1; every other field
  and its values belong to the nearest unit field above it.
- A SARIF result links to the rule whose `id` is its `ruleId`; a CycloneDX component links to each component its
  dependency entry lists in `dependsOn` (Behaviour 11's links, the format's own references).
- A search at a CRD field that has unit fields below it answers with those units (requirement 55), so such a field is
  left out of the lookups; a SARIF taxonomy-only log is asked about its taxa, and group, list_values and filters only
  for keys the log holds.
- Neither real SARIF log declares `tool.driver.rules`, the links' target, so the log of results is asked as a copy in
  which its driver declares one rule per ruleId of its results (`with_driver_rules`); the links questions come from
  that copy and so does every other answer about that log.
- A percentile is the nearest rank over the values in code-point order for strings (Behaviour 26).
"""

import json
from collections import Counter
from dataclasses import dataclass

PERCENTILES = [0, 50, 100]
QUESTIONS_PER_FORMAT = 100
RESULTS = "$.runs[*].results[*]"
DRIVER_RULES = "$.runs[*].tool.driver.rules[*]"
COMPONENTS = "$.components[*]"

Scalar = str | int | float | bool
Json = Scalar | None | list["Json"] | dict[str, "Json"]


@dataclass(frozen=True)
class Pointers:
    """A search's answer: the sorted distinct pointers of its hits."""

    pointers: tuple[str, ...]


@dataclass(frozen=True)
class Units:
    """An aggregation's answer read as its `units`."""

    units: int


@dataclass(frozen=True)
class Grouping:
    """An aggregation's answer read as its groups: units by group value, and each unit's set of group values."""

    counts: Counter[str]
    unit_values: tuple[frozenset[str], ...]


@dataclass(frozen=True)
class Statistics:
    """An aggregation's answer read as how many values the units hold and each percentile's value."""

    values: int
    percentiles: tuple[tuple[int, Scalar], ...]


@dataclass(frozen=True)
class Listed:
    """list_values's answer: each value's occurrences, by the value's JSON text."""

    counts: Counter[str]


Gold = Pointers | Units | Grouping | Statistics | Listed


@dataclass(frozen=True)
class Question:
    """One question: the document it is asked of, the call and its keyword arguments, and the answer the raw file gives,
    whose type says how the call's answer is read."""

    kind: str
    document: str
    call: str
    arguments: dict[str, Json]
    gold: Gold

    def describe(self):
        return f"{self.kind} {self.document} {self.call}({json.dumps(self.arguments, sort_keys=True)})"


def statistics_of(values):
    """The Statistics of a list of values: their count and their percentiles by nearest rank."""
    return Statistics(values=len(values), percentiles=tuple(nearest_rank(values)))


def nearest_rank(values, percentiles=PERCENTILES):
    """Each percentile's value by nearest rank: rank ceil(p * n / 100), at least 1, in sorted order."""
    ordered = sorted(values)
    count = len(ordered)
    return [(percentile, ordered[max(1, -(-percentile * count // 100)) - 1]) for percentile in percentiles]


def is_scalar(value):
    return isinstance(value, (str, int, float, bool))


def count_key_values(node, key, found=None):
    """Every scalar value of `key` anywhere in the node, as a Counter of its JSON text."""
    found = Counter() if found is None else found
    if isinstance(node, dict):
        for name, child in node.items():
            if name == key and is_scalar(child):
                found[json.dumps(child)] += 1
            count_key_values(child, key, found)
    elif isinstance(node, list):
        for child in node:
            count_key_values(child, key, found)
    return found


def grouping(unit_values):
    """A Grouping from each unit's set of group values."""
    counts = Counter(value for values in unit_values for value in values)
    return Grouping(counts=counts, unit_values=tuple(frozenset(values) for values in unit_values))


def fill(fixed, lookups, size):
    """The fixed questions, then lookups up to `size`; fewer than `size` when the pool runs out."""
    return fixed + lookups[: max(0, size - len(fixed))]


def interleave(*pools):
    merged = []
    for position in range(max((len(pool) for pool in pools), default=0)):
        merged += [pool[position] for pool in pools if position < len(pool)]
    return merged


def list_component_pointers(document):
    """Each component's bom-ref with its pointer: the metadata component and every component of a `components` list at
    any depth below the root."""
    found = {}

    def walk(components, base):
        for position, component in enumerate(components or []):
            if not isinstance(component, dict):
                continue
            pointer = f"{base}/components/{position}"
            if isinstance(component.get("bom-ref"), str):
                found[component["bom-ref"]] = pointer
            walk(component.get("components"), pointer)

    metadata_component = (document.get("metadata") or {}).get("component")
    if isinstance(metadata_component, dict) and isinstance(metadata_component.get("bom-ref"), str):
        found[metadata_component["bom-ref"]] = "/metadata/component"
    walk(document.get("components"), "")
    return found


def sbom_questions(label, document, size):
    """`size` questions about one SBOM."""
    top = [
        (f"/components/{position}", component)
        for position, component in enumerate(document.get("components") or [])
        if isinstance(component, dict)
    ]
    fixed = [Question("count", label, "aggregate", {"jsonpath": COMPONENTS}, Units(len(top)))]
    types = Counter(component["type"] for _, component in top if isinstance(component.get("type"), str))
    fixed += [
        Question(
            "filter",
            label,
            "aggregate",
            {"jsonpath": COMPONENTS, "filters": [{"key": "component.type", "equals": value}]},
            Units(types[value]),
        )
        for value in sorted(types)
    ]
    fixed.append(
        Question(
            "group",
            label,
            "aggregate",
            {"jsonpath": COMPONENTS, "group": "component.type"},
            grouping(
                [{component["type"]} if isinstance(component.get("type"), str) else set() for _, component in top]
            ),
        )
    )
    versions = [component["version"] for _, component in top if isinstance(component.get("version"), str)]
    if versions:
        fixed.append(
            Question(
                "percentile",
                label,
                "aggregate",
                {"jsonpath": COMPONENTS, "value": "component.version", "percentiles": PERCENTILES},
                statistics_of(versions),
            )
        )
    fixed += [
        Question("count", label, "list_values", {"key": key}, Listed(count_key_values(document, key)))
        for key in ("type", "bom-ref", "purl")
    ]
    fixed += sbom_link_questions(label, document, top)
    bom_refs = count_key_values(document, "bom-ref")
    names = count_key_values(document, "name")
    by_reference = [
        Question(
            "lookup",
            label,
            "search",
            {"filters": [{"key": "bom-ref", "equals": component["bom-ref"]}]},
            Pointers((pointer,)),
        )
        for pointer, component in top
        if isinstance(component.get("bom-ref"), str) and bom_refs[json.dumps(component["bom-ref"])] == 1
    ]
    by_name = [
        Question(
            "lookup", label, "search", {"filters": [{"key": "name", "equals": component["name"]}]}, Pointers((pointer,))
        )
        for pointer, component in top
        if isinstance(component.get("name"), str) and names[json.dumps(component["name"])] == 1
    ]
    return fill(fixed, interleave(by_reference, by_name), size)


def sbom_link_questions(label, document, top, per_direction=5):
    """links_to and linked_from of top-level components whose every linked component has a known pointer."""
    pointers = list_component_pointers(document)
    dependencies = [entry for entry in document.get("dependencies") or [] if isinstance(entry, dict)]
    depends_on = {entry.get("ref"): list(entry.get("dependsOn") or []) for entry in dependencies}
    linking_to, linked_from = [], []
    for pointer, component in top:
        reference = component.get("bom-ref")
        if not isinstance(reference, str):
            continue
        linkers = [entry.get("ref") for entry in dependencies if reference in (entry.get("dependsOn") or [])]
        if linkers and all(linker in pointers for linker in linkers):
            linking_to.append(
                Question(
                    "links",
                    label,
                    "aggregate",
                    {"links_to": pointer},
                    Units(len({pointers[linker] for linker in linkers})),
                )
            )
        targets = depends_on.get(reference) or []
        if targets and all(target in pointers for target in targets):
            linked_from.append(
                Question(
                    "links",
                    label,
                    "aggregate",
                    {"linked_from": pointer},
                    Units(len({pointers[target] for target in targets})),
                )
            )
    return linking_to[:per_direction] + linked_from[:per_direction]


def list_results(document):
    return [
        (f"/runs/{run_position}/results/{position}", result)
        for run_position, run in enumerate(document.get("runs") or [])
        for position, result in enumerate(run.get("results") or [])
        if isinstance(result, dict)
    ]


def list_driver_rules(document):
    return [
        (f"/runs/{run_position}/tool/driver/rules/{position}", rule)
        for run_position, run in enumerate(document.get("runs") or [])
        for position, rule in enumerate(((run.get("tool") or {}).get("driver") or {}).get("rules") or [])
        if isinstance(rule, dict)
    ]


def list_descriptor_ids(document):
    """The ids of every reporting descriptor of a tool component: driver, extensions and taxonomies; rules,
    notifications and taxa."""
    ids = Counter()
    for run in document.get("runs") or []:
        tool = run.get("tool") or {}
        components = [tool.get("driver") or {}, *(tool.get("extensions") or []), *(run.get("taxonomies") or [])]
        for component in components:
            for key in ("rules", "notifications", "taxa"):
                for descriptor in component.get(key) or []:
                    if isinstance(descriptor, dict) and isinstance(descriptor.get("id"), str):
                        ids[descriptor["id"]] += 1
    return ids


def sarif_questions(label, document, size):
    """`size` questions about one SARIF log."""
    results = list_results(document)
    rules = list_driver_rules(document)
    fixed = [Question("count", label, "aggregate", {"jsonpath": RESULTS}, Units(len(results)))]
    if rules:
        fixed.append(Question("count", label, "aggregate", {"jsonpath": DRIVER_RULES}, Units(len(rules))))
    rule_ids = Counter(result["ruleId"] for _, result in results if isinstance(result.get("ruleId"), str))
    levels = Counter(result["level"] for _, result in results if isinstance(result.get("level"), str))
    fixed += [
        Question("filter", label, "aggregate", {"filters": [{"key": "ruleId", "equals": value}]}, Units(count))
        for value, count in sorted(rule_ids.items(), key=lambda item: (-item[1], item[0]))[:10]
    ]
    fixed += [
        Question(
            "filter",
            label,
            "aggregate",
            {"jsonpath": RESULTS, "filters": [{"key": "level", "equals": value}]},
            Units(levels[value]),
        )
        for value in sorted(levels)
    ]
    # A group, a list of values or a filter is asked only for a key the log holds: a key it lacks is refused.
    fixed += [
        Question(
            "group",
            label,
            "aggregate",
            {"jsonpath": RESULTS, "group": key},
            grouping([{result[key]} if isinstance(result.get(key), str) else set() for _, result in results]),
        )
        for key in ("ruleId", "level")
        if any(isinstance(result.get(key), str) for _, result in results)
    ]
    if rule_ids:
        values = [result["ruleId"] for _, result in results if isinstance(result.get("ruleId"), str)]
        fixed.append(
            Question(
                "percentile",
                label,
                "aggregate",
                {"jsonpath": RESULTS, "value": "ruleId", "percentiles": PERCENTILES},
                statistics_of(values),
            )
        )
    fixed += [
        Question("count", label, "list_values", {"key": key}, Listed(count_key_values(document, key)))
        for key in ("ruleId", "level", "uri")
        if count_key_values(document, key)
    ]
    fixed += sarif_link_questions(label, results, rules, list_descriptor_ids(document))
    ids = count_key_values(document, "id")
    texts = count_key_values(document, "text")
    by_rule = [
        Question("lookup", label, "search", {"filters": [{"key": "id", "equals": rule["id"]}]}, Pointers((pointer,)))
        for pointer, rule in rules
        if isinstance(rule.get("id"), str) and ids[json.dumps(rule["id"])] == 1
    ]
    # A taxonomy-only log has no result or rule: its units are the taxa, reporting descriptors like the rules.
    by_taxon = [
        Question("lookup", label, "search", {"filters": [{"key": "id", "equals": taxon["id"]}]}, Pointers((pointer,)))
        for pointer, taxon in list_taxa(document)
        if isinstance(taxon.get("id"), str) and ids[json.dumps(taxon["id"])] == 1
    ]
    by_message = [
        Question(
            "lookup",
            label,
            "search",
            {"filters": [{"key": "text", "equals": result["message"]["text"]}]},
            Pointers((pointer,)),
        )
        for pointer, result in results
        if isinstance((result.get("message") or {}).get("text"), str)
        and texts[json.dumps(result["message"]["text"])] == 1
    ]
    return fill(fixed, interleave(by_rule, by_taxon, by_message), size)


def with_driver_rules(document):
    """A copy of the log in which each run whose driver declares no rules is given one rule, `{"id": <ruleId>}`, per
    distinct ruleId of its results in first-seen order, so its results have the link target the SARIF mapping declares
    (Behaviour 11, "completed by hand with links"). A run with rules already, or with no ruleId, is left as it is, so a
    log that needs nothing comes back equal to the one given."""
    copied = json.loads(json.dumps(document))
    for run in copied.get("runs") or []:
        driver = (run.get("tool") or {}).get("driver")
        if not isinstance(driver, dict) or driver.get("rules"):
            continue
        rule_ids = list(
            dict.fromkeys(
                result["ruleId"]
                for result in run.get("results") or []
                if isinstance(result, dict) and isinstance(result.get("ruleId"), str)
            )
        )
        if rule_ids:
            driver["rules"] = [{"id": rule_id} for rule_id in rule_ids]
    return copied


def sarif_set_questions(logs, total):
    """`total` questions over the (label, document) logs, as (position of the log, question) pairs in log order. A
    taxonomy-only log (no result) is asked for its own pool, at most its equal share; the logs of results are given
    what it cannot fill, so the set is `total` questions."""
    asked = {
        position: sarif_questions(label, document, total // len(logs))
        for position, (label, document) in enumerate(logs)
        if not list_results(document)
    }
    others = [position for position in range(len(logs)) if position not in asked]
    remaining = total - sum(len(questions) for questions in asked.values())
    for turn, position in enumerate(others):
        share = remaining // (len(others) - turn)
        label, document = logs[position]
        asked[position] = sarif_questions(label, document, share)
        remaining -= len(asked[position])
    return [(position, question) for position in sorted(asked) for question in asked[position]]


def list_taxa(document):
    """Each taxon of the log with its pointer: the `taxa` of the driver, of each extension and of each run taxonomy."""
    found = []
    for run_position, run in enumerate(document.get("runs") or []):
        tool = run.get("tool") or {}
        components = [(f"/runs/{run_position}/tool/driver", tool.get("driver") or {})]
        components += [
            (f"/runs/{run_position}/tool/extensions/{position}", component)
            for position, component in enumerate(tool.get("extensions") or [])
        ]
        components += [
            (f"/runs/{run_position}/taxonomies/{position}", component)
            for position, component in enumerate(run.get("taxonomies") or [])
        ]
        for base, component in components:
            found += [
                (f"{base}/taxa/{position}", taxon)
                for position, taxon in enumerate(component.get("taxa") or [])
                if isinstance(taxon, dict)
            ]
    return found


def sarif_link_questions(label, results, rules, descriptor_ids, per_direction=5):
    """Results linking to a driver rule whose id no other reporting descriptor has, and the rule a result links to."""
    unique = {
        rule["id"]: pointer
        for pointer, rule in rules
        if isinstance(rule.get("id"), str) and descriptor_ids[rule["id"]] == 1
    }
    linking_to = []
    for rule_id, pointer in unique.items():
        linkers = [result_pointer for result_pointer, result in results if result.get("ruleId") == rule_id]
        if linkers:
            linking_to.append(
                Question("links", label, "aggregate", {"jsonpath": RESULTS, "links_to": pointer}, Units(len(linkers)))
            )
    linked_from = [
        Question(
            "links",
            label,
            "search",
            {"jsonpath": DRIVER_RULES, "linked_from": pointer},
            Pointers((unique[result["ruleId"]],)),
        )
        for pointer, result in results
        if result.get("ruleId") in unique
    ]
    return linking_to[:per_direction] + linked_from[:per_direction]


CHILD_KEYS = ("properties", "items", "additionalProperties")


@dataclass
class Field:
    pointer: str
    jsonpath: str
    node: dict
    parent: "Field | None"
    level: int
    is_unit: bool = False
    owner: "Field | None" = None


def escape_token(token):
    return str(token).replace("~", "~0").replace("/", "~1")


def quote_name(name):
    return "'" + str(name).replace("\\", "\\\\").replace("'", "\\'") + "'"


def list_fields(schema, pointer, jsonpath, parent=None, level=1):
    """Every field below a schema in document order: each schema reached through properties, items and
    additionalProperties, the schema itself left out (Behaviour 22)."""
    children = [
        (f"{pointer}/properties/{escape_token(name)}", f"{jsonpath}['properties'][{quote_name(name)}]", child)
        for name, child in (schema.get("properties") or {}).items()
    ]
    children += [
        (f"{pointer}/{keyword}", f"{jsonpath}['{keyword}']", schema[keyword])
        for keyword in ("items", "additionalProperties")
        if keyword in schema
    ]
    fields = []
    for child_pointer, child_path, child in children:
        if isinstance(child, dict):
            field = Field(child_pointer, child_path, child, parent, level)
            fields += [field, *list_fields(child, child_pointer, child_path, field, level + 1)]
    return fields


def mark_units(fields):
    """Behaviour 22: a field is a unit when it has a description; when no field above it and none below it has one; or
    when it is in the first two levels and no field above it has one. Any other field belongs to the nearest unit
    around it."""
    described_below = {id(field): False for field in fields}
    for field in fields:
        ancestor = field.parent
        while ancestor is not None:
            if "description" in field.node:
                described_below[id(ancestor)] = True
            ancestor = ancestor.parent
    for field in fields:
        above = False
        ancestor = field.parent
        while ancestor is not None:
            above = above or "description" in ancestor.node
            ancestor = ancestor.parent
        field.is_unit = (
            "description" in field.node
            or (not above and not described_below[id(field)])
            or (field.level <= 2 and not above)
        )
    for field in fields:
        owner = field
        while not owner.is_unit:
            owner = owner.parent
        field.owner = owner
    return fields


def own_values(node, key, found):
    """The scalar values of `key` in a field's own node: every key but its child fields, at any depth."""
    for name, child in node.items():
        if name == key and is_scalar(child):
            found.append(child)
        if name in CHILD_KEYS and (name == "properties" or isinstance(child, dict)):
            continue
        collect_all(child, key, found)
    return found


def collect_all(node, key, found):
    if isinstance(node, dict):
        for name, child in node.items():
            if name == key and is_scalar(child):
                found.append(child)
            collect_all(child, key, found)
    elif isinstance(node, list):
        for child in node:
            collect_all(child, key, found)


def unit_values(fields, key):
    """Each unit field's set of values of `key`, its own and those of the fields it holds, by unit pointer."""
    values = {field.pointer: set() for field in fields if field.is_unit}
    for field in fields:
        values[field.owner.pointer].update(own_values(field.node, key, []))
    return values


def version_fields(definition, position):
    schema = definition["spec"]["versions"][position].get("schema", {}).get("openAPIV3Schema")
    if not isinstance(schema, dict):
        return None
    root = f"/spec/versions/{position}/schema/openAPIV3Schema"
    path = f"$['spec']['versions'][{position}]['schema']['openAPIV3Schema']"
    return root, mark_units(list_fields(schema, root, path))


def list_holding(fields):
    """The ids of the fields that have a unit field below them: a search at such a field answers with the units it holds,
    not with the field (requirement 55)."""
    holding = set()
    for field in fields:
        if field.is_unit:
            ancestor = field.parent
            while ancestor is not None:
                holding.add(id(ancestor))
                ancestor = ancestor.parent
    return holding


def find_leaf_unit_field(definitions):
    """The path and pointer of the first unit field, in file order, that holds no other unit field and whose path no
    other field of the first version of any definition has: a search at that path is that unit alone."""
    versions = [found for found in (version_fields(definition, 0) for definition in definitions) if found is not None]
    paths = Counter(field.jsonpath for _, fields in versions for field in fields)
    for _, fields in versions:
        holding = list_holding(fields)
        for field in fields:
            if field.is_unit and id(field) not in holding and paths[field.jsonpath] == 1:
                return field.jsonpath, field.pointer
    raise ValueError("no unit field of the definitions holds no other unit and has a path of its own")


def crd_questions(named_definitions, size):
    """`size` questions about a set of CRDs, given as (document name, definition) pairs; pointers are
    `<document>#<pointer>`."""
    fixed = []
    lookup_pools = []
    every_field = []
    for name, definition in named_definitions:
        versions = [version_fields(definition, position) for position in range(len(definition["spec"]["versions"]))]
        for root, fields in [version for version in versions if version is not None]:
            within = f"{name}#{root}"
            fixed.append(
                Question(
                    "count", name, "aggregate", {"within": within}, Units(sum(1 for field in fields if field.is_unit))
                )
            )
        if versions[0] is None:
            continue
        root, fields = versions[0]
        within = f"{name}#{root}"
        types = unit_values(fields, "type")
        fixed += [
            Question(
                "filter",
                name,
                "aggregate",
                {"within": within, "filters": [{"key": "type", "equals": value}]},
                Units(sum(1 for held in types.values() if value in held)),
            )
            for value in ("string", "integer", "boolean")
        ]
        fixed.append(
            Question("group", name, "aggregate", {"within": within, "group": "type"}, grouping(list(types.values())))
        )
        formats = [value for held in [own_values(field.node, "format", []) for field in fields] for value in held]
        if formats:
            fixed.append(
                Question(
                    "percentile",
                    name,
                    "aggregate",
                    {"within": within, "value": "format", "percentiles": PERCENTILES},
                    statistics_of(formats),
                )
            )
        every_field += [(name, field) for field in fields]
        # A lookup at a field that has unit fields below it answers with those units (requirement 55), so it leaves the
        # pool; every other field is a unit or lies inside one, and the lookup answers with that unit.
        holding = list_holding(fields)
        lookup_pools.append([(name, field) for field in fields if 2 <= field.level <= 4 and id(field) not in holding])
    definitions = [definition for _, definition in named_definitions]
    for key in ("kind", "plural", "scope", "group"):
        counted = Counter()
        for definition in definitions:
            count_key_values(definition, key, counted)
        fixed.append(Question("count", "set", "list_values", {"key": key}, Listed(counted)))
    paths = Counter(field.jsonpath for _, field in every_field)
    lookups = [
        Question("lookup", name, "search", {"jsonpath": field.jsonpath}, Pointers((f"{name}#{field.owner.pointer}",)))
        for name, field in interleave(*lookup_pools)
        if paths[field.jsonpath] == 1
    ]
    return fill(fixed, lookups, size)
