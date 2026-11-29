"""将工作空间 .agents/skills/* 以目录联接安全挂载到 ~/.agents/skills/。

防毁与边界保护：
1. 目标已存在同名真实目录时直接报冲突并跳过，绝不覆盖或删除；
2. 卸载/清理只允许操作指向本工作空间 .agents/skills/ 的联接；
3. 对 ~/.agents/skills/ 中指向外部项目的失效联接仅打印提示，绝不越权删除。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from _common import find_workspace_root


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _is_link_or_junction(path: Path) -> bool:
    is_junc = getattr(os.path, "isjunction", lambda _p: False)
    return os.path.islink(path) or bool(is_junc(path))


def _read_link_target(path: Path) -> Path | None:
    if not _is_link_or_junction(path):
        return None
    try:
        raw = os.readlink(path)
    except OSError:
        return None
    if raw.startswith("\\\\?\\"):
        raw = raw[4:]
    p = Path(raw)
    if not p.is_absolute():
        p = (path.parent / p).resolve()
    return p


def _norm(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _is_managed_target(target: Path, src_root: Path) -> bool:
    t_norm = _norm(target)
    s_norm = _norm(src_root)
    return t_norm == s_norm or t_norm.startswith(s_norm + os.sep)


def _create_link(dst: Path, src: Path) -> None:
    if os.name == "nt":
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "mklink /J 失败")
    else:
        os.symlink(src, dst, target_is_directory=True)


def _remove_link(dst: Path) -> None:
    if os.name == "nt":
        os.rmdir(dst)
    else:
        dst.unlink()


def inspect_global_dir(global_skills: Path, src_root: Path, dry_run: bool) -> None:
    print(f"全局技能目录: {global_skills}")
    if not global_skills.exists():
        print("[INFO] 全局技能目录尚不存在，挂载时将自动创建。")
        return

    for entry in sorted(global_skills.iterdir(), key=lambda p: p.name.lower()):
        if not _is_link_or_junction(entry):
            print(f"[LOCAL-DIR] 保留已有真实目录/文件: {entry.name}")
            continue
        target = _read_link_target(entry)
        if target is None:
            print(f"[EXTERNAL-WARN] 无法解析联接目标（已跳过不动）: {entry.name}")
            continue
        exists = target.exists()
        if _is_managed_target(target, src_root):
            if exists:
                print(f"[MANAGED-OK] 本空间已托管联接: {entry.name} -> {target}")
            else:
                if dry_run:
                    print(f"[DRY-RUN][MANAGED-BROKEN] 将清理本空间失效联接: {entry.name} -> {target}")
                else:
                    _remove_link(entry)
                    print(f"[CLEANED][MANAGED-BROKEN] 已清理本空间失效联接: {entry.name}")
        else:
            if exists:
                print(f"[EXTERNAL-OK] 外部有效联接（非本空间托管，不动）: {entry.name} -> {target}")
            else:
                print(
                    f"[EXTERNAL-BROKEN] 外部失效联接（非本空间托管，仅提示绝不删除）: "
                    f"{entry.name} -> {target}"
                )


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="跨端目录联接安全挂载/卸载工作空间技能")
    parser.add_argument("--unmount", action="store_true", help="卸载所有指向本工作空间的全局联接")
    parser.add_argument("--dry-run", action="store_true", help="仅预览检测结果，不做实际增删")
    args = parser.parse_args(argv)

    root = find_workspace_root()
    src_root = (root / ".agents" / "skills").resolve()
    global_skills = Path.home() / ".agents" / "skills"

    print(f"本工作空间技能源: {src_root}")
    inspect_global_dir(global_skills, src_root, dry_run=args.dry_run)
    print("-" * 60)

    if args.unmount:
        if not global_skills.exists():
            print("[INFO] 全局技能目录不存在，无需卸载。")
            return 0
        removed = 0
        for entry in sorted(global_skills.iterdir(), key=lambda p: p.name.lower()):
            if not _is_link_or_junction(entry):
                continue
            target = _read_link_target(entry)
            if target and _is_managed_target(target, src_root):
                if args.dry_run:
                    print(f"[DRY-RUN][UNMOUNT] 将卸载托管联接: {entry.name} -> {target}")
                else:
                    _remove_link(entry)
                    print(f"[UNMOUNTED] 已卸载托管联接: {entry.name}")
                removed += 1
        print(f"卸载完成：处理 {removed} 个本工作空间托管联接（未触碰外部目录与联接）。")
        return 0

    if not src_root.is_dir():
        print(f"[WARN] 本工作空间技能源目录不存在: {src_root}")
        return 0

    skills = [
        p
        for p in sorted(src_root.iterdir(), key=lambda d: d.name.lower())
        if p.is_dir() and (p / "SKILL.md").is_file()
    ]
    if not skills:
        print("[INFO] 本工作空间 .agents/skills/ 下暂无包含 SKILL.md 的技能。")
        return 0

    if not args.dry_run:
        global_skills.mkdir(parents=True, exist_ok=True)

    conflicts = 0
    for skill_dir in skills:
        dst = global_skills / skill_dir.name
        if dst.exists() or _is_link_or_junction(dst):
            if _is_link_or_junction(dst):
                cur_target = _read_link_target(dst)
                if cur_target and _norm(cur_target) == _norm(skill_dir):
                    print(f"[OK] 已正确挂载，无需重复操作: {skill_dir.name} -> {skill_dir}")
                else:
                    conflicts += 1
                    print(
                        f"[CONFLICT] 目标已存在指向外部的同名联接，安全跳过: "
                        f"{skill_dir.name} -> {cur_target}"
                    )
            else:
                conflicts += 1
                print(
                    f"[CONFLICT] 目标已存在同名真实目录/文件，绝不覆盖，已跳过: {dst}"
                )
            continue

        if args.dry_run:
            print(f"[DRY-RUN][MOUNT] 将创建目录联接: {dst} -> {skill_dir}")
        else:
            try:
                _create_link(dst, skill_dir)
                print(f"[MOUNTED] 已创建目录联接: {dst} -> {skill_dir}")
            except RuntimeError as exc:
                print(f"[ERROR] 挂载失败 {skill_dir.name}: {exc}", file=sys.stderr)
                return 1

    if conflicts:
        print(f"\n[提示] 检测到 {conflicts} 处同名冲突，均已安全跳过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
