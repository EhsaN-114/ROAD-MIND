"""Drawing on the video: road zones, crossings, vehicles and people."""

from __future__ import annotations

import cv2
import numpy as np
import supervision as sv

from app.video.tracker import Zone

# BGR. Same palette as the dashboard: paper white, road-marking yellow, a calm blue for people.
PAPER = (223, 232, 236)
MARKING = (0, 194, 242)
PEOPLE = (209, 179, 143)
INK = (20, 20, 20)
STOPPED = (58, 72, 229)
CROSSING = (209, 179, 143)

# vehicles that carry many people are drawn in yellow, so a bus stands out from cars at a glance
HIGH_OCCUPANCY = {"bus", "leguna"}
TYPE_LABELS = {"battery_rickshaw": "E-rickshaw", "cng": "CNG"}
FONT = cv2.FONT_HERSHEY_SIMPLEX


def _tag(
    img: np.ndarray,
    text: str,
    x: int,
    y: int,
    bg: tuple[int, int, int],
    fg: tuple[int, int, int] = INK,
    scale: float = 0.42,
) -> None:
    (tw, th), _ = cv2.getTextSize(text, FONT, scale, 1)
    x = int(max(0, min(x, img.shape[1] - tw - 10)))
    y = int(max(th + 8, y))
    cv2.rectangle(img, (x, y - th - 8), (x + tw + 10, y), bg, -1)
    cv2.putText(img, text, (x + 5, y - 5), FONT, scale, fg, 1, cv2.LINE_AA)


def _brackets(img: np.ndarray, x1: int, y1: int, x2: int, y2: int, colour: tuple[int, int, int], thick: int) -> None:
    """Corner marks instead of a full box: the vehicle stays visible and the picture stays calm."""
    arm = max(6, int(min(x2 - x1, y2 - y1) * 0.22))
    for cx, cy, dx, dy in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
        cv2.line(img, (cx, cy), (cx + dx * arm, cy), colour, thick, cv2.LINE_AA)
        cv2.line(img, (cx, cy), (cx, cy + dy * arm), colour, thick, cv2.LINE_AA)


def draw_zones(img: np.ndarray, roads: list[Zone], crossings: list[Zone], stats: dict) -> None:
    h, w = img.shape[:2]
    road_stats = {r["id"]: r for r in stats.get("roads", [])}
    busiest = max(road_stats.values(), key=lambda r: r.get("people", 0), default={}).get("id")

    overlay = img.copy()
    for road in roads:
        if len(road.polygon) >= 3:
            cv2.fillPoly(overlay, [road.pixel_polygon(w, h)], MARKING if road.id == busiest else PAPER)
    cv2.addWeighted(overlay, 0.08, img, 0.92, 0, dst=img)

    for i, road in enumerate(roads, 1):
        if len(road.polygon) < 3:
            continue
        poly = road.pixel_polygon(w, h)
        colour = MARKING if road.id == busiest else PAPER
        cv2.polylines(img, [poly], True, colour, 1, cv2.LINE_AA)
        s = road_stats.get(road.id, {})
        top = poly[np.argmin(poly[:, 1])]  # label at the far edge of the road, away from the vehicles
        _tag(
            img, f"ROAD {i}  {round(s.get('people', 0))} people", int(top[0]) - 40, int(top[1]) + 2, colour, scale=0.45
        )

    cross_stats = {c["id"]: c for c in stats.get("crossings", [])}
    for crossing in crossings:
        if len(crossing.polygon) < 3:
            continue
        poly = crossing.pixel_polygon(w, h)
        cv2.polylines(img, [poly], True, CROSSING, 1, cv2.LINE_AA)
        n = cross_stats.get(crossing.id, {}).get("people", 0)
        top = poly[np.argmin(poly[:, 1])]
        _tag(img, f"CROSSING  {n} waiting", int(top[0]) - 40, int(top[1]) + 2, CROSSING)


def draw_detections(img: np.ndarray, detections: sv.Detections, occupancy: dict | None = None) -> None:
    if len(detections) == 0:
        return
    types = detections.data.get("type", [])
    stopped = detections.data.get("stopped", np.zeros(len(detections), dtype=bool))
    for (x1, y1, x2, y2), vtype, is_stopped in zip(detections.xyxy.astype(int), types, stopped):
        if vtype in ("person", "rider"):
            _brackets(img, x1, y1, x2, y2, PEOPLE, 1)
            continue
        colour = MARKING if vtype in HIGH_OCCUPANCY else PAPER
        _brackets(img, x1, y1, x2, y2, colour, 2)
        if x2 - x1 > 54:
            name = TYPE_LABELS.get(vtype, str(vtype).capitalize())
            ppl = (occupancy or {}).get(vtype)
            _tag(img, f"{name} {ppl:g}" if ppl else name, x1, y1, colour, scale=0.4)
        if is_stopped:  # a small red mark under queued vehicles
            cv2.circle(img, (int((x1 + x2) / 2), int(y2)), 3, STOPPED, -1, cv2.LINE_AA)


def annotate(
    frame: np.ndarray,
    detections: sv.Detections,
    roads: list[Zone],
    crossings: list[Zone],
    stats: dict,
    occupancy: dict | None = None,
) -> np.ndarray:
    img = frame.copy()
    draw_zones(img, roads, crossings, stats)
    draw_detections(img, detections, occupancy)
    return img
