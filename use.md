# 无人机巡检烟雾证据复核平台：使用与验证指南

当前为 V0.9 开发版。操作顺序：上传视频 → 完成分析 → 建立冻结事件 → 查看规则/模型报告 → 人工复核。进入 `/incidents` 查看事件；`/monitor` 提供视频回放与模拟遥测。详细能力、历史验收与待补证据见 [项目状态](docs/project-status.md)，近期工作见 [开发计划](docs/ai-fullstack-refocus-plan.md)。下文 V0.8 等章节和已勾选清单保留为历史操作记录。

本文说明如何在 Windows 环境中一键启动 UAV 烟雾分析平台，使用实时监控地图、建立不可变火情事件，并完成 V0.8 的功能验收。既有的视频上传、烟雾分析、地图遥测和目标定位功能仍然保留。

2026-10-19 证据口径更新：新分析区分原始候选、有效证据、被过滤与未检出原始候选；地图优先使用有效证据。标注视频仍保留原始框以便检查，事件与关键帧只采纳有效证据。启动新版时正常应用默认数据库结构；旧事件不回填，重新分析后建立新事件才能看到新版来源。详细定义和隔离数据库验证命令见 [证据来源契约](docs/evidence-provenance.md)。

## Agent 开发版（V0.9 联调中）

真实效果评测入口见 [标注与评测指南](docs/evidence-evaluation.md)：按原视频分组标注，使用已完成任务分别计算原始/有效证据的误报和漏报。当前仅提供空模板与工具，没有虚构评测样本或准确率。

打开 `/incidents` 默认查看待复核事件，“仍不确定”继续保留；已确认和误报可从“全部事件”查看。事件内按“来源 → 回看证据 → 空间参考 → 辅助建议 → 人工结论”操作。冲突后草稿保留，先重新读取前一版本再人工确认；详情和验证边界见 [工作台说明](docs/review-workspace-verification.md)。

模型现在只补充解释和建议；统计、时间、坐标及缺失项由后端生成。页面分别显示事实、模型解释、校验结果和规则降级；缓存记录可回到来源运行，旧报告不覆盖。边界、测试和新版真实模型待验项见 [模型解释协议](docs/model-interpretation.md)。

每个新版分析批次会保存权重 SHA-256、检测器/运行库版本、设备、阈值和阶段耗时；启动脚本支持沿用当前窗口设置的 `SMOKE_MODEL_PATH`。配置与真实短视频验证见 [推理版本与耗时](docs/inference-reproducibility.md)。旧批次不会补填当前模型信息。

推理任务现支持重启后查询已完成结果；正在执行或等待的任务被中断后标为失败，选择重试会建立新批次。默认单任务执行、最多等待 2 个任务，容量满返回 429；调整方法和恢复边界见 [任务容量与恢复](docs/analysis-task-recovery.md)。同一结果目录只运行一个推理服务实例。

可信证据链更新：新分析会展示统一事实、检出/未检出帧、连续性、时空候选及 INSUFFICIENT / WEAK / MODERATE / STRONG 证据强度。强度不是火灾概率；既有历史报告保持原样，请点击“开始分析”生成新版。

事件详情新增“人工复核”：选择结论、填写复核人和依据、勾选人工确认后保存。结论仅追加历史，不修改冻结快照，也不下发任务。首次启动新版必须应用默认幂等数据库结构（不要使用 `-SkipDatabaseSchema`）。本地复核人尚未经过登录身份认证；不要直接作为公网多人审批服务。

详细契约、阈值与验收边界见 `docs/trusted-evidence-chain.md`。

当前新增独立 Agent 服务、事件分析 API 和页面。使用项目现有 Python 3.9 环境：

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform"
& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -m uvicorn app.fire_agent.api:app --app-dir python --host 127.0.0.1 --port 8002
```

访问 `http://127.0.0.1:8002/health`，应返回 `status=UP`、`provider=rules`。默认无需模型密钥。
配置使用当前 PowerShell 环境变量，例如 `$env:FIRE_AGENT_SPRING_URL = "http://127.0.0.1:8080"`。
实施进度与未完成验收见 `docs/agent-development-progress.md`。

Agent 离线测试（不调用付费模型）：

```powershell
& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -B -m unittest discover -s python\tests -p "test_fire_agent*.py" -v
```

12 个可重复运行的合成验收案例：

```powershell
& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -B python\tools\evaluate_fire_agent.py
```

预期输出 `total=12`、`passed=12`、`real_model_evaluated=false`，退出码为 0。
这些检查验证缺失数据、模型故障和结构化引用校验，不代表真实模型分析质量或火情识别准确率。
完整验收状态见 `docs/v0.9-verification.md`。

只读工具固定读取指定事件快照。`FIRE_AGENT_HTTP_TIMEOUT` 默认 10 秒，
`FIRE_AGENT_MAX_RESPONSE_BYTES` 默认 8000000 字节，`FIRE_AGENT_MAX_TOOL_CALLS` 默认每次运行 8 次。
事件、分析批次、版本或哈希不匹配会终止读取；定位缺失按缺项返回。

