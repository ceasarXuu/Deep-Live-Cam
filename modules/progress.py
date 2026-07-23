"""Task progress domain model.

This module deliberately has no Qt or processing-module dependencies. It
calculates trustworthy progress snapshots from explicit stage and unit data.
"""

from __future__ import annotations

import time
import threading
import uuid
from collections import deque
from dataclasses import dataclass, replace
from typing import Callable, Iterable, Optional

from modules.progress_types import (
    CancellationToken,
    ProgressStage,
    TaskCancelled,
    TaskState,
)

__all__ = [
    "CancellationToken",
    "ProgressStage",
    "TaskCancelled",
    "TaskState",
]


@dataclass(frozen=True)
class StageSpec:
    stage: ProgressStage
    weight: float


@dataclass(frozen=True)
class ProgressSnapshot:
    task_id: str
    state: TaskState
    stage: Optional[ProgressStage] = None
    stage_fraction: Optional[float] = None
    overall_fraction: float = 0.0
    completed: Optional[float] = None
    total: Optional[float] = None
    unit: str = ""
    message: str = ""
    elapsed_seconds: float = 0.0
    units_per_second: Optional[float] = None
    eta_seconds: Optional[float] = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    output_path: Optional[str] = None
    fps: Optional[float] = None
    frame_time_ms: Optional[float] = None
    dropped_frames: int = 0
    performance_limited: bool = False


class ProgressPlan:
    def __init__(self, stages: Iterable[StageSpec]):
        stage_list = list(stages)
        total_weight = sum(stage.weight for stage in stage_list)
        if not stage_list or total_weight <= 0:
            raise ValueError("progress plan requires positive stage weights")
        self.stages = tuple(
            StageSpec(stage.stage, stage.weight / total_weight)
            for stage in stage_list
        )

    @classmethod
    def image(cls, enhancer_enabled: bool = True) -> "ProgressPlan":
        stages = [
            StageSpec(ProgressStage.PREPARE, 0.08),
            StageSpec(ProgressStage.MODEL_PREPARE, 0.10),
            StageSpec(ProgressStage.SWAP, 0.52),
        ]
        if enhancer_enabled:
            stages.append(StageSpec(ProgressStage.ENHANCE, 0.25))
        stages.append(StageSpec(ProgressStage.VERIFY, 0.05))
        return cls(stages)

    @classmethod
    def video(
        cls,
        enhancer_enabled: bool = True,
        audio_enabled: bool = True,
    ) -> "ProgressPlan":
        stages = [
            StageSpec(ProgressStage.PREPARE, 0.05),
            StageSpec(ProgressStage.MODEL_PREPARE, 0.08),
            StageSpec(ProgressStage.SWAP, 0.57),
        ]
        if enhancer_enabled:
            stages.append(StageSpec(ProgressStage.ENHANCE, 0.15))
        stages.append(StageSpec(ProgressStage.ENCODE, 0.10))
        if audio_enabled:
            stages.append(StageSpec(ProgressStage.AUDIO, 0.03))
        stages.append(StageSpec(ProgressStage.VERIFY, 0.02))
        return cls(stages)

    @classmethod
    def preview(cls, enhancer_enabled: bool = True) -> "ProgressPlan":
        stages = [
            StageSpec(ProgressStage.PREPARE, 0.20),
            StageSpec(ProgressStage.MODEL_PREPARE, 0.20),
            StageSpec(ProgressStage.SWAP, 0.40),
        ]
        if enhancer_enabled:
            stages.append(StageSpec(ProgressStage.ENHANCE, 0.15))
        stages.append(StageSpec(ProgressStage.VERIFY, 0.05))
        return cls(stages)

    @classmethod
    def mapping(cls) -> "ProgressPlan":
        return cls(
            [
                StageSpec(ProgressStage.PREPARE, 0.20),
                StageSpec(ProgressStage.DETECT, 0.80),
            ]
        )

    @classmethod
    def live(cls) -> "ProgressPlan":
        return cls(
            [
                StageSpec(ProgressStage.LIVE_START, 0.25),
                StageSpec(ProgressStage.MODEL_PREPARE, 0.50),
                StageSpec(ProgressStage.FIRST_FRAME, 0.25),
                StageSpec(ProgressStage.LIVE_RUNNING, 0.01),
            ]
        )

    @property
    def stage_ids(self) -> tuple[ProgressStage, ...]:
        return tuple(stage.stage for stage in self.stages)

    def weight_for(self, stage: ProgressStage) -> float:
        for spec in self.stages:
            if spec.stage is stage:
                return spec.weight
        raise ValueError(f"stage is not in progress plan: {stage.value}")

    def overall_fraction(
        self,
        current: ProgressStage,
        current_fraction: Optional[float],
    ) -> float:
        completed_weight = 0.0
        for spec in self.stages:
            if spec.stage is current:
                fraction = (
                    0.0
                    if current_fraction is None
                    else max(0.0, min(1.0, current_fraction))
                )
                return min(1.0, completed_weight + spec.weight * fraction)
            completed_weight += spec.weight
        raise ValueError(f"stage is not in progress plan: {current.value}")


