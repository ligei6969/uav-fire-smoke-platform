# P5：人工标注、原始检测与有效证据评测

更新：2026-10-19。工具已实现；尚无本轮人工标注集，未报告真实准确率或过滤效果。

## 标注准备

复制 [空数据集模板](../configs/evaluation/dataset.template.json) 到本地 `results/evaluation/`，不要填写虚构结果。至少 30 个非重叠片段，记录独立源视频数量；按原视频分配 TUNE 或 TEST，同一视频不能同时调参与测试，也不能通过改文件名重复计数。

源视频格式（示意，需替换为真实文件哈希与已确认的使用说明）：

```json
{
  "source_id": "video-A",
  "sha256": "原视频实际SHA256小写六十四位",
  "split": "TEST",
  "permission_note": "记录来源、允许的使用范围及确认依据"
}
```

片段格式：

```json
{
  "clip_id": "A-smoke-01",
  "source_id": "video-A",
  "start_sec": 10.0,
  "end_sec": 20.0,
  "label": "SMOKE",
  "smoke_onset_sec": 12.0,
  "tags": ["smoke", "camera_motion"],
  "reviewer": "填写实际标注人",
  "annotation_note": "记录人工观察依据、画质局限及是否截断了事件"
}
```

sources/clips 分别放入对应数组。以上仅说明结构，不是已验收样本。

- SMOKE / NO_SMOKE 表示画面是否有可见烟雾，不是现场火灾确认；无法判断的片段先人工复查，不强行标为负例。
- 时间按完整原视频、半开区间 `[start_sec,end_sec)` 标注。正片段必须人工标出可见烟雾起点，负片段 onset 为 null。
- 一个正片段代表一个标注事件，不把同一个连续事件切成多段冒充多个独立事件；重叠片段拒绝。
- tags 可选 smoke、clear、cloud、fog、reflection、blur、camera_motion。测试集同时包含正负例、至少一种困难负例和画质/运动挑战；记录各类数量及来源数量。
- 数据集 `synthetic=true` 永远不能被标为真实评测就绪。`real_dataset_ready` 只检查格式与覆盖条件，不验证用户声明的权限或标注正确性，也不证明样本有代表性。

## 使用完成批次作为预测输入

复制 [预测模板](../configs/evaluation/predictions.template.json)。每个已标注源视频都要对应一个完整原视频的完成任务目录：

```json
{
  "schema_version": 1,
  "tasks": {
    "video-A": {"task_dir": "../../analysis/该视频完成任务的UUID目录"}
  }
}
```

路径相对预测映射文件；也可用绝对本机路径。不发送网络请求、不重新推理、不访问数据库。目录必须有 task.json、video_summary.json 和 detection_results.json。

工具核对任务 COMPLETED、上传内容哈希等于标注源视频哈希、保存摘要一致、有效帧为原始帧子集、时间与帧/FPS 一致、原始/有效/过滤/未检出计数一致，以及推理版本信息。每次报告只使用同一权重/阈值/过滤器/运行时配置，混合配置拒绝；不同版本分别评测，使用相同标注清单哈希比较。

没有任务日志或新推理版本的旧产物不会被默认为可信新评测数据；先保留旧历史，再显式重分析。缺预测或分析覆盖不足报错，不能把它们当未检出。报告保存任务 ID、输入/产物哈希和版本参数；这不是对人工篡改本机文件的签名认证。

## 命令

在产品根目录，用实际已配置的 Python：

```powershell
python -B python/tools/evaluate_evidence.py --manifest configs/evaluation/dataset.template.json --validate-only
```

空模板只验证格式，不计算性能，并以退出码 2 提醒数据集未就绪；不是“通过真实评测”。开发时可加 `--allow-incomplete` 改变退出码，报告的未就绪标记不会被修改。

填完本地标注和预测映射后：

```powershell
python -B python/tools/evaluate_evidence.py --manifest results/evaluation/dataset-v1.json --predictions results/evaluation/predictions-v1.json --output results/evaluation/report-v1.json
```

报告只新建，拒绝覆盖已有文件。人工纠正标注应递增数据集版本并生成新报告；同名拒绝，不能静默覆盖历史。

## 指标定义

TUNE 与保留 TEST 分开统计，不合并为漂亮总分：

| 指标 | 定义 |
|---|---|
| 片段误报率 | FP / (FP + TN) |
| 片段漏报率 | FN / (TP + FN) |
| 片段召回 | TP / (TP + FN)，片段内任一候选视为命中 |
| 事件召回 | 人工起点之后有检出/正片段数；起点之前的候选不算事件命中 |
| 首次检出延迟 | 首个人工起点后的检出时刻减起点；漏检保持 null，不填零 |

原始检测与有效证据分别给出分子、分母、错误片段 ID 和预测时间；报告 false_positives、false_negatives、missed_events 的过滤后减过滤前变化。检测到事件的平均延迟必须连同 delay_sample_count、漏检事件数一起读，避免幸存者偏差。零分母为 null，不能解释为 0% 或 100%。

这不是 mAP、像素分割精度、校准火灾概率或实机定位精度评测。小样本对比不代表泛化能力。

## 实测边界

本日 Windows Python 3.9.25 全量 141 项通过；新增 9 项评测契约在 Ubuntu 24.04 / WSL2 Linux 6.6.87.2 / Python 3.12.3 也实际通过。合成测试明确覆盖“误报减少但漏报增加”、空数据/零分母、起点前误命中、时间边界、源视频泄漏、预测缺失、版本混用和报告覆盖保护。

这证明计算与输入保护可在上述两环境运行，不代表已完成真实数据评测、Linux 全服务部署或 CPU/GPU 干净环境复现。下一验收需要用户提供允许使用的人工标注清单和对应完成批次。
