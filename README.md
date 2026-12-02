# 无人机巡检烟雾证据复核与 AI 辅助分析平台

面向森林防火巡检的**视频分析 + 证据复核**平台。主流程：巡检视频 → 分析批次 → 有效证据 → 冻结事件 → AI 辅助解释 → 人工复核。
Java（Spring Boot + MySQL）承载视频、批次、事件、审计与人工复核；Python（FastAPI）承载 YOLO 推理与单事件分析；前端为 Vue 3 + TypeScript。

**可核对的结果**

- Java **93 项**、接口契约 **17 项**、浏览器流程 **10 项**（桌面 + 手机）全部通过
- 复核并发用 **409 版本冲突**保护：保留草稿、刷新版本后显式确认再提交，服务异常不填充假数据
- 分析失败或重试**新建批次**，旧结果不被覆盖；冻结快照与审计字段可追溯

> 边界：地图与遥测为模拟数据（SIMULATION / UNVERIFIED），模型输出不构成火灾确认或飞行许可；仓库不含模型权重与真实巡检视频。

以下保留原有背景、版本沿革和操作说明，其中版本号与测试数量是历史记录；当前状态以以上入口为准。

## 1. Project Background

This project is a hardware-free offline validation platform derived from prior real-world DJI M350 + Jetson Nano forest fire smoke detection development experience.

The earlier real hardware work included DJI M350 payload development, Jetson Nano edge deployment, video stream acquisition and processing, FFmpeg decoding, OpenCV image preprocessing, YOLO smoke detection inference, gimbal tracking, and target geolocation using UAV GPS, altitude, gimbal attitude, and camera parameters.

The current `uav_smoke_platform` version does not claim to reconnect the real UAV or Jetson hardware. Its goal is to preserve and refactor that workflow into a runnable, testable, and demonstrable offline platform for smoke target geolocation and recheck mission planning when UAV hardware is not available.

## 2. Current Version

Current version: `V0.8`

The project has progressed from an offline mission-planning proof of concept to
a three-part platform:

- `V0.1`: complete offline C++ smoke geolocation and recheck mission-planning
  workflow, with JSON output and Python visualization.
- `V0.2`: real MP4 frame-by-frame smoke analysis using Ultralytics YOLO, with
  annotated video, detection records, summary statistics, and keyframes.
- `V0.3`: Spring Boot video-management web MVP backed by MySQL, including
  upload, list, detail, edit, delete, and HTTP Range video playback.
- `V0.4`: FastAPI asynchronous smoke-analysis task service, including upload,
  task status, result retrieval, validation, and isolated task artifacts.
- `V0.5`: Spring Boot and FastAPI integration, including persisted analysis
  attempts, browser-side status polling, result review, retry, and proxied
  annotated video and keyframes.
- `V0.6`: realtime UAV monitoring with simulated telemetry over SSE, a
  MapLibre provider abstraction, a default OpenStreetMap basemap, optional
  MapTiler satellite imagery, a fixed simulated fire point with live distance,
  smoke targets, mission waypoints, and a no-map fallback. The monitor can play
  every uploaded video beside the map as a selectable simulated live feed. A
  Google Maps provider interface is reserved but not activated.
- `V0.7`: video-time synchronized target geolocation. The monitor reads the
  completed YOLO detection artifact for the selected video, aligns the nearest
  detection frame with deterministic replay telemetry, calculates a geographic
  smoke-target position, and generates four recheck waypoints on the live map.
- `V0.7.1`: monitoring-page refinement with equal-height map/video workspaces,
  a wider and clearer telemetry sidebar, stronger information hierarchy, and
  responsive desktop, tablet, and mobile layouts.
- `V0.8`: immutable fire-incident snapshots bound to an explicit completed
  analysis attempt, including frozen detection evidence, synchronized simulated
  telemetry, target geolocation, recheck waypoints, idempotent creation, and
  read-only history/detail APIs and pages.

The automated suites currently contain 16 Python tests, 40 Spring Boot tests,
and 4 C++ tests. The earlier real-model `11.mp4` verification is recorded in
[`python/V0.4_VERIFICATION.md`](python/V0.4_VERIFICATION.md), and the complete
web-to-inference V0.5 verification is recorded in
[`web/springboot/uav-video-platform/docs/v0.5-verification.md`](web/springboot/uav-video-platform/docs/v0.5-verification.md).
The current V0.8 local integration verification is recorded in
[`web/springboot/uav-video-platform/docs/v0.8-verification.md`](web/springboot/uav-video-platform/docs/v0.8-verification.md).

