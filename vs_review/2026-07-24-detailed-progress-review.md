# Subagent VS Review: 详细处理进度

- Created: 2026-07-24T05:25:24+08:00
- Updated: 2026-07-24T16:30:00+08:00
- Report schema: adversarial-v1
- Task: 为 Deep-Live-Cam 完整实现可信的详细进度、后台处理、安全取消、结果卡和实时指标。
- Report path: `vs_review/2026-07-24-detailed-progress-review.md`
- Review mode: fresh internal subagents
- Source session policy: no inherited main-agent context
- Status: passed

## Round 1: 整体实现完整性审查

### Review Input

#### Objective

验证详细进度功能是否完整落入图片、视频、预览、模型准备与实时摄像头的生产路径，并满足 PRD 的状态、计数、取消、错误和恢复约束。

#### Review Target

截至提交 `787c276e0f771be3b232667b6b2bd4c0992f498c` 的实现、测试、部署文档和验收声明。

#### Target Locations

- `prd/2026-07-24-detailed-progress.md`
- `docs/plans/2026-07-24-detailed-progress-implementation.md`
- `modules/progress.py`
- `modules/progress_ui.py`
- `modules/file_task.py`
- `modules/task_runtime.py`
- `modules/live_progress.py`
- `modules/preview_progress.py`
- `modules/core.py`
- `modules/ui.py`
- `modules/processors/frame/core.py`
- `modules/utilities.py`
- `tests/test_*progress*.py`
- `tests/test_ui_status.py`
- `tests/test_temp_cleanup.py`
- `docs/macos-local-deployment.md`

#### Change Introduction

新增纯 Python 进度领域模型、Qt 进度面板、文件/预览/实时后台 worker、帧与下载字节进度、安全取消、任务临时输出、结果操作和运行指标；现有状态返回与原始异常仍是失败事实来源。

#### Risk Focus

- 生产入口是否确实传递 tracker/token，而不是只有测试或协议。
- 并发、迟到信号、取消、重试和终态是否存在状态竞态。
- 图片、视频、预览、模型下载、CoreML 准备和实时路径是否漏项。
- 正式输出和模型文件是否可能在失败或取消时被部分覆盖。

#### User-Perspective Review Focus

- 用户能否明确理解等待、处理中、取消中、失败、成功和实时状态。
- 取消、重试、打开输出和视频滑动预览是否按可见行为工作。
- 不可测阶段是否会误导为百分比卡死。

#### Implementation Completeness Focus

- 对照 PRD 第 10 节和八项实施计划，核对每项生产代码入口、测试及运行证据。
- 识别 mock-only、scaffold-only、未接入 UI 或从未触发的阶段。
- 核对后台处理是否真正离开 Qt 主线程。

#### Target Benefit Focus

- 主窗口响应性、安全取消、进度可信度与故障可诊断性是否有可验证证据。
- 识别没有基线或没有真实设备验证的收益声明。

#### Assumptions To Attack

- Qt signal 总能正确隔离旧任务。
- 当前 worker 指针能覆盖所有取消和重试时序。
- 单任务互斥覆盖文件、预览和实时三类任务。
- 处理器显式 `False`、Python 异常和取消不会互相误判。
- 测试能代表真实 CoreML 和 FFmpeg 路径。

#### Adversarial Lenses

- requirements
- state
- concurrency
- failure
- usability
- implementation-completeness
- target-benefit
- testing
- observability
- maintenance

#### Verification Status

- 自动化：75 tests passed。
- 静态检查：compileall、Ruff、`git diff --check` passed。
- 真实冒烟：CoreML 图片、GPEN-256 图片、10 帧视频、视频取消、CoreML 预览 passed。
- 实时设备：OpenCV 报告本机摄像头未授权或无设备；失败路径和模拟指标测试 passed，真实首帧与 FPS 未验证。

#### Reviewer Instructions

- Fresh internal subagent session.
- No inherited main-agent context.
- Read target files directly.
- Do not modify files.
- Cite evidence paths and line numbers when possible.
- Try to falsify the completion claim rather than summarize the implementation.
- Return all findings with severity, failure scenario, evidence, required fix, missing tests and missing observability.

### Internal Subagent Unavailable Fallback

- Internal subagent unavailable reason: n/a
- Local CLI discovery commands: n/a
- Discovered CLI candidates: n/a
- User-recommended alternative agent requested: n/a
- User-recommended agent command: n/a
- User-recommended agent verification: n/a
- User approval requested: n/a
- User-approved CLI command: n/a
- User decision: n/a
- Fallback outcome: n/a

### Reviewer Timeout Policy

| Complexity | Initial Wait | Extension | Max Attempts Per Role | Blocking Closure Behavior |
|---|---:|---:|---:|---|
| complex | 10 minutes | one bounded 5-minute extension | 2 | cannot pass if review is unavailable |

