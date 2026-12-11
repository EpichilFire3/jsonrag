"""The final comparison's two figures as SVG, written by hand: the README's grouped bar chart and the report's scatter."""

import math
from collections.abc import Iterable, Sequence
from xml.sax.saxutils import escape

from jsonrag_eval.report_tables import HEADLINE_ARMS, Headline, Point
from jsonrag_eval.slice_arms import ARMS, Arm

ARM_LABELS: dict[Arm, str] = {
    "jsonrag-tools": "full jsonrag (context plus tools)",
    "standard": "best standard pipeline",
    "jq-agent": "jq agent",
    "jsonrag-context": "jsonrag context only",
    "whole-document": "whole document",
    "standard-default": "standard default",
    "standard-tuned": "standard tuned",
    "jsonrag-default": "jsonrag default",
    "jsonrag-tuned": "jsonrag tuned",
    "jsonrag-tuned-tools": "jsonrag tuned with tools",
}
ARM_COLOURS: dict[Arm, str] = {
    "jsonrag-tools": "#1b6ca8",
    "standard": "#d98324",
    "jq-agent": "#6a994e",
    "jsonrag-context": "#7a5195",
    "whole-document": "#8d8d8d",
    "standard-default": "#e9c46a",
    "standard-tuned": "#d98324",
    "jsonrag-default": "#9d8ec7",
    "jsonrag-tuned": "#7a5195",
    "jsonrag-tuned-tools": "#1b6ca8",
}


def pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def short_tokens(tokens: float) -> str:
    return f"{tokens / 1000:.1f}k" if tokens >= 1000 else f"{tokens:.0f}"


def _svg(width: int, height: int, title: str, body: Iterable[str]) -> str:
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">'
    return "\n".join(
        [head, f"<title>{escape(title)}</title>", '<rect width="100%" height="100%" fill="white"/>', *body, "</svg>\n"]
    )


def _text(x: float, y: float, text: str, size: int = 11, anchor: str = "middle") -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" font-family="sans-serif" font-size="{size}" text-anchor="{anchor}">{escape(text)}</text>'


def _legend(arms: Sequence[Arm], x: int, y: int = 8) -> list[str]:
    return [
        f'<rect x="{x + 200 * i}" y="{y}" width="12" height="12" fill="{ARM_COLOURS[arm]}"/>'
        + _text(x + 200 * i + 17, y + 10, ARM_LABELS[arm], 11, "start")
        for i, arm in enumerate(arms)
    ]


def _y_axis(left: int, top: int, plot: int, width: int) -> list[str]:
    ticks = []
    for step in range(5):
        y = top + plot - plot * step / 4
        ticks += [
            f'<line x1="{left}" x2="{width - 10}" y1="{y}" y2="{y}" stroke="#ddd"/>',
            _text(left - 6, y + 4, f"{step * 25}%", 10, "end"),
        ]
    return ticks


def bar_chart(
    result: Headline,
    arms: Sequence[Arm] = HEADLINE_ARMS,
    title: str = "Right-answer rate where structure matters, by format",
) -> str:
    """Right-answer rate per format for the headline arms, tokens per answer under each bar."""
    left, top, plot, group, bar = 50, 40, 260, 170, 48
    width = max(left + group * len(result.formats) + 10, left + 200 * len(arms))
    body = [*_legend(arms, left), *_y_axis(left, top, plot, width)]
    for index, fmt in enumerate(result.formats):
        x0 = left + index * group + 12
        for slot, arm in enumerate(arms):
            (found,) = (b for b in result.bars if b.format == fmt and b.arm == arm)
            x, height = x0 + slot * (bar + 4), found.rate * plot
            body += [
                f'<rect x="{x}" y="{top + plot - height:.1f}" width="{bar}" height="{height:.1f}" fill="{ARM_COLOURS[arm]}"/>',
                _text(x + bar / 2, top + plot - height - 4, pct(found.rate), 10),
                _text(x + bar / 2, top + plot + 14, f"{short_tokens(found.tokens)} tok", 9),
            ]
        body.append(_text(x0 + 1.5 * (bar + 4), top + plot + 36, fmt, 12))
    return _svg(width, top + plot + 50, title, body)


def scatter(points: Sequence[Point]) -> str:
    """Right-answer rate against tokens per answer on a log scale, one point per format and arm."""
    left, top, plot, span = 50, 60, 300, 640
    low = math.floor(math.log10(max(min(p.tokens for p in points), 1)))
    high = max(math.ceil(math.log10(max(p.tokens for p in points))), low + 1)

    def x_of(tokens: float) -> float:
        return left + span * (math.log10(max(tokens, 1)) - low) / (high - low)

    body = [*_legend(ARMS[:3], left), *_legend(ARMS[3:], left, 26), *_y_axis(left, top, plot, left + span + 20)]
    for decade in range(low, high + 1):
        body.append(_text(x_of(10**decade), top + plot + 16, short_tokens(10**decade), 10))
    body.append(_text(left + span / 2, top + plot + 34, "tokens per answer", 11))
    for point in points:
        y = top + plot - point.rate * plot
        body.append(
            f'<circle cx="{x_of(point.tokens):.1f}" cy="{y:.1f}" r="5" fill="{ARM_COLOURS[point.arm]}" fill-opacity="0.8">'
            f"<title>{escape(point.format)}, {ARM_LABELS[point.arm]}: {pct(point.rate)} at {point.tokens:.0f} tokens</title></circle>"
        )
    return _svg(left + span + 20, top + plot + 48, "Right-answer rate against tokens per answer", body)
