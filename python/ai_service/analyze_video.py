"""Analyze a real video frame by frame with a real Ultralytics YOLO model."""

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.evidence_contract import EvidenceProvenance
from ai_service.inference_metrics import file_sha256, inference_metadata


KEYFRAME_FILENAMES = {
    "first_detection": "first_detection.jpg",
    "max_confidence": "max_confidence.jpg",
    "last_detection": "last_detection.jpg",
}

EVIDENCE_FILTER_VERSION = "temporal-quality-v2"
MAX_CANDIDATE_GAP_SEC = 1.0
CONTEXT_PADDING_SEC = 2.0
SUPPORT_WINDOW_SEC = 1.0
MIN_SUPPORTING_FRAMES = 3
MIN_RELATIVE_SHARPNESS = 0.10
MAX_NORMALIZED_CENTER_DISTANCE = 0.20
MAX_BOX_AREA_RATIO = 4.0

def browser_transcode_command(
    ffmpeg_executable: str,
    source: Path,
    destination: Path,
) -> List[str]:
    """Build the FFmpeg command used for browser-compatible MP4 output."""
    return [
        ffmpeg_executable,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(destination),
    ]


def transcode_browser_video(source: Path, destination: Path) -> None:
    """Transcode an intermediate video to H.264/AVC for HTML5 playback."""
    try:
        import imageio_ffmpeg
    except ImportError as exc:
        raise RuntimeError(
            "imageio-ffmpeg is required for browser-compatible video"
        ) from exc

    completed = subprocess.run(
        browser_transcode_command(
            imageio_ffmpeg.get_ffmpeg_exe(),
            source,
            destination,
        ),
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        destination.unlink(missing_ok=True)
        detail = completed.stderr.strip() or "unknown FFmpeg error"
        raise RuntimeError("Unable to encode H.264 annotated video: {}".format(detail))
    if not destination.is_file() or destination.stat().st_size <= 0:
        raise RuntimeError("FFmpeg did not create the annotated video")


def frame_max_confidence(frame_result: Dict[str, Any]) -> float:
    boxes = frame_result.get("boxes", [])
    return max((float(box["confidence"]) for box in boxes), default=0.0)


def percentile(values: Sequence[float], percentage: float) -> float:
    """Return a linearly interpolated percentile without an extra dependency."""
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * percentage / 100.0
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def temporal_support_frame_ids(
    frame_ids: Sequence[int],
    fps: float,
) -> set[int]:
    """Return only frames that participate in a supported short window."""
    ordered = sorted(int(frame_id) for frame_id in frame_ids)
    window_frames = max(1, int(round(fps * SUPPORT_WINDOW_SEC)))
    supported: set[int] = set()
    for start in range(len(ordered) - MIN_SUPPORTING_FRAMES + 1):
        end = start + MIN_SUPPORTING_FRAMES
        window = ordered[start:end]
        if window[-1] - window[0] <= window_frames:
            supported.update(window)
    return supported


def strongest_bbox(frame_result: Dict[str, Any]) -> Optional[Sequence[float]]:
    boxes = frame_result.get("boxes", [])
    if not boxes:
        return None
    strongest = max(boxes, key=lambda box: float(box.get("confidence", 0.0)))
    bbox = strongest.get("bbox")
    return bbox if isinstance(bbox, (list, tuple)) and len(bbox) == 4 else None


def spatially_continuous(
    previous: Dict[str, Any],
    current: Dict[str, Any],
    frame_width: Optional[int],
    frame_height: Optional[int],
) -> bool:
    """Conservatively split large strongest-box jumps when dimensions are known."""
    if not frame_width or not frame_height:
        return True
    previous_bbox = strongest_bbox(previous)
    current_bbox = strongest_bbox(current)
    if previous_bbox is None or current_bbox is None:
        return True
    previous_width = max(0.0, float(previous_bbox[2]) - float(previous_bbox[0]))
    previous_height = max(0.0, float(previous_bbox[3]) - float(previous_bbox[1]))
    current_width = max(0.0, float(current_bbox[2]) - float(current_bbox[0]))
    current_height = max(0.0, float(current_bbox[3]) - float(current_bbox[1]))
    previous_area = previous_width * previous_height
    current_area = current_width * current_height
    if previous_area <= 0.0 or current_area <= 0.0:
        return True
    area_ratio = max(previous_area, current_area) / min(previous_area, current_area)
    previous_center = (
        (float(previous_bbox[0]) + float(previous_bbox[2])) / (2.0 * frame_width),
        (float(previous_bbox[1]) + float(previous_bbox[3])) / (2.0 * frame_height),
    )
    current_center = (
        (float(current_bbox[0]) + float(current_bbox[2])) / (2.0 * frame_width),
        (float(current_bbox[1]) + float(current_bbox[3])) / (2.0 * frame_height),
    )
    center_distance = math.hypot(
        current_center[0] - previous_center[0],
        current_center[1] - previous_center[1],
    )
    return (
        center_distance <= MAX_NORMALIZED_CENTER_DISTANCE
        and area_ratio <= MAX_BOX_AREA_RATIO
    )


def assess_temporal_evidence(
    detection_frames: Sequence[Dict[str, Any]],
    frame_quality_scores: Sequence[float],
    fps: float,
    frame_width: Optional[int] = None,
    frame_height: Optional[int] = None,
) -> Dict[str, Any]:
    """Filter isolated or locally blurred detections using neighboring frames."""
    ordered = sorted(detection_frames, key=lambda item: int(item["frame_id"]))
    max_gap_frames = max(1, int(round(fps * MAX_CANDIDATE_GAP_SEC)))
    padding_frames = max(1, int(round(fps * CONTEXT_PADDING_SEC)))

    temporal_groups: List[List[Dict[str, Any]]] = []
    for frame_result in ordered:
        if (
            not temporal_groups
            or int(frame_result["frame_id"])
            - int(temporal_groups[-1][-1]["frame_id"])
            > max_gap_frames
        ):
            temporal_groups.append([])
        temporal_groups[-1].append(frame_result)

    groups: List[Tuple[List[Dict[str, Any]], float]] = []
    for temporal_group in temporal_groups:
        context_start = max(
            0, int(temporal_group[0]["frame_id"]) - padding_frames
        )
        context_end = min(
            len(frame_quality_scores),
            int(temporal_group[-1]["frame_id"]) + padding_frames + 1,
        )
        reference_score = percentile(
            frame_quality_scores[context_start:context_end], 90.0
        )
        spatial_groups: List[List[Dict[str, Any]]] = []
        for frame_result in temporal_group:
            if (
                not spatial_groups
                or not spatially_continuous(
                    spatial_groups[-1][-1],
                    frame_result,
                    frame_width,
                    frame_height,
                )
            ):
                spatial_groups.append([])
            spatial_groups[-1].append(frame_result)
        groups.extend((group, reference_score) for group in spatial_groups)

    enriched: List[Dict[str, Any]] = []
    evidence: List[Dict[str, Any]] = []
    candidates: List[Dict[str, Any]] = []
    for index, (group, reference_score) in enumerate(groups, start=1):
        first_frame_id = int(group[0]["frame_id"])
        last_frame_id = int(group[-1]["frame_id"])

        group_enriched: List[Dict[str, Any]] = []
        usable_frame_ids: List[int] = []
        for frame_result in group:
            frame_id = int(frame_result["frame_id"])
            score = (
                float(frame_quality_scores[frame_id])
                if 0 <= frame_id < len(frame_quality_scores)
                else 0.0
            )
            relative_score = score / reference_score if reference_score > 0.0 else 1.0
            usable = relative_score >= MIN_RELATIVE_SHARPNESS
            quality = {
                "method": "full_frame_laplacian_variance_local_context",
                "sharpness_score": score,
                "context_reference_score": reference_score,
                "relative_sharpness": relative_score,
                "status": "USABLE" if usable else "LOW_QUALITY",
            }
            item = dict(frame_result)
            item["image_quality"] = quality
            group_enriched.append(item)
            if usable:
                usable_frame_ids.append(frame_id)

        supporting_frame_ids = temporal_support_frame_ids(usable_frame_ids, fps)
        if supporting_frame_ids:
            status = "SUPPORTED"
            reason = None
            evidence.extend(
                item
                for item in group_enriched
                if int(item["frame_id"]) in supporting_frame_ids
            )
        elif not usable_frame_ids:
            status = "REJECTED_LOW_IMAGE_QUALITY"
            reason = "候选段检出帧相对前后连续帧明显模糊"
        else:
            status = "INSUFFICIENT_TEMPORAL_SUPPORT"
            reason = "清晰检出未达到一秒窗口内三帧相互支持"

        enriched.extend(group_enriched)
        candidates.append(
            {
                "candidate_id": "candidate-{}".format(index),
                "first_frame_id": first_frame_id,
                "last_frame_id": last_frame_id,
                "raw_detection_frame_count": len(group),
                "usable_detection_frame_count": len(usable_frame_ids),
                "supporting_detection_frame_count": len(supporting_frame_ids),
                "status": status,
                "reason": reason,
            }
        )

    if evidence:
        overall_status = "SUPPORTED"
    elif enriched:
        overall_status = "REJECTED"
    else:
        overall_status = "NO_DETECTION"
    return {
        "raw_detections": enriched,
        "evidence_detections": evidence,
        "assessment": {
            "version": EVIDENCE_FILTER_VERSION,
            "status": overall_status,
            "raw_positive_frame_count": len(enriched),
            "evidence_positive_frame_count": len(evidence),
            "candidate_count": len(candidates),
            "parameters": {
                "max_candidate_gap_sec": MAX_CANDIDATE_GAP_SEC,
                "context_padding_sec": CONTEXT_PADDING_SEC,
                "support_window_sec": SUPPORT_WINDOW_SEC,
                "minimum_supporting_frames": MIN_SUPPORTING_FRAMES,
                "minimum_relative_sharpness": MIN_RELATIVE_SHARPNESS,
                "maximum_normalized_center_distance": MAX_NORMALIZED_CENTER_DISTANCE,
                "maximum_box_area_ratio": MAX_BOX_AREA_RATIO,
            },
            "candidates": candidates,
        },
    }


def select_keyframes(
    detection_frames: Sequence[Dict[str, Any]],
) -> List[Tuple[str, Dict[str, Any]]]:
    """Select first, strongest, and last detection frames without duplicates."""
    if not detection_frames:
        return []

    ordered = sorted(detection_frames, key=lambda item: int(item["frame_id"]))
    first = ordered[0]
    strongest = max(
        ordered,
        key=lambda item: (
            frame_max_confidence(item),
            -int(item["frame_id"]),
        ),
    )
    last = ordered[-1]

    selected: List[Tuple[str, Dict[str, Any]]] = []
    seen_frame_ids = set()
    for role, frame_result in (
        ("first_detection", first),
        ("max_confidence", strongest),
        ("last_detection", last),
    ):
        frame_id = int(frame_result["frame_id"])
        if frame_id not in seen_frame_ids:
            selected.append((role, frame_result))
            seen_frame_ids.add(frame_id)
    return selected


def build_video_summary(
    video: str,
    fps: float,
    frame_count: int,
    width: int,
    height: int,
    detection_frames: Sequence[Dict[str, Any]],
    raw_detection_frames: Optional[Sequence[Dict[str, Any]]] = None,
    evidence_filter: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build summary statistics from evidence-grade positive frames."""
    ordered = sorted(detection_frames, key=lambda item: int(item["frame_id"]))
    raw_ordered = sorted(
        raw_detection_frames if raw_detection_frames is not None else ordered,
        key=lambda item: int(item["frame_id"]),
    )
    confidences = [
        float(box["confidence"])
        for frame_result in ordered
        for box in frame_result.get("boxes", [])
    ]
    selected = select_keyframes(ordered)

    def frame_ids(frames):
        ids = [item["frame_id"] for item in frames]
        if len(set(ids)) != len(ids) or any(type(f) is not int or not 0 <= f < frame_count for f in ids):
            raise ValueError("Detection frame IDs must be unique and inside the analyzed video")
        return set(ids)

    raw_ids, accepted_ids = frame_ids(raw_ordered), frame_ids(ordered)
    if not accepted_ids <= raw_ids:
        raise ValueError("Accepted evidence must be a subset of raw detections")
    provenance = EvidenceProvenance(
        schemaVersion=1, filterVersion=(evidence_filter or {}).get("version", "UNVERSIONED"),
        rawDetectionFrameCount=len(raw_ids), acceptedEvidenceFrameCount=len(accepted_ids),
        suppressedDetectionFrameCount=len(raw_ids - accepted_ids),
        noRawDetectionFrameCount=frame_count-len(raw_ids), confidenceBasis="ACCEPTED_ALL_BOXES")

    return {
        "video": video,
        "smoke_detected": bool(ordered),
        "fps": float(fps),
        "frame_count": int(frame_count),
        "width": int(width),
        "height": int(height),
        "duration_sec": (frame_count / fps) if fps > 0.0 else 0.0,
        "positive_frame_count": len(ordered),
        "positive_frame_ratio": (
            len(ordered) / frame_count if frame_count > 0 else 0.0
        ),
        "raw_smoke_detected": bool(raw_ordered),
        "raw_positive_frame_count": len(raw_ordered),
        "raw_positive_frame_ratio": (
            len(raw_ordered) / frame_count if frame_count > 0 else 0.0
        ),
        "first_detection_sec": (
            float(ordered[0]["timestamp_sec"]) if ordered else None
        ),
        "last_detection_sec": (
            float(ordered[-1]["timestamp_sec"]) if ordered else None
        ),
        "max_confidence": max(confidences) if confidences else None,
        "mean_confidence": (
            sum(confidences) / len(confidences) if confidences else None
        ),
        "keyframes": [
            {
                "type": role,
                "frame_id": int(frame_result["frame_id"]),
                "timestamp_sec": float(frame_result["timestamp_sec"]),
                "file": "keyframes/{}".format(KEYFRAME_FILENAMES[role]),
            }
            for role, frame_result in selected
        ],
        "evidence_filter": evidence_filter,
        "evidence_provenance": provenance.model_dump(exclude_none=True),
    }


def measure_frame_quality(frame: Any, cv2: Any) -> float:
    """Measure whole-frame detail at a fixed scale for comparable scores."""
    height, width = frame.shape[:2]
    target_width = min(320, width)
    target_height = max(1, int(round(height * target_width / width)))
    resized = cv2.resize(
        frame,
        (target_width, target_height),
        interpolation=cv2.INTER_AREA,
    )
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def annotate_detection_frame(
    frame: Any,
    boxes: Sequence[Dict[str, Any]],
    cv2: Any,
) -> Any:
    """Draw stored detections without rerunning the model."""
    annotated = frame.copy()
    for box in boxes:
        left, top, right, bottom = [int(round(value)) for value in box["bbox"]]
        cv2.rectangle(annotated, (left, top), (right, bottom), (255, 0, 0), 3)
        label = "{} {:.2f}".format(
            box.get("class_name", box.get("class_id", "object")),
            float(box["confidence"]),
        )
        text_y = max(24, top - 8)
        cv2.putText(
            annotated,
            label,
            (max(0, left), text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 0, 0),
            2,
            cv2.LINE_AA,
        )
    return annotated


def write_selected_keyframes(
    video_path: Path,
    keyframe_dir: Path,
    selected: Sequence[Tuple[str, Dict[str, Any]]],
    cv2: Any,
) -> None:
    """Decode only selected original frames and persist their annotations."""
    if not selected:
        return
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError(
            "Unable to reopen video for keyframes: {}".format(video_path)
        )
    try:
        for role, frame_result in selected:
            capture.set(cv2.CAP_PROP_POS_FRAMES, int(frame_result["frame_id"]))
            ok, frame = capture.read()
            if not ok:
                raise RuntimeError(
                    "Unable to decode keyframe {}".format(frame_result["frame_id"])
                )
            annotated = annotate_detection_frame(
                frame,
                frame_result.get("boxes", []),
                cv2,
            )
            path = keyframe_dir / KEYFRAME_FILENAMES[role]
            if not cv2.imwrite(str(path), annotated):
                raise RuntimeError("Unable to write keyframe: {}".format(path))
    finally:
        capture.release()


def positive_float(value: str) -> float:
    number = float(value)
    if not 0.0 <= number <= 1.0:
        raise argparse.ArgumentTypeError("value must be between 0 and 1")
    return number


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def class_name(names: Any, class_id: int) -> str:
    if isinstance(names, dict):
        return str(names.get(class_id, class_id))
    if isinstance(names, (list, tuple)) and 0 <= class_id < len(names):
        return str(names[class_id])
    return str(class_id)


def extract_boxes(result: Any, names: Any) -> List[Dict[str, Any]]:
    boxes: List[Dict[str, Any]] = []
    if result.boxes is None:
        return boxes

    for detected_box in result.boxes:
        boxes.append(
            {
                "bbox": [
                    float(value)
                    for value in detected_box.xyxy[0].detach().cpu().tolist()
                ],
                "confidence": float(
                    detected_box.conf[0].detach().cpu().item()
                ),
                "class_id": int(detected_box.cls[0].detach().cpu().item()),
                "class_name": class_name(
                    names,
                    int(detected_box.cls[0].detach().cpu().item()),
                ),
            }
        )
    return boxes


def analyze_video(
    video_path: Path,
    model_path: Path,
    output_dir: Path,
    device: str = "0",
    confidence: float = 0.25,
) -> Dict[str, Any]:
    """Run real inference on every decodable frame and write all artifacts."""
    started = time.perf_counter()
    timings = dict(model_hash=0.0, model_load=0.0, decode=0.0, inference=0.0,
                   render=0.0, quality=0.0, transcode=0.0, filter=0.0, keyframes=0.0)
    try:
        import cv2
        import torch
        from ultralytics import YOLO
        from ultralytics import __version__ as detector_version
    except ImportError as exc:
        raise RuntimeError(
            "opencv-python and ultralytics are required"
        ) from exc

    video_path = video_path.resolve()
    model_path = model_path.resolve()
    output_dir = output_dir.resolve()
    if not video_path.is_file():
        raise FileNotFoundError("Video does not exist: {}".format(video_path))
    if not model_path.is_file():
        raise FileNotFoundError("Model does not exist: {}".format(model_path))
    measured = time.perf_counter()
    weights_hash = file_sha256(model_path)
    timings["model_hash"] += time.perf_counter() - measured

    output_dir.mkdir(parents=True, exist_ok=True)
    keyframe_dir = output_dir / "keyframes"
    keyframe_dir.mkdir(parents=True, exist_ok=True)

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError("Unable to open video: {}".format(video_path))

    width = int(round(capture.get(cv2.CAP_PROP_FRAME_WIDTH)))
    height = int(round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    reported_frame_count = int(
        round(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    )
    if width <= 0 or height <= 0 or not math.isfinite(fps) or fps <= 0.0:
        capture.release()
        raise RuntimeError(
            "Invalid video metadata: width={}, height={}, fps={}".format(
                width,
                height,
                fps,
            )
        )

    annotated_video = output_dir / "annotated_video.mp4"
    intermediate_video = output_dir / "annotated_video.processing.mp4"
    writer = cv2.VideoWriter(
        str(intermediate_video),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    if not writer.isOpened():
        capture.release()
        raise RuntimeError(
            "Unable to create intermediate annotated video: {}".format(
                intermediate_video
            )
        )

    print("Loading model: {}".format(model_path), flush=True)
    try:
        measured = time.perf_counter()
        model = YOLO(str(model_path))
        timings["model_load"] = time.perf_counter() - measured
        measured = time.perf_counter()
        if file_sha256(model_path) != weights_hash:
            raise RuntimeError("Model weights changed during loading; start a new attempt")
        timings["model_hash"] += time.perf_counter() - measured
    except Exception:
        capture.release()
        writer.release()
        raise
    print(
        "Opened video: {} ({}x{}, {:.6f} FPS, {} reported frames)".format(
            video_path,
            width,
            height,
            fps,
            reported_frame_count,
        ),
        flush=True,
    )

    detection_frames: List[Dict[str, Any]] = []
    frame_quality_scores: List[float] = []
    processed_frames = 0

    try:
        while True:
            measured = time.perf_counter()
            ok, frame = capture.read()
            timings["decode"] += time.perf_counter() - measured
            if not ok:
                break

            measured = time.perf_counter()
            result = model.predict(
                source=frame,
                conf=confidence,
                device=device,
                verbose=False,
            )[0]
            boxes = extract_boxes(result, model.names)
            timings["inference"] += time.perf_counter() - measured
            measured = time.perf_counter()
            annotated_frame = result.plot()
            writer.write(annotated_frame)
            timings["render"] += time.perf_counter() - measured
            measured = time.perf_counter()
            quality_score = measure_frame_quality(frame, cv2)
            frame_quality_scores.append(quality_score)
            timings["quality"] += time.perf_counter() - measured

            if boxes:
                frame_result = {
                    "frame_id": processed_frames,
                    "timestamp_sec": processed_frames / fps,
                    "boxes": boxes,
                }
                detection_frames.append(frame_result)

            processed_frames += 1
            if processed_frames % 100 == 0:
                print(
                    "Processed {}/{} frames; positive frames: {}".format(
                        processed_frames,
                        (
                            reported_frame_count
                            if reported_frame_count > 0
                            else "?"
                        ),
                        len(detection_frames),
                    ),
                    flush=True,
                )
    finally:
        capture.release()
        writer.release()

    if processed_frames == 0:
        raise RuntimeError("No frames were decoded from the video")
    if not intermediate_video.is_file() or intermediate_video.stat().st_size == 0:
        raise RuntimeError("Intermediate annotated video was not created correctly")

    measured = time.perf_counter()
    transcode_browser_video(intermediate_video, annotated_video)
    timings["transcode"] = time.perf_counter() - measured
    intermediate_video.unlink()

    measured = time.perf_counter()
    evidence_result = assess_temporal_evidence(
        detection_frames,
        frame_quality_scores,
        fps,
        frame_width=width,
        frame_height=height,
    )
    timings["filter"] = time.perf_counter() - measured
    raw_detections = evidence_result["raw_detections"]
    evidence_detections = evidence_result["evidence_detections"]
    evidence_filter = evidence_result["assessment"]
    detection_payload = {
        "video": str(video_path),
        "model": str(model_path),
        "fps": fps,
        "frame_count": processed_frames,
        "width": width,
        "height": height,
        "detections": raw_detections,
        "evidence_detections": evidence_detections,
        "evidence_filter": evidence_filter,
    }
    summary = build_video_summary(
        video=str(video_path),
        fps=fps,
        frame_count=processed_frames,
        width=width,
        height=height,
        detection_frames=evidence_detections,
        raw_detection_frames=raw_detections,
        evidence_filter=evidence_filter,
    )

    measured = time.perf_counter()
    for filename in KEYFRAME_FILENAMES.values():
        (keyframe_dir / filename).unlink(missing_ok=True)
    write_selected_keyframes(
        video_path,
        keyframe_dir,
        select_keyframes(evidence_detections),
        cv2,
    )
    timings["keyframes"] = time.perf_counter() - measured
    timings["total_processing"] = time.perf_counter() - started
    names = model.names
    classes = [str(value) for _, value in sorted(names.items())] if isinstance(names, dict) else [str(value) for value in names]
    summary["evidence_provenance"]["inference"] = inference_metadata(
        weights_hash, detector_version, torch.__version__, cv2.__version__, device,
        getattr(getattr(model, "predictor", None), "device", "UNKNOWN"), confidence, classes, timings)
    detection_payload["evidence_provenance"] = summary["evidence_provenance"]

    write_json(output_dir / "detection_results.json", detection_payload)
    write_json(output_dir / "video_summary.json", summary)

    print("Analysis complete: {}".format(output_dir), flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze a real MP4 with a real YOLO model."
    )
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--device",
        default="0",
        help="Ultralytics device such as 0 or cpu (default: 0).",
    )
    parser.add_argument(
        "--conf",
        type=positive_float,
        default=0.25,
        help="Confidence threshold from 0 to 1 (default: 0.25).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    analyze_video(
        video_path=args.video,
        model_path=args.model,
        output_dir=args.output_dir,
        device=args.device,
        confidence=args.conf,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
