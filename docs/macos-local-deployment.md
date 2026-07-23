# macOS 本地部署与故障排查记录

## 项目内环境

- 项目目录：`/Volumes/inwolf-4T/projects/Deep-Live-Cam`
- Python 环境：`/Volumes/inwolf-4T/projects/Deep-Live-Cam/.venv`
- 模型目录：`/Volumes/inwolf-4T/projects/Deep-Live-Cam/models`
- 启动命令：

  ```bash
  cd /Volumes/inwolf-4T/projects/Deep-Live-Cam
  source .venv/bin/activate
  python run.py --execution-provider coreml
  ```

环境、Python 包和模型都位于项目所在的数据盘，不依赖系统 Python 的全局包目录。

当前增强模型及校验值：

| 模型 | 大小 | SHA-256 |
| --- | ---: | --- |
| `gfpgan-1024.onnx` | 365,875,079 B | `ee8dd6415e388b3a410689d5d9395a2bf50b5973b588421ebfa57bc266f19e24` |
| `gpen_bfr_256.onnx` | 75,792,988 B | `bad8bf0426873828df2dbf4e3b3d9ababba9da7965b8b72426569486f7ae5c25` |
| `gpen_bfr_512.onnx` | 284,340,240 B | `d5f066b9068a8b74217f9712e28e875a6144629b108a6f7355acbdb3a2832c54` |

GFPGAN 来自项目维护方的 Hugging Face 模型库；GPEN 来自 FaceFusion 的 `models-3.0.0` 模型库。旧的 `harisreedhar/Face-Upscalers-ONNX` Release 地址已经返回 404，不能继续作为自动下载源。

## 已确认的 macOS 注意事项

### 内存限制

macOS 的 `RLIMIT_DATA` 约束的是数据段，不适合作为 Python/Qt/ONNX Runtime 进程的总内存上限。程序在 Darwin 上跳过该限制，并输出：

```text
[DLC.CORE] memory_limit_skipped platform=macOS reason=RLIMIT_DATA_limits_sbrk_not_process_memory
```

### 首次处理耗时

CoreML 和 InsightFace 首次加载、编译模型时可能需要十余秒。文件处理必须在后台线程运行，避免阻塞 Qt 主事件循环。开始和结束可由以下日志确认：

```text
[DLC.UI] processing_worker event=start
[DLC.UI] processing_worker event=finish
```

首次处理慢但随后恢复属于模型预热；如果界面长期不恢复，应同时采集终端日志和进程主线程采样，不能仅根据忙碌光标判断死锁。

### 图片预览

图片目标使用项目的 Unicode 兼容图片读取器，视频目标才使用 `cv2.VideoCapture`。预览推理在独立后台线程执行，并将读取、换脸、增强和验证阶段发送到主窗口进度面板。拖动视频滑块时，正在处理的旧帧会在处理器边界安全取消，只保留最后一次帧请求。

预览 worker 的运行边界日志为：

```text
[DLC.UI] preview_worker event=start
[DLC.UI] preview_worker event=finish
```

无法读取目标时，进度层直接使用现有明确状态 `Unable to read target media`，不会虚构新的异常类型。

## 详细进度面板

主窗口的统一进度区域覆盖图片、视频、预览、模型准备和实时摄像头启动：

- 可测阶段显示总体百分比、`已完成 / 总量`、速度、耗时和 ETA；
- 模型加载、CoreML 编译等不可测阶段显示动态等待状态和已用时间，不伪造百分比；
- ETA 至少观察 10 个单位或 2 秒后才显示；
- 展开详情可查看阶段列表和近期状态；
- 成功后显示输出路径，并提供“打开文件”和“打开目录”；
- 失败保留原始异常类型与消息；显式返回失败时保留程序现有状态，不新增业务错误包装；
- 文件与预览处理中可安全取消，单次推理完成后在最近的阶段或帧边界停止；
- 正式输出只在完整成功后原子替换，取消或失败不会提交部分结果。

模型下载先写入同目录的 `.partial` 文件，按真实字节更新进度，下载成功后原子提交。取消或失败会移除本任务的部分文件。

实时模式没有确定终点。启动阶段显示摄像头打开、模型准备和首帧；进入运行态后改为 FPS、单帧耗时与丢帧数，并在持续达不到目标帧率时显示性能提示，不显示完成百分比。

## 摄像头权限

如果终端出现 OpenCV 的摄像头未授权或找不到设备提示：

1. 打开“系统设置 → 隐私与安全性 → 相机”；
2. 允许实际启动应用的宿主（例如 Terminal、iTerm 或 Codex）访问相机；
3. 完全退出并重新启动宿主和本应用；
4. 确认摄像头未被其他应用独占，再重新选择摄像头。

没有真实设备或系统权限时，只能验证摄像头失败路径和模拟帧指标，不能把它记录为真实实时冒烟通过。

## 取消与恢复

- 点击“取消处理”后，状态先进入“正在取消…”，按钮禁用以避免重复请求；
- 当前不可中断的 CoreML 调用会先完成，然后在最近安全边界停止；
- 取消后显示“已取消”，不会显示“处理失败”；
- 视频、图片和模型下载的任务临时文件会被清理；已有正式输出保持不变；
- 失败卡的“重试”复用原路径、处理器选择和实时摄像头编号。

映射视频会把分析得到的原始帧视为重试资产。每次处理先复制到带文件任务 ID 的工作目录，换脸、增强和编码只修改工作副本：

- 处理或编码失败：清理工作副本，保留原始映射帧供同一请求重试；
- 成功或取消且未启用 Keep Frames：清理原始映射帧和任务工作副本；
- 启用 Keep Frames：保留帧目录，由用户自行管理磁盘空间。

读帧、逐帧处理或写帧明确失败时不会继续编码成成功；现有 `False` 沿处理器接口传播，原始 Python 异常保留类型与消息。

不要直接强制结束进程来代替正常取消，除非进程已经无法响应且终端采样确认没有安全恢复路径。

## 日志与排障边界

关键运行边界使用结构化前缀：

```text
[DLC.UI] processing_worker event=start|finish
[DLC.UI] preview_worker event=start|finish
[DLC.MODEL] event=download_complete path=... bytes=...
[DLC.CORE] memory_limit_skipped ...
```

进度状态来自函数返回值、`update_status()`、真实帧/字节计数和原始 Python 异常。程序不会扫描普通日志文字来猜测成功或失败。未知异常的完整 traceback 保留在终端，界面只展示原始类型、消息和失败阶段。

## 本次实施经验

- 处理器 `pre_check()` 可能触发模型下载，必须放在后台任务内部；放在点击事件中会在进度面板出现前阻塞 Qt。
- 模型下载与媒体输出都应先写任务专属临时路径，再原子提交；这样取消不会污染正式文件。
- macOS 摄像头权限属于宿主进程权限，自动化测试通过不能替代真实设备冒烟。
- 预览也会触发完整模型加载和 CoreML 推理，必须与文件处理、实时处理共享单任务互斥规则。

## 验证清单

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
python -m compileall -q modules tests
uvx ruff check modules/ui.py tests/test_ui_status.py
```

手工冒烟时依次确认：

1. 应用启动后出现主窗口；
2. 选择源图片和图片目标，点击 Preview 能显示结果；
3. 点击 Start 后主窗口仍能响应，Start 在任务期间不可重复点击；
4. 输出完成后 Start 恢复可用，终端出现 worker 完成日志；
5. 首次加载和后续处理均没有 Python traceback。

本次详细进度功能的完整检查命令为：

```bash
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
python -m compileall -q modules tests
uvx ruff check modules tests
git diff --check
```
