"""Lifecycle helpers for immutable mapped-video retry assets."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import modules.globals
from modules.utilities import TEMP_DIRECTORY

if TYPE_CHECKING:
    from modules.task_request import FileTaskRequest


def copy_mapped_frames_for_task(
    frame_paths: list[str],
    target_path: str,
    task_id: str,
) -> dict[str, str]:
    """Create task-owned working copies without mutating retry assets."""
    target_name, _ = os.path.splitext(os.path.basename(target_path))
    safe_task_id = "".join(
        character
        for character in task_id
        if character.isalnum() or character in {"-", "_"}
    )
    working_directory = os.path.join(
        os.path.dirname(target_path),
        TEMP_DIRECTORY,
        f"{target_name}-{safe_task_id}",
    )
    Path(working_directory).mkdir(parents=True, exist_ok=True)
    copies: dict[str, str] = {}
    destinations: set[str] = set()
    for frame_path in frame_paths:
        destination = os.path.join(
            working_directory,
            os.path.basename(frame_path),
        )
        if destination in destinations and frame_path not in copies:
            raise ValueError(
                f"Mapped frame name collision: {frame_path}"
            )
        if frame_path not in copies:
            shutil.copy2(frame_path, destination)
            copies[frame_path] = destination
            destinations.add(destination)
    return copies


def prepare_active_mapped_frames(
    request: FileTaskRequest,
    task_id: str,
) -> list[str]:
    """Redirect the active legacy map to task-owned working copies."""
    frame_paths = list(request.mapped_frame_paths)
    copies = copy_mapped_frames_for_task(
        frame_paths,
        request.target_path,
        task_id,
    )
    for mapping in modules.globals.source_target_map:
        for frame in mapping.get("target_faces_in_frame", ()):
            location = frame.get("location")
            if location in copies:
                frame["location"] = copies[location]
    return [copies[path] for path in frame_paths]
