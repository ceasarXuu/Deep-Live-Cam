"""File-task lifecycle coordination for progress and staged outputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressTracker,
    TaskCancelled,
)
from modules.utilities import (
    cleanup_task_artifacts,
    get_staged_output_path,
    has_image_extension,
)


@dataclass(frozen=True)
class FileTaskContext:
    tracker: ProgressTracker
    cancel_token: CancellationToken
    target_path: str
    staged_output_path: str

    @classmethod
    def create(
        cls,
        *,
        target_path: str,
        output_path: str,
        frame_processors: Iterable[str],
        audio_enabled: bool,
        tracker: ProgressTracker | None,
        cancel_token: CancellationToken | None,
    ) -> "FileTaskContext":
        enhancer_enabled = any(
            name.startswith("face_enhancer")
            for name in frame_processors
        )
        if tracker is None:
            if has_image_extension(target_path or ""):
                plan = ProgressPlan.image(
                    enhancer_enabled=enhancer_enabled
                )
            else:
                plan = ProgressPlan.video(
                    enhancer_enabled=enhancer_enabled,
                    audio_enabled=audio_enabled,
                )
            tracker = ProgressTracker(plan)
        return cls(
            tracker=tracker,
            cancel_token=cancel_token or CancellationToken(),
            target_path=target_path,
            staged_output_path=get_staged_output_path(
                output_path,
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
        try:
            process(
                self.tracker,
                self.cancel_token,
                self.staged_output_path,
            )
        except TaskCancelled:
            self._cleanup()
            self.tracker.cancelled("处理已安全取消")
        except Exception as error:
            self._cleanup()
            self.tracker.failed(error)
            raise

    def _cleanup(self) -> None:
        cleanup_task_artifacts(
            self.target_path,
            self.staged_output_path,
        )