单 Agent 内核支持规则报告和明确标记的 Mock 测试输出。模型超时、格式错误、证据 ID 不存在或模拟标记错误时，
返回规则基础报告并记录降级原因。无证据时不调用模型；烟雾状态未知不能当作“无烟雾”。
这些能力已有离线测试，完整业务链路仍需按版本验证记录验收。
数据库新增 `fire_agent_run` 与 `fire_agent_tool_call`，下次 `start.ps1` 启动时自动应用幂等结构。
运行记录绑定事件、分析批次、快照版本和哈希；成功或失败终态不能被后来结果覆盖。

### DeepSeek V4.1-Flash 模型配置

官方 API 模型标识为 `deepseek-flash`，使用 Anthropic 兼容协议。
在运行 Agent 的同一个 PowerShell 窗口设置（密钥输入时隐藏，不直接写在命令历史中）：

```powershell
$env:FIRE_AGENT_PROVIDER = "anthropic"
$env:FIRE_AGENT_MODEL_URL = "https://api.deepseek.com/anthropic"
$env:FIRE_AGENT_MODEL = "deepseek-flash"
$env:FIRE_AGENT_ALLOW_REMOTE = "true"
$agentSecret = Read-Host "输入 DeepSeek API Key" -AsSecureString
$env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new("", $agentSecret).Password
Remove-Variable agentSecret
```

`FIRE_AGENT_ALLOW_REMOTE=true` 表示允许发送冻结事件的检测摘要与模拟坐标。
不上传原视频、原始图像或本地视频链接。默认最多输出 3000 Token，每次模型请求 30 秒，暂时性错误最多重试 1 次。
关闭远程调用：`$env:FIRE_AGENT_ALLOW_REMOTE = "false"`。清除本窗口密钥：`Remove-Item Env:DEEPSEEK_API_KEY`。
不要把真实密钥保存到项目文件或 Git。当前配置只作用于本窗口及它随后启动的子进程。
协议与模型说明：https://api-docs.deepseek.com/guides/anthropic_api/ 、https://api-docs.deepseek.com/ 。

### Agent 内部联通配置

合成模型对照测试（使用上面的当前窗口环境变量，不访问真实事件）：

```powershell
& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -B python\tools\verify_fire_agent_provider.py --scenario all --output results\provider-comparison.json
```

默认不加参数只测定位缺失样例；`all` 测完整、定位缺失、航点缺失和无证据四种情况。
输出同时包含规则报告、校验前模型结构化报告、最终采用报告及 Token/耗时。
`ACCEPTED` 表示通过本次结构和引用校验；`REJECTED` 保留被拒绝的模型输出供诊断；
`NOT_CALLED` 表示无证据而未调用模型。`PARTIAL_COMPLETED` 需结合 `degraded` 和错误码判断。
`NO_MODEL_OUTPUT` 表示请求失败或未产生可解析的结构化结果，需查看错误码和 `http_status_codes`。
HTTP 401/403 会停止后续案例，报告同时列出计划案例数和已执行案例数。
任一案例失败时进程退出码为 1；合成报告质量仍需要人工检查。
`results` 由 Git 忽略，脚本会脱敏配置中的密钥和内部令牌，不打印请求头。

Java 与 Python 都需要相同的 `FIRE_AGENT_INTERNAL_TOKEN` 环境变量，用于内部请求鉴权。
设置 `FIRE_AGENT_ENABLED=true` 才允许 Java 创建分析任务；Python 未配置内部令牌时拒绝分析请求。
浏览器使用 `POST /api/fire-incidents/{caseId}/agent-runs` 创建运行，使用同路径 GET 查看历史，
使用 `GET /api/fire-incidents/{caseId}/agent-runs/{runId}` 读取状态与结构化结果。
Java 在 MySQL 保存最终结果，服务重启后将未完成运行标记为失败以便人工重试。
Java 等待 Agent 的完整响应（包括正文）最多 70 秒，正文上限 2 MB；超时会取消请求并保存失败状态，不自动重新触发分析。

