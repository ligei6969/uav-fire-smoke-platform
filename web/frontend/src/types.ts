/** Database identifiers are JSON strings, including values above Number.MAX_SAFE_INTEGER. */
export type Id = string

export interface ApiResult<T> {
  success: boolean
  message: string
  data: T
}

export interface Video {
  id: Id
  title: string
  description: string | null
  originalFilename: string
  fileSize: number | null
  contentType: string | null
  status: string
  createdAt: string
  updatedAt: string
}

export interface VideoQuery {
  page: number
  pageSize: number
  keyword?: string
}

export interface VideoPage {
  items: Video[]
  total: number
  page: number
  pageSize: number
}

export interface UploadVideoRequest {
  title: string
  description: string
  file: File
}

export interface InferenceMetadata {
  implementationVersion: string
  weightsSha256: string
  detectorVersion: string
  pythonVersion: string
  torchVersion: string
  openCvVersion: string
  requestedDevice: string
  actualDevice: string
  confidenceThreshold: number
  detectorClasses: string[]
  timingsMs: Record<string, number>
}

export interface EvidenceProvenance {
  schemaVersion: number
  filterVersion: string
  rawDetectionFrameCount: number
  acceptedEvidenceFrameCount: number
  suppressedDetectionFrameCount: number
  noRawDetectionFrameCount: number
  confidenceBasis: 'ACCEPTED_ALL_BOXES'
  inference?: InferenceMetadata
}

export interface DetectionStatistics {
  smokeDetected: boolean | null
  fps: number | null
  frameCount: number | null
  durationSec: number | null
  positiveFrameCount: number | null
  positiveFrameRatio: number | null
  firstDetectionSec: number | null
  lastDetectionSec: number | null
  maxConfidence: number | null
  meanConfidence: number | null
}

export interface VideoAnalysis extends DetectionStatistics {
  attemptId: Id | null
  videoId: Id
  taskId: string | null
  status: string
  errorMessage: string | null
  submittedAt: string | null
  startedAt: string | null
  completedAt: string | null
  annotatedVideoUrl: string | null
  detectionResultsUrl: string | null
  firstKeyframeUrl: string | null
  maxKeyframeUrl: string | null
  lastKeyframeUrl: string | null
  evidenceProvenance?: EvidenceProvenance
}

export interface IncidentSummary {
  id: Id
  videoId: Id
  analysisTaskId: Id
  videoTitle: string
  originalFilename: string
  status: string
  smokeDetected: boolean | null
  simulation: boolean
  missingDataCodes: string[]
  snapshotVersion: number
  snapshotHash: string
  sourceCompletedAt: string | null
  createdAt: string
  frozenAt: string | null
}

export interface DetectionBox {
  left: number
  top: number
  right: number
  bottom: number
  imageWidth: number
  imageHeight: number
}

export interface IncidentEvidence {
  id: Id
  frameId: number
  videoTimeSec: number
  confidence: number
  detectionBox: DetectionBox
  firstDetection: boolean
  maxConfidenceDetection: boolean
  lastDetection: boolean
  firstKeyframeUrl: string | null
  maxKeyframeUrl: string | null
  lastKeyframeUrl: string | null
  videoEvidenceUrl: string
}

export interface IncidentLocation {
  id: Id
  status: string
  detected: boolean
  geolocated: boolean
  telemetrySequence: number | null
  telemetryTimestamp: string | null
  droneLatitude: number | null
  droneLongitude: number | null
  droneAltitudeM: number | null
  headingDeg: number | null
  gimbalPitchDeg: number | null
  speedMps: number | null
  targetLatitude: number | null
  targetLongitude: number | null
  targetAltitudeM: number | null
  northOffsetM: number | null
  eastOffsetM: number | null
  horizontalDistanceM: number | null
  referenceErrorM: number | null
  simulation: boolean
}

export interface IncidentWaypoint {
  id: Id
  sequenceNo: number
  sourceId: string
  label: string
  latitude: number
  longitude: number
  altitudeM: number | null
  confidence: number | null
  simulation: boolean
}

export interface Incident extends IncidentSummary, DetectionStatistics {
  evidence: IncidentEvidence[]
  location: IncidentLocation | null
  waypoints: IncidentWaypoint[]
  evidenceProvenance?: EvidenceProvenance
}

