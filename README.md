# 无人机巡检烟雾证据复核平台

森林防火巡检的视频分析与人工复核平台。上传一段巡检视频，系统按批次跑 YOLO 检测，把有烟雾的帧冻结成事件，再由规则或模型给出解释，最后交给人复核并留档。

浏览器只访问 Java；Python 只被 Java 调用。三个进程各管一段：

| 进程 | 技术栈 | 职责 |
| --- | --- | --- |
| 业务入口 `:8080` | Spring Boot + MySQL 8.4 | 视频、分析批次、冻结事件、运行审计、人工复核 |
| 推理服务 `:8000` | FastAPI + Ultralytics YOLO | 逐帧检测、产物落盘、单事件分析 |
| 页面 | Spring Boot 模板 + 原生 JS | 视频详情、实时监控、事件复核工作台 |

![事件复核工作台](docs/screenshots/review-desktop.png)

## 一条视频走完的流程

```text
上传视频
  -> 启动分析（新建一个 analysisTaskId，即一次独立批次）
  -> Python 逐帧解码 + YOLO 推理
  -> 有检测的帧 + 首帧/最强帧/末帧关键帧 + 标注视频
  -> Java 拉取产物，冻结成事件（绑定那个批次 id）
  -> 规则或模型解释（只读结构化数据，不看原视频）
  -> 人工复核：确认 / 误报 / 存疑，逐次追加，不改历史
```

关键约束是**批次不可变**：重试或重新分析一定新建批次，旧结果留在原地不被覆盖。事件再绑定到某一个明确的批次上，所以任何时候都能回答「这条结论是哪次推理跑出来的、当时用了哪个模型和哪版参数」。

## 功能

**视频与批次**
- 上传、列表、详情、编辑、逻辑删除；MP4 走 HTTP Range，可拖动进度
- 一次分析一个批次，状态为 `COMPLETED` / `PARTIAL_COMPLETED` / `FAILED`
- 分析失败或中途丢失的批次标记为失败，可原地重试，不必重传视频

**检测与证据**
- 逐帧解码推理，记录正检帧、置信度、检测框
- 输出标注视频、汇总统计、首帧/最强帧/末帧关键帧
- 每条证据带来源（哪一帧、哪个批次、哪次运行）

**冻结事件**
- `caseId + snapshotVersion + snapshotHash` 固定一份证据包
- 完整性用 `READY` / `INCOMPLETE` 表示 —— 缺证据就冻结成不完整，不让下游猜
- 事件快照只读，重新分析不会改动已有事件

**实时监控**
- 模拟遥测经 SSE 推送到页面：位置、高度、航向、速度、云台姿态
- 地图默认 MapLibre + OpenStreetMap，无需 Key；卫星图可选 MapTiler
- 可以把已上传的视频当作「模拟实时画面」放在地图旁边播放
- 地图资源不可用时降级为坐标面板，页面仍可用

**目标定位与复查航点**
- `GET /api/videos/{videoId}/geolocation?timeSec=...`
- 取最接近的检测帧，与视频时间同步的回放遥测做相机射线与地面求交
- 返回明确状态：`LOCATED` / `NO_DETECTION` / `GEOMETRY_UNAVAILABLE`
- 定位成功时生成四个复查航点，直接画到地图上

**人工复核**
- 结论三态：`CONFIRMED` / `FALSE_POSITIVE` / `UNCERTAIN`
- 提交携带版本号；版本落后返回 409，前端保留草稿，刷新确认后重提
- 每次复核是追加记录，历史可追溯

## 和真实无人机的关系

这个仓库是从 DJI M350 + Jetson 那套实机流程里抽出来、去掉硬件依赖后的离线版本。相机几何、云台姿态到地面目标的解算、四航点复查规划都沿用原来的做法，但**当前不连真机**：

- 遥测是模拟的，不是飞控数据；页面上的坐标和航点标记为 SIMULATION / UNVERIFIED
- 地图是视频回放的**空间上下文**，不是实时航迹
- 没有飞控航点上传、没有避障、没有 A* / RRT 路径规划
- `cpp/` 是独立的离线定位原型（C++ 实现 + CTest），当前没有接入 Web 调用链

## 目录