### Reviewer Selection

| Reviewer | Reason Selected | Risk Area |
|---|---|---|
| implementation-completeness-adversary | 当前声称八项计划和完整用户流程已落地，最高风险是生产路径漏接、mock-only 证据或验收项未真正覆盖 | 生产接线、状态竞态、验收覆盖、真实运行证据 |

### Reviewer Launch Records

| Reviewer | Internal Mechanism | Session / Job ID | Trace Source | Context Forked | Input Packet | Context Explicitly Excluded | Read-only |
|---|---|---|---|---|---|---|---|
| implementation-completeness-adversary | collaboration subagent | `/root/progress_adversarial_review` | `spawn_agent` tool record | `fork_context=false` | Round 1 Review Input | main-agent history, reasoning, drafts and conclusions | yes |

### Reviewer Timeout Records

| Reviewer Output Key | Reviewer Role | Attempt | Session / Job ID | Waited | Status | Reason | Action |
|---|---|---:|---|---:|---|---|---|
| R1 | implementation-completeness-adversary | 1 | `/root/progress_adversarial_review` | 约 9 分钟 | completed | 完整读取生产代码、测试、计划和运行反例 | completed |

### Reviewer Outputs

#### R1

##### Summary

审查结论为不能通过：发现 4 个 blocking、11 个 major 和 3 个 target-benefit warning。75 项测试通过不能证明完整落地，运行反例确认 `cancelled → succeeded`、实时启动取消无效，以及 NSFW 文件任务停留在 Running。

##### Blocking Findings

- `DP-B01`：NSFW 图片/视频路径直接返回，worker 结束但 tracker 没有终态。证据：`modules/core.py:293-295,345-346`。
- `DP-B02`：图片处理器静默返回、协调器忽略结果、扩展名式校验可把原目标副本提交为成功并覆盖既有输出。证据：`modules/core.py:293-338`、`modules/processors/frame/face_swapper.py:1021-1079`、`modules/utilities.py:304-315`。
- `DP-B03`：任务反复读取可变 globals，UI 只禁用 Start/Live，失败重试没有冻结原请求，路径漂移可造成错误处理和错误清理。证据：`modules/ui.py:815-917,997-1012,1043-1050`、`modules/core.py:261-468`。
- `DP-B04`：map-faces 视频抽帧、检测和聚类在 Qt 点击处理器同步执行，worker 和进度面板尚未创建。证据：`modules/ui.py:949-960`、`modules/face_analyser.py:287-330`。

##### Non-blocking Risks

- `DP-M01`：实时启动显示取消按钮，但 handler 不路由 live worker，worker 也没有 token。
- `DP-M02`：tracker 无合法转换与终态保护，取消后可恢复 Running/Succeeded，live stop 后迟到帧可恢复 Live。
- `DP-M03`：实时处理线程异常没有 failed snapshot，关闭仅等 2 秒后可能销毁仍运行 QThread。
- `DP-M04`：详情缺阶段历史/耗时，长时间不可测调用期间 elapsed 不刷新。
- `DP-M05`：视频 in-memory 和 disk future 吞掉原始异常并 fallback/继续。
- `DP-M06`：视频 temp 目录不是 task-owned，取消会清理同目标旧资源。
- `DP-M07`：GFPGAN/GPEN 真正 session 创建发生在 ENHANCE，MODEL_PREPARE 边界不真实；preview 缺该阶段。
- `DP-M08`：FFmpeg encode/audio 没有媒体时间 callback，in-memory 编码时间混在 SWAP，VFR total 为估算。
- `DP-M09`：模型下载在提交前不核对 Content-Length，也没有已知哈希校验。
- `DP-M10`：ETA 使用全阶段均速，不是约定的近期平滑速度。
- `DP-M11`：缺 result report、可追溯 smoke 证据、plan-report 和远端 push。

##### User-Perspective Checks

- NSFW、无源脸、实时启动取消、处理中修改参数、原参数重试和 map-faces 长视频均被判定失败或不完整。
- CoreML/GPEN 长等待的阶段和时钟不完整；详情缺阶段列表与耗时。
- 打开成功输出/目录已接入；视频滑块最后请求优先已有基础接线但缺高频真实 smoke。

##### Implementation Completeness Checks

