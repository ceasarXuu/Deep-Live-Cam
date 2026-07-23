# Detailed Progress Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为图片、视频、模型准备和实时模式提供可信的阶段进度、ETA、安全取消、结果卡与运行指标。

**Architecture:** 新建纯 Python 进度领域模块，负责状态、阶段权重、ETA 和取消，不依赖 Qt；新建独立 Qt 进度面板，避免继续扩张已有超大 `modules/ui.py`。后台任务通过结构化快照更新界面，业务失败仍以现有返回值、`update_status()` 和原始异常为准，进度层只附加阶段。

**Tech Stack:** Python 3.11、PySide6、QThread/Signal、unittest、现有 ONNX Runtime/CoreML 与 FFmpeg 流水线。

---

## 执行约束

- 当前仓库规则禁止未经确认创建分支，因此在现有 `main` 工作树执行，不创建 writing-plans 默认建议的 worktree。
- 每个生产代码行为必须先有失败测试，并实际运行确认失败原因正确。
- 每个主题单独提交；每批结束运行相关测试，最终运行全部测试、compileall 和 Ruff。
- 不通过解析普通日志推断业务成功或失败。
- 不用新异常包装现有业务异常；取消可使用独立控制信号或控制流类型，但不得显示为处理失败。
- 新代码文件原则上不超过 500 行。

### Task 1: Progress Domain Model And Calculation

**Files:**
- Create: `modules/progress.py`
- Create: `tests/test_progress.py`

**Step 1: Write failing state and weight tests**

测试必须覆盖：

```python
def test_stage_weights_are_normalized_after_disabled_stage_is_removed():
    plan = ProgressPlan.image(enhancer_enabled=False)
    assert sum(stage.weight for stage in plan.stages) == 1.0
    assert ProgressStage.ENHANCE not in plan.stage_ids


def test_overall_fraction_combines_completed_and_current_stage():
    plan = ProgressPlan.video(enhancer_enabled=True)
    fraction = plan.overall_fraction(
        current=ProgressStage.SWAP,
        current_fraction=0.5,
    )
    assert 0.0 < fraction < 1.0
```

同时覆盖单调钳制、不可测阶段 `fraction=None`、终态互斥和旧任务快照身份。

**Step 2: Run tests and verify RED**

Run:

```bash
source .venv/bin/activate
python -m unittest tests.test_progress -v
```

Expected: FAIL because `modules.progress` does not exist.

**Step 3: Implement minimal domain model**

实现：

- `TaskState` 和 `ProgressStage` 枚举；
- 不可变 `StageSpec`、`ProgressSnapshot`；
- `ProgressPlan.image()`、`ProgressPlan.video()`；
- 阶段权重归一化与总进度计算；
- `ProgressTracker` 的阶段开始、计数更新、完成和终态；
- ETA 在至少 10 个样本或 2 秒后才可用，阶段切换时重置。

领域模块不得导入 PySide6 或业务处理器。

**Step 4: Run tests and verify GREEN**

Run:

```bash
python -m unittest tests.test_progress -v
uvx ruff check modules/progress.py tests/test_progress.py
```

Expected: all tests pass; Ruff reports no issues.

**Step 5: Commit**

```bash
git add modules/progress.py tests/test_progress.py
git commit -m "feat(progress): add task progress domain"
```

### Task 2: Safe Cancellation Contract

**Files:**
- Modify: `modules/progress.py`
- Modify: `tests/test_progress.py`

**Step 1: Write failing cancellation tests**

```python
def test_cancel_request_is_idempotent():
    token = CancellationToken()
    assert token.request_cancel()
    assert not token.request_cancel()
    assert token.is_cancelled


def test_cancelled_tracker_uses_cancelled_terminal_state():
    tracker = ProgressTracker(...)
    tracker.cancelled()
    assert tracker.snapshot.state is TaskState.CANCELLED
    assert tracker.snapshot.error is None
```

覆盖线程安全、取消中状态和取消不进入 Failed。

**Step 2: Run tests and verify RED**

Run: `python -m unittest tests.test_progress -v`

Expected: FAIL because cancellation API is absent.

**Step 3: Implement minimal cancellation API**

使用 `threading.Event` 实现：

- `CancellationToken.request_cancel()`；
- `is_cancelled`；
- `raise_if_cancelled()` 使用仅用于控制流的 `TaskCancelled`；
- `ProgressTracker.cancelling()` 与 `cancelled()`。

