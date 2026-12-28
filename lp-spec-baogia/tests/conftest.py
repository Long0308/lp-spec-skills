# -*- coding: utf-8 -*-
"""Cấu hình chung cho pytest: đưa core/ vào sys.path, cung cấp đường dẫn skill."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))


@pytest.fixture(scope="session")
def skill_root() -> Path:
    return SKILL_ROOT


@pytest.fixture(scope="session")
def utf8_env() -> dict[str, str]:
    """Môi trường cho tiến trình con: in tiếng Việt không lỗi mã."""
    return {**os.environ, "PYTHONIOENCODING": "utf-8"}
