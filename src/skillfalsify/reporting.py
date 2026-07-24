"""Atomic artifact writers and dependency-free SVG charts."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from pathlib import Path
from typing import Any


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def write_json(path: Path, payload: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
    )


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    atomic_write_text(
        path,
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n" for row in rows),
    )


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        atomic_write_text(path, "")
        return
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def risk_coverage_svg(points: list[dict[str, float]]) -> str:
    width, height = 760, 420
    left, top, chart_width, chart_height = 72, 42, 640, 300
    coordinates = []
    for point in points:
        x = left + point["coverage"] * chart_width
        y = top + (1.0 - point["risk"]) * chart_height
        coordinates.append(f"{x:.1f},{y:.1f}")
    path = " ".join(coordinates) if coordinates else f"{left},{top + chart_height}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="{width}" height="{height}" fill="#f7f5ef"/>
  <text x="72" y="25" fill="#16211f" font-family="Arial" font-size="18" font-weight="700">Selective risk by procedure coverage</text>
  <line x1="{left}" y1="{top}" x2="{left}" y2="{top + chart_height}" stroke="#60706b" stroke-width="1"/>
  <line x1="{left}" y1="{top + chart_height}" x2="{left + chart_width}" y2="{top + chart_height}" stroke="#60706b" stroke-width="1"/>
  <polyline points="{path}" fill="none" stroke="#d05f3d" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>
  <text x="{left + chart_width / 2:.0f}" y="390" text-anchor="middle" fill="#364743" font-family="Arial" font-size="14">Coverage</text>
  <text x="20" y="{top + chart_height / 2:.0f}" transform="rotate(-90 20 {top + chart_height / 2:.0f})" text-anchor="middle" fill="#364743" font-family="Arial" font-size="14">Observed negative-transfer risk</text>
  <text x="{left}" y="{top + chart_height + 22}" fill="#60706b" font-family="Arial" font-size="12">0</text>
  <text x="{left + chart_width - 8}" y="{top + chart_height + 22}" fill="#60706b" font-family="Arial" font-size="12">1</text>
  <text x="{left - 25}" y="{top + 5}" fill="#60706b" font-family="Arial" font-size="12">1</text>
</svg>
"""


def applicability_map_svg(rows: list[dict[str, Any]]) -> str:
    width, height = 760, 420
    left, top, chart_width, chart_height = 72, 42, 640, 300
    circles: list[str] = []
    for row in rows:
        distance = min(float(row["distance"]), 2.0) / 2.0
        risk = float(row["probability"])
        x = left + distance * chart_width
        y = top + (1.0 - risk) * chart_height
        color = "#d05f3d" if int(row["label"]) else "#177e72"
        circles.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{color}" fill-opacity="0.72">'
            f"<title>{row['operator']} risk={risk:.3f}</title></circle>"
        )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="{width}" height="{height}" fill="#f7f5ef"/>
  <text x="72" y="25" fill="#16211f" font-family="Arial" font-size="18" font-weight="700">Learned procedure applicability map</text>
  <line x1="{left}" y1="{top}" x2="{left}" y2="{top + chart_height}" stroke="#60706b" stroke-width="1"/>
  <line x1="{left}" y1="{top + chart_height}" x2="{left + chart_width}" y2="{top + chart_height}" stroke="#60706b" stroke-width="1"/>
  {''.join(circles)}
  <text x="{left + chart_width / 2:.0f}" y="390" text-anchor="middle" fill="#364743" font-family="Arial" font-size="14">Typed mutation distance</text>
  <text x="20" y="{top + chart_height / 2:.0f}" transform="rotate(-90 20 {top + chart_height / 2:.0f})" text-anchor="middle" fill="#364743" font-family="Arial" font-size="14">Predicted negative-transfer risk</text>
  <circle cx="575" cy="24" r="5" fill="#177e72"/><text x="585" y="28" font-family="Arial" font-size="12" fill="#364743">safe</text>
  <circle cx="630" cy="24" r="5" fill="#d05f3d"/><text x="640" y="28" font-family="Arial" font-size="12" fill="#364743">harmful</text>
</svg>
"""


def architecture_svg() -> str:
    boxes = [
        (30, 85, 150, 62, "Source trace", "observable evidence"),
        (220, 85, 150, 62, "Procedure", "typed policy"),
        (410, 85, 150, 62, "Mutation search", "legal neighbors"),
        (600, 85, 150, 62, "Paired sandbox", "control vs treatment"),
        (410, 220, 150, 62, "Risk model", "CPU applicability"),
        (220, 220, 150, 62, "Calibration", "selective threshold"),
        (30, 220, 150, 62, "Controller", "use or fallback"),
    ]
    rendered = []
    for x, y, width, height, title, subtitle in boxes:
        rendered.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="12" fill="#ffffff" stroke="#9aacA6"/>'
            f'<text x="{x + 14}" y="{y + 27}" font-family="Arial" font-size="15" font-weight="700" fill="#16211f">{title}</text>'
            f'<text x="{x + 14}" y="{y + 47}" font-family="Arial" font-size="12" fill="#60706b">{subtitle}</text>'
        )
    arrows = [
        (180, 116, 220, 116),
        (370, 116, 410, 116),
        (560, 116, 600, 116),
        (675, 147, 485, 220),
        (410, 251, 370, 251),
        (220, 251, 180, 251),
    ]
    arrow_svg = "".join(
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#d05f3d" stroke-width="2.5" marker-end="url(#arrow)"/>'
        for x1, y1, x2, y2 in arrows
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="780" height="330" viewBox="0 0 780 330">
  <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#d05f3d"/></marker></defs>
  <rect width="780" height="330" fill="#f7f5ef"/>
  <text x="30" y="38" font-family="Arial" font-size="24" font-weight="700" fill="#16211f">FALSIFY execution loop</text>
  {''.join(rendered)}
  {arrow_svg}
</svg>
"""
