"""Color palette, Unicode glyphs, and Rich / prompt_toolkit themes for the CLI.

All palette entries are mid-tone hex colors chosen to remain legible on both
dark and light terminal backgrounds, and ``SERIES`` is curated for color-vision
deficiency accessibility across context breakdown charts.
"""

from __future__ import annotations

from prompt_toolkit.styles import Style
from rich.theme import Theme

# Semantic mid-tone hex palette used across both Rich renderables and prompt_toolkit.
ACCENT: str = "#2bb3a3"
IRIS: str = "#8b83f0"
GOOD: str = "#3fb26f"
BAD: str = "#e0605e"
WARN: str = "#d29a3a"
MUTED: str = "#868e99"

# Context-breakdown chart colors in segment order; each category retains its hue,
# and the set is validated for color-blind readers on dark and light backgrounds.
SERIES: tuple[str, ...] = (
    "#338ced",
    "#e76624",
    "#00a888",
    "#d28e05",
    "#e24d8b",
    "#0aac23",
    "#9887ef",
)

# Structural and status glyphs rendered in prompts, call trees, and spinners.
PROMPT: str = "❯"
DOT: str = "●"
BRANCH: str = "⎿"
SPARK: str = "✦"
SPINNER: str = "◜◠◝◞◡◟"

# Three-row ASCII/block-element wordmark shown in the startup welcome banner.
LOGO: tuple[str, ...] = (
    "  ▟▙  ",
    " ▟▘▝▙ ",
    "▟▛▀▀▜▙",
)

# Rich theme mapping semantic token names, diff surfaces, and Markdown roles.
RICH: Theme = Theme(
    {
        "accent": ACCENT,
        "iris": IRIS,
        "good": GOOD,
        "bad": BAD,
        "warn": WARN,
        "muted": MUTED,
        "mark": f"bold {ACCENT}",
        "title": f"bold {IRIS}",
        "thought": f"italic {MUTED}",
        # Pair foreground and background explicitly so terminal defaults do not clash.
        "user": "#e8ebf0 on #343a44",
        "user.mark": f"bold {ACCENT} on #343a44",
        "diff.add": "#d5f5e0 on #1d3f2c",
        "diff.del": "#fbdcdc on #4a2226",
        "markdown.h1": f"bold {ACCENT}",
        "markdown.h2": f"bold {ACCENT}",
        "markdown.h3": "bold",
        "markdown.h4": "bold",
        "markdown.code": IRIS,
        "markdown.item.bullet": ACCENT,
        "markdown.item.number": ACCENT,
        "markdown.block_quote": MUTED,
        "markdown.hr": MUTED,
        "markdown.link": ACCENT,
        "markdown.link_url": f"underline {MUTED}",
        "markdown.table.header": "bold",
        "markdown.table.border": MUTED,
    }
)

# prompt_toolkit style classes for the interactive input bar, rules, and mode badges.
PROMPT_TOOLKIT: Style = Style.from_dict(
    {
        "prompt": f"{ACCENT} bold",
        "muted": MUTED,
        "choice": f"{ACCENT} bold",
        "rule.ask": MUTED,
        "rule.edits": IRIS,
        "rule.auto": WARN,
        "rule.shell": GOOD,
        "shell": f"{GOOD} bold",
        "mode.edits": IRIS,
        "mode.auto": WARN,
    }
)


def blend(position: float) -> str:
    """Linearly interpolate an RGB hex color between ``ACCENT`` and ``IRIS``.

    Args:
        position: Normalized interpolation factor in ``[0.0, 1.0]``, where
            ``0.0`` produces ``ACCENT`` and ``1.0`` produces ``IRIS``.

    Returns:
        Six-digit ``#rrggbb`` hex color string for the interpolated color.
    """
    pairs = zip(bytes.fromhex(ACCENT[1:]), bytes.fromhex(IRIS[1:]))
    return "#" + "".join(f"{round(a + (b - a) * position):02x}" for a, b in pairs)
