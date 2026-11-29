"""为标准工程一键创建六行任务卡（10_任务/NN_标题/TASK.md）并同步登记索引。"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

from _common import find_workspace_root, load_config
import sync_index

INVALID_TITLE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
TASK_PREFIX_RE = re.compile(r"^(\d{2,})_")


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def clean_title(raw: str) -> str:
    s = INVALID_TITLE_RE.sub("", raw.strip())
    s = re.sub(r"\s+", "-", s).strip("-.")
    return s[:32].rstrip("-.")


def next_task_number(tasks_dir: Path) -> str:
    max_n = 0
    scan_dirs = [tasks_dir]
    arch_dir = tasks_dir / "99_归档"
    if arch_dir.is_dir():
        scan_dirs.append(arch_dir)

    for sdir in scan_dirs:
        for child in sdir.iterdir():
            if not child.is_dir() or child.name == "99_归档":
                continue
            m = TASK_PREFIX_RE.match(child.name)
            if m:
                max_n = max(max_n, int(m.group(1)))
    return f"{max_n + 1:02d}"


def render_template(src: Path, dst: Path, mapping: dict[str, str]) -> None:
    content = src.read_text(encoding="utf-8")
    for k, v in mapping.items():
        content = content.replace(f"{{{{{k}}}}}", v)
    dst.write_text(content, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="为标准工程创建六行任务卡")
    parser.add_argument("--project", required=True, help="目标标准工程路径或项目编号（如 P001）")
    parser.add_argument("--title", required=True, help="本轮任务简短动作标题")
    parser.add_argument("--gate", default="G1", help="所属阶段门（默认 G1）")
    args = parser.parse_args(argv)

    root = find_workspace_root()
    cfg = load_config(root)
    project_dir = sync_index.resolve_project_path(root, args.project)
    if not project_dir:
        print(f"[ERROR] 找不到项目目录: {args.project}", file=sys.stderr)
        return 2

    tasks_dir = project_dir / "10_任务"
    if not tasks_dir.is_dir() or not (project_dir / "01_项目现状.md").is_file():
        print(f"[ERROR] 仅标准工程支持建任务卡（缺少 10_任务/ 或 01_项目现状.md）: {project_dir}", file=sys.stderr)
        return 2

    cleaned = clean_title(args.title)
    if not cleaned:
        print("[ERROR] 任务标题清洗后为空，请提供有效中文或英文标题", file=sys.stderr)
        return 2

    task_id = next_task_number(tasks_dir)
    task_dir = tasks_dir / f"{task_id}_{cleaned}"
    if task_dir.exists():
        print(f"[ERROR] 任务目录已存在: {task_dir}", file=sys.stderr)
        return 2

    task_dir.mkdir(parents=True, exist_ok=False)
    tpl_dir = root / "90_骨架中心" / "templates" / "standard"
    mapping = {
        "TASK_ID": task_id,
        "TASK_TITLE": cleaned,
        "GATE": args.gate.strip() or "G1",
        "DATE": dt.date.today().isoformat(),
    }
    render_template(tpl_dir / "TASK.md", task_dir / "TASK.md", mapping)
    render_template(tpl_dir / "TASK_README.md", task_dir / "README.md", mapping)

    rel_task = task_dir.relative_to(root).as_posix()
    print(f"[CREATED] 任务卡已生成: {rel_task}/TASK.md")
    sync_index.sync_project(root, project_dir, cfg, apply=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
