"""按 AUTO-INDEX 锚点自动同步项目总索引、分区 README 与标准工程一级目录索引。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from _common import find_workspace_root, load_config, parse_project_meta

START_MARK = "<!-- AUTO-INDEX:START -->"
END_MARK = "<!-- AUTO-INDEX:END -->"

ZONES = [
    ("10_标准工程", "标准工程"),
    ("20_轻量区", "轻量区"),
    ("99_归档区", "归档区"),
]
STANDARD_DIRS = ["10_任务", "20_交接", "30_证据", "40_工作区", "50_交付"]
PROJECT_DIR_RE = re.compile(r"^(P\d{3,})_(.+)$", re.IGNORECASE)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _load_wsignore(project_dir: Path) -> list[str]:
    ignore_file = project_dir / ".wsignore"
    if not ignore_file.is_file():
        return []
    prefixes: list[str] = []
    for raw in ignore_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        prefixes.append(line.replace("\\", "/").strip("/"))
    return prefixes


def _is_ignored(name: str, rel_posix: str, cfg: dict, wsignore: list[str]) -> bool:
    if name == "README.md" or name.startswith("."):
        return True
    if name in cfg.get("default_ignore_dirs", []):
        return True
    for pref in cfg.get("default_ignore_prefixes", []):
        if name.startswith(pref):
            return True
    norm_rel = rel_posix.strip("/")
    for pref in wsignore:
        if norm_rel == pref or norm_rel.startswith(pref + "/"):
            return True
    return False


def _sanitize_cell(text: str, max_len: int = 80) -> str:
    cleaned = re.sub(r"\s+", " ", text).replace("|", "｜").strip()
    if not cleaned:
        return "-"
    if len(cleaned) > max_len:
        return cleaned[: max_len - 1].rstrip() + "…"
    return cleaned


def _extract_first_sentence(lines: list[str]) -> str:
    in_code = False
    for raw in lines:
        s = raw.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_code = not in_code
            continue
        if in_code or not s:
            continue
        if s.startswith("#") or s.startswith(">") or s.startswith("<!--") or s.startswith("---"):
            continue
        if s.startswith("|"):
            continue
        s = re.sub(r"^[\-\*•\d\.]+\s*", "", s).strip()
        s = re.sub(r"^\*\*([^*]+)\*\*\s*[：:]?\s*", r"\1：", s)
        if s:
            return _sanitize_cell(s)
    return "-"


def extract_project_goal(project_dir: Path, mode: str) -> str:
    """提取一句话目标；任何提取失败一律返回 '-' 兜底，绝不报错中断。"""
    try:
        if mode == "standard" or (project_dir / "00_项目锚.md").is_file():
            anchor = project_dir / "00_项目锚.md"
            if anchor.is_file():
                lines = anchor.read_text(encoding="utf-8", errors="replace").splitlines()
                in_goal_sec = False
                sec_lines: list[str] = []
                for line in lines:
                    if re.match(r"^##\s+", line):
                        if in_goal_sec:
                            break
                        if "目标" in line:
                            in_goal_sec = True
                            continue
                    elif in_goal_sec:
                        sec_lines.append(line)
                goal = _extract_first_sentence(sec_lines)
                if goal != "-":
                    return goal
                return _extract_first_sentence(lines)

        readme = project_dir / "README.md"
        if readme.is_file():
            lines = readme.read_text(encoding="utf-8", errors="replace").splitlines()
            body: list[str] = []
            passed_meta = False
            for idx, line in enumerate(lines):
                if re.match(r"^##\s+", line):
                    passed_meta = True
                    continue
                if passed_meta or idx >= 20:
                    body.append(line)
            goal = _extract_first_sentence(body)
            if goal != "-":
                return goal
            # 回退：尝试读取顶部引用中的定位说明
            for line in lines[:15]:
                m = re.search(r"定位\*\*?[：:]\s*(.+)", line)
                if m:
                    return _sanitize_cell(m.group(1))
    except OSError:
        return "-"
    return "-"


def _get_meta_file(project_dir: Path, zone_dir: str) -> Path:
    status_file = project_dir / "01_项目现状.md"
    readme_file = project_dir / "README.md"
    if zone_dir == "10_标准工程":
        return status_file
    if zone_dir == "20_轻量区":
        return readme_file
    return status_file if status_file.is_file() else readme_file


def scan_projects(root: Path, cfg: dict) -> list[dict]:
    projects: list[dict] = []
    ignore_dirs = set(cfg.get("default_ignore_dirs", []))
    ignore_prefixes = tuple(cfg.get("default_ignore_prefixes", []))

    for zone_dir, zone_label in ZONES:
        zpath = root / zone_dir
        if not zpath.is_dir():
            continue
        for child in sorted(zpath.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if child.name in ignore_dirs or child.name.startswith(ignore_prefixes):
                continue
            meta_file = _get_meta_file(child, zone_dir)
            meta = parse_project_meta(meta_file)
            m = PROJECT_DIR_RE.match(child.name)
            pid = meta.get("id") or (m.group(1).upper() if m else "-")
            mode = meta.get("mode") or (
                "standard" if (child / "01_项目现状.md").is_file() else "light"
            )
            status = meta.get("status") or ("Archived" if zone_dir == "99_归档区" else "-")
            gate = meta.get("gate") or "-"
            updated = meta.get("updated") or "-"
            goal = extract_project_goal(child, mode)
            num_m = re.search(r"\d+", pid)
            sort_num = int(num_m.group(0)) if num_m else 999999
            projects.append(
                {
                    "id": pid,
                    "sort_num": sort_num,
                    "dir_name": child.name,
                    "zone_dir": zone_dir,
                    "zone_label": zone_label,
                    "path": child,
                    "mode": mode,
                    "arch": meta.get("arch", ""),
                    "status": status,
                    "gate": gate,
                    "updated": updated,
                    "goal": goal,
                }
            )
    projects.sort(key=lambda item: (item["sort_num"], item["dir_name"].lower()))
    return projects


def replace_auto_block(file_path: Path, new_body: str, apply: bool, root: Path) -> str:
    """安全替换 AUTO-INDEX 锚点区间；缺失锚点绝不覆写整文件。"""
    rel = file_path.relative_to(root).as_posix() if file_path.is_relative_to(root) else str(file_path)
    if not file_path.is_file():
        print(f"[SKIP] 文件不存在，跳过: {rel}")
        return "skipped"

    raw = file_path.read_text(encoding="utf-8", errors="replace")
    start_idx = raw.find(START_MARK)
    end_idx = raw.find(END_MARK)
    if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
        print(f"[SKIP] 缺失 AUTO-INDEX 锚点，安全跳过不覆写: {rel}")
        return "skipped"

    before = raw[: start_idx + len(START_MARK)]
    after = raw[end_idx:]
    updated = f"{before}\n{new_body.strip()}\n{after}"
    if updated == raw:
        print(f"[UNCHANGED] {rel}")
        return "unchanged"

    if apply:
        file_path.write_text(updated, encoding="utf-8", newline="\n")
        print(f"[APPLIED] {rel}")
        return "applied"

    print(f"[DRY-RUN] 将更新: {rel}")
    for line in new_body.strip().splitlines()[:12]:
        print(f"    {line}")
    return "dry-run"


def _build_global_table(projects: list[dict]) -> str:
    header = [
        "| 编号 | 项目名称 | 所属区 | 模式 | 状态 | 当前门 | 更新日期 | 一句话目标 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    if not projects:
        header.append("| - | （当前暂无项目） | - | - | - | - | - | - |")
        return "\n".join(header)
    for p in projects:
        link = f"[{p['dir_name']}]({p['zone_dir']}/{p['dir_name']}/)"
        header.append(
            f"| {p['id']} | {link} | {p['zone_label']} | {p['mode']} | {p['status']} | "
            f"{p['gate']} | {p['updated']} | {p['goal']} |"
        )
    return "\n".join(header)


def _build_zone_table(projects: list[dict], empty_label: str) -> str:
    header = [
        "| 编号 | 项目名称 | 模式 | 状态 | 当前门 | 更新日期 | 一句话目标 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    if not projects:
        header.append(f"| - | （{empty_label}） | - | - | - | - | - |")
        return "\n".join(header)
    for p in projects:
        link = f"[{p['dir_name']}]({p['dir_name']}/)"
        header.append(
            f"| {p['id']} | {link} | {p['mode']} | {p['status']} | "
            f"{p['gate']} | {p['updated']} | {p['goal']} |"
        )
    return "\n".join(header)


def _describe_entry(entry: Path) -> str:
    try:
        if entry.is_dir():
            task_md = entry / "TASK.md"
            if task_md.is_file():
                lines = task_md.read_text(encoding="utf-8", errors="replace").splitlines()
                title = next((l.lstrip("# ").strip() for l in lines if l.startswith("# ")), entry.name)
                status = ""
                for l in lines[:15]:
                    m = re.match(r"^[\-\*•\s]*状态\s*[：:]\s*(.+)", l)
                    if m:
                        status = m.group(1).strip()
                        break
                return _sanitize_cell(f"{title}（状态：{status}）" if status else title, 60)
            readme = entry / "README.md"
            if readme.is_file():
                lines = readme.read_text(encoding="utf-8", errors="replace").splitlines()
                for l in lines[:10]:
                    m = re.search(r"定位\*\*?[：:]\s*(.+)", l)
                    if m:
                        return _sanitize_cell(m.group(1), 60)
                heading = next((l.lstrip("# ").strip() for l in lines if l.startswith("# ")), "")
                if heading and heading != entry.name:
                    return _sanitize_cell(heading, 60)
            return "目录"
        if entry.suffix.lower() == ".md":
            lines = entry.read_text(encoding="utf-8", errors="replace").splitlines()
            heading = next((l.lstrip("# ").strip() for l in lines if l.startswith("# ")), "")
            return _sanitize_cell(heading, 60) if heading else "Markdown 文档"
        return "文件"
    except OSError:
        return "-"


def _build_dir_list(target_dir: Path, project_dir: Path, cfg: dict, wsignore: list[str]) -> str:
    entries: list[Path] = []
    for child in sorted(target_dir.iterdir(), key=lambda p: p.name.lower()):
        rel = child.relative_to(project_dir).as_posix()
        if _is_ignored(child.name, rel, cfg, wsignore):
            continue
        entries.append(child)
    if not entries:
        return "（当前暂无条目）"
    lines: list[str] = []
    for item in entries:
        suffix = "/" if item.is_dir() else ""
        label = f"{item.name}{suffix}"
        href = label.replace(" ", "%20")
        desc = _describe_entry(item)
        lines.append(f"- [{label}]({href}) — {desc}")
    return "\n".join(lines)


def resolve_project_path(root: Path, raw_arg: str) -> Path | None:
    p = Path(raw_arg)
    if p.is_dir():
        return p.resolve()
    cand = (root / raw_arg).resolve()
    if cand.is_dir():
        return cand
    # 按编号或目录名在三区查找
    key = raw_arg.strip().lower()
    for zone_dir, _ in ZONES:
        zpath = root / zone_dir
        if not zpath.is_dir():
            continue
        for child in zpath.iterdir():
            if not child.is_dir():
                continue
            if child.name.lower() == key or child.name.lower().startswith(key + "_"):
                return child.resolve()
    return None


def sync_all(root: Path, cfg: dict, apply: bool) -> dict[str, int]:
    projects = scan_projects(root, cfg)
    stats = {"applied": 0, "dry-run": 0, "unchanged": 0, "skipped": 0}

    res = replace_auto_block(root / "01_项目索引.md", _build_global_table(projects), apply, root)
    stats[res] += 1

    empty_map = {
        "10_标准工程": "本区暂无项目",
        "20_轻量区": "本区暂无项目",
        "99_归档区": "当前暂无归档项目",
    }
    for zone_dir, _ in ZONES:
        zone_projects = [p for p in projects if p["zone_dir"] == zone_dir]
        res = replace_auto_block(
            root / zone_dir / "README.md",
            _build_zone_table(zone_projects, empty_map[zone_dir]),
            apply,
            root,
        )
        stats[res] += 1
    return stats


def sync_project(root: Path, project_dir: Path, cfg: dict, apply: bool) -> dict[str, int]:
    stats = {"applied": 0, "dry-run": 0, "unchanged": 0, "skipped": 0}
    wsignore = _load_wsignore(project_dir)

    targets = [project_dir] + [project_dir / d for d in STANDARD_DIRS if (project_dir / d).is_dir()]
    for tdir in targets:
        readme = tdir / "README.md"
        body = _build_dir_list(tdir, project_dir, cfg, wsignore)
        res = replace_auto_block(readme, body, apply, root)
        stats[res] += 1
    return stats


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="按 AUTO-INDEX 锚点同步工作空间索引")
    parser.add_argument("--project", help="同步指定标准工程的根与五大一级目录 README.md")
    parser.add_argument("--all", action="store_true", help="同步总索引 01_项目索引.md 与三分区 README.md")
    parser.add_argument("--apply", action="store_true", help="真正写盘（默认仅 Dry-Run 预览）")
    args = parser.parse_args(argv)

    root = find_workspace_root()
    cfg = load_config(root)

    run_all = args.all or not args.project
    if run_all:
        sync_all(root, cfg, args.apply)

    if args.project:
        project_dir = resolve_project_path(root, args.project)
        if not project_dir:
            print(f"[ERROR] 找不到项目目录: {args.project}", file=sys.stderr)
            return 2
        sync_project(root, project_dir, cfg, args.apply)

    if not args.apply:
        print("（当前为 Dry-Run 预览模式，未写盘；确认无误后请追加 --apply 执行。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
