"""Immutable file-processing request captured before a worker starts."""

from __future__ import annotations

from contextlib import contextmanager
import copy
from dataclasses import dataclass
from typing import Iterator

import modules.globals


@dataclass(frozen=True)
class FileTaskRequest:
    source_path: str
    target_path: str
    output_path: str
    frame_processors: tuple[str, ...]
    keep_fps: bool
    keep_audio: bool
    keep_frames: bool
    many_faces: bool
    map_faces: bool
    poisson_blend: bool
    color_correction: bool
    nsfw_filter: bool
    video_encoder: str | None
    video_quality: int | None
    face_swapper_enabled: bool
    opacity: float
    sharpness: float
    mouth_mask: bool
    mouth_mask_size: float
    enable_interpolation: bool
    interpolation_weight: float
    fp_ui: tuple[tuple[str, bool], ...]
    source_target_map: tuple

    @property
    def mapped_frame_paths(self) -> tuple[str, ...]:
        paths = []
        for mapping in self.source_target_map:
            for frame in mapping.get("target_faces_in_frame", ()):
                location = frame.get("location")
                if location and location not in paths:
                    paths.append(location)
        return tuple(paths)

    @classmethod
    def capture(cls) -> "FileTaskRequest":
        g = modules.globals
        return cls(
            source_path=g.source_path or "",
            target_path=g.target_path or "",
            output_path=g.output_path or "",
            frame_processors=tuple(g.frame_processors),
            keep_fps=g.keep_fps,
            keep_audio=g.keep_audio,
            keep_frames=g.keep_frames,
            many_faces=g.many_faces,
            map_faces=g.map_faces,
            poisson_blend=g.poisson_blend,
            color_correction=g.color_correction,
            nsfw_filter=g.nsfw_filter,
            video_encoder=g.video_encoder,
            video_quality=g.video_quality,
            face_swapper_enabled=g.face_swapper_enabled,
            opacity=g.opacity,
            sharpness=g.sharpness,
            mouth_mask=g.mouth_mask,
            mouth_mask_size=g.mouth_mask_size,
            enable_interpolation=g.enable_interpolation,
            interpolation_weight=g.interpolation_weight,
            fp_ui=tuple(sorted(g.fp_ui.items())),
            source_target_map=tuple(
                copy.deepcopy(g.source_target_map)
            ),
        )

    @contextmanager
    def activate(self) -> Iterator[None]:
        """Expose the frozen request to legacy processors for task duration."""
        g = modules.globals
        values = {
            field: getattr(self, field)
            for field in self.__dataclass_fields__
            if field != "source_target_map"
        }
        values["frame_processors"] = list(self.frame_processors)
        values["fp_ui"] = dict(self.fp_ui)
        values["source_target_map"] = list(
            copy.deepcopy(self.source_target_map)
        )
        previous = {field: getattr(g, field) for field in values}
        try:
            for field, value in values.items():
                setattr(g, field, value)
            yield
        finally:
            for field, value in previous.items():
                setattr(g, field, value)