export type ReviewStatus = 'CONFIRMED' | 'FALSE_POSITIVE' | 'UNCERTAIN'
export type FalsePositiveReason = 'cloud' | 'fog' | 'reflection' | 'building' | 'vegetation' | 'unknown'

export interface ReviewRequest {
  snapshotHash: string
  expectedReviewId: Id | null
  status: ReviewStatus
  reviewer: string
  note: string
  falsePositiveReason: FalsePositiveReason | null
  humanConfirmed: boolean
}

export interface Review {
  id: Id
  caseId: Id
  snapshotHash: string
  previousReviewId: Id | null
  status: ReviewStatus
  reviewer: string
  note: string
  falsePositiveReason: FalsePositiveReason | null
  simulation: boolean
  createdAt: string
}

export interface ReviewState {
  status: ReviewStatus | 'PENDING_REVIEW'
  latestReviewId: Id | null
  history: Review[]
}

export type AgentRunStatus = 'PENDING' | 'COMPLETED' | 'PARTIAL_COMPLETED' | 'FAILED' | 'NEEDS_HUMAN_REVIEW'

export interface EvidenceCitation {
  evidence_id: Id
  timestamp: number
  detection_confidence: number
  claim: string
}

export interface AgentReport {
  case_id: Id
  snapshot_hash: string
  incident_summary: string
  suspected_fire_assessment: string
  priority: 'LOW' | 'MEDIUM' | 'HIGH' | 'HUMAN_REVIEW'
  evidence_ids: Id[]
  evidence_reasoning: string[]
  location_summary: string | null
  uncertainties: string[]
  missing_data: string[]
  recommended_actions: string[]
  safety_notes: string[]
  simulation: boolean
  fact_version?: string | null
  core_facts?: Record<string, unknown> | null
  assessment?: '候选烟雾事件' | '未提供烟雾证据'
  evidence_strength?: 'INSUFFICIENT' | 'WEAK' | 'MODERATE' | 'STRONG'
  requires_human_review?: boolean
  citations?: EvidenceCitation[]
}

export interface AgentToolCall {
  tool_name: string
  arguments_json: Record<string, unknown>
  result_json: unknown
  status: string
  latency_ms: number
  error_message: string | null
}

export interface AgentInterpretation {
  case_id: Id
  snapshot_hash: string
  interpretation_summary: string
  priority: AgentReport['priority']
  evidence_explanations: { evidence_id: Id; explanation: string }[]
  uncertainties: string[]
  recommended_actions: string[]
  safety_notes: string[]
  simulation: boolean
  requires_human_review: true
}

export interface AgentTrace {
  run_id: Id
  case_id: Id
  analysis_task_id: Id
  snapshot_version: number
  snapshot_hash: string
  agent_name: string
  model_provider: string
  model_name: string
  prompt_version: string
  status: AgentRunStatus
  degraded: boolean
  input_json: Record<string, unknown> | null
  output_json: AgentReport | null
  tool_calls: AgentToolCall[]
  error_message: string | null
  input_tokens: number | null
  output_tokens: number | null
  latency_ms: number
  created_at: string
  completed_at: string
  agent_version?: string
  cache_hit?: boolean
  cache_source_run_id?: Id | null
  report_version?: string
  model_interpretation?: AgentInterpretation | null
  validation_result?: { status: string; error_code: string | null }
}

export interface AgentRun {
  id: Id
  caseId: Id
  analysisTaskId: Id
  snapshotVersion: number
  snapshotHash: string
  status: AgentRunStatus
  trace: AgentTrace | null
  createdAt: string
  completedAt: string | null
}

// Backend DTO names remain available to consumers that use those names.
export type VideoResponse = Video
export type VideoPageResponse = VideoPage
export type VideoAnalysisResponse = VideoAnalysis
export type FireIncidentSummaryResponse = IncidentSummary
export type FireIncidentResponse = Incident
export type FireIncidentEvidenceResponse = IncidentEvidence
export type FireIncidentLocationResponse = IncidentLocation
export type FireIncidentWaypointResponse = IncidentWaypoint
export type IncidentReviewRequest = ReviewRequest
