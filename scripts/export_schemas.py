"""Rewrite the committed JSON Schema of every data contract, in both packages and the P1 and P2 members.

Run after changing a contract: uv run scripts/export_schemas.py
"""

import jsonrag.contracts as product
import jsonrag_eval.contracts as evaluation
import p1_retrieval.contracts as p1
import p2_assembly.contracts as p2
from jsonrag import mapping, validation


def main() -> None:
    for package in (product, evaluation, p1, p2):
        product.write_schemas(package.CONTRACTS, package.SCHEMAS)
    product.write_schemas((*mapping.CONTRACTS, *validation.CONTRACTS), product.SCHEMAS)


if __name__ == "__main__":
    main()
