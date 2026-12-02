# 检测与有效证据来源契约

版本：evidence provenance v1；2026-10-19。当前实现见 [共享样例](../configs/contracts/evidence-v1.json)。

## 定义

推理保留原始 detections 和过滤后 evidence_detections。视频摘要、关键帧、事件和地图默认使用后者；旧产物没有该字段时，地图标记 LEGACY_RAW。

一帧至少保留一个框便计入有效证据，不重复按框计数：

- rawDetectionFrameCount = acceptedEvidenceFrameCount + suppressedDetectionFrameCount。
- frameCount = rawDetectionFrameCount + noRawDetectionFrameCount。
- positiveFrameCount 是 acceptedEvidenceFrameCount 的兼容别名。
- meanConfidence 采用有效证据帧内所有框的平均值；冻结证据每帧只保留最强框，不能从它重算均值。
- confidenceBasis 固定 ACCEPTED_ALL_BOXES；filterVersion 来自实际过滤器。
- 时间线的首末跨度不代表连续检出时长；候选片段中的缺证据帧不能称为未检出原始候选。

标注视频仍保留原始候选框以便人工检查；关键帧及事件只采纳有效证据，因此标注框和事件数量可能不同。

## 传递和历史兼容

推理摘要 evidence_provenance → HTTP videoSummary.evidenceProvenance → 分析批次 JSON 列 → 冻结事件 JSON 列 → Agent fact_snapshot。

新增列只做兼容升级，不给旧记录反向填充。新来源事件采用 snapshotVersion=2，哈希覆盖来源 JSON。版本 1 哈希算法保持原样，旧响应省略空来源字段，旧运行结果不修改。重复创建旧事件仍返回同一个 caseId/hash。

旧批次没有来源时：confidence_basis/filter_version 为 LEGACY_UNKNOWN，原始候选、被过滤、未检出原始候选为 null；仅能确定总帧数减证据帧数，不将其冒充阴性检测数。派生事实升级至 fire-facts-v2，新提示词和 Agent 版本隔离旧缓存。

P2 已在可选 inference 字段增加权重哈希、设备与参数及耗时，见 [推理版本记录](inference-reproducibility.md)。缺少来源信息的旧批次仍不会被自动标成使用当前模型或过滤器。

## 操作与验证

正常运行 start.ps1 会先应用幂等结构；首次使用这版不要跳过数据库结构更新。已有事件仍读原快照；重新分析视频、建立新事件后才会获得新来源统计。

PowerShell（在产品根目录）：

~~~powershell
& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -B -m unittest discover -s python/tests -q
& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -B python/tools/verify_evidence_schema.py --mysql-bin "J:\uav-smoke-platform\uav_smoke_platform\.runtime\mysql-dist\mysql-8.4.11-winx64\bin"
~~~

第二个命令会创建独立临时 MySQL，随机本地端口，测试旧表升级两次、旧快照不变及新 JSON 读写，结束后清理自己的测试目录。不会连接现有业务数据库。MySQL 路径按本机安装调整。

Java 与 Python 读取同一个共享样例，覆盖 20 总帧、10 原始候选、6 有效、4 被过滤、10 未检出原始候选，以及多框均值。另有全被过滤、非法帧集合、来源计数矛盾、旧接口省略来源和旧事件幂等读取等测试。