| Plan Item | Expected Behavior | Production Code Path | Test Evidence | Runtime Evidence | Status | Finding |
|---|---|---|---|---|---|---|
| Task 1 domain | 合法、互斥状态和近期 ETA | `modules/progress.py` | 基础权重/门槛 | 终态反例失败 | partial | M02/M10 |
| Task 2 cancel | 文件、预览、实时安全取消 | progress/UI/live | 文件/预览 mock | live 取消反例失败 | partial | M01/M02/M06 |
| Task 3 panel | 摘要、详情、动态耗时、结果 | `modules/progress_ui.py` | 合成快照 | 无动态等待证据 | partial | M04 |
| Task 4 file worker | 后台、冻结请求、旧事件隔离 | `modules/ui.py`/`core.py` | mock worker | NSFW/map-faces 反例失败 | partial | B01/B03/B04 |
| Task 5 media | 显式结果、帧/编码/audio | core/processors | 虚拟帧 | 图片/视频 smoke | partial | B02/M05/M08 |
| Task 6 integrity | task-owned staging + 真校验 | utilities/file_task | rename tests | 伪 PNG 测试 | partial | B02/M06 |
| Task 7 live | 启动、取消、异常、指标、停止 | live/UI | 模拟指标 | 真实设备未授权 | partial | M01/M03 |
| Task 8 verify | 报告、日志、截图、push | docs/report/git | 75 tests | 4/5 smoke | incomplete | M11 |

##### Target Benefit Checks

- `DP-TB01`：主窗口响应性没有基线/目标/事件循环测量，且 map-faces 仍阻塞。
- `DP-TB02`：进度可信度没有 decoded frame、FFmpeg media time 或 ETA 误差对比。
- `DP-TB03`：实时可诊断性和性能指标没有真实设备验证。

##### Required Fixes

- 修复 B01–B04 后进行新一轮无上下文闭环审查。
- 为 live cancel/exception、terminal guard、阶段历史/动态 elapsed、task-owned temp、真实模型准备、下载长度和近期 ETA 建立生产实现与测试。
- 补 result report、smoke 证据和远端同步结果。

##### Missing Tests

- NSFW 终态、无脸/静默返回/损坏输出、冻结请求与重试等值、map-faces 后台取消。
- live startup cancel、processing exception、慢推理关闭和迟到指标。
- 非法终态转换、task temp 隔离、截断下载、动态 elapsed/阶段历史。
- VFR/FFmpeg media-time/audio cancel 与真实摄像头。

##### Missing Logs / Observability

- 缺 task_id、冻结参数摘要、终态/耗时、取消边界、cleanup target 和输出校验日志。
- 缺 live startup/first-frame/worker exception/stop wait 和 download declared/received bytes。

##### Evidence

- 原始完整输出保存在 Codex 子代理会话 `/root/progress_adversarial_review`。
- 关键证据路径及行号保留在上述每项 finding。

### Main Agent Response

| Reviewer | Finding | Broken Assumption / Failure Scenario | Severity | Decision | Evidence / Reason | Action Taken | Follow-up |
|---|---|---|---|---|---|---|---|
| completeness | DP-B01 | NSFW 无终态 | blocking | accept | 反例成立 | 显式 `failed_status("Processing ignored!")`，新增 NSFW 终态测试 | Round 2 |
| completeness | DP-B02 | 静默处理失败可假成功并覆盖输出 | blocking | accept | 反例成立且原测试无效 | `process_image()` 改为显式 bool；协调器拒绝非 True；图片真实 decode、视频首帧 probe 后才提交；既有输出保护测试 | Round 2 |
| completeness | DP-B03 | globals 漂移和重试不保留原参数 | blocking | accept | 反例成立 | 新增冻结 `FileTaskRequest`；worker 全程 activate；禁用配置控件；retry 复用同一 request、新 tracker/task_id | Round 2 |
| completeness | DP-B04 | map-faces 视频阻塞 Qt | blocking | accept | 生产入口同步执行成立 | 迁入后台 worker；抽帧/逐帧分析发布阶段与计数并检查取消 | Round 2 |
| completeness | DP-M01 | live Cancel 无效 | major | accept | UI 行为与 handler 不一致 | LiveStartupWorker 新增 token/cancelled；handler 路由 live worker | Round 2 |
| completeness | DP-M02 | 终态可逆、迟到 live 恢复 | major | accept | 运行反例成立 | tracker 加 RLock、terminal guard、Cancelling guard 和 live closed guard；3 项回归测试 | Round 2 |
| completeness | DP-M03 | live 异常/关闭竞态 | major | accept | 未捕获异常和 2 秒销毁成立 | processing worker 顶层保留 traceback 并 failed；关闭等待 worker 明确退出 | Round 2 |
| completeness | DP-M04 | 详情/动态 elapsed 缺失 | major | accept | PRD 与 UI 不一致 | panel 增加 1 秒 UI timer、阶段历史、阶段状态与阶段耗时 | Round 2 |
| completeness | DP-M05 | 视频异常被吞 | major | accept | 通用 exception 降级不符合错误边界 | disk future 直接传播；in-memory 通用异常打印 traceback 后原样抛出；显式 False 保留处理器状态 | Round 2 |
| completeness | DP-M06 | temp 非 task-owned | major | accept | 同目标任务清理冲突成立 | 活跃 file task 的 temp 目录加入 task_id；cleanup 显式限定 task_id | Round 2 |
| completeness | DP-M07 | 模型准备阶段不真实 | major | accept | lazy session 在增强阶段成立 | enhancer `pre_start()` 创建/预热 session；preview 增加 MODEL_PREPARE 并执行 pre_check/pre_start | Round 2 |
| completeness | DP-M08 | FFmpeg media-time/VFR 尚未结构化 | major | defer | 当前 FFmpeg helper 没有稳定媒体时间接口；现有阶段明确为不可测，不伪造百分比 | 保留 indeterminate ENCODE/AUDIO，报告为验证缺口 | 后续独立 FFmpeg instrumentation 任务 |
| completeness | DP-M09 | 下载长度/哈希校验 | major | accept | 截断长度反例成立；当前 URL 没有随响应提供可信期望哈希 | 提交前严格核对 Content-Length，截断测试；已知本地增强模型哈希记录在部署文档 | 哈希 manifest 作为后续供应链任务 |
| completeness | DP-M10 | ETA 非近期平滑 | major | accept | 实现与设计不一致 | 改为最近 5 秒/最多 30 样本滑动窗口速度 | Round 2 |
| completeness | DP-M11 | 报告/push 未完成 | major | accept | 当时事实成立 | 本轮结束补 result report、review report、smoke 证据并尝试 push | 最终验收 |
| completeness | DP-TB01 | 响应性收益无基线 | warning | accept | 没有量化基线 | 修复 map-faces 主线程阻塞；报告不宣称量化提升 | 结果报告 |
| completeness | DP-TB02 | 进度误差/ETA 未量化 | warning | accept | 没有 VFR/FFmpeg 对比 | 报告为未测收益，不宣称准确率指标 | 结果报告 |
| completeness | DP-TB03 | 真实 live 未验证 | warning | accept | 本机权限/设备阻塞 | 保留明确外部验证缺口 | 结果报告 |

