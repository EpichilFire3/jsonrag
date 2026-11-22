"""Rewrite the committed JSON Schema of every data contract, in both packages and the P1 member.

Run after changing a contract: uv run scripts/export_schemas.py
"""

import jsonrag.contracts as product
import jsonrag_eval.contracts as evaluation
import p1_retrieval.contracts as p1


def main() -> None:
    for package in (product, evaluation, p1):
        product.write_schemas(package.CONTRACTS, package.SCHEMAS)


if __name__ == "__main__":
    main()
