"""Qt widget for rendering task progress snapshots."""

from __future__ import annotations

import os
import time
from dataclasses import replace
from typing import Optional

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QProgressBar,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from modules.progress import ProgressSnapshot, ProgressStage, TaskState


STAGE_LABELS = {
    ProgressStage.PREPARE: "准备输入",
    ProgressStage.MODEL_DOWNLOAD: "下载模型",
    ProgressStage.MODEL_PREPARE: "准备 CoreML 模型",
    ProgressStage.DETECT: "检测人脸",
    ProgressStage.SWAP: "进行人脸交换",
    ProgressStage.ENHANCE: "增强人脸",
    ProgressStage.ENCODE: "编码视频",
    ProgressStage.AUDIO: "恢复音频",
    ProgressStage.VERIFY: "校验输出",
    ProgressStage.LIVE_START: "启动实时处理",
    ProgressStage.FIRST_FRAME: "等待首个处理帧",
    ProgressStage.LIVE_RUNNING: "实时运行中",
}


def _format_number(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.1f}"


def _format_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


class ProgressPanel(QFrame):
    cancelRequested = Signal()
    retryRequested = Signal()
    openFileRequested = Signal(str)
    openDirectoryRequested = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("progressPanel")
        self._task_id: Optional[str] = None
        self._output_path: Optional[str] = None
        self._last_snapshot: Optional[ProgressSnapshot] = None
        self._last_rendered_at = time.monotonic()
        self._stage_history: list[dict] = []
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._refresh_elapsed)
        self._elapsed_timer.start()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(7)

        header = QHBoxLayout()
        self.title_label = QLabel("处理进度")
        self.title_label.setObjectName("progressTitle")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.percent_label = QLabel("")
        header.addWidget(self.percent_label)
        root.addLayout(header)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(False)
        root.addWidget(self.progress_bar)

        self.stage_label = QLabel("")
        self.stage_label.setWordWrap(True)
        root.addWidget(self.stage_label)

        self.metrics_label = QLabel("")
        self.metrics_label.setObjectName("progressMetrics")
        self.metrics_label.setWordWrap(True)
        root.addWidget(self.metrics_label)

        actions = QHBoxLayout()
        self.cancel_button = QPushButton("取消处理")
        self.cancel_button.setObjectName("danger")
        self.cancel_button.clicked.connect(self.cancelRequested.emit)
        actions.addWidget(self.cancel_button)

        self.retry_button = QPushButton("使用原参数重试")
        self.retry_button.clicked.connect(self.retryRequested.emit)
        self.retry_button.hide()
        actions.addWidget(self.retry_button)

        self.open_file_button = QPushButton("打开文件")
        self.open_file_button.clicked.connect(self._emit_open_file)
        self.open_file_button.hide()
        actions.addWidget(self.open_file_button)

        self.open_directory_button = QPushButton("打开目录")
        self.open_directory_button.clicked.connect(self._emit_open_directory)
        self.open_directory_button.hide()
        actions.addWidget(self.open_directory_button)

        actions.addStretch(1)
        self.details_button = QToolButton()
        self.details_button.setText("展开详情 ▾")
        self.details_button.clicked.connect(self._toggle_details)
        actions.addWidget(self.details_button)
        root.addLayout(actions)

        self.details_widget = QWidget()
        details_layout = QVBoxLayout(self.details_widget)
        details_layout.setContentsMargins(0, 4, 0, 0)
        self.stage_details_label = QLabel("")
        self.stage_details_label.setWordWrap(True)
        details_layout.addWidget(self.stage_details_label)
        self.recent_status = QListWidget()
        self.recent_status.setMaximumHeight(120)
        details_layout.addWidget(self.recent_status)
        self.details_widget.hide()
        root.addWidget(self.details_widget)

    def render(self, snapshot: ProgressSnapshot) -> None:
        if snapshot.task_id != self._task_id:
            self._task_id = snapshot.task_id
            self.recent_status.clear()
            self._stage_history.clear()
        if (
            snapshot.stage is not None
            and (
                not self._stage_history
                or self._stage_history[-1]["stage"] is not snapshot.stage
            )
        ):
            if self._stage_history:
                self._stage_history[-1]["ended_at"] = (
                    snapshot.elapsed_seconds
                )
            self._stage_history.append(
                {
                    "stage": snapshot.stage,
                    "started_at": snapshot.elapsed_seconds,
                    "ended_at": None,
                }
            )
        if snapshot.state in {
            TaskState.CANCELLED,
            TaskState.FAILED,
            TaskState.SUCCEEDED,
        } and self._stage_history:
            self._stage_history[-1]["ended_at"] = snapshot.elapsed_seconds
        self._last_snapshot = snapshot
        self._last_rendered_at = time.monotonic()
        self._output_path = snapshot.output_path

        if snapshot.message:
            last_item = self.recent_status.item(self.recent_status.count() - 1)
            if last_item is None or last_item.text() != snapshot.message:
                self.recent_status.addItem(snapshot.message)
                while self.recent_status.count() > 10:
                    self.recent_status.takeItem(0)

        self._render_progress(snapshot)
        self._render_text(snapshot)
        self._render_actions(snapshot)
        self.setProperty(
            "performanceLimited",
            snapshot.performance_limited,
        )
        self.style().unpolish(self)
        self.style().polish(self)

    def _refresh_elapsed(self) -> None:
        snapshot = self._last_snapshot
        if snapshot is None or snapshot.state not in {
            TaskState.PREPARING,
            TaskState.RUNNING,
            TaskState.CANCELLING,
        }:
            return
        refreshed = replace(
            snapshot,
            elapsed_seconds=(
                snapshot.elapsed_seconds
                + time.monotonic()
                - self._last_rendered_at
            ),
        )
        self._render_text(refreshed)

    def _render_progress(self, snapshot: ProgressSnapshot) -> None:
        if snapshot.state is TaskState.LIVE:
            self.progress_bar.hide()
            self.percent_label.setText("")
            return

        self.progress_bar.show()
        is_busy = (
            snapshot.stage_fraction is None
            and snapshot.state in {TaskState.PREPARING, TaskState.RUNNING}
        )
        if is_busy:
            self.progress_bar.setRange(0, 0)
            self.percent_label.setText("")
            return

        self.progress_bar.setRange(0, 100)
        percent = round(max(0.0, min(1.0, snapshot.overall_fraction)) * 100)
        self.progress_bar.setValue(percent)
        self.percent_label.setText(f"{percent}%")

    def _render_text(self, snapshot: ProgressSnapshot) -> None:
        stage_name = STAGE_LABELS.get(snapshot.stage, "")
        if snapshot.state is TaskState.SUCCEEDED:
            self.title_label.setText("处理完成")
            self.stage_label.setText(snapshot.message or "输出已完成并校验")
        elif snapshot.state is TaskState.FAILED:
            self.title_label.setText("处理失败")
            detail = ": ".join(
                part
                for part in (snapshot.error_type, snapshot.error_message)
                if part
            )
            self.stage_label.setText(
                " · ".join(part for part in (stage_name, detail) if part)
            )
        elif snapshot.state is TaskState.CANCELLED:
            self.title_label.setText("已取消")
            self.stage_label.setText(snapshot.message or stage_name)
        elif snapshot.state is TaskState.CANCELLING:
            self.title_label.setText("正在取消…")
            self.stage_label.setText(snapshot.message or stage_name)
        elif snapshot.state is TaskState.LIVE:
            self.title_label.setText("实时运行中")
            self.stage_label.setText(snapshot.message or stage_name)
        else:
            self.title_label.setText("处理进度")
            self.stage_label.setText(snapshot.message or stage_name)

        metrics = []
        if snapshot.state is TaskState.LIVE:
            if snapshot.fps is not None:
                metrics.append(f"{snapshot.fps:.1f} FPS")
            if snapshot.frame_time_ms is not None:
                metrics.append(f"{snapshot.frame_time_ms:.1f} ms/帧")
            metrics.append(f"丢帧 {snapshot.dropped_frames}")
            self.metrics_label.setText(" · ".join(metrics))
            self.stage_details_label.setText(
                "性能受限"
                if snapshot.performance_limited
                else "实时处理稳定运行"
            )
            return
        if snapshot.completed is not None and snapshot.total is not None:
            count = (
                f"{_format_number(snapshot.completed)} / "
                f"{_format_number(snapshot.total)}"
            )
            if snapshot.unit:
                count += f" {snapshot.unit}"
            metrics.append(count)
        if snapshot.units_per_second is not None:
            suffix = f" {snapshot.unit}/秒" if snapshot.unit else "/秒"
            metrics.append(f"{snapshot.units_per_second:.1f}{suffix}")
        metrics.append(f"已用 {_format_duration(snapshot.elapsed_seconds)}")
        if snapshot.eta_seconds is not None:
            metrics.append(f"预计剩余 {_format_duration(snapshot.eta_seconds)}")
        elif snapshot.state in {TaskState.PREPARING, TaskState.RUNNING}:
            metrics.append("正在估算")
        self.metrics_label.setText(" · ".join(metrics))

        history_lines = []
        for index, entry in enumerate(self._stage_history):
            stage = entry["stage"]
            started_at = entry["started_at"]
            is_current = index == len(self._stage_history) - 1
            ended_at = entry["ended_at"]
            status = (
                "运行中"
                if is_current and ended_at is None
                else "已完成"
            )
            duration = max(
                0.0,
                (ended_at or snapshot.elapsed_seconds) - started_at,
            )
            history_lines.append(
                f"{STAGE_LABELS.get(stage, stage.value)} · "
                f"{status} · {_format_duration(duration)}"
            )
        if snapshot.stage_fraction is None and history_lines:
            history_lines[-1] += " · 阶段进度不可测"
        self.stage_details_label.setText(
            "\n".join(history_lines) or "未指定阶段"
        )

    def _render_actions(self, snapshot: ProgressSnapshot) -> None:
        active = snapshot.state in {TaskState.PREPARING, TaskState.RUNNING}
        self.cancel_button.setVisible(active)
        self.cancel_button.setEnabled(active)
        self.cancel_button.setText(
            "正在取消…" if snapshot.state is TaskState.CANCELLING else "取消处理"
        )

        failed = snapshot.state is TaskState.FAILED
        self.retry_button.setVisible(failed)

        succeeded = (
            snapshot.state is TaskState.SUCCEEDED
            and bool(snapshot.output_path)
            and os.path.isfile(snapshot.output_path)
        )
        self.open_file_button.setVisible(succeeded)
        self.open_directory_button.setVisible(succeeded)
        self.open_file_button.setEnabled(succeeded)
        self.open_directory_button.setEnabled(succeeded)

    def _toggle_details(self) -> None:
        expanded = self.details_widget.isHidden()
        self.details_widget.setVisible(expanded)
        self.details_button.setText(
            "收起详情 ▴" if expanded else "展开详情 ▾"
        )

    def _emit_open_file(self) -> None:
        if self._output_path:
            self.openFileRequested.emit(self._output_path)

    def _emit_open_directory(self) -> None:
        if self._output_path:
            self.openDirectoryRequested.emit(os.path.dirname(self._output_path))
