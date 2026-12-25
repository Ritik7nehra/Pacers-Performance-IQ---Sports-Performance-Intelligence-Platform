from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.metrics import absolute_asymmetry, joint_angle, movement_quality_score, vector_angle_from_vertical

LANDMARK = {
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_hip": 23,
    "right_hip": 24,
    "left_knee": 25,
    "right_knee": 26,
    "left_ankle": 27,
    "right_ankle": 28,
    "left_heel": 29,
    "right_heel": 30,
    "left_foot": 31,
    "right_foot": 32,
}

SKELETON = [
    ("left_shoulder", "right_shoulder"),
    ("left_shoulder", "left_hip"),
    ("right_shoulder", "right_hip"),
    ("left_hip", "right_hip"),
    ("left_hip", "left_knee"),
    ("left_knee", "left_ankle"),
    ("right_hip", "right_knee"),
    ("right_knee", "right_ankle"),
    ("left_ankle", "left_heel"),
    ("left_heel", "left_foot"),
    ("right_ankle", "right_heel"),
    ("right_heel", "right_foot"),
]


def _point(landmarks: Sequence[Any], name: str) -> np.ndarray:
    item = landmarks[LANDMARK[name]]
    return np.array([float(item.x), float(item.y)], dtype=float)


def _visibility(landmarks: Sequence[Any], names: Sequence[str]) -> float:
    values: list[float] = []
    for name in names:
        item = landmarks[LANDMARK[name]]
        value = getattr(item, "visibility", None)
        if value is not None and np.isfinite(float(value)):
            values.append(float(value))
    return float(np.mean(values)) if values else float("nan")


def calculate_frame_metrics(landmarks: Sequence[Any]) -> dict[str, float]:
    """Calculate auditable 2D kinematic features for one detected pose."""
    left_shoulder = _point(landmarks, "left_shoulder")
    right_shoulder = _point(landmarks, "right_shoulder")
    left_hip = _point(landmarks, "left_hip")
    right_hip = _point(landmarks, "right_hip")
    left_knee = _point(landmarks, "left_knee")
    right_knee = _point(landmarks, "right_knee")
    left_ankle = _point(landmarks, "left_ankle")
    right_ankle = _point(landmarks, "right_ankle")

    left_knee_angle = joint_angle(left_hip, left_knee, left_ankle)
    right_knee_angle = joint_angle(right_hip, right_knee, right_ankle)
    left_hip_angle = joint_angle(left_shoulder, left_hip, left_knee)
    right_hip_angle = joint_angle(right_shoulder, right_hip, right_knee)

    shoulder_mid = (left_shoulder + right_shoulder) / 2.0
    hip_mid = (left_hip + right_hip) / 2.0
    trunk_lean = vector_angle_from_vertical(shoulder_mid - hip_mid)

    ankle_width = abs(float(left_ankle[0] - right_ankle[0]))
    knee_width = abs(float(left_knee[0] - right_knee[0]))
    knee_separation_ratio = knee_width / max(ankle_width, 1e-6)
    asymmetry = absolute_asymmetry(left_knee_angle, right_knee_angle)
    confidence = _visibility(
        landmarks,
        [
            "left_shoulder",
            "right_shoulder",
            "left_hip",
            "right_hip",
            "left_knee",
            "right_knee",
            "left_ankle",
            "right_ankle",
        ],
    )
    score = movement_quality_score(
        left_knee_angle,
        right_knee_angle,
        trunk_lean,
        knee_separation_ratio,
    )

    return {
        "knee_flexion_left_deg": left_knee_angle,
        "knee_flexion_right_deg": right_knee_angle,
        "hip_flexion_left_deg": left_hip_angle,
        "hip_flexion_right_deg": right_hip_angle,
        "trunk_lean_deg": trunk_lean,
        "knee_separation_ratio": knee_separation_ratio,
        "landing_asymmetry_pct": asymmetry,
        "pose_confidence": confidence,
        "movement_quality_score": score,
        "hip_mid_y": float(hip_mid[1]),
    }


def summarize_trial(frame_metrics: pd.DataFrame) -> dict[str, float | int | str]:
    """Summarize a clip around the deepest detected knee-flexion frame."""
    if frame_metrics.empty:
        raise ValueError("No valid pose frames were detected.")

    working = frame_metrics.copy()
    working["mean_knee_angle"] = working[
        ["knee_flexion_left_deg", "knee_flexion_right_deg"]
    ].mean(axis=1)
    high_confidence = working[working["pose_confidence"].fillna(0) >= 0.70]
    if high_confidence.empty:
        high_confidence = working

    deepest_index = high_confidence["mean_knee_angle"].idxmin()
    deepest = working.loc[deepest_index]
    window = working.loc[max(working.index.min(), deepest_index - 2) : min(working.index.max(), deepest_index + 2)]

    return {
        "representative_frame": int(deepest["frame_number"]),
        "representative_timestamp_ms": int(deepest["timestamp_ms"]),
        "knee_flexion_left_deg": float(window["knee_flexion_left_deg"].mean()),
        "knee_flexion_right_deg": float(window["knee_flexion_right_deg"].mean()),
        "hip_flexion_left_deg": float(window["hip_flexion_left_deg"].mean()),
        "hip_flexion_right_deg": float(window["hip_flexion_right_deg"].mean()),
        "trunk_lean_deg": float(window["trunk_lean_deg"].mean()),
        "knee_separation_ratio": float(window["knee_separation_ratio"].mean()),
        "landing_asymmetry_pct": float(window["landing_asymmetry_pct"].mean()),
        "movement_quality_score": float(window["movement_quality_score"].mean()),
        "pose_confidence": float(window["pose_confidence"].mean()),
        "valid_frame_count": int(len(working)),
        "clinical_use": "screening_only_not_diagnostic",
    }