### 一键启动并使用智能分析

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform"
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Stop
powershell -ExecutionPolicy Bypass -File .\start.ps1 -EnableFireAgent -NoBrowser
```

该命令启动 MySQL、烟雾分析、火情 Agent（8002）和 Spring Boot，并在子进程之间传递临时内部令牌。
已有 Web/Agent 服务时，先停止再启用，避免复用未启用 Agent 的旧进程。
不设置模型环境变量时使用规则报告。要使用 DeepSeek，先在本窗口完成上面的模型环境变量配置，再启动。
打开火情事件详情的“智能火情分析”，点击“开始分析”；完成后可查看建议、证据、不确定性及历史记录。
点击报告里的证据按钮，回到对应分析批次的视频时间。没有地图的 INCOMPLETE 事件也可以分析。
停止命令仍为 `powershell -ExecutionPolicy Bypass -File .\start.ps1 -Stop`。

分析期间页面使用 `GET /api/fire-incidents/{caseId}/agent-runs/{runId}/stream` 接收 SSE `run` 状态事件；
终态自动断开，网络错误时降级为状态查询。此接口推送运行快照，不是模型逐字输出。
单服务最多 32 个状态连接、单连接约 90 秒；切换历史或离开页面会清理连接。
断线或刷新后以 MySQL 历史为准，连接错误不会触发新的模型分析。

### 分析结果缓存

默认缓存有效期为 600 秒，可在启动前设置 `$env:FIRE_AGENT_CACHE_TTL = "0"` 关闭，或设为其他秒数。
缓存仅在 Agent 进程内保存，最多 128 条、总计 8 MB，重启清空；MySQL 历史不会清空。
先校验快照并调用只读工具，再按事件、批次、哈希、快照版本、Agent/提示词版本、Provider/模型和输入内容隔离缓存。
模型失败后的规则降级结果不缓存；命中时重新校验证据，生成新的审计运行，标明来源运行和本次未调用模型（Token 为 0）。
同时启动的请求不做合并，可能各自调用一次模型；当前服务限制最多 2 次并发分析。

## 1. 环境与目录

项目目录：

```text
J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform
```

运行平台需要：

- MySQL 8.4
- JDK 26
- Maven 3.9
- Python 3.9（`psdk` Conda 环境）
- NVIDIA GPU 和可用的 CUDA 环境
- `models/yolov8s.pt` 模型文件

推荐直接使用项目根目录的 `start.ps1` 一键启动。脚本会自动启动 MySQL、FastAPI 和 Spring Boot，等待服务就绪，并打开网站。

V0.8 的实时飞行数据为模拟数据，不需要连接真实无人机。烟雾检测框来自已完成的 YOLO 视频分析结果，定位时使用与视频时间同步的模拟遥测和相机姿态。普通地图默认使用 MapLibre GL JS 和 OpenStreetMap，无需申请 API Key；卫星地图可选用 MapTiler，需要自行申请 Key。Google 地图只保留接口，当前版本不会调用 Google API 或产生相关费用。

## 2. 一键启动与停止

### 一键启动

打开 PowerShell，执行：

```powershell
cd J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

脚本会自动完成：

1. 启动 `.runtime` 中的 MySQL 8.4，并使用端口 3307。
2. 自动执行幂等数据库结构脚本，创建或补齐 V0.8 火情事件表。
3. 使用 `psdk` Python 环境启动 FastAPI，并使用端口 8000。
4. 查找 Maven、构建 Spring Boot JAR，并使用端口 8080 启动网站。
5. 等待三个服务就绪。
6. 打开 <http://127.0.0.1:8080>。

实时监控页面：

<http://127.0.0.1:8080/monitor>

运行日志保存在：

```text
J:\uav-smoke-platform\uav_smoke_platform\.runtime\logs
```

### 停止全部服务

在上述项目目录中执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Stop
```

如果不希望启动后自动打开浏览器：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -NoBrowser
```

可选参数：

```text
-MySqlPort          MySQL 端口，默认 3307
-FastApiPort        FastAPI 端口，默认 8000
-WebPort            Spring Boot 端口，默认 8080
-DbUsername         MySQL 用户名，默认 root
-DbPassword         MySQL 密码，默认读取 DB_PASSWORD
-PythonExecutable   Python 路径，默认自动查找 psdk 环境
-MavenExecutable    Maven 路径，默认自动查找
-VideoStorageRoot   上传视频存储目录，默认使用 .runtime\storage\videos
-MapProvider        地图提供者：maplibre、google 或 none，默认 maplibre
-MapStyle           地图样式：osm 或 satellite，默认 osm
-MapTilerApiKey     MapTiler Key，仅卫星地图需要
-SkipDatabaseSchema 跳过自动数据库结构更新，仅限外部维护数据库时使用
```

### 2.1 配置环境变量

`start.ps1` 会读取 PowerShell 环境变量。项目不会自动读取 `.env` 文件，因此不要只在项目目录里新建 `.env` 后期待它自动生效。

#### 只在当前 PowerShell 窗口生效

关闭当前 PowerShell 窗口后，这些设置会自动失效：

```powershell
cd J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform

# 卫星地图密钥
$env:MAPTILER_API_KEY = "你的 MapTiler Key"

# 使用卫星地图
$env:MAP_STYLE = "satellite"
$env:MAP_PROVIDER = "maplibre"

# 如果本机 MySQL 设置了密码
$env:DB_PASSWORD = "你的 MySQL 密码"

# 可选：明确指定 Python、Maven 和 GPU
$env:SMOKE_PYTHON = "C:\Users\jb\miniconda3\envs\psdk\python.exe"
$env:MAVEN_CMD = "C:\Users\jb\.m2\wrapper\dists\apache-maven-3.9.16-bin\5grr65jo27hi51sujmtcldfovl\apache-maven-3.9.16\bin\mvn.cmd"
$env:SMOKE_DEVICE = "0"

powershell -ExecutionPolicy Bypass -File .\start.ps1
```

命令行参数的优先级高于同名环境变量。例如以下命令会临时使用普通地图，即使已经设置了 `$env:MAP_STYLE = "satellite"`：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -MapStyle osm
```

#### 永久保存到当前 Windows 用户

以下设置会保存到当前用户环境中。设置后需要关闭并重新打开 PowerShell，再启动平台：

```powershell
[Environment]::SetEnvironmentVariable(
    "MAPTILER_API_KEY",
    "你的 MapTiler Key",
    "User"
)