**Step 4: Run tests and verify GREEN**

Run:

```bash
python -m unittest tests.test_progress -v
uvx ruff check modules/progress.py tests/test_progress.py
```

Expected: all tests pass.

**Step 5: Commit**

```bash
git add modules/progress.py tests/test_progress.py
git commit -m "feat(progress): add safe cancellation contract"
```

### Task 3: Collapsible Progress Panel

**Files:**
- Create: `modules/progress_ui.py`
- Create: `tests/test_progress_ui.py`

**Step 1: Write failing widget tests**

在 `QT_QPA_PLATFORM=offscreen` 下覆盖：

```python
def test_running_snapshot_renders_fraction_and_cancel():
    panel.render(snapshot)
    assert panel.progress_bar.value() == 42
    assert panel.cancel_button.isEnabled()


def test_indeterminate_stage_uses_busy_progress_bar():
    panel.render(snapshot_with_fraction_none)
    assert panel.progress_bar.minimum() == 0
    assert panel.progress_bar.maximum() == 0


def test_success_card_exposes_output_actions():
    panel.render(success_snapshot)
    assert panel.open_file_button.isVisible()
    assert panel.open_directory_button.isVisible()
```

还需覆盖详情展开、取消中按钮、失败原始消息和实时运行指标。

**Step 2: Run tests and verify RED**

Run:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest tests.test_progress_ui -v
```

Expected: FAIL because `modules.progress_ui` does not exist.

**Step 3: Implement minimal widget**

创建 `ProgressPanel(QWidget)`：

- 标题、`QProgressBar`、阶段文本、计数/速度/ETA；
- 取消按钮和详情展开按钮；
- 阶段详情与近期状态列表；
- 成功、失败、取消结果状态；
- 打开文件/目录按钮只发信号，不直接猜测路径；
- `render(snapshot)` 只渲染领域快照。

**Step 4: Run tests and verify GREEN**

Run:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest tests.test_progress_ui -v
uvx ruff check modules/progress_ui.py tests/test_progress_ui.py
```

Expected: all tests pass.

**Step 5: Commit**

```bash
git add modules/progress_ui.py tests/test_progress_ui.py
git commit -m "feat(ui): add detailed progress panel"
```

### Task 4: Integrate The File Processing Worker

**Files:**
- Modify: `modules/ui.py`
- Modify: `tests/test_ui_status.py`
- Modify: `modules/core.py`
- Create or modify: `tests/test_core_progress.py`

**Step 1: Write failing worker integration tests**

覆盖：

- `_StartWorker` 创建 tracker 和 cancellation token；
- worker 通过 Qt 信号发送快照；
- MainWindow 忽略非当前任务的快照；
- Start 期间禁用，取消可用，结束后恢复；
- 原始异常类型和消息传给 tracker，终端 traceback 保留。

**Step 2: Verify RED**

Run:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest \
  tests.test_ui_status tests.test_core_progress -v
```

**Step 3: Implement integration**

- `core.start(progress_tracker=None, cancel_token=None)` 保持无参数调用兼容；
- `_StartWorker` 将 tracker/token 传入现有 `start_cb`；
- MainWindow 嵌入 `ProgressPanel`；
- `update_status()` 仍是现有文本接口，同时可向当前 tracker 追加状态；
- 捕获异常时 `traceback.print_exc()`，tracker 只记录原始类型、消息和阶段。

**Step 4: Verify GREEN**

运行相关测试、compileall 和 Ruff。

**Step 5: Commit**

```bash
git add modules/ui.py modules/core.py tests/test_ui_status.py tests/test_core_progress.py
git commit -m "feat(progress): connect file task lifecycle"
```

### Task 5: Image And Video Progress Sources

**Files:**
- Modify: `modules/core.py`
- Modify: `modules/processors/frame/core.py`
- Modify: `tests/test_core_progress.py`
- Create or modify: `tests/test_video_progress.py`

**Step 1: Write failing source tests**

覆盖：

- 图片准备、换脸、增强和输出校验阶段；
- 视频总帧数、逐帧计数和 100% 完成；
- `process_video_in_memory()` 每帧检查取消；
- 取消后不进入磁盘 fallback；
- 取消不会把部分 `temp.mp4` 提交为正式输出。

**Step 2: Verify RED**

Run:

```bash
python -m unittest tests.test_core_progress tests.test_video_progress -v
```

**Step 3: Implement progress hooks**

- 现有 `tqdm` 保留终端体验，同时发布同一真实帧计数；
- 模型准备和图片单步推理使用不可测阶段；
- FFmpeg 能提供媒体时间时发布编码进度，否则保持不可测；
- `TaskCancelled` 单独传播，不能被普通 `except Exception` 变成失败或 fallback。

**Step 4: Verify GREEN**

运行相关测试与 Ruff。

**Step 5: Commit**

```bash
git add modules/core.py modules/processors/frame/core.py \
  tests/test_core_progress.py tests/test_video_progress.py
