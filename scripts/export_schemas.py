"""Rewrite the committed JSON Schema of every data contract, in both packages.

Run after changing a contract: uv run --all-packages scripts/export_schemas.py
"""
import jsonrag_eval.contracts as evaluation

import jsonrag.contracts as product

for package in (product, evaluation):
    product.write_schemas(package.CONTRACTS, package.SCHEMAS)
