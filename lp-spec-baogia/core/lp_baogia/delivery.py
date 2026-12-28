# -*- coding: utf-8 -*-
"""Giao file: chép bản đã qua cổng từ thư mục làm việc ra thư mục giao, cất bản cũ sang thư mục lưu, không bao giờ ghi đè hay xoá.
Tên tệp giao có chỗ `{ngay}`: bản mang ngày khác của cùng tên cũng được cất, để thư mục giao chỉ còn đúng một bản đang dùng."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

DATE_SLOT = "{ngay}"
DATE_PATTERN = r"\d{8}"
TEMP_SUFFIX = ".dang-chep"


class DeliveryError(ValueError):
    """Khai báo giao file sai, thiếu tệp nguồn, hoặc tệp đích đang mở."""


@dataclass(frozen=True)
class DeliveryItem:
    source: Path  # tệp trong thư mục làm việc
    target: Path  # tệp ở thư mục giao
    archived: tuple[tuple[Path, Path], ...]  # (bản cũ, chỗ cất)
    unchanged: bool  # tệp đích đã giống hệt nguồn


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_open_elsewhere(path: Path) -> bool:
    """Tệp đang mở trong Excel: có tệp khoá ~$ cạnh nó hoặc không mở ghi được."""
    if (path.parent / f"~${path.name}").exists():
        return True
    try:
        with path.open("r+b"):
            return False
    except PermissionError:
        return True


def _free_name(folder: Path, name: str, stamp: str) -> Path:
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate, n = folder / f"{stem}_cat-{stamp}{suffix}", 2
    while candidate.exists():
        candidate, n = folder / f"{stem}_cat-{stamp}-{n}{suffix}", n + 1
    return candidate


def _previous_versions(template: Path) -> list[Path]:
    """Mọi tệp cùng tên, khác hoặc cùng ngày, đang nằm ở thư mục giao."""
    if not template.parent.is_dir():
        return []
    pattern = re.compile(DATE_PATTERN.join(re.escape(part) for part in template.name.split(DATE_SLOT)))
    return sorted(p for p in template.parent.iterdir() if p.is_file() and pattern.fullmatch(p.name))


def plan_delivery(config_path: Path, run_dir: Path, code: str, day: str, stamp: str) -> tuple[DeliveryItem, ...]:
    """Đọc `du_an/<mã>_giao.json`, trả kế hoạch; chưa đụng tệp nào."""
    if not re.fullmatch(DATE_PATTERN, day):
        raise DeliveryError(f"ngày {day!r} phải có dạng YYYYMMDD")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        archive, entries = Path(config["thu_muc_ban_cu"]), config["tep"]
    except (OSError, json.JSONDecodeError, KeyError) as e:
        raise DeliveryError(f"khai báo giao file {config_path.name} thiếu hoặc hỏng: {e!r}") from e
    items = []
    for entry in entries:
        source, template = run_dir / entry["tu"].replace("{code}", code), Path(entry["den"])
        if not source.is_file():
            raise DeliveryError(f"chưa có {source}: chạy chuỗi trước")
        if not template.is_absolute() or not archive.is_absolute():
            raise DeliveryError("đường dẫn giao và thư mục bản cũ phải là đường dẫn tuyệt đối")
        target = template.with_name(template.name.replace(DATE_SLOT, day))
        same = target.is_file() and sha256_of(target) == sha256_of(source)
        old = [p for p in _previous_versions(template) if not (same and p == target)]
        items.append(DeliveryItem(source, target, tuple((p, _free_name(archive, p.name, stamp)) for p in old), same))
    return tuple(items)


def open_files(items: tuple[DeliveryItem, ...]) -> tuple[Path, ...]:
    return tuple(old for item in items for old, _ in item.archived if is_open_elsewhere(old))


def deliver(items: tuple[DeliveryItem, ...]) -> tuple[str, ...]:
    """Thực hiện kế hoạch. Mọi bản mới được chép và so mã băm TRƯỚC khi dời bản cũ, nên hỏng giữa chừng không làm mất bản nào."""
    busy = open_files(items)
    if busy:
        raise DeliveryError("đang mở trong chương trình khác, đóng lại rồi chạy tiếp: " + ", ".join(p.name for p in busy))
    pending = [item for item in items if not item.unchanged]
    for item in pending:
        item.target.parent.mkdir(parents=True, exist_ok=True)
        temp = item.target.with_name(item.target.name + TEMP_SUFFIX)
        shutil.copyfile(item.source, temp)
        if sha256_of(temp) != sha256_of(item.source):
            raise DeliveryError(f"chép {item.source.name} bị sai khác, chưa dời bản cũ nào")
    log = []
    for item in items:
        moved: list[tuple[Path, Path]] = []
        for old, kept in item.archived:
            kept.parent.mkdir(parents=True, exist_ok=True)
            os.rename(old, kept)  # rename trên Windows báo lỗi nếu đích đã có: không ghi đè
            moved.append((old, kept))
            log.append(f"cất   {old.name} → {kept}")
        if item.unchanged:
            log.append(f"giữ   {item.target} (đã giống bản mới)")
            continue
        try:
            os.rename(item.target.with_name(item.target.name + TEMP_SUFFIX), item.target)
        except OSError as e:
            for old, kept in reversed(moved):  # trả bản cũ về chỗ để nơi giao không bị trống
                os.rename(kept, old)
            for left in pending:
                left.target.with_name(left.target.name + TEMP_SUFFIX).unlink(missing_ok=True)  # tệp tạm do chính lượt này tạo
            raise DeliveryError(f"không đặt được {item.target.name}: {e}; đã trả bản cũ của tệp này về chỗ") from e
        log.append(f"giao  {item.target} · sha256 {sha256_of(item.target)[:12]}")
    return tuple(log)