git commit -m "feat(progress): report media processing progress"
```

### Task 6: Safe Temporary Output Cleanup And Result Actions

**Files:**
- Modify: `modules/utilities.py`
- Modify: `modules/core.py`
- Modify: `modules/ui.py`
- Modify: `modules/progress_ui.py`
- Create or modify: `tests/test_temp_cleanup.py`
- Modify: `tests/test_progress_ui.py`

**Step 1: Write failing cleanup tests**

覆盖：

- 取消只处理当前任务临时目录；
- 原视频和既有正式输出不被删除；
- 部分输出进入可恢复位置或按产品确认的清理策略处理；
- 成功后才替换正式输出；
- 打开文件和目录使用成功快照中的路径。

**Step 2: Verify RED**

Run:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest \
  tests.test_temp_cleanup tests.test_progress_ui -v
```

**Step 3: Implement cleanup and actions**

- 将现有宽泛 `clean_temp()` 调用收敛到当前任务目标；
- 避免退出信号先删目录、worker 随后继续 fallback 的竞态；
- UI 的打开操作只在成功且路径存在时启用。

**Step 4: Verify GREEN**

运行相关测试、Ruff 和中断冒烟。

**Step 5: Commit**

```bash
git add modules/utilities.py modules/core.py modules/ui.py \
  modules/progress_ui.py tests/test_temp_cleanup.py tests/test_progress_ui.py
git commit -m "fix(progress): make cancellation cleanup recoverable"
```

### Task 7: Live Startup And Runtime Metrics

**Files:**
- Modify: `modules/ui.py`
- Modify: `modules/progress_ui.py`
- Modify: `tests/test_progress_ui.py`
- Create or modify: `tests/test_live_progress.py`

**Step 1: Write failing live tests**

覆盖摄像头打开、模型准备、首帧和运行态转换，以及 FPS、单帧耗时、丢帧数和停止。

**Step 2: Verify RED**

Run:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest \
  tests.test_progress_ui tests.test_live_progress -v
```

**Step 3: Implement live reporting**

- 实时启动使用阶段快照；
- 进入运行后清除百分比，显示实时指标；
- 停止实时窗口后回到 Idle；
- 性能受限只改变状态颜色，不中断视频。

**Step 4: Verify GREEN**

运行相关测试与 UI offscreen 冒烟。

**Step 5: Commit**

```bash
git add modules/ui.py modules/progress_ui.py \
  tests/test_progress_ui.py tests/test_live_progress.py
git commit -m "feat(progress): add live runtime metrics"
```

### Task 8: Full Verification, Documentation And Review

**Files:**
- Modify: `docs/macos-local-deployment.md`
- Modify: `prd/2026-07-24-detailed-progress.md`
- Create: `docs/reports/2026-07-24-detailed-progress-result.md`

**Step 1: Run full automated verification**

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
python -m compileall -q modules tests
uvx ruff check modules tests
git diff --check
```

Expected: all commands pass.

**Step 2: Run real smoke flows**

- 图片 + Face Swapper；
- 图片 + 一个 enhancer；
- 短视频完成；
- 视频安全取消；
- 实时摄像头启动与停止。

记录实际日志、输出和 UI 截图。

**Step 3: Update docs and PRD acceptance evidence**

文档说明进度语义、不可测阶段、取消行为、结果卡和日志边界。

**Step 4: Produce evidence-based plan report**

按 plan-report 模板计算每个任务的验证比例；未执行的真实冒烟不得标为完成。

**Step 5: Commit and push**

```bash
git add docs prd
git commit -m "docs(progress): document verified task feedback"
git push origin main
```

若 GitHub HTTPS 凭据仍不可用，记录精确阻塞，不影响本地提交和运行验证。