[Environment]::SetEnvironmentVariable(
    "MAP_STYLE",
    "satellite",
    "User"
)

[Environment]::SetEnvironmentVariable(
    "MAP_PROVIDER",
    "maplibre",
    "User"
)
```

如需永久保存数据库密码或程序路径，使用相同方法：

```powershell
[Environment]::SetEnvironmentVariable("DB_PASSWORD", "你的 MySQL 密码", "User")
[Environment]::SetEnvironmentVariable("SMOKE_PYTHON", "Python完整路径", "User")
[Environment]::SetEnvironmentVariable("MAVEN_CMD", "mvn.cmd完整路径", "User")
```

不建议把 `MAPTILER_API_KEY`、数据库密码等密钥直接写入 `start.ps1`、`application.yml`、Git提交或截图。

#### 查看环境变量是否已经配置

普通变量可以直接查看：

```powershell
$env:MAP_STYLE
$env:MAP_PROVIDER
$env:SMOKE_PYTHON
$env:MAVEN_CMD
```

检查密钥是否存在时，不要把密钥全文打印到共享终端或截图中：

```powershell
if ([string]::IsNullOrWhiteSpace($env:MAPTILER_API_KEY)) {
    "MAPTILER_API_KEY 未配置"
} else {
    "MAPTILER_API_KEY 已配置"
}
```

#### 删除环境变量

删除当前 PowerShell 窗口中的变量：

```powershell
Remove-Item Env:MAPTILER_API_KEY -ErrorAction SilentlyContinue
Remove-Item Env:MAP_STYLE -ErrorAction SilentlyContinue
```

删除永久用户变量：

```powershell
[Environment]::SetEnvironmentVariable("MAPTILER_API_KEY", $null, "User")
[Environment]::SetEnvironmentVariable("MAP_STYLE", $null, "User")
```

环境变量修改后，如果平台已经运行，需要重启服务：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Stop
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

#### 平台支持的主要环境变量

| 环境变量 | 用途 | 默认值或说明 |
|---|---|---|
| `MAPTILER_API_KEY` | MapTiler卫星地图密钥 | 空；为空时卫星图回退OSM |
| `MAP_PROVIDER` | 地图提供者 | `maplibre` |
| `MAP_STYLE` | 地图样式 | `osm`，可设为`satellite` |
| `DB_PASSWORD` | MySQL密码 | 本机验证数据库通常为空 |
| `SMOKE_PYTHON` | Python解释器路径 | 自动查找`psdk`环境 |
| `MAVEN_CMD` | `mvn.cmd`完整路径 | 自动查找Maven缓存 |
| `JAVA_HOME` | JDK目录 | 自动查找Java命令 |
| `UAV_VIDEO_STORAGE_ROOT` | 上传视频存储目录 | `.runtime\storage\videos` |
| `SMOKE_DEVICE` | YOLO推理设备 | `0`；CPU可设置为`cpu` |
| `UAV_CENTER_LATITUDE` | 模拟飞行中心纬度 | `31.2304` |
| `UAV_CENTER_LONGITUDE` | 模拟飞行中心经度 | `121.4737` |
| `MAP_ZOOM` | 地图初始缩放级别 | `15` |
| `TELEMETRY_INTERVAL_MS` | 模拟遥测更新间隔 | `1000`毫秒 |
| `TELEMETRY_MAX_TRACK_POINTS` | 最大轨迹点数 | `600` |
| `CAMERA_HORIZONTAL_FOV_DEG` | 相机水平视场角 | `84.0`度 |
| `GEOLOCATION_DETECTION_WINDOW_SEC` | 视频定位检测时间窗口 | `0.75`秒 |
| `RECHECK_RADIUS_M` | 复查航点半径 | `50.0`米 |
| `RECHECK_ALTITUDE_M` | 复查航点高度 | `65.0`米 |

大多数情况下只需要配置 `MAPTILER_API_KEY`；本地默认MySQL、Python和Maven能够自动识别时，不需要设置其他变量。

一键脚本会统一使用以下稳定目录保存上传视频：

```text
J:\uav-smoke-platform\uav_smoke_platform\.runtime\storage\videos
```

第一次使用 V0.6.3 启动时，脚本会把旧版 Spring Boot 工作目录中的上传视频复制到该目录；原文件会保留。这可以避免升级或从不同目录启动后出现“数据库有视频记录，但播放接口返回 404”。

## 3. 实时地图使用方法

### 3.1 默认免费普通地图

直接执行一键启动命令即可：

```powershell
cd J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

进入“实时监控”后可以看到：

- 蓝色无人机标记及实时航向
- 蓝色历史飞行轨迹
- 红色烟雾目标
- 橙色固定模拟着火点（经纬度不会随时间变化）
- 黄色复查航点和虚线任务路线
- 纬度、经度、高度、速度、航向和云台俯仰角
- 无人机到固定着火点的实时地面距离（不计飞行高度）
- SSE 实时连接状态
- “地图显示”下拉框，可在 OSM、卫星地图、仅坐标和 Google 预留模式之间切换
- 地图右上角的 `+`、`−` 和“定位”按钮，用于缩放和重新跟随无人机

