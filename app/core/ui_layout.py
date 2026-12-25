from __future__ import annotations


def chat_content_width(viewport_width: int, *, maximum: int = 768, side_margin: int = 56, minimum: int = 420) -> int:
    """Return the centered ChatGPT-style content width for a chat viewport."""
    viewport = max(0, int(viewport_width))
    return min(maximum, max(minimum, viewport - side_margin))
