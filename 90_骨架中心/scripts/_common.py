"""工作空间极薄公共模块（纯标准库，无副作用，严格 <=80 行）。"""

from __future__ import annotations

import json
import re
from pathlib import Path

_KEY_MAP = {
    "编号": "id",
    "模式": "mode",
    "状态": "status",
    "当前门": "gate",
    "更新日期": "updated",
}
_BRACKET_RE = re.compile(r"^(.*?)\s*[（(]([^（）()]*)[）)]\s*$")
_ARCH_RE = re.compile(r"架构版本\s*[：:]\s*([^\s｜|，,；;]+)")


def find_workspace_root() -> Path:
    """基于脚本自身位置动态定位工作空间根目录，零硬编码路径。"""
    return Path(__file__).resolve().parents[2]


def load_config(root: Path) -> dict:
    """读取 90_骨架中心/config.json 配置表。"""
    cfg_path = root / "90_骨架中心" / "config.json"
    with cfg_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _clean_token(text: str) -> str:
    """剥离前后空白、Markdown 加粗与反引号修饰。"""
    prev = None
    cur = text.strip()
    while cur != prev:
        prev = cur
        cur = cur.strip().strip("*`_").strip()
    return cur


def parse_project_meta(path: Path) -> dict[str, str]:
    """仅扫描前 20 行（遇首个 ## 标题停止），宽容解析 5 行纯文本元信息。"""
    if not path.is_file():
        return {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}

    meta: dict[str, str] = {}
    for line in lines[:20]:
        if re.match(r"^##\s", line):
            break
        stripped = re.sub(r"^[\s\-\*•]+", "", line).strip()
        if not stripped:
            continue
        sep_pos = min(
            (p for p in (stripped.find("："), stripped.find(":")) if p != -1),
            default=-1,
        )
        if sep_pos == -1:
            continue
        raw_key = _clean_token(stripped[:sep_pos])
        key = _KEY_MAP.get(raw_key)
        if not key:
            continue
        raw_val = _clean_token(stripped[sep_pos + 1 :])
        m = _BRACKET_RE.match(raw_val)
        if m:
            val_main, note = _clean_token(m.group(1)), m.group(2)
            if key == "mode":
                arch_m = _ARCH_RE.search(note)
                if arch_m:
                    meta["arch"] = _clean_token(arch_m.group(1))
            raw_val = val_main
        meta[key] = raw_val
    return meta