地图切换会立即生效，不需要停止或重新启动服务。其中 Google 选项用于验证预留接口，目前会明确进入坐标面板；卫星地图没有配置 MapTiler Key 时会自动回退到 OSM，并说明原因。

默认启用“跟随无人机”。手动滚轮缩放、双击缩放、触控缩放或拖动地图时，页面会自动关闭跟随，避免每秒一次的遥测定位动画打断用户操作。点击地图右上角“定位”可以重新开启跟随并回到无人机位置。

目标列表中的“识别准确率”以百分比显示。进入视频定位联动后，它来自当前检测框的 YOLO 模型分数，表示模型倾向于把该区域识别为烟雾的程度；它不是人工统计的准确率，也不表示火情严重程度。尚未取得视频检测结果时，页面保留的初始目标仅为地图演示数据。

默认底图需要访问 MapLibre 脚本 CDN 和 OpenStreetMap 在线瓦片。它适合本机开发和功能演示；如果外网不可用，页面会自动进入无地图模式，坐标和遥测数据仍会继续更新。

### 3.2 可选卫星地图

先在 MapTiler 申请 API Key，然后在当前 PowerShell 窗口执行：

```powershell
$env:MAPTILER_API_KEY = "你的 MapTiler Key"
powershell -ExecutionPolicy Bypass -File .\start.ps1 -MapStyle satellite
```

如果没有设置 Key，系统不会报错退出，而是显示提示并自动回退到 OpenStreetMap 普通地图。MapTiler 的免费额度和使用范围以其账户页面的当前条款为准，正式部署前应设置 Key 的来源限制。

### 3.3 无地图与 Google 预留接口

完全禁用在线地图，只查看坐标和遥测：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -MapProvider none
```

验证 Google 预留适配器：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -MapProvider google
```

Google 模式目前会明确显示“接口已保留”，并回退到坐标面板。后续接入时只需新增 Google 地图提供者实现，不需要修改遥测接口和页面业务数据结构。

### 3.4 实时数据接口验证

查看当前完整快照：

```powershell
curl.exe http://127.0.0.1:8080/api/telemetry/snapshot
```

持续查看 SSE 数据流，确认 `sequence`、经纬度和飞行参数不断变化：

```powershell
curl.exe -N http://127.0.0.1:8080/api/telemetry/stream
```

查看实际生效的地图模式：

```powershell
curl.exe http://127.0.0.1:8080/api/map/config
```

### 3.5 地图与上传视频同屏模拟实时传输

实时监控页会同时显示地图和“模拟实时视频”播放器。播放器会自动读取视频库中所有状态正常的上传视频；当前已有三条视频时，下拉框会显示“视频源 1、视频源 2、视频源 3”，每一条都可以单独切换和播放。

使用步骤：

1. 先在“上传视频”页面上传需要演示的 MP4；已经上传的视频不需要重复上传。
2. 打开 <http://127.0.0.1:8080/monitor>。
3. 在“选择上传的视频源”下拉框中选择任意一条视频。
4. 页面会从一个随系统时间推进的位置开始静音播放，并循环播放，以模拟无人机实时回传画面。
5. 可以暂停或拖动进度条查看历史画面；点击“回到实时”会重新定位到当前模拟直播位置并继续播放。
6. 同时观察地图上的无人机轨迹、固定着火点和“无人机距火点（地面）”，确认视频播放期间遥测仍持续更新。

浏览器通常只允许网页自动静音播放，所以播放器默认静音；需要声音时可在播放器控制条中手动取消静音。本功能使用已上传的本地视频模拟实时视频流，不代表当前已经接入无人机 RTSP/RTMP/WebRTC 图传。后续接入真实图传时可以保留同一播放器区域并替换视频源适配器。

固定模拟着火点由遥测快照接口的 `firePoint` 字段提供。它的经纬度始终不变；无人机经纬度继续移动，页面使用两组坐标计算并显示实时距离。

### 3.6 视频检测与目标定位联动

V0.7.1 会把播放器当前时间与该视频已完成的 YOLO 分析结果对齐。当当前时间附近存在烟雾检测框时，系统会同步取得同一视频时刻的模拟无人机位置、航向和云台俯仰角，计算目标经纬度，并在地图上更新烟雾目标和四个复查航点。

使用步骤：

1. 确认所选视频已经完成烟雾分析；没有完成分析的视频会显示“等待分析结果”。
2. 打开实时监控页并选择一个视频源。
3. 播放或拖动到有烟雾的画面，查看右侧“视频定位联动”卡片。
4. 定位成功时，卡片显示视频时间、检测帧、识别准确率、同步遥测坐标、目标坐标和固定着火点偏差。
5. 地图上的红色目标与黄色复查航点会切换为本次计算结果。
6. 当前画面附近没有检测框时会显示“当前时刻未检测到烟雾”，最近一次有效定位仍保留在地图上，避免画面闪烁。