### Closure Status

- Blocking findings found: yes
- Accepted blocking findings fixed: yes
- Blocking re-review completed: no
- Blocking re-review passed: no
- Blocking re-review round links:
  - Round 2 pending
- Blocking re-review launch records:
  - pending
- Rejected findings backed by evidence: n/a
- Deferred findings documented: yes
- Implementation completeness gaps resolved or accepted by user: pending re-review
- Target benefit warnings recorded: yes
- Blocked reason: accepted blocking findings require fresh closure review
- Allowed to proceed: no

## Round 2: Blocking Closure Review

### Review Input

#### Objective

验证 Round 1 的 DP-B01、DP-B02、DP-B03、DP-B04 是否在生产路径中真正关闭，并检查修复是否引入新的阻断回归。

#### Review Target

提交 `7c2133a` 与 `a1aca70`，以及当前 `main` 的相关实现和测试。

#### Target Locations

- `modules/core.py`
- `modules/file_task.py`
- `modules/task_request.py`
- `modules/ui.py`
- `modules/face_analyser.py`
- `modules/progress.py`
- `modules/progress_ui.py`
- `modules/live_progress.py`
- `modules/utilities.py`
- `modules/processors/frame/*.py`
- `tests/test_core_progress.py`
- `tests/test_task_request.py`
- `tests/test_ui_status.py`
- `tests/test_progress.py`
- `tests/test_live_progress.py`

#### Change Introduction

阻断修复包括明确 NSFW 终态、处理器 bool 结果与真实媒体 probe、冻结任务请求与控件锁定、map-faces 后台可取消分析；同时修复终态保护、live cancel/exception、动态 elapsed、task-owned temp、模型准备边界、截断下载和近期 ETA。

#### Risk Focus

- 修复是否只存在于测试而未接入 Start/retry/map-faces/live 生产入口。
- 冻结请求的 legacy globals activation 是否覆盖处理器实际读取。
- map-faces 抽帧结果是否仍能被后续文件任务使用。
- terminal guard 是否会阻止必要的正常状态变化。

#### Verification Status

- 86 tests passed；compileall、Ruff、diff check passed。
- 修复后真实 CoreML 图片 3040×5404 成功，15.57 秒。

#### Reviewer Instructions

- Fresh internal subagent session; no inherited context.
- Read Round 1 findings, response table and current files directly.
- Do not modify files.
- For each blocking finding return closed / still open with a concrete production-path counterexample.
- Identify any new blocking regression caused by the fixes.

### Reviewer Timeout Policy

| Complexity | Initial Wait | Extension | Max Attempts Per Role | Blocking Closure Behavior |
|---|---:|---:|---:|---|
| complex | 10 minutes | one bounded 5-minute extension | 2 | cannot pass if review is unavailable |

