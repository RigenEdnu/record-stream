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


def parse_master_m3u8_variant_url(content: str, quality: str = "best") -> Optional[str]:
    """Return the variant playlist URI matching the requested quality label."""
    if not content or "#EXT-X-STREAM-INF" not in content:
        return None

    variants: list[tuple[str, int, str]] = []
    lines = [line.strip() for line in content.splitlines()]
    for idx, line in enumerate(lines):
        if not line.startswith("#EXT-X-STREAM-INF"):
            continue
        uri = ""
        for next_line in lines[idx + 1 :]:
            if not next_line:
                continue
            if not next_line.startswith("#"):
                uri = next_line
                break
        if not uri:
            continue
        res_match = re.search(r"RESOLUTION=\d+x(\d+)", line)
        fps_match = re.search(r"FRAME-RATE=([\d.]+)", line)
        bw_match = re.search(r"BANDWIDTH=(\d+)", line)
        if res_match:
            height = int(res_match.group(1))
            fps = float(fps_match.group(1)) if fps_match else None
            label = f"{height}p{int(round(fps))}" if fps and fps >= 50 else f"{height}p"
            score = height * 100 + (int(round(fps)) if fps else 30)
        else:
            label = ""
            score = int(bw_match.group(1)) if bw_match else 0
        variants.append((label, score, uri))

    if not variants:
        return None

    q = (quality or "best").strip().lower()
    if q == "best":
        return max(variants, key=lambda v: v[1])[2]
    if q == "worst":
        return min(variants, key=lambda v: v[1])[2]
    for label, _, uri in variants:
        if label.lower() == q:
            return uri
    return max(variants, key=lambda v: v[1])[2]


def count_m3u8_segments(content: str) -> Optional[int]:
    """Count total media segments in a VOD HLS media playlist."""
    if not content or "#EXTINF:" not in content or "#EXT-X-ENDLIST" not in content:
        return None
    count = sum(1 for line in content.splitlines() if line.startswith("#EXTINF:"))
    return count if count > 0 else None


def get_m3u8_duration_seconds(content: str) -> Optional[float]:
    """Sum #EXTINF durations for a VOD HLS media playlist."""
    if not content or "#EXTINF:" not in content or "#EXT-X-ENDLIST" not in content:
        return None
    total = 0.0
    found = False
    for line in content.splitlines():
        if line.startswith("#EXTINF:"):
            m = re.match(r"#EXTINF:\s*([\d.]+)", line)
            if m:
                total += float(m.group(1))
                found = True
    return total if found and total > 0 else None


def parse_master_m3u8_bandwidths(content: str) -> list[dict[str, object]]:
    """Return variant labels with bandwidth (bps) from an HLS master playlist."""
    if not content or "#EXT-X-STREAM-INF" not in content:
        return []
    seen: dict[str, dict[str, object]] = {}
    lines = [line.strip() for line in content.splitlines()]
    for idx, line in enumerate(lines):
        if not line.startswith("#EXT-X-STREAM-INF"):
            continue
        uri = ""
        for next_line in lines[idx + 1 :]:
            if next_line and not next_line.startswith("#"):
                uri = next_line
                break
        if not uri:
            continue
        avg_bw = re.search(r"AVERAGE-BANDWIDTH=(\d+)", line)
        peak_bw = re.search(r"(?<![A-Z-])BANDWIDTH=(\d+)", line)
        bw = int(avg_bw.group(1)) if avg_bw else (int(peak_bw.group(1)) if peak_bw else 0)
        res_match = re.search(r"RESOLUTION=\d+x(\d+)", line)
        fps_match = re.search(r"FRAME-RATE=([\d.]+)", line)
        if not res_match:
            continue
        height = int(res_match.group(1))
        fps = float(fps_match.group(1)) if fps_match else None
        label = f"{height}p{int(round(fps))}" if fps and fps >= 50 else f"{height}p"
        score = height * 100 + (int(round(fps)) if fps else 30)
        prev = seen.get(label)
        if not prev or bw > int(prev["bandwidth_bps"]):
            seen[label] = {
                "quality": label,
                "bandwidth_bps": bw,
                "is_average": bool(avg_bw),
                "score": score,
                "uri": uri,
            }
    return sorted(seen.values(), key=lambda x: int(x["score"]), reverse=True)