直接验证接口时，先从视频库或 `/api/videos` 取得视频 ID，再执行：

```powershell
$videoId = 1
curl.exe "http://127.0.0.1:8080/api/videos/$videoId/geolocation?timeSec=3.4"
```

通过标准：响应中的 `status` 为 `LOCATED` 时，`detected` 和 `geolocated` 为 `true`，并包含 `frameId`、`detectionBox`、`telemetry`、`target` 和 4 个 `missionWaypoints`。`NO_DETECTION` 表示该视频时刻附近没有检测框，不是系统故障。

当前定位用于无硬件演示：检测框是实际 YOLO 结果，但遥测、云台姿态和固定着火点是模拟数据，因此“固定着火点偏差”只用于验证计算链路，不代表真实测量误差。

### 3.7 建立和验证不可变火情事件

V0.8 可以把一个明确的分析批次冻结为火情事件快照。事件包含分析统计、逐帧检测证据、同步遥测、目标位置和复查航点；重新分析同一个视频不会修改已经创建的事件。

操作步骤：

1. 打开视频库，进入一个已经完成分析的视频。
2. 在烟雾分析结果下方点击“建立火情事件”。
3. 系统冻结当前页面显示的 `analysisTaskId`，完成后自动进入事件详情页。
4. 检查事件状态：数据完整时为 `READY`；定位或证据缺失时为 `INCOMPLETE`。
5. 点击任意检测证据，确认页面返回对应分析批次并定位到标注视频的原时间。
6. 在“位置与复查航点”中检查无人机位置、疑似目标和四个复查航点。
7. 打开 <http://127.0.0.1:8080/incidents> 查看全部历史事件。

也可以通过接口建立事件。先从视频分析接口取得明确的批次 ID：

```powershell
$videoId = "替换为视频ID"
$analysis = Invoke-RestMethod "http://127.0.0.1:8080/api/videos/$videoId/analysis"
$attemptId = $analysis.data.attemptId

$body = @{
    videoId = $videoId
    analysisTaskId = $attemptId
} | ConvertTo-Json

$incident = Invoke-RestMethod `
    -Method Post `
    -ContentType "application/json" `
    -Body $body `
    "http://127.0.0.1:8080/api/fire-incidents"

$caseId = $incident.data.id
Invoke-RestMethod "http://127.0.0.1:8080/api/fire-incidents/$caseId"
```

重复提交相同的 `analysisTaskId` 会返回同一个事件，不会重复创建。验证不可变性时：

1. 记录事件的 `snapshotHash` 和 `analysisTaskId`。
2. 重新分析原视频，产生新的分析批次。
3. 再次查询旧事件。
4. 确认旧事件的 `analysisTaskId`、证据和 `snapshotHash` 没有变化。
5. 使用新分析批次可以创建另一个新事件。

已完成视频的重新分析入口（会重新运行 YOLO，消耗本机算力并产生新的分析产物）：

```powershell
$videoId = "2091450657130004481" # 换成要验收的视频 ID
$analysisUrl = "http://127.0.0.1:8080/api/videos/$videoId/analysis"
$previous = (Invoke-RestMethod $analysisUrl).data
if ($previous.status -ne "COMPLETED") { throw "请先等待分析完成，失败任务请使用重试" }
$newAnalysis = (Invoke-RestMethod -Method Post "$analysisUrl/reanalyze?expectedAttempt=$($previous.attemptId)").data
$newAnalysis | Select-Object attemptId, taskId, status
# 重复执行这一行查询进度，直到 COMPLETED 或 FAILED；不要重复 POST。
(Invoke-RestMethod "$analysisUrl`?attempt=$($newAnalysis.attemptId)").data
```

`expectedAttempt` 必须是当前最新且已完成的批次，防止旧页面或重复提交创建多次分析。
失败重试仍使用原来的 `/retry`；`/reanalyze` 不覆盖旧批次、旧产物或已冻结事件。
完成后用新的 `attemptId` 作为 `analysisTaskId` 建立新事件。此步骤暂通过 API 操作，未新增页面按钮。

事件详情接口：

```text
GET /api/fire-incidents
GET /api/fire-incidents/{caseId}
GET /api/fire-incidents/{caseId}/evidence
GET /api/fire-incidents/{caseId}/location
GET /api/fire-incidents/{caseId}/waypoints
```

当前事件只是不可变数据快照，不包含大模型分析，也不会向无人机下发复查任务。

以下第 4～6 节是单独启动各服务的备用方法，主要用于故障排查。

## 4. 手动启动 MySQL

打开第一个 PowerShell 窗口，执行：

```powershell
$projectRoot = "J:\uav-smoke-platform\uav_smoke_platform"
$mysqlBase = "$projectRoot\.runtime\mysql-dist\mysql-8.4.11-winx64"

& "$mysqlBase\bin\mysqld.exe" `
  --no-defaults `
  "--basedir=$mysqlBase" `
  "--datadir=$projectRoot\.runtime\mysql-data" `
  --port=3307 `
  --bind-address=127.0.0.1 `
  --console
