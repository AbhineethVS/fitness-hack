"""Draw MediaPipe landmarks on the mirrored webcam image."""

import cv2

Point = tuple[float, float] | None
EDGES = (
    (7, 2), (2, 0), (0, 5), (5, 8),
    (11, 12), (11, 23), (12, 24), (23, 24),
    (11, 13), (13, 15), (15, 17), (15, 19), (15, 21), (17, 19),
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22), (18, 20),
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
)


def draw_skeleton(preview, points: tuple[Point, ...]) -> None:
    height, width = preview.shape[:2]
    mirrored = {
        i: (round((1 - p[0]) * (width - 1)), round(p[1] * (height - 1)))
        for i, p in enumerate(points)
        if p is not None
    }
    for a, b in EDGES:
        if a in mirrored and b in mirrored:
            cv2.line(preview, mirrored[a], mirrored[b], (42, 70, 37), 6, cv2.LINE_AA)
            cv2.line(preview, mirrored[a], mirrored[b], (132, 250, 78), 2, cv2.LINE_AA)
    for i in {joint for edge in EDGES for joint in edge} & mirrored.keys():
        cv2.circle(preview, mirrored[i], 6, (35, 54, 39), -1, cv2.LINE_AA)
        cv2.circle(preview, mirrored[i], 4, (176, 255, 202), -1, cv2.LINE_AA)