### Reviewer Selection

| Reviewer | Reason Selected | Risk Area |
|---|---|---|
| implementation-completeness-adversary | 闭环目标是验证四个生产落地阻断项，不接受仅测试层修复 | B01–B04 生产接线与修复回归 |

### Reviewer Launch Records

| Reviewer | Internal Mechanism | Session / Job ID | Trace Source | Context Forked | Input Packet | Context Explicitly Excluded | Read-only |
|---|---|---|---|---|---|---|---|
| implementation-completeness-adversary | collaboration subagent | `/root/progress_closure_review` | `spawn_agent` tool record | `fork_context=false` | Round 2 Review Input | main-agent history, reasoning, drafts and conclusions | yes |

### Reviewer Timeout Records

| Reviewer Output Key | Reviewer Role | Attempt | Session / Job ID | Waited | Status | Reason | Action |
|---|---|---:|---|---:|---|---|---|
| R2 | implementation-completeness-adversary | 1 | `/root/progress_closure_review` | 约 7 分钟 | completed | 对四个 blocker 运行定向反例 | completed |

### Reviewer Outputs

#### R2

##### Summary

闭环失败，仅 DP-B01 关闭。DP-B02、B03、B04 仍有生产反例，并新增 `DP-NB01`（Cancelling 可转 Succeeded）和 `DP-NB02`（关闭主窗口销毁运行中 QThread）。

##### Blocking Closure Matrix

| Finding | Verdict | Counterexample |
|---|---|---|
| DP-B01 | CLOSED | NSFW 图片/视频显式 failed，FileTaskContext 清理失败任务 |
| DP-B02 | STILL OPEN | 有源脸但目标无脸时，face swapper 写入未变化目标并返回 True |
| DP-B03 | STILL OPEN | request 未冻结 `fp_ui`；重试前切换 enhancer 会改变实际 processor；mapper 非模态期间控件恢复 |
| DP-B04 | STILL OPEN | mapping worker 抽帧使用无 task-id 目录，后续 file task 编码读取新 task-id 空目录 |

##### New Blocking Findings

- `DP-NB01`：`Cancelling → Succeeded` 未被 tracker guard 禁止；最终 cancel check 与 commit/success 间存在竞态。
- `DP-NB02`：MainWindow close 不取消/等待 file、preview、mapping、live worker；真实 Qt 复现 `QThread: Destroyed while thread is still running`，退出码 134。

##### Non-blocking Residual Risks

- live ready/cancel 边界仍弱；webcam close 的无界 wait 可能在卡死推理时冻结。
- source_target_map 为浅冻结；map-faces 缺 extraction→submit→encode 集成测试。
- M08 与 M11 仍未关闭。

##### Verification Evidence

- 86 tests passed。
- 定向反例复现 map 目录不一致、fp_ui 重试漂移、无目标脸返回 True、Cancelling→Succeeded、Qt close abort。

### Main Agent Response

| Reviewer | Finding | Severity | Decision | Evidence / Reason | Action Taken | Follow-up |
|---|---|---|---|---|---|---|
| completeness | DP-B01 | blocking | accept-closed | reviewer 确认 CLOSED | 无追加 | Round 3 |
| completeness | DP-B02 | blocking | accept | 无目标脸反例成立 | 图片处理前显式检测目标脸；无脸返回 False 且不写输出；新增测试 | Round 3 |
| completeness | DP-B03 | blocking | accept | fp_ui/mapper 漂移成立 | request 深拷贝 map 并冻结 fp_ui；mapper 生命周期保持配置禁用，关闭/提交后恢复 | Round 3 |
| completeness | DP-B04 | blocking | accept | mapping/file task temp ID 不一致成立 | mapping worker 激活自身 task runtime；file task 从冻结 map location 解析同一目录进行编码和清理；新增目录一致性测试 | Round 3 |
| completeness | DP-NB01 | blocking | accept | 终态竞态成立 | Cancelling 只允许 Cancelled；新增 guard 测试；最终 commit+terminal publish 与 cancel request 使用同一 token lock 原子化 | Round 3 |
| completeness | DP-NB02 | blocking | accept | Qt abort 真实复现成立 | MainWindow close 对四类 worker 请求取消并等待安全退出，再 destroy；新增生命周期测试 | Round 3 |

### Closure Status

- Blocking findings found: yes
- Accepted blocking findings fixed: yes
- Blocking re-review completed: yes
- Blocking re-review passed: no
- Blocking re-review round links:
  - Round 2
  - Round 3 pending
- Blocking re-review launch records:
  - `/root/progress_closure_review`
  - Round 3 pending
- Rejected findings backed by evidence: n/a
- Deferred findings documented: yes
- Implementation completeness gaps resolved or accepted by user: pending Round 3
- Target benefit warnings recorded: yes
- Blocked reason: Round 2 found remaining/new blockers
- Allowed to proceed: no

