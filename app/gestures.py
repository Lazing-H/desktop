"""
gestures.py — 摄像头手势识别（MediaPipe HandLandmarker Tasks API）。

输出稳定手势：fist(握拳) / open(张开手掌) / left / right / up / down / None
在没有摄像头或缺少依赖时，构造函数抛异常，由调用方自动降级成鼠标模式。
"""
from __future__ import annotations

import math
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, "models", "hand_landmarker.task")

WRIST, THUMB_TIP, INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP = 0, 4, 8, 12, 16, 20
INDEX_PIP, MIDDLE_PIP, RING_PIP, PINKY_PIP = 6, 10, 14, 18


def _dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def classify(hand) -> str:
    """根据 21 个关键点判断手势。"""
    lm = hand
    wrist = lm[WRIST]
    ext = []
    for tip, pip in ((INDEX_TIP, INDEX_PIP), (MIDDLE_TIP, MIDDLE_PIP),
                     (RING_TIP, RING_PIP), (PINKY_TIP, PINKY_PIP)):
        ext.append(_dist(lm[tip], wrist) > _dist(lm[pip], wrist) * 1.12)
    thumb = _dist(lm[THUMB_TIP], wrist) > _dist(lm[2], wrist) * 1.22
    n = sum(ext) + (1 if thumb else 0)
    if n <= 1:
        return "fist"
    if n >= 4:
        return "open"
    return "none"


class GestureThread(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True)
        if not os.path.exists(MODEL):
            raise RuntimeError("缺少手势模型文件 app/models/hand_landmarker.task")
        import cv2  # noqa: F401  仅用于探测依赖

        self._cv2 = cv2
        self._enabled = True
        self._stop = False
        self._gesture: str | None = None
        self._source = "摄像头"
        self._prev = None
        self._prev_t = time.time()
        self._last_center: tuple[float, float] | None = None
        self._vx = self._vy = 0.0
        self._last_swipe = 0.0
        self.fps = 0.0
        self.error: str | None = None
        self._cap = None

    # ------------------------------------------------ 生命周期
    def _open_camera(self):
        cv2 = self._cv2
        for api in (cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY):
            for idx in (0, 1, 2):
                cap = cv2.VideoCapture(idx, api)
                if cap.isOpened():
                    ok, _ = cap.read()
                    if ok:
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        cap.set(cv2.CAP_PROP_FPS, 30)
                        return cap
                cap.release()
        return None

    def run(self) -> None:
        try:
            self._run()
        except Exception as e:  # 任何异常都不让它拖垮主程序
            self.error = str(e)
            print("[手势] 线程退出：", e)

    def _run(self) -> None:
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        cap = self._open_camera()
        if cap is None:
            self.error = "未检测到摄像头"
            print("[手势] 未检测到摄像头，已降级为鼠标模式")
            return

        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=MODEL),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        landmarker = vision.HandLandmarker.create_from_options(options)
        t0 = time.perf_counter()
        frames = 0

        while not self._stop:
            if not self._enabled:
                time.sleep(0.2)
                continue
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.05)
                continue
            frame = self._cv2.flip(frame, 1)
            rgb = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts = int((time.perf_counter() - t0) * 1000)
            try:
                res = landmarker.detect_for_video(mp_img, ts)
            except Exception:
                continue

            g = None
            if res.hand_landmarks:
                hand = res.hand_landmarks[0]
                g = classify(hand)
                cx = sum(p.x for p in hand[5:]) / len(hand[5:])
                cy = sum(p.y for p in hand[5:]) / len(hand[5:])
                if self._last_center:
                    dx = cx - self._last_center[0]
                    dy = cy - self._last_center[1]
                    self._vx = self._vx * 0.6 + dx * 0.4
                    self._vy = self._vy * 0.6 + dy * 0.4
                    now = time.time()
                    if now - self._last_swipe > 0.55:
                        if abs(self._vx) > 0.032 and abs(self._vx) > abs(self._vy):
                            g = "right" if self._vx > 0 else "left"
                            self._last_swipe = now
                            self._vx = 0.0
                        elif abs(self._vy) > 0.034:
                            g = "down" if self._vy > 0 else "up"
                            self._last_swipe = now
                            self._vy = 0.0
                self._last_center = (cx, cy)
            else:
                self._last_center = None
                self._vx = self._vy = 0.0

            if g == "none":
                g = None
            if g != self._gesture:
                self._gesture = g
            frames += 1
            if frames % 15 == 0:
                self.fps = frames / max(1e-3, time.perf_counter() - t0)

        try:
            cap.release()
            landmarker.close()
        except Exception:
            pass

    # ------------------------------------------------ 外部接口
    def state(self):
        """返回 (gesture, source)。摄像头关闭时 gesture 为 None。"""
        if self._stop or not self._enabled:
            return None, "鼠标"
        return self._gesture, "摄像头"

    def active(self) -> bool:
        return bool(self._enabled and not self._stop and self.error is None)

    def toggle(self) -> None:
        self._enabled = not self._enabled
        self._gesture = None

    def stop(self) -> None:
        self._stop = True