## 3. Current Business Workflow

```text
Operator -> Spring Boot video web -> MySQL + local video storage
         -> start/status/retry API -> persisted analysis attempt
         -> FastAPI analysis task -> YOLO video inference
         -> Spring Boot media proxy -> annotated video + summary + keyframes

Mock UAV telemetry -> Spring Boot snapshot + SSE stream
                   -> map provider abstraction
                   -> MapLibre/OSM or optional MapTiler satellite
                   -> fixed fire point + live UAV-to-fire distance
                   -> selectable uploaded-video live simulation
                   -> no-map coordinate fallback

Completed YOLO detections + video-time synchronized replay telemetry
                   -> Spring Boot geolocation API
                   -> smoke target coordinate + reference error
                   -> four recheck waypoints -> live monitor map

Mock telemetry + detection -> C++ target geolocation
                           -> recheck mission planning
                           -> mission_plan.json -> 2D visualization
```

The browser communicates only with Spring Boot. FastAPI addresses and local
artifact paths are not exposed to the operator-facing page.

## 4. Implemented Features

- Common data structures:
  - `VideoPacket`
  - `TelemetryPacket`
  - `DetectionResult`

- Data source abstractions:
  - `VideoSource`
  - `TelemetrySource`

- Mock data sources:
  - `MockVideoSource`
  - `MockTelemetrySource`

- Smoke target geolocation:
  - `CalculateGroundTarget`
  - Computes a ground target position from UAV GPS, altitude, AGL height, gimbal pitch/roll/yaw, camera horizontal field of view, and detection center pixel.

- Smoke event construction:
  - `SmokeEventBuilder`
  - Converts `DetectionResult + TelemetryPacket` into `SmokeTargetEvent`.

- Recheck waypoint planning:
  - `MissionPlanner`
  - Generates four observation waypoints about 50 meters north, east, south, and west of the smoke target.
  - Current flight altitude is fixed at 120 meters.

- JSON output:
  - `MissionPlanWriter`
  - Writes `mission_plan.json` with the smoke target and mission waypoints.

- Complete offline demo:
  - `smoke_mission_demo`
  - Runs mock telemetry, mock detection, target geolocation, mission planning, and JSON output.

- Python visualization:
  - `python/sim/visualize_mission.py`
  - Reads `mission_plan.json`, converts waypoint latitude/longitude to local East/North meter offsets, and writes `results/mission_plan.png`.

- Automated C++ tests:
  - `target_geolocation_test`
  - `smoke_event_builder_test`
  - `mission_planner_test`
  - `mission_plan_writer_test`

- Real video smoke analysis:
  - Reads MP4 videos frame by frame with OpenCV.
  - Runs Ultralytics YOLO inference on each decodable frame.
  - Writes an annotated MP4, positive-frame detections, summary statistics,
    and first/strongest/last detection keyframes.

- Spring Boot video-management web application:
  - Stores video metadata in MySQL 8.4.
  - Supports upload, list, detail, edit, logical delete, and local file cleanup.
  - Serves MP4 content with HTTP Range support for browser playback.

- Realtime monitoring web application:
  - Generates deterministic simulated UAV position, altitude, heading, speed,
    and gimbal telemetry.
  - Streams telemetry through Server-Sent Events and retains a bounded track.
  - Displays UAV position, track, a fixed fire point, live distance, smoke
    targets, and recheck waypoints.
  - Plays any uploaded video beside the map as a selectable simulated live feed.
  - Uses a replaceable map-provider interface with offline/no-key fallback.

- FastAPI analysis task service:
  - `POST /api/v1/analysis-tasks` creates an asynchronous analysis task.
  - `GET /api/v1/analysis-tasks/{taskId}` returns task status.
  - `GET /api/v1/analysis-tasks/{taskId}/result` returns the completed summary
    and artifact paths.
  - Validates file type, upload size, task state, and output isolation.

## 5. Project Structure