## Round 3: Final Blocking Closure

### Review Input

#### Objective

只验证 Round 2 的 DP-B02、DP-B03、DP-B04、DP-NB01、DP-NB02 是否关闭，并检查 `ce4abd1` 是否引入新阻断回归。

#### Change Introduction

新增目标脸显式失败；冻结 fp_ui 并深拷贝 mapping；mapping task 目录通过 frozen frame locations 贯穿编码；取消与最终提交原子化；MainWindow close 协作取消并等待所有后台 worker。

#### Verification Status

- 90 tests passed。
- compileall、Ruff、diff check passed。
- `modules/core.py` 500 行，`modules/progress.py` 485 行。

#### Reviewer Instructions

- Fresh session, no inherited context, read-only.
- 对五个 blocker 分别给 CLOSED/STILL OPEN 及生产证据。
- 只报告由这些修复造成的新 blocking regression；非阻断残余单列。

### Reviewer Timeout Policy

| Complexity | Initial Wait | Extension | Max Attempts Per Role | Blocking Closure Behavior |
|---|---:|---:|---:|---|
| complex | 10 minutes | one bounded 5-minute extension | 2 | cannot pass if review is unavailable |

### Reviewer Selection

| Reviewer | Reason Selected | Risk Area |
|---|---|---|
| implementation-completeness-adversary | 必须以新会话复验 Round 2 接线反例，而非相信主代理修复声明 | 五个 blocker 的生产闭环 |

### Reviewer Launch Records

| Reviewer | Internal Mechanism | Session / Job ID | Trace Source | Context Forked | Input Packet | Context Explicitly Excluded | Read-only |
|---|---|---|---|---|---|---|---|
| implementation-completeness-adversary | collaboration subagent | `/root/progress_final_closure` | `spawn_agent` tool record | `fork_context=false` | Round 3 Review Input | main-agent history, reasoning, drafts and conclusions | yes |

### Reviewer Outputs

#### R3

##### Summary

Round 3 仍失败：DP-B04、DP-NB01、DP-NB02 关闭；DP-B02、DP-B03 仍开放；新增 DP-NB03（mapping 取消遗留 task-id 抽帧目录）。

##### Blocking Closure Matrix

| Finding | Verdict | Counterexample |
|---|---|---|
| DP-B02 | STILL OPEN | map_faces 图片分支不检测目标脸，空 map/无脸仍写原图并返回 True |
| DP-B03 | STILL OPEN | 失败 cleanup 删除 frozen mapping frame paths，retry 复用请求但资产已不存在 |
| DP-B04 | CLOSED | mapping runtime location 经 frozen request 传入处理、编码和成功清理 |
| DP-NB01 | CLOSED | Cancelling guard 与 token 原子 commit 两种交错均正确 |
| DP-NB02 | CLOSED | 真实四类 QThread close 复现均取消并 join，无 abort |

##### New Blocking Findings

- `DP-NB03`：mapping 抽帧在 task-id 目录执行；取消发生于 extract 完成后、location 入 map 前，generic PreviewWorker 没有清理该目录，重复操作可耗尽磁盘。

### Main Agent Response

| Reviewer | Finding | Severity | Decision | Action Taken | Follow-up |
|---|---|---|---|---|---|
| completeness | DP-B02 | blocking | accept | map 分支要求非空映射并显式检测目标脸；无脸返回 False；新增测试 | Round 4 |
| completeness | DP-B03 | blocking | accept | 显式失败/异常保留 frozen mapping frames 供 retry；成功清理，取消因无 retry 仍清理；新增失败/取消资产测试 | Round 4 |
| completeness | DP-NB03 | blocking | accept | MainWindow 保存 mapping target/task_id；mapping worker Failed/Cancelled 终态按精确 task-id 清理未交付目录；新增测试 | Round 4 |

### Closure Status

- Blocking findings found: yes
- Accepted blocking findings fixed: yes
- Blocking re-review completed: yes
- Blocking re-review passed: no
- Blocking re-review round links:
  - Round 2
  - Round 3
  - Round 4 pending
- Blocking re-review launch records:
  - `/root/progress_closure_review`
  - `/root/progress_final_closure`
  - Round 4 pending
- Deferred findings documented: yes
- Blocked reason: Round 3 retained two blockers and found one new blocker
- Allowed to proceed: no

## Round 4: Final Asset-Lifecycle Closure

### Review Input

#### Objective

验证 DP-B02、DP-B03、DP-NB03 的最后三个反例是否关闭，并确认 `4a2cbbe` 没有新阻断回归。

#### Verification Status

- 94 tests passed。
- compileall、Ruff、diff check passed。
- 目标脸、失败重试资产、取消清理和 mapping worker task-id 清理均新增测试。

