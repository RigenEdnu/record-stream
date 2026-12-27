from __future__ import annotations

import re
from typing import Optional


def parse_master_m3u8_variants(content: str) -> list[str]:
    """Return sorted unique quality labels from an HLS master playlist."""
    if not content or "#EXT-X-STREAM-INF" not in content:
        return ["best", "worst"]

    labels: dict[str, int] = {}
    for line in content.splitlines():
        if not line.startswith("#EXT-X-STREAM-INF"):
            continue
        res_match = re.search(r"RESOLUTION=\d+x(\d+)", line)
        if not res_match:
            continue
        height = int(res_match.group(1))
        fps_match = re.search(r"FRAME-RATE=([\d.]+)", line)
        fps: Optional[float] = float(fps_match.group(1)) if fps_match else None
        if fps and fps >= 50:
            label = f"{height}p{int(round(fps))}"
        else:
            label = f"{height}p"
        score = height * 100 + (int(round(fps)) if fps else 30)
        labels[label] = max(labels.get(label, 0), score)

    if not labels:
        return ["best", "worst"]

    ordered = [k for k, _ in sorted(labels.items(), key=lambda kv: kv[1], reverse=True)]
    return ["best", *ordered, "worst"]