```

控制台出现 `ready for connections` 表示启动成功。

当前 `.runtime/mysql-data` 是本机临时验证数据库，`root` 用户为空密码。该配置只能用于本机开发验证，不能用于生产环境。

## 5. 手动启动 FastAPI 分析服务

打开第二个 PowerShell 窗口，执行：

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform"

$env:SMOKE_MODEL_PATH = "models/yolov8s.pt"
$env:SMOKE_DEVICE = "0"

& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -m uvicorn `
  ai_service.api:app `
  --app-dir python `
  --host 127.0.0.1 `
  --port 8000
```

启动后访问：

<http://127.0.0.1:8000/docs>

能够看到 FastAPI 接口文档表示分析服务正常。

## 6. 手动启动 Spring Boot 网站

打开第三个 PowerShell 窗口，执行：

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform\web\springboot\uav-video-platform"

$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "3307"
$env:DB_USERNAME = "root"
$env:SMOKE_ANALYSIS_URL = "http://127.0.0.1:8000"
$env:APP_STORAGE_VIDEO_ROOT = "J:\uav-smoke-platform\uav_smoke_platform\.runtime\storage\videos"

$maven = "C:\Users\jb\.m2\wrapper\dists\apache-maven-3.9.16-bin\5grr65jo27hi51sujmtcldfovl\apache-maven-3.9.16\bin\mvn.cmd"

& $maven `
  "-Dspring-boot.run.arguments=--spring.datasource.password=" `
  spring-boot:run
```

控制台出现 `Started UavVideoPlatformApplication` 后访问：

<http://localhost:8080>

如果使用的 MySQL 已设置密码，请改为设置环境变量：

```powershell
$env:DB_PASSWORD = "你的 MySQL 密码"
& $maven spring-boot:run
```

## 7. 正常分析流程

本地测试视频位于：

```text
J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform\data\videos
```

建议先使用较小的 `16.mp4` 快速验证页面流程，最后使用 `11.mp4` 完成真实烟雾分析验收。

操作步骤：

1. 打开 <http://localhost:8080>。
2. 进入上传页面，选择 MP4 视频并填写标题。
3. 上传成功后进入视频详情页。
4. 点击“开始分析”。
5. 等待状态依次变为 `PENDING`、`RUNNING`、`COMPLETED`。
6. 检查烟雾统计、关键帧和标注视频是否正常显示。
7. 在单张关键帧预览下点击“首次检测”“最高置信度”“最后检测”，确认预览图会切换，标注视频会滚动到视野中并定位到对应时间。
8. 播放标注视频，确认能够播放、暂停和拖动进度条。
9. 刷新详情页，确认分析结果仍然存在。

完成分析后，页面应显示：

- 是否检测到烟雾
- 视频帧数和时长
- 阳性帧数和阳性帧比例
- 首次及最后检测时间
- 最大及平均置信度
- 首次、最大置信度和最后检测关键帧
- 带检测框的标注视频

`11.mp4` 已有验收结果可供大致对照：

```text
视频时长          约 243.7 秒
阳性帧数          约 2273
阳性帧比例        约 31.09%
首次检测时间      约 3.37 秒
最大置信度        约 0.937
```

在 RTX 4070 Laptop GPU 上，`11.mp4` 的完整推理通常需要约 5 分钟。

## 8. 失败与重试验证

1. 上传一个新视频。
2. 在 FastAPI 窗口按 `Ctrl+C` 停止分析服务。
3. 在视频详情页点击“开始分析”。
4. 确认页面显示 `FAILED`，并出现类似“无法连接烟雾分析服务”的错误信息。
5. 按照第 5 节的命令重新启动 FastAPI。
6. 返回详情页点击“重试分析”。
7. 确认不需要重新上传视频，任务即可进入 `PENDING`、`RUNNING` 并最终变为 `COMPLETED`。

## 9. 重启恢复验证

在一个视频分析完成后执行以下检查：

1. 在 Spring Boot 窗口按 `Ctrl+C` 停止网站。
2. 按照第 6 节的命令重新启动 Spring Boot。
3. 打开原视频详情页。
4. 确认分析状态、统计、关键帧和标注视频仍然存在。
5. 停止并重新启动 FastAPI。
6. 再次打开原详情页，确认已经完成的标注视频仍能播放。

这说明分析记录保存在 MySQL 中，分析产物保存在磁盘中，不依赖 Spring Boot 或 FastAPI 的进程内存。

## 10. HTTP Range 验证

从视频详情页地址中取得视频 ID，然后执行：

```powershell
$videoId = "替换为视频ID"

curl.exe -s -D - -o NUL `
  -H "Range: bytes=0-1023" `
  "http://localhost:8080/media/videos/$videoId/analysis/annotated"
```

通过标准：

```text
HTTP 206
Content-Type: video/mp4
Content-Length: 1024
Content-Range: bytes 0-1023/文件总大小
Accept-Ranges: bytes
```

HTTP Range 正常只是传输层验收，仍需在浏览器中实际播放并拖动视频，以确认浏览器能够解码 H.264 视频。

## 11. 自动化测试

### 11.1 Python 测试

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform"

& "C:\Users\jb\miniconda3\envs\psdk\python.exe" `
  -m unittest discover -s python\tests -v