```text
uav_smoke_platform/
  README.md
  AGENTS.md
  cpp/
    dji_adapter/
      CMakeLists.txt
      demos/
        smoke_mission_demo.cpp
      include/uav/
        mission_plan.hpp
        mission_plan_writer.hpp
        mission_planner.hpp
        mock_telemetry_source.hpp
        mock_video_source.hpp
        packets.hpp
        smoke_event.hpp
        smoke_event_builder.hpp
        target_geolocation.hpp
        telemetry_source.hpp
        video_source.hpp
      src/
        mission_plan_writer.cpp
        mission_planner.cpp
        mock_adapter_demo.cpp
        mock_telemetry_source.cpp
        mock_video_source.cpp
        smoke_event_builder.cpp
        target_geolocation.cpp
      tests/
        mission_plan_writer_test.cpp
        mission_planner_test.cpp
        smoke_event_builder_test.cpp
        target_geolocation_test.cpp
      mission_plan.json
  python/
    requirements.txt
    ai_service/
      analyze_video.py
      api.py
      api_config.py
      task_manager.py
    sim/
      visualize_mission.py
    tests/
  web/
    springboot/
      uav-video-platform/
  results/
    api_tasks/
    mission_plan.png
```

Generated build directories such as `build-mingw` are local build outputs.

## 6. Build

Run from the repository root:

```powershell
cd uav_smoke_platform/cpp/dji_adapter
cmake -S . -B build-mingw -G "MinGW Makefiles"
cmake --build build-mingw
```

The commands above build:

- `mock_adapter_demo.exe`
- `smoke_mission_demo.exe`
- `target_geolocation_test.exe`
- `smoke_event_builder_test.exe`
- `mission_planner_test.exe`
- `mission_plan_writer_test.exe`

## 7. Run Tests

Run from `uav_smoke_platform/cpp/dji_adapter`:

```powershell
ctest --test-dir build-mingw --output-on-failure
```

Expected V0.1 result:

```text
100% tests passed, 0 tests failed out of 4
```

## 8. Run Demo

Run from `uav_smoke_platform/cpp/dji_adapter`:

```powershell
.\build-mingw\smoke_mission_demo.exe
```

The demo writes:

```text
mission_plan.json
```

to the current working directory, which should be `uav_smoke_platform/cpp/dji_adapter` when using the command above.

## 9. Visualize Mission

The Python visualization uses the `psdk` conda environment.

Install Python dependencies if needed:

```powershell
conda run -n psdk python -m pip install -r uav_smoke_platform/python/requirements.txt
```

Run from the repository root:

```powershell
conda run -n psdk python uav_smoke_platform/python/sim/visualize_mission.py uav_smoke_platform/cpp/dji_adapter/mission_plan.json
```

The script writes:

```text
uav_smoke_platform/results/mission_plan.png
```

The plot uses the smoke target as the local origin:

```text
East = 0 m
North = 0 m
```

Each waypoint is converted from latitude/longitude into local meter offsets using a WGS84 local approximation. Longitude scaling includes the cosine of the target latitude.

## 10. Output Example

Example `smoke_mission_demo` console output:

```text
Smoke mission demo started.

Telemetry:
- drone latitude: 30
- drone longitude: 120
- altitude / AGL: 100 / 100
- gimbal pitch / roll / yaw: -90 / 0 / 0

Detection:
- confidence: 0.85
- center pixel: 960, 540

Smoke target:
- target latitude: 30
- target longitude: 120
- north offset: 6.12323e-15
- east offset: 0
- horizontal distance: 6.12323e-15

Mission:
- waypoint count: 4

Output:
- mission_plan.json path: mission_plan.json
```

Example JSON shape:

```json
{
  "event_type": "smoke_detected",
  "timestamp_ms": 0,
  "confidence": 0.85,
  "target": {
    "latitude_deg": 30,
    "longitude_deg": 120,
    "altitude_m": 0,
    "north_offset_m": 6.12323399573677e-15,
    "east_offset_m": 0,
    "horizontal_distance_m": 6.12323399573677e-15
  },
  "waypoints": [
    {
      "latitude_deg": 30.0004510500524,
      "longitude_deg": 120,
      "altitude_m": 120,
      "yaw_deg": 180
    }
  ]
}
```

The real V0.1 demo output contains four waypoints.

Example visualization output:

```text
Input JSON: C:\Users\jb\Desktop\Payload-SDK-3.10.0-task\uav_smoke_platform\cpp\dji_adapter\mission_plan.json
Waypoint count: 4
Output image: C:\Users\jb\Desktop\Payload-SDK-3.10.0-task\uav_smoke_platform\results\mission_plan.png
```

## 11. Current Limitations

V0.8 is still a hardware-free validation platform. It intentionally does not
claim to reconnect the full production UAV stack.

Current limitations:

- Analysis task state is in process memory and is not recovered after a FastAPI
  restart. Spring Boot persists submitted task IDs and completed result metadata,
  but an in-progress task lost by FastAPI is marked failed and must be retried.
- Video bytes are transferred from Spring Boot to FastAPI for each analysis
  attempt, so both services temporarily keep a copy of the source video.
- This refactored version does not connect to real DJI PSDK hardware.
- Realtime web telemetry is simulated; it is not yet sourced from a flight
  controller or DJI adapter.
- The default OSM and optional satellite basemaps require internet access. The
  page falls back to a coordinate panel when map resources are unavailable.
- It does not reacquire a real UAV video stream.
- Browser geolocation consumes real YOLO detection boxes, but their synchronized
  telemetry and camera attitude are deterministic replay data rather than real
  flight-controller measurements.
- There is no real flight-controller waypoint mission upload.
- There is no dynamic obstacle avoidance.
- There is no A* or RRT path planning.
- There is no PX4 or Gazebo simulation.
- `MissionPlanner` is only a rule-based recheck waypoint generator.

## 12. V0.5 Web and Analysis Integration

V0.5 delivers the complete operator workflow:

```text
Upload video -> start analysis -> track progress -> review detections
             -> play annotated video -> inspect summary and keyframes
```

Implemented work:

1. Added a separate analysis-attempt table containing
   task ID, status, error message, timestamps, and result metadata.
2. Added a Spring Boot FastAPI client with configurable service URL, timeouts,
   clear error mapping, and no hard-coded environment-specific paths.
3. Added backend endpoints and service methods to start analysis, query status,
   and obtain results without requiring the browser to call FastAPI directly.
4. Extended the video detail page with a start/retry action, progress state,
   failure feedback, smoke summary, keyframes, and annotated-video playback.
5. Added polling with terminal states (`COMPLETED` and `FAILED`) and duplicate
   active-task prevention.
6. Added Spring Boot service/client tests and FastAPI artifact and HTTP Range
   contract tests.
7. Updated deployment and operating documentation for running MySQL, Spring
   Boot, FastAPI, the YOLO model, and result storage together.

V0.5 acceptance criteria:

- An operator can complete the entire analysis workflow from the browser.
- Analysis status and result references survive a Spring Boot restart.
- Failed analysis can be diagnosed and retried without re-uploading the video.
- Existing C++, Python, and Spring Boot automated tests remain passing.
- Offline development remains possible without DJI hardware.

## 13. V0.6 Realtime Monitoring

V0.6 adds a browser monitoring workflow without changing the V0.5 analysis
pipeline:

```text
Simulated UAV -> snapshot API + SSE -> live telemetry panel
                               -> map provider -> UAV + track + targets + route
```

The default provider is MapLibre with OpenStreetMap and requires no API key.
MapTiler satellite imagery is optional. Selecting satellite mode without a key,
or losing access to online map resources, keeps the telemetry page operational
through an explicit fallback. The Google provider is a reserved adapter only.

## 14. V0.7.1 Detection Geolocation Integration

V0.7.1 connects completed YOLO detection frames with video-time synchronized
telemetry for target geolocation and recheck mission generation:

```text
Selected video time -> nearest YOLO detection frame -> replay telemetry sample
                    -> camera ray/ground intersection -> target coordinate
                    -> four recheck waypoints -> live map update
```

The API is available at
`GET /api/videos/{videoId}/geolocation?timeSec={seconds}`. It returns an
explicit `LOCATED`, `NO_DETECTION`, or `GEOMETRY_UNAVAILABLE` status, the source
frame and detection box, synchronized telemetry, target coordinate, and mission
waypoints. Real DJI PSDK and flight-controller integration remains behind the
existing adapters until hardware is available for safe validation.

## 15. V0.8 Immutable Fire Incident Snapshots

V0.8 freezes one explicit `video_analysis_task.id` into a reproducible incident:

```text
completed analysis attempt -> incident case -> evidence + location + waypoints
```

The create request must provide both `videoId` and `analysisTaskId`. Repeating
the request is idempotent, while re-analyzing a video creates a different source
attempt and never mutates an existing incident. Missing evidence or geolocation
freezes the case as `INCOMPLETE` instead of asking a future Agent to infer what
data was available. V0.8 remains model-free and does not dispatch UAV missions.

The frozen contract is documented in
`web/springboot/uav-video-platform/docs/v0.8-fire-incident-contract.md`.
