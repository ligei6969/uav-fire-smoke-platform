"""Opt-in short real-video/real-model check; stores only local ignored verification artifacts."""

import argparse
import contextlib
import json
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.analyze_video import analyze_video
from ai_service.api import _summary_payload

ROOT = Path(__file__).resolve().parents[2]


def verify(video, model, frames, device):
    import imageio_ffmpeg
    if not video.is_file() or not model.is_file() or not 1 <= frames <= 120:
        raise ValueError("Existing input/model and 1-120 frames are required")
    work = ROOT / "results/pipeline_verification" / str(uuid.uuid4())
    work.mkdir(parents=True, exist_ok=False)
    clip = work / "input.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
                    "-ss", "3", "-i", str(video), "-frames:v", str(frames), "-vf", "scale=640:-2",
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
                   check=True, timeout=60)
    with contextlib.redirect_stdout(sys.stderr):
        summary = analyze_video(clip, model, work / "output", device=device)
    response = _summary_payload(summary)
    provenance = response["evidenceProvenance"]
    if (response["frameCount"] != frames
            or frames != provenance["rawDetectionFrameCount"] + provenance["noRawDetectionFrameCount"]
            or provenance["rawDetectionFrameCount"] != provenance["acceptedEvidenceFrameCount"] + provenance["suppressedDetectionFrameCount"]):
        raise AssertionError("Real pipeline violates frame-count contract")
    return dict(status="PASSED", mode="short_real_video", device=provenance["inference"]["actualDevice"],
                frame_count=frames, provenance=provenance, output_directory=str(work))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--frames", type=int, default=12)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    print(json.dumps(verify(args.video.resolve(), args.model.resolve(), args.frames, args.device),
                     ensure_ascii=False))