```

通过标准：16 个测试全部通过并显示 `OK`。

### 11.2 Spring Boot 测试

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform\web\springboot\uav-video-platform"

$maven = "C:\Users\jb\.m2\wrapper\dists\apache-maven-3.9.16-bin\5grr65jo27hi51sujmtcldfovl\apache-maven-3.9.16\bin\mvn.cmd"

& $maven test
```

通过标准：40 个测试全部通过并显示 `BUILD SUCCESS`。

### 11.3 C++ 测试

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform"

cmake -G "MinGW Makefiles" `
  -S cpp\dji_adapter `
  -B build\dji_adapter-validation

cmake --build build\dji_adapter-validation

ctest `
  --test-dir build\dji_adapter-validation `
  --output-on-failure
```

通过标准：4 个测试全部通过，显示 `100% tests passed`。

### 11.4 浏览器脚本语法检查

```powershell
Set-Location "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform"

node --check `
  web\springboot\uav-video-platform\src\main\resources\static\js\video-detail.js

node --check `
  web\springboot\uav-video-platform\src\main\resources\static\js\live-monitor.js

node --check `
  web\springboot\uav-video-platform\src\main\resources\static\js\incident-detail.js
```

命令无输出且退出码为 0 表示通过。

## 12. V0.8 验收清单

- [x] 一键启动自动应用 V0.8 幂等数据库结构
- [x] 已完成分析的视频可以建立火情事件
- [x] 事件明确绑定创建时的 `analysisTaskId`
- [x] 重复提交同一分析批次返回同一个事件
- [x] 事件详情显示检测证据、遥测、目标位置和复查航点
- [x] 点击检测证据可以回到指定分析批次的视频原时间
- [x] 重新分析视频不会改变旧事件内容和 `snapshotHash`
- [x] 使用新分析批次可以建立新事件
- [x] 缺少定位或证据时事件冻结为 `INCOMPLETE`
- [x] 页面明确标记模拟数据和任务未下发
- [x] 火情事件列表可以查看历史冻结事件
- [x] 所有 Spring Boot 测试和三个 JavaScript 语法检查通过

V0.7.1 回归检查：

- [x] 一键启动后首页、实时监控、视频库和 FastAPI 均可访问
- [x] 实时监控页显示“实时连接”和“模拟数据”
- [x] 无人机位置、轨迹点数量及遥测数值持续变化
- [x] 地图显示 2 个疑似烟雾目标、4 个复查航点和任务路线
- [x] 地图显示橙色固定着火点，刷新和持续运行后其经纬度不变
- [x] “无人机距火点（地面）”随无人机移动持续变化
- [x] 关闭“跟随无人机”后可以自由拖动地图
- [x] 页面内可以切换 OSM、卫星地图、仅坐标和 Google 预留模式
- [x] 不配置 MapTiler Key 并选择卫星图时自动回退 OSM
- [x] 使用 `-MapProvider none` 时坐标与遥测仍正常更新
- [x] 使用 `-MapProvider google` 时显示预留接口提示且页面不报错
- [x] SSE 接口持续输出递增的 `sequence`
- [x] 地图和模拟实时视频在同一个监控页面显示
- [x] 地图和视频卡片等高显示，地图下方没有大块空白
- [x] 桌面端右侧信息栏文字不拥挤，中等屏幕自动变为两列信息卡
- [x] 视频源下拉框能列出并播放全部三条已上传视频
- [x] 暂停或拖动视频后，“回到实时”可以恢复模拟直播位置
- [x] 已完成分析的视频在有检测框的时刻显示 `LOCATED`
- [x] “视频定位联动”显示检测帧、识别准确率、同步遥测和目标坐标
- [x] 定位成功后地图目标和 4 个复查航点随当前视频检测结果更新
- [x] 无检测框的时刻显示明确提示，并保留最近一次有效定位
- [x] 定位接口返回检测框、同步遥测、目标坐标和 4 个复查航点
- [x] Spring Boot 40 个测试和三个 JavaScript 语法检查通过

V0.5 回归检查：

- [x] MySQL、FastAPI 和 Spring Boot 均可正常启动
- [x] 浏览器可以上传并管理视频
- [x] 分析状态可以从 `PENDING` 进入 `RUNNING` 和 `COMPLETED`
- [x] 页面可以显示分析统计和关键帧
- [x] 标注视频可以播放并拖动进度条
- [x] 刷新页面后分析结果仍然存在
- [x] Spring Boot 重启后分析结果仍然存在
- [x] FastAPI 停止时页面显示明确失败信息
- [x] FastAPI 恢复后可以直接重试，不需要重新上传
- [x] 标注视频代理返回 HTTP 206 Range 响应
- [x] Python、Spring Boot、C++ 和 JavaScript 检查全部通过
- [x] 已保存运行中、完成、失败重试和标注视频的验收截图

已有的详细验证记录位于：

```text
web/springboot/uav-video-platform/docs/v0.5-verification.md
```
