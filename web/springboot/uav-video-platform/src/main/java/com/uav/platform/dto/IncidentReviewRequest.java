package com.uav.platform.dto;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/** A deliberate human decision, separate from immutable detection facts. */
public record IncidentReviewRequest(
        @NotBlank @Pattern(regexp = "[a-f0-9]{64}") String snapshotHash,
        @Pattern(regexp = "[1-9][0-9]{0,18}") String expectedReviewId,
        @NotNull Status status,
        @NotBlank @Size(max = 80) String reviewer,
        @NotBlank @Size(max = 1000) String note,
        @Pattern(regexp = "cloud|fog|reflection|building|vegetation|unknown") String falsePositiveReason,
        @AssertTrue boolean humanConfirmed) {
    public enum Status { CONFIRMED, FALSE_POSITIVE, UNCERTAIN }
}
