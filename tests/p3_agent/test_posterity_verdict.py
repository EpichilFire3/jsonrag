"""The verdict's posterity rows beside the same tasks at the chosen budget (.epf3/spec/p3-agent-card.md, Addendum 1
requirement 62 and data flow Posterity step 3; ticket #107 criterion 1).

Requirement 62: the posterity stage decides nothing; "the verdict reports it beside the same tasks at the chosen budget".

The run's rows come from tests/p3_agent/agent_rows.py with no runner-up carried, so converge's default is the anchor,
hybrid in unquoted. On DeepSeek's W-BIG converge tasks the anchor is given 3 losses: it misses tasks 0 to 12, so on the
50 posterity tasks (converge-w-big-000 to 049) it succeeds on 37 of 50 (74 percent), and on all 100 W-BIG tasks on 87
(87 percent). The minified cell misses tasks 0 to 9 (40 of 50 on the same tasks), so a report that mixed it in would give
77 of 100. The posterity rows, hybrid on DeepSeek with a 16k list, miss tasks 0 to 26: 23 of 50 (46 percent).

Neither the spec nor the bundle fixes how a rate is written, so a rate is found in any of its three plain forms (percent,
fraction or count of successes), and only in the verdict's sections that name the posterity stage or its 16k list. A
section is a heading line and the lines up to the next heading. A number is read as the other verdict tests read one: a
number inside a name (gpt-oss-20b) is not one.
"""

import re

from agent_rows import SPEND, VERDICT_STATUS, build_row, build_run_rows, gold_of, style_of

from p3_agent.decision import DEEPSEEK
from p3_agent.verdict import Posterity, render_verdict

DEFAULT = "hybrid"
POSTERITY_TASKS = 50
POSTERITY_MISSES = 27
ANCHOR_WORSE_ON_BIG = {(DEEPSEEK, "anchor", "w-big"): (3, 0)}

# (percent, tolerance), (fraction, tolerance), (successes, tolerance).
SAME_TASKS_AT_CHOSEN_BUDGET = ((74.0, 0.05), (0.74, 0.0005), (37.0, 0.0))
POSTERITY_RATE = ((46.0, 0.05), (0.46, 0.0005), (23.0, 0.0))


def build_posterity_rows():
    """The default on DeepSeek on the first 50 W-BIG converge tasks, missing the first 27."""
    return [
        build_row(
            "posterity",
            f"converge-w-big-{index:03d}",
            DEFAULT,
            DEEPSEEK,
            "w-big",
            style_of(index),
            index >= POSTERITY_MISSES,
            gold=gold_of("w-big", index),
        )
        for index in range(POSTERITY_TASKS)
    ]


def posterity_verdict():
    """The verdict of a complete run whose posterity stage ran."""
    rows = build_run_rows(ANCHOR_WORSE_ON_BIG, runner_up=False) + build_posterity_rows()
    posterity = Posterity(state="run", label=DEFAULT, detail="")
    return render_verdict(rows, VERDICT_STATUS, SPEND, posterity=posterity)


def read_numbers(text):
    """The numbers in text, as floats; a number that is part of a name is not one."""
    found = re.findall(r"(?<![\w.,])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w|\.\d|,\d)", text)
    return [float(number.replace(",", "")) for number in found]


def posterity_sections(text):
    """The verdict's sections, each a heading and the lines up to the next, that name the posterity stage or 16k."""
    sections = []
    current = []
    for line in text.splitlines():
        if line.lstrip().startswith("#") and current:
            sections.append(current)
            current = []
        current.append(line)
    sections.append(current)
    kept = ["\n".join(lines) for lines in sections if re.search(r"posterity|16k", "\n".join(lines), re.IGNORECASE)]
    return "\n".join(kept)


def reports_rate(text, forms):
    """Whether text holds the rate in one of its forms."""
    numbers = read_numbers(text)
    return any(abs(number - value) <= tolerance for value, tolerance in forms for number in numbers)


def test_verdict_reports_the_default_on_the_posterity_tasks_at_the_chosen_budget():
    assert reports_rate(posterity_sections(posterity_verdict()), SAME_TASKS_AT_CHOSEN_BUDGET) is True


def test_verdict_reports_the_posterity_rows_success():
    assert reports_rate(posterity_sections(posterity_verdict()), POSTERITY_RATE) is True
