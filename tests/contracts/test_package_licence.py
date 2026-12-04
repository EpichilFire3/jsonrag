"""The product package's licence field is `MIT` (generalization spec, Addendum 2, Technical constraints; ticket criterion 6)."""

from importlib.metadata import metadata


def test_product_package_states_the_mit_licence_alone():
    # A build backend writes the field as License-Expression (metadata 2.4) or as License.
    fields = metadata("jsonrag")
    stated = [*(fields.get_all("License-Expression") or []), *(fields.get_all("License") or [])]
    assert stated == ["MIT"]
