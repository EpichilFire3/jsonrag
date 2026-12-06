"""Written by jsonrag.codegen from known_retrievers.json. Never edit it: run codegen again."""

import pathlib

import jsonrag.adapter
import jsonrag.mapping
import jsonrag.metaschema
import jsonrag.retriever

_HERE = pathlib.Path(__file__).parent


class CycloneDX15Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("http://cyclonedx.org/schema/bom-1.5.schema.json", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/cyclonedx_1_5.json"))


class FHIRR4Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("http://hl7.org/fhir/json-schema/4.0", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/fhir_r4.json"))


class KubernetesCRDV1Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("urn:kubernetes:crd:v1", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/kubernetes_crd_v1.json"))


class Postman21Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("https://schema.getpostman.com/json/collection/v2.1.0/", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/postman_2_1.json"))


class SARIF210Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema(
        "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json", _HERE
    )
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/sarif_2_1_0.json"))
