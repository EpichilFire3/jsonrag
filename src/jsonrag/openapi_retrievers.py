"""Written by jsonrag.codegen from openapi_retrievers.json. Never edit it: run codegen again."""

import pathlib

import jsonrag.adapter
import jsonrag.mapping
import jsonrag.metaschema
import jsonrag.retriever

_HERE = pathlib.Path(__file__).parent


class Swagger20Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("http://swagger.io/v2/schema.json", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/swagger_2_0.json"))


class OpenAPI30Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("https://spec.openapis.org/oas/3.0/schema/2024-10-18", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/openapi_3_0.json"))


class OpenAPI31Retriever(jsonrag.retriever.Retriever):
    metaschema = jsonrag.metaschema.load_metaschema("https://spec.openapis.org/oas/3.1/schema-base/2025-11-23", _HERE)
    adapter = jsonrag.adapter.Adapter(jsonrag.mapping.load_mapping(_HERE / "mappings/openapi_3_1.json"))
