# Pose model setup

**Status: never run.** No model file is bundled and the script has no tests. The movement data used elsewhere in
this project is simulated.

The optional video pipeline uses the MediaPipe Tasks `PoseLandmarker` interface.

1. Install `requirements-biomechanics.txt`.
2. Download an official compatible `pose_landmarker.task` model from the MediaPipe Pose Landmarker documentation.
3. Store it in this directory, for example:
   `models/pose_landmarker_full.task`
4. Run:

```bash
python -m src.biomechanics.pose_assessment \
  --video data/raw/drop_jump.mp4 \
  --model models/pose_landmarker_full.task \
  --athlete-id P01 \
  --date 2026-04-15
```

The model file is intentionally not bundled. Review its license and version at download time.

## Capture protocol

- Use a stable tripod and fixed distance.
- Keep the full body visible throughout the movement.
- Record at 60 fps or higher when possible.
- Use consistent lighting, clothing contrast, floor position, and camera height.
- Capture frontal and sagittal views separately rather than mixing planes.
- Reject low-confidence frames and visually inspect overlays.
- Validate operational metrics against a trusted reference system before staff use.

These outputs are movement-screening features. They are not a diagnosis, injury probability, or replacement for force plates, clinical examination, or laboratory 3D motion capture.
