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


class KubernetesCRDV1Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("urn:kubernetes:crd:v1", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/kubernetes_crd_v1.json"))
