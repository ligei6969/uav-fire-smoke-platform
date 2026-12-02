# 推理版本与阶段耗时

新批次在 evidenceProvenance.inference 保存实际执行信息，并经现有来源 JSON 随批次与事件冻结：

- 权重 SHA-256，推理实现版本和真实导入的检测器版本。
- Python、Torch、OpenCV 版本；模型实际类别名。
- 请求设备、实际设备与置信度阈值。
- model_hash、model_load、decode、inference、render、quality、transcode、filter、keyframes、total_processing，单位毫秒。

加载前后检查权重哈希一致，过程中更换文件会失败并要求新建批次。历史无此信息的批次继续保持未知，不补写当前版本。模型版本比较时使用不同权重文件，保留旧文件；哈希记录不会替代权重归档。

total_processing 截止写最终 JSON 之前，包含首次库导入等初始化；各阶段之和不保证等于总值。它不是端到端请求延迟，也不是 GPU 的精准逐 kernel 计时。未记录的显存/CPU 内存及长视频吞吐仍需专项评测。

PowerShell 在启动服务的同一窗口配置：

~~~powershell
$env:SMOKE_MODEL_PATH = "J:\uav-smoke-platform\uav_smoke_platform\uav_smoke_platform\models\yolov8s.pt"
$env:SMOKE_DEVICE = "cpu"
$env:SMOKE_CONFIDENCE = "0.25"
powershell -ExecutionPolicy Bypass -File .\start.ps1 -EnableFireAgent -NoBrowser
~~~

start.ps1 尊重已有 SMOKE_MODEL_PATH；未配置时使用产品 models/yolov8s.pt。相对路径按产品根解析。已有服务须先正常停止再重新启动，环境变量不会自动改变已经运行的进程。

## 真实短视频验证（2026-10-19）

本机从已有 11.mp4 的第 3 秒开始截取 12 帧，缩放至 640×360，以现有烟雾权重做 CPU 推理、过滤、H.264 转码和 HTTP 摘要契约检查，结果 PASSED。

- 权重：06e7305328ef7c66549de0e1451fbf39cabe68a95472b3e3283bda9a1e5274f5，类别 smoke。
- 实际设备 cpu；Python 3.9.25 / Ultralytics 8.4.92 / Torch 2.5.1+cu121 / OpenCV 5.0.0。
- 已分析 12 帧，原始候选 0、有效证据 0、被过滤 0、未检出原始候选 12。该小片段未检出不代表整段视频无烟雾，也不是算法准确率评估。
- 模型加载 142.362 ms，推理累计 3319.160 ms，转码 85.586 ms，处理总计 8338.952 ms（包含首次库导入）。
- 本样例模型加载占比小，暂不改变每任务加载模型方式；先收集长视频/热进程数据再决定优化。
- 产物：results/pipeline_verification/7d4e8ad7-72a4-4323-abd2-4e40414252b4；未加入 Git。

可复测命令：

~~~powershell
& "C:\Users\jb\miniconda3\envs\psdk\python.exe" -B python/tools/verify_smoke_pipeline.py --video data/videos/11.mp4 --model models/yolov8s.pt --frames 12 --device cpu
~~~

脚本只创建新的忽略目录，使用本地视频/权重，不调用远程模型。后续真实 GPU 中断恢复、长视频性能及带标注的效果评测尚未完成。依赖声明补齐本机已使用的直接库，尚不能据此声称干净 Linux 环境已复现。