#### Reviewer Instructions

- Fresh read-only session，无继承上下文。
- 对三个 blocker 给 CLOSED/STILL OPEN 与生产反例。
- 检查失败→retry→成功和 mapping cancel 的资产生命周期。
- 只把 correctness/data-loss/process-abort/disk-exhaustion 级问题列为新 blocker。

### Reviewer Timeout Policy

| Complexity | Initial Wait | Extension | Max Attempts Per Role | Blocking Closure Behavior |
|---|---:|---:|---:|---|
| normal | 8 minutes | one bounded 4-minute extension | 2 | cannot pass if review is unavailable |

### Reviewer Selection

| Reviewer | Reason Selected | Risk Area |
|---|---|---|
| implementation-completeness-adversary | 最后范围是 mapping 和输出资产生产生命周期 | 假成功、retry 资产、cancel 清理 |

### Reviewer Launch Records

| Reviewer | Internal Mechanism | Session / Job ID | Trace Source | Context Forked | Input Packet | Context Explicitly Excluded | Read-only |
|---|---|---|---|---|---|---|---|
| implementation-completeness-adversary | collaboration subagent | `/root/progress_asset_closure` | `spawn_agent` tool record | `fork_context=false` | Round 4 Review Input | main-agent history, reasoning, drafts and conclusions | yes |

### Reviewer Outputs

#### R4

Round 4 失败，三个目标均有生产反例：

| Finding | Verdict | Counterexample |
|---|---|---|
| DP-B02 | STILL OPEN | 非空但缺 source/target face 的 mapping 仍调用 `process_frame_v2()`，未换脸原图被写出并返回 True |
| DP-B03 | STILL OPEN | encoding failure 在生命周期保护前调用 `clean_temp()` 删除重试帧；处理器还会原地改写唯一映射帧 |
| DP-NB03 | STILL OPEN | `closeEvent()` 等待 worker 后立即退出，queued finished slot 未执行时映射 task-id 目录仍存在 |

验证证据：94/94 tests passed；非法映射、编码失败、原帧变异和真实 Qt close 均由 reviewer 独立复现。结论为 FAIL。

### Main Agent Response

| Finding | Decision | Action Taken | Follow-up |
|---|---|---|---|
| DP-B02 | accept | 图片映射提交前验证可用 source/target pair；many-faces 同时要求默认源脸；非法映射不调用处理函数也不写输出 | Round 5 |
| DP-B03 | accept | 原映射帧改为不可变 retry asset；每次文件任务复制到 task-owned working directory，处理/编码只操作副本；失败保留原资产，成功/取消按 keep_frames 清理 | Round 5 |
| DP-NB03 | accept | `closeEvent()` 在 join 后按保存的 target/task-id 同步清理映射目录，不依赖 Qt queued slot | Round 5 |

### Closure Status

- Blocking re-review completed: yes
- Blocking re-review passed: no
- Blocked reason: Round 4 retained all three scoped blockers
- Allowed to proceed: no

## Round 5: Retry And Frame-Failure Closure

### Review Input

#### Objective

验证提交 `4858738` 是否关闭非法图片映射、映射重试资产和关闭时目录清理，并检查 working-copy 设计是否产生新阻断。

#### Verification Status

- 主代理：99 tests passed，compileall、diff check passed。
- Reviewer：对提交创建隔离归档，独立运行 99 项测试与生产反例。

#### Reviewer Instructions

- Read-only；自行构造 invalid mapping、失败→同请求重试、逐帧异常、成功/取消清理和真实 QThread close 反例。
- 只报告 correctness、data-loss、process-abort、disk-exhaustion 级阻断。

### Reviewer Selection And Launch

| Reviewer | Session | Scope | Read-only |
|---|---|---|---|
| implementation-completeness-adversary | `/root/progress_round5_closure` | DP-B02、DP-B03、DP-NB03 与新阻断回归 | yes |

### Reviewer Outputs

#### R5

Round 5 结论 FAIL：DP-B02、DP-NB03 已关闭，DP-B03 仍有两个根因级阻断。

| Finding | Verdict | Independent evidence |
|---|---|---|
| DP-B02 | CLOSED | 空映射、缺 source/target、many-faces 缺默认源脸、目标无脸共 6 个反例均 False、无写出；有效映射对照成功 |
| DP-NB03 | CLOSED | 真实 PreviewWorker/QThread 且不运行 event loop，`closeEvent()` 返回前精确目录已清理，兄弟任务与目标视频保留 |
| DP-B03 request immutability | STILL OPEN | `activate()` 只浅拷贝 tuple 外层；working path 污染冻结 request，第二次重试复制已删除路径并抛 FileNotFoundError；成功/取消也清不到原 mapping 目录 |
| DP-B03 frame failure | STILL OPEN | `process_frame_v2` 原始异常被替换为原帧并继续；高保真文件任务最终 state=succeeded 且提交输出 |

