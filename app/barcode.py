"""Code 39 barcode for the student card. It scans to the student ID."""
from markupsafe import Markup

# Nine elements per character, bar first, alternating bar and space. w = wide, n = narrow.
CODE39 = {
    "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn", "4": "nnnwwnnnw",
    "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw", "8": "wnnwnnwnn", "9": "nnwwnnwnn",
    "P": "nnwnwnnwn", "T": "nnnnwnwwn", "*": "nwnnwnwnn",
}
WIDE = 3


def code39_svg(text, height=34):
    x, bars = 0, []
    for char in f"*{text}*":
        for position, size in enumerate(CODE39[char]):
            width = WIDE if size == "w" else 1
            if position % 2 == 0:
                bars.append(f'<rect x="{x}" width="{width}" height="{height}"/>')
            x += width
        x += 1  # gap between characters
    return Markup(f'<svg class="barcode" viewBox="0 0 {x - 1} {height}" preserveAspectRatio="none" role="img" '
                  f'aria-label="Barcode for {Markup.escape(text)}">{"".join(bars)}</svg>')