```text
cpp/dji_adapter/        离线定位与四航点规划原型（C++，含 4 个 CTest）
python/
  ai_service/           视频分析任务服务（FastAPI）
  app/                  单事件分析助手（可选，端口 8002）
  tests/                Python 测试
web/springboot/
  uav-video-platform/   业务服务（Spring Boot + MySQL）
web/frontend/           Vue 3 组件（可选，证据图表）
configs/                运行配置
docs/                   架构、契约与验证记录
use.md                  完整操作手册（启动、配置、逐项验证）
```

## 本地运行

需要 MySQL 8.4、JDK 26、Maven 3.9、Python 3.9+、Node 22.18+ 或 24.12+。真实推理要 GPU 和 CUDA；没有 GPU 也能跑通链路，只是慢。

模型文件 `models/yolov8s.pt` 不随仓库提供，需自行下载放到 `models/` 下，或用 `SMOKE_MODEL_PATH` 指定路径。

### 一键启动

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

脚本会依次拉起 MySQL（默认 3307）、FastAPI（8000）、Spring Boot（8080），等端口就绪后打开 `http://127.0.0.1:8080`。日志和视频存储在仓库同级目录的 `.runtime/` 下。

前置条件：MySQL 发行版解压在 `.runtime/mysql-dist/`，数据目录在 `.runtime/mysql-data/`，库结构由脚本按 `mysql-8.4-schema.sql` 幂等应用。

停止：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Stop
```

常用参数：`-MySqlPort` `-FastApiPort` `-WebPort` `-DbUsername` `-DbPassword` `-MapStyle` `-MapTilerApiKey` `-NoBrowser` `-EnableFireAgent`。

### 可选的 Vue 前端

`web/frontend` 里另有一份 Vue 3 + TypeScript 的组件（证据图表），不是主界面。要单独调试它：

```powershell
cd web\frontend
npm ci
npm run dev
```

Vite 起在 `:5173`，`/api` 与 `/media` 代理到 `BACKEND_ORIGIN`（默认 `http://127.0.0.1:8089`），需要指到 8080 时设这个环境变量即可。

### 手动启动

三步分别见 `use.md` 的「手动启动 MySQL」「手动启动 FastAPI 分析服务」「手动启动 Spring Boot 网站」。核心是给 Spring Boot 传这几个环境变量：`DB_HOST` `DB_PORT` `DB_USERNAME` `DB_PASSWORD` `SMOKE_ANALYSIS_URL` `APP_STORAGE_VIDEO_ROOT` `MAP_PROVIDER` `MAP_STYLE`。

## 测试

```powershell
# Python
python -m unittest discover -s python\tests -v

# Java
cd web\springboot\uav-video-platform
mvn test

# C++
cmake -G "MinGW Makefiles" -S cpp\dji_adapter -B build\dji_adapter-validation
cmake --build build\dji_adapter-validation
ctest --test-dir build\dji_adapter-validation --output-on-failure
```

最近一次本机回归（2026-10-19）：Python 141 项、Java 81 项、DOM 契约 9 项、C++ 4 项通过。数字随改动变化，最新状态见 [`docs/project-status.md`](docs/project-status.md)。

前端另有 Playwright 浏览器流程用例（桌面 + 手机），跑之前要先起后端：

```powershell
cd web\frontend
npx playwright test
```

## 边界

- 分析批次的状态在 FastAPI 进程内存里，进程重启后未完成的批次会失败，需要重试；Spring Boot 侧保存的批次 id 和已完成结果不受影响
- 每次分析都会把视频字节从 Java 传到 Python，两边各留一份源视频
- 模型输出只是线索，不代表真实火情，也不能作为飞行许可
- 检测分数、证据强度、复查优先级是三件不同的事，都不能叫「火灾概率」
- 事件分析是固定读取六个只读工具，不是自主多智能体；模型只拿结构化数据，不直接看视频

完整契约见 [`docs/project-status.md`](docs/project-status.md) 与
[`docs/trusted-evidence-chain.md`](docs/trusted-evidence-chain.md)。

## 数据与模型

仓库不含烟雾数据集（图像、视频、标注）、模型权重和真实巡检视频。页面截图里的检测框来自一次本地推理，仅作界面说明；地图底图来自 OpenStreetMap。
