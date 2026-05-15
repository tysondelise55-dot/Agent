from __future__ import annotations

import glob
import json
import os

from config.schema import CourseConfig


def load_course_config(path: str) -> CourseConfig:
    with open(path) as f:
        data = json.load(f)
    return CourseConfig(**data)


def load_all_courses(directory: str) -> dict[str, CourseConfig]:
    configs: dict[str, CourseConfig] = {}
    for path in sorted(glob.glob(os.path.join(directory, "*.json"))):
        cfg = load_course_config(path)
        configs[cfg.id] = cfg
    return configs
