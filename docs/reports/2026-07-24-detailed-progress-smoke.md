# 详细进度真实冒烟记录

## 环境

- 项目：`/Volumes/inwolf-4T/projects/Deep-Live-Cam`
- Python：项目内 `.venv`，3.11.15
- 平台：macOS Darwin arm64，Apple Silicon
- 执行提供方：CoreMLExecutionProvider，CPUExecutionProvider
- 模型：项目内 `models/`
- 日期：2026-07-24

## 运行结果

| 场景 | 结果 | 证据 |
|---|---|---|
| CoreML 图片换脸 | Passed | 3040×5404 PNG；修复后一次运行 15.57 秒；输出 `image-after-adversarial-fixes.png` |
| GPEN-256 图片增强 | Passed | 3040×5404 PNG；一次运行 19.02 秒；输出 `image-swap-gpen256.png` |
| CoreML 图片预览 | Passed | 3040×5404；后台 worker 完成；一次运行 14.20 秒 |
| 10 帧视频处理 | Passed | 320×568、5 fps、2 秒、10 帧；输入与输出均可由 ffprobe 解码 |
| 视频安全取消 | Passed | 第 2 帧请求取消；终态为 Cancelled，正式输出与 partial/temp 文件均未提交 |
| 实时摄像头 | Blocked | OpenCV 报告宿主无相机权限或无可用设备；失败路径和模拟 FPS/延迟/丢帧指标已通过自动化测试 |

本地冒烟产物位于 `/tmp/dlc-progress-smoke.RjXfst/`，属于临时验证文件，不作为仓库交付物。仓库中的界面证据为
`docs/reports/assets/detailed-progress-states.png`。

## 自动化与静态验证

最终封闭修复后的命令：

```bash
source .venv/bin/activate
python -m unittest discover -s tests -p 'test_*.py' -q
python -m compileall -q modules tests
git diff --check
```

结果：

- 102/102 tests passed。
- `compileall` passed。
- `git diff --check` passed。
- 项目 `.venv` 中未安装 Ruff；未把“Ruff 未执行”误记为通过。

## 可追溯日志

关键生命周期日志已在真实运行和自动化中观察到：

```text
[DLC.UI] processing_worker event=start
[DLC.UI] processing_worker event=finish
[DLC.UI] preview_worker event=start
[DLC.UI] preview_worker event=finish
[DLC.TASK] event=start task_id=...
[DLC.TASK] event=cleanup task_id=...
[DLC.TASK] event=finish task_id=... state=...
[DLC.MODEL] event=download_complete path=... bytes=...
```

这些日志只提供可观测性；成功、失败和取消仍由函数明确返回值、原始 Python 异常和进度状态机决定，不通过扫描日志文字推断。

## 未完成的外部验证

1. 真实摄像头首帧、持续 FPS、丢帧和关闭行为需在 macOS 授予宿主相机权限后补测。
2. FFmpeg 编码与音频阶段当前显示不可测等待状态；尚未接入 `-progress` 媒体时间，因此不声称编码阶段百分比或 VFR 总量精确。
3. 模型下载已校验 Content-Length；独立可信哈希 manifest 属于后续供应链增强。
