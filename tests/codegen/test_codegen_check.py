"""The check on generated classes: it passes when the committed module is what codegen writes from the manifest, and
fails when it is not (core-promotion spec, requirement 3 and the codegen constraint)."""

import subprocess
import sys

import pytest

from jsonrag.codegen import is_stale, write_retrievers


@pytest.fixture
def run_check():
    """Run the check from the command line on a manifest."""

    def run(manifest):
        return subprocess.run(
            [sys.executable, "-m", "jsonrag.codegen", "--check", str(manifest)],
            capture_output=True,
            text=True,
            check=False,
        )

    return run


def edit_by_hand(module):
    """Change a generated module the way a person would: one more line in its last class."""
    module.write_text(module.read_text(encoding="utf-8") + "\n    edited_by_hand = True\n", encoding="utf-8")


def test_committed_product_classes_equal_what_codegen_writes(package_directory):
    assert is_stale(package_directory / "openapi_retrievers.json") is False


def test_check_finds_a_class_edited_by_hand(product_manifest_copy):
    edit_by_hand(write_retrievers(product_manifest_copy))
    assert is_stale(product_manifest_copy) is True


def test_check_finds_a_module_never_written(product_manifest_copy):
    assert is_stale(product_manifest_copy) is True


def test_check_finds_a_manifest_changed_after_codegen(project):
    write_retrievers(project.list_entries({"class": "KitchenRetriever"}))
    changed = project.list_entries({"class": "PantryRetriever"})
    assert is_stale(changed) is True


def test_check_command_passes_on_the_committed_product_classes(package_directory, run_check):
    completed = run_check(package_directory / "openapi_retrievers.json")
    assert completed.returncode == 0, completed.stderr


def test_committed_known_format_classes_equal_what_codegen_writes(package_directory):
    # The second manifest the package ships (ticket #139): the bundled CycloneDX 1.5 and Kubernetes CRD v1 classes.
    assert is_stale(package_directory / "known_retrievers.json") is False


def test_check_command_passes_on_the_committed_known_format_classes(package_directory, run_check):
    completed = run_check(package_directory / "known_retrievers.json")
    assert completed.returncode == 0, completed.stderr


def test_check_command_fails_on_a_class_edited_by_hand(product_manifest_copy, run_check):
    edit_by_hand(write_retrievers(product_manifest_copy))
    completed = run_check(product_manifest_copy)
    assert completed.returncode != 0
    assert "openapi_retrievers" in completed.stdout + completed.stderr
