"""Small reproducibility helpers; no model registry or external telemetry."""

import hashlib
import platform

from app.evidence_contract import InferenceMetadata

IMPLEMENTATION_VERSION = "smoke-inference-v0.5.0"


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inference_metadata(weights_hash, detector_version, torch_version, opencv_version,
                       requested_device, actual_device, confidence, class_names, timings):
    return InferenceMetadata(
        implementationVersion=IMPLEMENTATION_VERSION, weightsSha256=weights_hash,
        detectorVersion=detector_version, pythonVersion=platform.python_version(),
        torchVersion=str(torch_version), openCvVersion=opencv_version,
        requestedDevice=str(requested_device), actualDevice=str(actual_device),
        confidenceThreshold=float(confidence), detectorClasses=list(class_names),
        timingsMs={key: round(value * 1000, 3) for key, value in timings.items()}).model_dump()
