# 后端事实与模型解释：P3 协议

更新：2026-10-19。代码、离线协议及 DOM 契约已测试；新版真实模型对照和人工增益认可尚未执行。

## 谁负责什么

| 展示/审计部分 | 现有 API trace 路径 | 唯一来源 |
|---|---|---|
| backendFacts | input_json.summary.fact_snapshot | 冻结事件，经确定性代码计算 |
| modelInterpretation | model_interpretation | 模型结构化解释原文，通过或拒绝都不静默改写 |
| validationResult | validation_result | 后端的结构、身份、引用和有限安全规则 |
| adoptedReport | output_json | 后端事实报告，加通过校验的建议、不确定性、安全说明 |

保持现有 trace/output_json API，避免另建重复接口。report_version=incident-report-v2，prompt_version=incident-v0.9.8，agent_version=incident-agent-v0.9.5。提示词及 Agent 版本参与缓存键。

后端独占统计、均值、时间、坐标、航点、缺失数据、证据强度和证据事实。模型不能输出或覆盖这些字段。当前流程是代码固定读取六个只读工具，不是模型自主选择工具。

## 模型只返回解释性增量

IncidentInterpretation 包含 case_id、snapshot_hash、simulation、requires_human_review=true，以及：

- interpretation_summary：证据局限与人工需要查看的内容。
- evidence_explanations：只能引用本次详细 evidence 集合中的编号；正文不写数字或复述统计。
- priority：复查建议，不是火灾等级；弱证据不能提升到 MEDIUM/HIGH。
- uncertainties、recommended_actions、safety_notes：补充说明，不删改规则边界和后端缺失项。

模型只收到有界的结构化输入，不直接看视频。Provider 移除视频 URL 和检测框，候选详情最多八项；媒体仍由本机操作员回看。未获授权不得外发其他事件。不要把模型对画面的猜测作为视觉观测。

Anthropic Messages 工具名仍为 submit_incident_analysis，但其 schema 改为小型增量。旧 ProviderResult.output 仅作为既有模拟/历史兼容通道；真实 Anthropic Provider 使用 interpretation，不再要求模型复述整套事实。

## 通过、拒绝和缓存

1. 无有效证据：不调用模型，生成规则报告，校验状态 NOT_CALLED。
2. 有解释：先严格 Pydantic 校验，再核对事件/哈希/模拟标记、引用唯一性和白名单。
3. 限制模型新增数字、确认火灾、任务执行、趋势或立即自动行动等表述；模拟摘要和建议必须保留模拟提示。
4. 合法增量：ACCEPTED；事实保持原值，模型摘要和证据解读单独显示。保留人工复核要求。
5. 语义不合规：REJECTED；已结构化的模型原文保留审计，正文仍采用规则报告。格式错误不保存任意 HTTP 响应正文。
6. 超时/网络异常：NO_MODEL_OUTPUT；降级原因使用固定错误码，不存任意异常或认证信息。
7. 缓存命中：REUSED；复用已校验的采用报告，本次模型 Token 为零；解释原文查看 cache_source_run_id 对应的来源运行，不伪装成本次新生成。

规则是有限检查，不是消除所有幻觉的证明。定性错误、同义改写和错误补采建议仍需人工识别；模型功能保持可选。规则模式与无地图状态不应阻止证据回看或人工复核。

## 验证

在产品目录使用已安装的 Python 和 Node：

```powershell
python -B -m unittest discover -s python/tests -q
python -B python/tools/evaluate_fire_agent.py
node --test web/springboot/uav-video-platform/src/test/js/fire-agent.test.cjs
```

本日 Python 132 项、Java 75 项、DOM 契约 4 项、离线安全案例 12/12 通过。专项先发现“已用模型但仍标为未调用”的来源错误，修复后通过。DOM 测试使用最小模拟节点，不等于真实浏览器视觉验收。真实模型未调用，不填写采用率、增益率或 Token 节约百分比。

真实联调继续使用 [诊断工具](../python/tools/verify_fire_agent_provider.py)，需在同一启动窗口安全配置密钥；先运行合成场景，再按已授权冻结身份进行事件对照。工具新增 model_interpretation_before_grounding 与 validation_result，保留 rules_report、adopted_report、延迟和 Token。使用方法及历史失败见 [V0.9 验收](v0.9-verification.md)。

人工至少填写：有用新增内容、无依据推断、引用与回看是否相符、模拟/缺失边界、是否认可净增益。明确保留“没有增益”案例；收到 HTTP 200 或通过 schema 都不算价值验收。
