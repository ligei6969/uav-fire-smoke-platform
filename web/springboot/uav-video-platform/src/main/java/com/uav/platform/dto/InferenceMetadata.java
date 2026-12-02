package com.uav.platform.dto;

import java.util.List;
import java.util.Map;

/** Actual run metadata, embedded in the existing provenance snapshot. */
public record InferenceMetadata(
        String implementationVersion, String weightsSha256, String detectorVersion,
        String pythonVersion, String torchVersion, String openCvVersion,
        String requestedDevice, String actualDevice, Double confidenceThreshold,
        List<String> detectorClasses, Map<String, Double> timingsMs) {
    public InferenceMetadata {
        var fields = java.util.Arrays.asList(implementationVersion, detectorVersion, pythonVersion,
                torchVersion, openCvVersion, requestedDevice, actualDevice);
        if (fields.stream().anyMatch(value -> value == null || value.isBlank() || value.length() > 100)
                || weightsSha256 == null || !weightsSha256.matches("[a-f0-9]{64}")
                || confidenceThreshold == null || !Double.isFinite(confidenceThreshold)
                || confidenceThreshold < 0 || confidenceThreshold > 1
                || detectorClasses == null || detectorClasses.isEmpty() || detectorClasses.size() > 256
                || detectorClasses.stream().anyMatch(value -> value == null || value.isBlank())
                || timingsMs == null || timingsMs.isEmpty() || timingsMs.size() > 16
                || timingsMs.values().stream().anyMatch(value -> value == null || !Double.isFinite(value) || value < 0)) {
            throw new IllegalArgumentException("Invalid inference metadata");
        }
        detectorClasses = List.copyOf(detectorClasses);
        timingsMs = java.util.Collections.unmodifiableMap(new java.util.TreeMap<>(timingsMs));
    }
}
