"""一键归档项目至 99_归档区/ 或受控删除（默认 Dry-Run，加 --execute 执行）。"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from _common import find_workspace_root, load_config
import sync_index

ZONES = ("10_标准工程", "20_轻量区", "99_归档区")


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _find_by_id(root: Path, pid: str) -> list[tuple[str, Path]]:
    target = pid.strip().upper()
    matches: list[tuple[str, Path]] = []
    for zone in ZONES:
        zpath = root / zone
        if not zpath.is_dir():
            continue
        for child in zpath.iterdir():
            if child.is_dir() and child.name.upper().startswith(target + "_"):
                matches.append((zone, child))
    return matches


def _dir_stats(path: Path) -> tuple[int, int]:
    files = 0
    total_bytes = 0
    for cur, _, filenames in os.walk(path):
        for fn in filenames:
            files += 1
            try:
                total_bytes += (Path(cur) / fn).stat().st_size
            except OSError:
                pass
    return files, total_bytes


def _fmt_size(num: int) -> str:
    size = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{num} B"


def _git_status_summary(project_dir: Path) -> str:
    if not (project_dir / ".git").exists():
        return "无独立 .git 仓库"
    res = subprocess.run(
        ["git", "status", "--short"],
        cwd=project_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        return f"git status 异常: {res.stderr.strip()}"
    lines = [l for l in res.stdout.splitlines() if l.strip()]
    return "工作区干净" if not lines else f"存在 {len(lines)} 项未提交变更"


def _update_meta_archived(project_dir: Path) -> Path | None:
    meta_file = (
        project_dir / "01_项目现状.md"
        if (project_dir / "01_项目现状.md").is_file()
        else project_dir / "README.md"
    )
    if not meta_file.is_file():
        return None
    today = dt.date.today().isoformat()
    lines = meta_file.read_text(encoding="utf-8", errors="replace").splitlines()
    new_lines: list[str] = []
    in_header = True
    for idx, line in enumerate(lines):
        if idx >= 20 or re.match(r"^##\s", line):
            in_header = False
        if in_header and re.match(r"^[\s\-\*•]*\*?`?状态`?\*?\s*[：:]", line):
            new_lines.append("- 状态：Archived")
        elif in_header and re.match(r"^[\s\-\*•]*\*?`?更新日期`?\*?\s*[：:]", line):
            new_lines.append(f"- 更新日期：{today}")
        else:
            new_lines.append(line)
    meta_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8", newline="\n")
    return meta_file


def _force_remove_readonly(func, path, _exc_info) -> None:
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        raise


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="归档或受控删除工作空间项目")
    parser.add_argument("--id", required=True, help="项目编号（如 P001）")
    parser.add_argument("--delete", action="store_true", help="受控永久删除（默认仅移入 99_归档区）")
    parser.add_argument("--execute", action="store_true", help="真正执行（默认仅 Dry-Run 预览）")
    args = parser.parse_args(argv)

    root = find_workspace_root()
    cfg = load_config(root)
    matches = _find_by_id(root, args.id)
    if not matches:
        print(f"[ERROR] 未找到编号为 {args.id} 的项目目录", file=sys.stderr)
        return 2
    if len(matches) > 1:
        found = ", ".join(f"{z}/{p.name}" for z, p in matches)
        print(f"[ERROR] 编号 {args.id} 存在多个匹配，请先人工核查: {found}", file=sys.stderr)
        return 2

    zone, src_dir = matches[0]
    file_cnt, total_bytes = _dir_stats(src_dir)
    git_summary = _git_status_summary(src_dir)
    action = "受控永久删除" if args.delete else f"移入 99_归档区/{src_dir.name}"

    print(f"目标项目: {zone}/{src_dir.name}")
    print(f"完整路径: {src_dir}")
    print(f"文件统计: {file_cnt} 个文件，共 {_fmt_size(total_bytes)}")
    print(f"Git 状态: {git_summary}")
    print(f"计划操作: {action}")

    if not args.execute:
        print("\n[DRY-RUN] 当前为预览模式，未执行任何改动；确认后请追加 --execute。")
        return 0

    if args.delete:
        # 双重边界校验，绝不越出三区范围
        allowed_parents = {(root / z).resolve() for z in ZONES}
        if src_dir.resolve().parent not in allowed_parents:
            print("[ERROR] 安全边界校验失败，拒绝删除非工作空间业务区目录", file=sys.stderr)
            return 2
        shutil.rmtree(src_dir, onexc=_force_remove_readonly)
        print(f"[DELETED] 已受控删除: {zone}/{src_dir.name}")
    else:
        if zone == "99_归档区":
            print("[SKIP] 该项目已在 99_归档区，仅确保元信息为 Archived 并同步索引。")
            dst_dir = src_dir
        else:
            dst_dir = root / "99_归档区" / src_dir.name
            if dst_dir.exists():
                print(f"[ERROR] 归档区已存在同名目录，拒绝覆盖: {dst_dir}", file=sys.stderr)
                return 2
            shutil.move(str(src_dir), str(dst_dir))
            print(f"[ARCHIVED] 已移入: 99_归档区/{dst_dir.name}")
        updated_file = _update_meta_archived(dst_dir)
        if updated_file:
            print(f"[META] 已更新状态为 Archived: {updated_file.relative_to(root).as_posix()}")

    sync_index.sync_all(root, cfg, apply=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
