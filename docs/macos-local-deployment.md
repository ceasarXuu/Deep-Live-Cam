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

图片目标使用项目的 Unicode 兼容图片读取器，视频目标才使用 `cv2.VideoCapture`。读取失败时程序停止本次预览并记录：

```text
[DLC.UI] preview_frame_unavailable path='...' frame=0
```

这能避免空帧继续进入 InsightFace，并保留可定位的路径与帧号。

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