非阻断残余：映射抽帧中的 FFmpeg 子进程仍不可协作取消，关闭可能等待其自然返回，但最终清理正确。

### Main Agent Response

| Finding | Decision | Action Taken | Follow-up |
|---|---|---|---|
| DP-B03 request immutability | accept | `FileTaskRequest.activate()` 每次深拷贝整个 mapping；新增同一冻结请求连续失败后再次准备测试 | Round 6 |
| DP-B03 frame failure | accept | 磁盘逐帧处理用显式 bool 沿现有接口传播；读/处理/写已有 Python 异常原样抛出；core 对明确 False 进入 Failed，不提交输出 | Round 6 |

### Closure Status

- Blocking findings found: yes
- Accepted blocking findings fixed: yes
- Blocking re-review completed: yes
- Blocking re-review passed: no
- Blocking re-review round links:
  - Round 2
  - Round 3
  - Round 4
  - Round 5
  - Round 6 pending
- Blocked reason: Round 5 retained DP-B03 request mutation and swallowed frame errors
- Allowed to proceed: no

## Round 6: Final Production Closure

### Review Input

#### Objective

验证提交 `f2014ca` 的冻结请求深拷贝和逐帧明确失败传播，并重新扫描所有已关闭阻断项是否回归。

#### Verification Status

- 102 tests passed。
- compileall、`git diff --check` passed。
- `modules/core.py` 500 行；新增同请求二次重试、显式 frame failure 与原异常传播测试。

### Reviewer Selection And Launch

| Reviewer | Session | Scope | Read-only |
|---|---|---|---|
| implementation-completeness-adversary | `/root/progress_round6_closure` | DP-B03 最终封闭及 B02/NB03 回归 | yes |

### Reviewer Outputs

#### R6

最终封闭复核 PASS。Reviewer 对提交
`f2014ca0d12395e5b8fa83699fa5294198d58888` 构造了不依赖仓库现有断言的完整生产路径反例。

| Item | Verdict | Independent evidence |
|---|---|---|
| 同一冻结请求失败后重试 | CLOSED | 首次编码失败保留旧正式输出；同一 request 第二次完整处理、编码并成功 |
| 原 mapping 稳定性 | CLOSED | request 路径始终为原路径；失败前后 PNG 字节一致；成功按 keep_frames 清理 |
| 工作副本隔离 | CLOSED | 两次 task-id 使用不同目录，失败与成功后均按约定清理 |
| keep_frames 生命周期 | CLOSED | 成功/取消 × True/False 四种组合全部符合 |
| 读帧失败 | CLOSED | None 明确失败；异常保留原对象、类型和消息 |
| 处理失败 | CLOSED | 原异常及 None 均阻止编码和正式输出提交 |
| 写帧失败 | CLOSED | False 明确失败；异常原样穿透 |
| 正常映射视频 | CLOSED | 工作副本、编码、校验、提交和成功终态完整 |
| 非法图片映射 | CLOSED | 畸形非空映射仍拒绝且无处理/写出 |
| closeEvent 清理 | CLOSED | 无 queued slot 时仍精确清理 mapping task 目录 |
| 新阻断回归 | PASS | 未发现 |

验证：

- 自构造高保真脚本 4/4 顶层场景通过，覆盖 6 类逐帧故障和 4 种资产保留组合。
- 定向回归 38/38 passed。
- 全量回归 102/102 passed。
- compileall、`git diff --check` passed。
- reviewer 未修改仓库。

非阻断残余：

- 同批多线程帧可能在某帧失败后完成，但仅修改 task-owned 工作副本；不会编码或提交，随后清理。
- `keep_frames=True` 会保留原 mapping 与工作副本，符合开关语义但需要用户自行管理磁盘。
- 映射抽帧中的 FFmpeg 子进程仍不可协作取消，关闭可能等待其返回；最终清理已验证。

### Closure Status

- Blocking findings found: yes
- Accepted blocking findings fixed: yes
- Blocking re-review completed: yes
- Blocking re-review passed: yes
- Blocking re-review round links:
  - Round 2
  - Round 3
  - Round 4
  - Round 5
  - Round 6
- Blocking re-review launch records:
  - `/root/progress_closure_review`
  - `/root/progress_final_closure`
  - `/root/progress_asset_closure`
  - `/root/progress_round5_closure`
  - `/root/progress_round6_closure`
- Rejected findings backed by evidence: n/a
- Deferred findings documented: yes
- Implementation completeness gaps resolved or accepted by user: yes
- Target benefit warnings recorded: yes
- Blocked reason: n/a
- Allowed to proceed: yes
