"""Which rows share a reply is known before spend (.spec/p2-assembly-card.md, Addendum 8 requirement 70; ticket #65).

When two cells send byte-identical text for the same task and model, one call serves both rows. The plan records a hash
of each task's render under each cell before any call: plan_2b's render_hashes maps each task id (factual_tasks.
derive_task_id) to, per cell of the plan, "<policy> + <serialisation>" and the sha256 (hex) of the task operation's
render text in that cell. A render over the node cap has no text and no entry.

The plan is the hand plan frozen over the hand pets corpus, and each task operation's text in each cell is rendered over
that corpus by prompts.render_task_texts, which leaves out a cell over the node cap (gate_inputs in
tests/p2_assembly/conftest.py). That the committed plan_2b.json holds the hashes of the built corpus's renders is a
fact of the data, not of the code. The hashes are compared per cell as sets, since tasks that share an operation share its
render.
"""

import hashlib

from p2_assembly.factual_tasks import derive_task_id


def test_plan_records_render_hashes_for_every_task(gate_inputs):
    plan = gate_inputs.plan
    expected = sorted({derive_task_id(task) for task in [*plan.request_tasks, *plan.factual_tasks]})
    assert sorted(plan.render_hashes) == expected


def test_plan_render_hashes_name_only_the_plans_cells(gate_inputs):
    plan = gate_inputs.plan
    labels = {f"{cell.policy} + {cell.serialisation}" for cell in plan.cells}
    named = {label for hashes in plan.render_hashes.values() for label in hashes}
    assert sorted(named - labels) == []


def test_plan_render_hash_is_the_sha256_of_the_task_operations_text_in_that_cell(gate_inputs):
    plan = gate_inputs.plan
    expected = {
        f"{cell.policy} + {cell.serialisation}": sorted(
            {
                hashlib.sha256(cells[cell].encode("utf-8")).hexdigest()
                for cells in gate_inputs.texts.values()
                if cell in cells
            }
        )
        for cell in plan.cells
    }
    recorded = {
        label: sorted({hashes[label] for hashes in plan.render_hashes.values() if label in hashes})
        for label in expected
    }
    assert recorded == expected
