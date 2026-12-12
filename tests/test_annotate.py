"""The video overlay draws without errors and marks buses differently from cars."""

import numpy as np
import supervision as sv

from app.video.annotate import MARKING, PAPER, annotate
from app.video.tracker import Zone


def _detections():
    d = sv.Detections(xyxy=np.array([[20, 20, 120, 100], [200, 40, 300, 110], [320, 30, 340, 90]], dtype=float))
    d.data["type"] = np.array(["bus", "car", "person"])
    d.data["stopped"] = np.array([True, False, False])
    return d


def test_overlay_draws_and_keeps_frame_size():
    frame = np.zeros((240, 400, 3), dtype=np.uint8)
    road = Zone(id="R1", name="North", polygon=[[0, 0.5], [0.5, 0.5], [0.5, 1], [0, 1]])
    out = annotate(frame, _detections(), [road], [], {"roads": [{"id": "R1", "people": 41}]}, {"bus": 40, "car": 1.5})
    assert out.shape == frame.shape and out.any()
    assert not frame.any()  # the original frame is left untouched
    assert tuple(out[20, 21]) == MARKING  # bus corner in road-marking yellow
    assert tuple(out[40, 201]) == PAPER  # car corner in paper white