def _draw_pose(frame: Any, landmarks: Sequence[Any], cv2_module: Any) -> Any:
    height, width = frame.shape[:2]
    points: dict[str, tuple[int, int]] = {}
    for name, index in LANDMARK.items():
        landmark = landmarks[index]
        points[name] = (int(float(landmark.x) * width), int(float(landmark.y) * height))

    for start, end in SKELETON:
        cv2_module.line(frame, points[start], points[end], (255, 255, 255), 2, cv2_module.LINE_AA)
    for point in points.values():
        cv2_module.circle(frame, point, 4, (0, 187, 253), -1, cv2_module.LINE_AA)
    return frame


def analyze_video(
    video_path: Path,
    model_path: Path,
    output_dir: Path,
    athlete_id: str,
    assessment_date: str,
    movement_type: str = "Drop jump landing",
    camera_view: str = "Standardized frontal or sagittal",
    write_annotated_video: bool = True,
) -> tuple[Path, Path]:
    """Run MediaPipe Pose Landmarker in video mode and export clip features.

    Imports are local so the rest of the portfolio runs without the optional
    computer-vision dependencies.
    """
    try:
        import cv2
        import mediapipe as mp
    except ImportError as exc:
        raise RuntimeError(
            "Install optional dependencies with `pip install -r requirements-biomechanics.txt`."
        ) from exc

    if not video_path.exists():
        raise FileNotFoundError(video_path)
    if not model_path.exists():
        raise FileNotFoundError(
            f"Pose model not found: {model_path}. See models/README.md for setup instructions."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError(f"Unable to open video: {video_path}")

    fps = float(capture.get(cv2.CAP_PROP_FPS))
    if not np.isfinite(fps) or fps <= 0:
        fps = 30.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))

    writer = None
    annotated_path = output_dir / f"{athlete_id}_{assessment_date}_annotated.mp4"
    if write_annotated_video:
        writer = cv2.VideoWriter(
            str(annotated_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            fps,
            (width, height),
        )

    BaseOptions = mp.tasks.BaseOptions
    PoseLandmarker = mp.tasks.vision.PoseLandmarker
    PoseLandmarkerOptions = mp.tasks.vision.PoseLandmarkerOptions
    RunningMode = mp.tasks.vision.RunningMode
    options = PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model_path)),
        running_mode=RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )

    rows: list[dict[str, float | int]] = []
    frame_number = 0
    with PoseLandmarker.create_from_options(options) as landmarker:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            timestamp_ms = int(round(frame_number / fps * 1000.0))
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = landmarker.detect_for_video(mp_image, timestamp_ms)

            if result.pose_landmarks:
                landmarks = result.pose_landmarks[0]
                metrics = calculate_frame_metrics(landmarks)
                metrics.update({"frame_number": frame_number, "timestamp_ms": timestamp_ms})
                rows.append(metrics)
                if writer is not None:
                    frame = _draw_pose(frame, landmarks, cv2)
                    cv2.putText(
                        frame,
                        f"Knee L/R: {metrics['knee_flexion_left_deg']:.1f}/{metrics['knee_flexion_right_deg']:.1f}",
                        (20, 32),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.65,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )
            if writer is not None:
                writer.write(frame)
            frame_number += 1

    capture.release()
    if writer is not None:
        writer.release()

    frame_table = pd.DataFrame(rows)
    if frame_table.empty:
        raise RuntimeError(
            "No valid pose was detected. Check that the full athlete is visible and the camera is stable."
        )

    frame_path = output_dir / f"{athlete_id}_{assessment_date}_frame_metrics.csv"
    frame_table.to_csv(frame_path, index=False)
    summary = summarize_trial(frame_table)
    summary.update(
        {
            "movement_trial_id": f"{athlete_id}-{assessment_date}-VIDEO",
            "date": assessment_date,
            "athlete_id": athlete_id,
            "movement_type": movement_type,
            "camera_view": camera_view,
            "source_system": "mediapipe_pose_landmarker",
            "video_file": video_path.name,
            "fps": fps,
        }
    )
    summary_path = output_dir / f"{athlete_id}_{assessment_date}_movement_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    pd.DataFrame([summary]).to_csv(
        output_dir / f"{athlete_id}_{assessment_date}_movement_summary.csv", index=False
    )
    return frame_path, summary_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract 2D movement-screening features from a standardized athlete video."
    )
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/biomechanics"))
    parser.add_argument("--athlete-id", required=True)
    parser.add_argument("--date", required=True, help="Assessment date in YYYY-MM-DD format")
    parser.add_argument("--movement-type", default="Drop jump landing")
    parser.add_argument("--camera-view", default="Standardized frontal or sagittal")
    parser.add_argument("--no-annotated-video", action="store_true")
    args = parser.parse_args()

    frame_path, summary_path = analyze_video(
        video_path=args.video,
        model_path=args.model,
        output_dir=args.output_dir,
        athlete_id=args.athlete_id,
        assessment_date=args.date,
        movement_type=args.movement_type,
        camera_view=args.camera_view,
        write_annotated_video=not args.no_annotated_video,
    )
    print(f"Frame metrics: {frame_path}")
    print(f"Trial summary: {summary_path}")


if __name__ == "__main__":
    main()
