"""Report visual differences against the two reviewed Chromium references."""
import json
from pathlib import Path

from PIL import Image, ImageChops

REFERENCE = Path(__file__).parent / "reference"
REPORT = Path("reports/ui-audit/visual")


def compare(role):
    with Image.open(REFERENCE / f"{role}.png") as before, Image.open(REPORT / f"{role}.png") as after:
        width, height = max(before.width, after.width), max(before.height, after.height)
        # Pad to compare the entire page without scaling or cropping.
        layers = []
        for image in (before, after):
            canvas = Image.new("RGB", (width, height))
            canvas.paste(image)
            layers.append(canvas)
        diff = ImageChops.difference(*layers)
        diff.save(REPORT / f"{role}-diff.png")
        pixels = sum(1 for pixel in diff.get_flattened_data() if max(pixel) > 16)
        return {"role": role, "before": before.size, "after": after.size,
                "changed_pixels": pixels, "fraction": pixels / (width * height)}


if __name__ == "__main__":
    results = [compare(role) for role in ("manager", "admin")]
    (REPORT / "comparison.json").write_text(json.dumps(results, indent=2))
    for row in results:
        print(row)
        if row["changed_pixels"] or row["before"] != row["after"]:
            print(f"::warning::Review visual difference for {row['role']} in ui-ux-audit/visual")