class ProgressTracker:
    def __init__(
        self,
        plan: ProgressPlan,
        *,
        task_id: Optional[str] = None,
        clock: Callable[[], float] = time.monotonic,
        publish: Optional[Callable[[ProgressSnapshot], None]] = None,
    ):
        self.plan = plan
        self._clock = clock
        self._publish = publish
        self._lock = threading.RLock()
        self._closed = False
        self._task_started_at = clock()
        self._stage_started_at = self._task_started_at
        self._max_completed = 0.0
        self._samples = deque(maxlen=30)
        self._max_overall = 0.0
        self._auxiliary_stage = False
        self._snapshot = ProgressSnapshot(
            task_id=task_id or uuid.uuid4().hex,
            state=TaskState.IDLE,
        )

    @property
    def snapshot(self) -> ProgressSnapshot:
        with self._lock:
            return self._snapshot

    def start_stage(
        self,
        stage: ProgressStage,
        *,
        total: Optional[float] = None,
        unit: str = "",
        message: str = "",
    ) -> ProgressSnapshot:
        self.plan.weight_for(stage)
        self._auxiliary_stage = False
        now = self._clock()
        self._stage_started_at = now
        self._max_completed = 0.0
        self._samples.clear()
        self._samples.append((now, 0.0))
        overall = self.plan.overall_fraction(stage, None)
        self._max_overall = max(self._max_overall, overall)
        state = (
            TaskState.PREPARING
            if stage is ProgressStage.PREPARE
            else TaskState.RUNNING
        )
        return self._set_snapshot(
            state=state,
            stage=stage,
            stage_fraction=None,
            overall_fraction=self._max_overall,
            completed=0.0 if total is not None else None,
            total=total,
            unit=unit,
            message=message,
            units_per_second=None,
            eta_seconds=None,
            error_type=None,
            error_message=None,
        )

    def start_auxiliary_stage(
        self,
        stage: ProgressStage,
        *,
        total: Optional[float] = None,
        unit: str = "",
        message: str = "",
    ) -> ProgressSnapshot:
        self._auxiliary_stage = True
        self._stage_started_at = self._clock()
        self._max_completed = 0.0
        self._samples.clear()
        self._samples.append((self._stage_started_at, 0.0))
        return self._set_snapshot(
            state=TaskState.PREPARING,
            stage=stage,
            stage_fraction=None,
            completed=0.0 if total is not None else None,
            total=total,
            unit=unit,
            message=message,
            units_per_second=None,
            eta_seconds=None,
            error_type=None,
            error_message=None,
        )

    def update(
        self,
        completed: float,
        *,
        total: Optional[float] = None,
        message: Optional[str] = None,
    ) -> ProgressSnapshot:
        if self._snapshot.stage is None:
            raise RuntimeError("cannot update progress before a stage starts")
        now = self._clock()
        active_total = total if total is not None else self._snapshot.total
        self._max_completed = max(self._max_completed, max(0.0, completed))
        if (
            not self._samples
            or self._samples[-1][1] != self._max_completed
        ):
            self._samples.append((now, self._max_completed))
        while (
            len(self._samples) > 2
            and now - self._samples[0][0] > 5.0
        ):
            self._samples.popleft()
        stage_fraction = None
        if active_total is not None and active_total > 0:
            self._max_completed = min(self._max_completed, active_total)
            stage_fraction = self._max_completed / active_total
        overall = (
            self._max_overall
            if self._auxiliary_stage
            else self.plan.overall_fraction(
                self._snapshot.stage,
                stage_fraction,
            )
        )
        self._max_overall = max(self._max_overall, overall)

        stage_elapsed = max(0.0, now - self._stage_started_at)
        speed = None
        eta = None
        if (
            self._max_completed > 0
            and stage_elapsed > 0
            and (self._max_completed >= 10 or stage_elapsed >= 2)
        ):
            sample_started_at, sample_started_value = self._samples[0]
            sample_elapsed = now - sample_started_at
            if sample_elapsed > 0:
                speed = (
                    self._max_completed - sample_started_value
                ) / sample_elapsed
            if (
                active_total is not None
                and speed is not None
                and speed > 0
            ):
                eta = max(0.0, active_total - self._max_completed) / speed

        changes = {
            "stage_fraction": stage_fraction,
            "overall_fraction": self._max_overall,
            "completed": self._max_completed,
            "total": active_total,
            "units_per_second": speed,
            "eta_seconds": eta,
        }
        if message is not None:
            changes["message"] = message
        return self._set_snapshot(**changes)

    def complete_stage(self, message: Optional[str] = None) -> ProgressSnapshot:
        if self._snapshot.stage is None:
            raise RuntimeError("cannot complete progress before a stage starts")
        overall = self.plan.overall_fraction(self._snapshot.stage, 1.0)
        self._max_overall = max(self._max_overall, overall)
        changes = {
            "stage_fraction": 1.0,
            "overall_fraction": self._max_overall,
            "completed": (
                self._snapshot.total
                if self._snapshot.total is not None
                else self._snapshot.completed
            ),
            "units_per_second": None,
            "eta_seconds": None,
        }
        if message is not None:
            changes["message"] = message
        return self._set_snapshot(**changes)

    def complete_auxiliary_stage(
        self,
        message: Optional[str] = None,
    ) -> ProgressSnapshot:
        changes = {
            "stage_fraction": 1.0,
            "completed": (
                self._snapshot.total
                if self._snapshot.total is not None
                else self._snapshot.completed
            ),
            "units_per_second": None,
            "eta_seconds": None,
        }
        if message is not None:
            changes["message"] = message
        return self._set_snapshot(**changes)

    def note(self, message: str) -> ProgressSnapshot:
        return self._set_snapshot(message=message)

    def succeeded(
        self,
        *,
        output_path: Optional[str] = None,
        message: str = "",
    ) -> ProgressSnapshot:
        self._max_overall = 1.0
        return self._set_snapshot(
            state=TaskState.SUCCEEDED,
            stage_fraction=1.0,
            overall_fraction=1.0,
            message=message,
            units_per_second=None,
            eta_seconds=0.0,
            output_path=output_path,
        )

    def failed(self, error: BaseException) -> ProgressSnapshot:
        return self._set_snapshot(
            state=TaskState.FAILED,
            units_per_second=None,
            eta_seconds=None,
            error_type=type(error).__name__,
            error_message=str(error),
        )

    def failed_status(self, message: str) -> ProgressSnapshot:
        return self._set_snapshot(
            state=TaskState.FAILED,
            units_per_second=None,
            eta_seconds=None,
            error_type=None,
            error_message=message,
        )

    def cancelling(self, message: str = "") -> ProgressSnapshot:
        return self._set_snapshot(
            state=TaskState.CANCELLING,
            message=message or self._snapshot.message,
            units_per_second=None,
            eta_seconds=None,
        )

    def cancelled(self, message: str = "") -> ProgressSnapshot:
        return self._set_snapshot(
            state=TaskState.CANCELLED,
            message=message or self._snapshot.message,
            units_per_second=None,
            eta_seconds=None,
            error_type=None,
            error_message=None,
        )

    def live(
        self,
        *,
        fps: float,
        frame_time_ms: float,
        dropped_frames: int,
        performance_limited: bool,
    ) -> ProgressSnapshot:
        return self._set_snapshot(
            state=TaskState.LIVE,
            stage=ProgressStage.LIVE_RUNNING,
            stage_fraction=None,
            units_per_second=None,
            eta_seconds=None,
            fps=max(0.0, fps),
            frame_time_ms=max(0.0, frame_time_ms),
            dropped_frames=max(0, dropped_frames),
            performance_limited=performance_limited,
            message="实时处理已启动",
        )

    def idle(self, message: str = "") -> ProgressSnapshot:
        self._closed = True
        return self._set_snapshot(
            state=TaskState.IDLE,
            stage=None,
            stage_fraction=None,
            completed=None,
            total=None,
            unit="",
            message=message,
            units_per_second=None,
            eta_seconds=None,
            fps=None,
            frame_time_ms=None,
            dropped_frames=0,
            performance_limited=False,
        )

    def _set_snapshot(self, **changes) -> ProgressSnapshot:
        terminal_states = {
            TaskState.CANCELLED,
            TaskState.FAILED,
            TaskState.SUCCEEDED,
        }
        proposed_state = changes.get("state")
        with self._lock:
            current_state = self._snapshot.state
            if current_state in terminal_states:
                if proposed_state is not current_state:
                    return self._snapshot
            if self._closed and proposed_state is not TaskState.IDLE:
                return self._snapshot
            if (
                current_state is TaskState.CANCELLING
                and proposed_state
                in {
                    TaskState.PREPARING,
                    TaskState.RUNNING,
                    TaskState.LIVE,
                }
            ):
                return self._snapshot
            changes["elapsed_seconds"] = max(
                0.0,
                self._clock() - self._task_started_at,
            )
            self._snapshot = replace(self._snapshot, **changes)
            snapshot = self._snapshot
        if self._publish is not None:
            self._publish(snapshot)
        return snapshot
