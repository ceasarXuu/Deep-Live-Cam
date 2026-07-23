"""File-task lifecycle coordination for progress and staged outputs."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Callable, Sequence

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressStage,
    ProgressTracker,
    TaskCancelled,
)
from modules.utilities import (
    cleanup_mapped_frame_artifacts,
    cleanup_task_artifacts,
    get_staged_output_path,
    has_image_extension,
    commit_staged_output,
)
from modules.task_runtime import activate
from modules.task_request import FileTaskRequest


@dataclass(frozen=True)
class FileTaskContext:
    tracker: ProgressTracker
    cancel_token: CancellationToken
    request: FileTaskRequest
    staged_output_path: str

    @classmethod
    def create(
        cls,
        *,
        request: FileTaskRequest,
        tracker: ProgressTracker | None,
        cancel_token: CancellationToken | None,
    ) -> "FileTaskContext":
        enhancer_enabled = any(
            name.startswith("face_enhancer")
            for name in request.frame_processors
        )
        if tracker is None:
            if has_image_extension(request.target_path):
                plan = ProgressPlan.image(
                    enhancer_enabled=enhancer_enabled
                )
            else:
                plan = ProgressPlan.video(
                    enhancer_enabled=enhancer_enabled,
                    audio_enabled=request.keep_audio,
                )
            tracker = ProgressTracker(plan)
        return cls(
            tracker=tracker,
            cancel_token=cancel_token or CancellationToken(),
            request=request,
            staged_output_path=get_staged_output_path(
                request.output_path,
                tracker.snapshot.task_id,
            ),
        )

    def execute(
        self,
        process: Callable[
            [ProgressTracker, CancellationToken, str],
            None,
        ],
    ) -> None:
        started_at = time.monotonic()
        task_id = self.tracker.snapshot.task_id
        print(
            "[DLC.TASK] "
            f"event=start task_id={task_id} kind=file "
            f"target={self.request.target_path!r} "
            f"output={self.request.output_path!r}",
            flush=True,
        )
        try:
            with self.request.activate():
                with activate(self.tracker, self.cancel_token):
                    process(
                        self.tracker,
                        self.cancel_token,
                        self.staged_output_path,
                    )
            if (
                self.tracker.snapshot.state.value == "succeeded"
                and self.request.map_faces
                and not self.request.keep_frames
            ):
                cleanup_mapped_frame_artifacts(
                    list(self.request.mapped_frame_paths)
                )
            if self.tracker.snapshot.state.value == "failed":
                self._cleanup(preserve_mapped_frames=True)
        except TaskCancelled:
            self._cleanup()
            self.tracker.cancelled("处理已安全取消")
        except Exception as error:
            self._cleanup(preserve_mapped_frames=True)
            self.tracker.failed(error)
            raise
        finally:
            print(
                "[DLC.TASK] "
                f"event=finish task_id={task_id} "
                f"state={self.tracker.snapshot.state.value} "
                f"elapsed={time.monotonic() - started_at:.2f}",
                flush=True,
            )

    def _cleanup(
        self,
        *,
        preserve_mapped_frames: bool = False,
    ) -> None:
        print(
            "[DLC.TASK] "
            f"event=cleanup task_id={self.tracker.snapshot.task_id} "
            f"staged={self.staged_output_path!r}",
            flush=True,
        )
        cleanup_task_artifacts(
            self.request.target_path,
            self.staged_output_path,
            self.tracker.snapshot.task_id,
        )
        if (
            self.request.map_faces
            and not self.request.keep_frames
            and not preserve_mapped_frames
        ):
            cleanup_mapped_frame_artifacts(
                list(self.request.mapped_frame_paths)
            )


def prepare_file_processors(
    *,
    tracker: ProgressTracker,
    cancel_token: CancellationToken,
    processors: Sequence,
    report_status: Callable[[str], None],
) -> bool:
    tracker.start_stage(
        ProgressStage.PREPARE,
        message="检查输入",
    )
    cancel_token.raise_if_cancelled()
    tracker.complete_stage("输入检查完成")

    for processor in processors:
        previous_message = tracker.snapshot.message
        if not processor.pre_check():
            message = (
                tracker.snapshot.message
                if tracker.snapshot.message != previous_message
                else ""
            ) or (
                f"{processor.NAME} 模型检查失败"
            )
            report_status(message)
            tracker.failed_status(message)
            return False
        cancel_token.raise_if_cancelled()

    tracker.start_stage(
        ProgressStage.MODEL_PREPARE,
        message="加载并准备模型",
    )
    for processor in processors:
        previous_message = tracker.snapshot.message
        if not processor.pre_start():
            message = (
                tracker.snapshot.message
                if tracker.snapshot.message != previous_message
                else ""
            ) or f"{processor.NAME} 准备失败"
            report_status(message)
            tracker.failed_status(message)
            return False
        cancel_token.raise_if_cancelled()
    tracker.complete_stage("模型准备完成")
    return True


def finalize_file_output(
    *,
    tracker: ProgressTracker,
    cancel_token: CancellationToken,
    staged_path: str,
    output_path: str,
    validation_message: str,
    success_message: str,
    after_commit: Callable[[], None] | None = None,
) -> None:
    """Commit and publish success atomically against cancellation."""

    def commit() -> None:
        commit_staged_output(staged_path, output_path)
        if after_commit is not None:
            after_commit()
        tracker.complete_stage(validation_message)
        tracker.succeeded(
            output_path=output_path,
            message=success_message,
        )

    cancel_token.run_if_active(commit)
