"""查看截图像素的 HSV / BGR 值，辅助人工填写识别配置。"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np


def main() -> int:
    parser = argparse.ArgumentParser(description="读取截图中若干像素的 OpenCV HSV 值")
    parser.add_argument("image", type=Path)
    parser.add_argument("x", type=int)
    parser.add_argument("y", type=int)
    parser.add_argument("--radius", type=int, default=2, help="采样半径，默认 2")
    args = parser.parse_args()
    data = np.fromfile(args.image, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        print("无法读取图片")
        return 2
    height, width = image.shape[:2]
    if not (0 <= args.x < width and 0 <= args.y < height):
        print(f"坐标超出图片范围 {width}×{height}")
        return 2
    x0, x1 = max(0, args.x - args.radius), min(width, args.x + args.radius + 1)
    y0, y1 = max(0, args.y - args.radius), min(height, args.y + args.radius + 1)
    roi = image[y0:y1, x0:x1]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    bgr = roi.reshape(-1, 3)
    print(f"中心像素 BGR={bgr[len(bgr) // 2].tolist()} HSV={hsv[len(hsv) // 2].tolist()}")
    print(f"邻域 HSV 最小={hsv.min(axis=0).tolist()} 最大={hsv.max(axis=0).tolist()}")
    print(f"邻域 HSV 中位数={np.median(hsv, axis=0).astype(int).tolist()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
