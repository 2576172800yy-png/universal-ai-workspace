"""无状态只读三合一统一体检脚本（绝不修改或回写任何文档）。

退出码：0 = 无红灯（允许黄灯），1 = 存在红灯，2 = 参数或环境错误。
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

from _common import find_workspace_root, load_config, parse_project_meta
import sync_index

VALID_STATUSES = {"Planning", "Active", "Paused", "Completed", "Archived"}
CLOSED_TASK_STATUSES = {
    "完成",
    "已完成",
    "作废",
    "已作废",
    "done",
    "completed",
    "cancelled",
    "canceled",
}
STANDARD_DIRS = ["10_任务", "20_交接", "30_证据", "40_工作区", "50_交付"]
EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "file://", "tel:")
LINK_RE = re.compile(r"\[[^\]\n]*\]\(([^)\n]+)\)")
HANDOFF_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _strip_inline_code(line: str) -> str:
    """剥离单行内的反引号代码段，确保绝不扫描行内反引号。"""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            ticks = line[i:j]
            end = line.find(ticks, j)
            if end != -1:
                i = end + len(ticks)
                continue
        out.append(line[i])
        i += 1
    return "".join(out)


def _extract_links_with_lines(text: str) -> list[tuple[int, str]]:
    """先剥离三重反引号代码块与行内反引号，再只提取标准 Markdown 链接。"""
    results: list[tuple[int, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        m = FENCE_RE.match(raw_line)
        if m:
            token = m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = token[0]
                fence_len = len(token)
                continue
            if token[0] == fence_char and len(token) >= fence_len and raw_line.strip() == token:
                in_fence = False
                continue
        if in_fence:
            continue
        cleaned = _strip_inline_code(raw_line)
        for lm in LINK_RE.finditer(cleaned):
            results.append((lineno, lm.group(1)))
    return results


def _normalize_link_target(raw_target: str) -> str | None:
    t = raw_target.strip()
    if not t:
        return None
    if t.startswith("<") and ">" in t:
        t = t[1 : t.find(">")].strip()
    else:
        # 去除可选标题，如 (path/to/file.md "title")
        m = re.match(r'^([^\s]+)\s+["\'].*["\']\s*$', t)
        if m:
            t = m.group(1)
    lower = t.lower()
    if t.startswith("#") or lower.startswith(EXTERNAL_SCHEMES):
        return None
    t = t.split("#", 1)[0].split("?", 1)[0].strip()
    return t or None


def check_links(
    md_file: Path,
    root: Path,
    bucket: list[str],
    level_label: str,
) -> None:
    if not md_file.is_file():
        return
    try:
        text = md_file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        bucket.append(f"[{level_label}] 无法读取文件 {_rel(md_file, root)}: {exc}")
        return

    for lineno, raw_target in _extract_links_with_lines(text):
        target = _normalize_link_target(raw_target)
        if not target:
            continue
        found = False
        try:
            cand = (md_file.parent / target).resolve()
            if cand.exists():
                found = True
            elif "%" in target:
                decoded = urllib.parse.unquote(target)
                cand2 = (md_file.parent / decoded).resolve()
                if cand2.exists():
                    found = True
        except (OSError, ValueError):
            found = False
        if not found:
            bucket.append(
                f"[{level_label}] 断链 {_rel(md_file, root)}:{lineno} -> ({target})"
            )


def _extract_registered_names(readme_file: Path) -> set[str]:
    """从 README.md 提取已登记的直接子项名称（基于链接目标或反引号条目）。"""
    text = readme_file.read_text(encoding="utf-8", errors="replace")
    # 剥离 HTML 注释（保留 AUTO-INDEX 之间的正文，仅去注释标签）
    text = re.sub(r"<!--[\s\S]*?-->", "", text)
    registered: set[str] = set()
    for _, raw_target in _extract_links_with_lines(text):
        target = _normalize_link_target(raw_target)
        if not target:
            continue
        clean = target.replace("\\", "/").lstrip("./").rstrip("/")
        if "/" not in clean and clean:
            registered.add(clean)
            if "%" in clean:
                registered.add(urllib.parse.unquote(clean))
    # 兼容手工用反引号或表格列举的直接条目名
    for m in re.finditer(r"`([^`\n/\\]+)/?`", text):
        registered.add(m.group(1).strip())
    return registered


def _parse_task_status(task_md: Path) -> str:
    try:
        lines = task_md.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in lines[:20]:
        if re.match(r"^##\s", line):
            break
        s = re.sub(r"^[\s\-\*•]+", "", line).strip()
        sep = min((p for p in (s.find("："), s.find(":")) if p != -1), default=-1)
        if sep == -1:
            continue
        key = s[:sep].strip().strip("*`_").strip()
        if key == "状态":
            val = s[sep + 1 :].strip().strip("*`_").strip()
            val = re.sub(r"\s*[（(][^（）()]*[）)]\s*$", "", val).strip()
            return val
    return ""


def _check_budget(
    md_file: Path,
    root: Path,
    warnings: list[str],
    max_lines: int | None = None,
    max_chars: int | None = None,
) -> None:
    if not md_file.is_file():
        return
    try:
        text = md_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    lines = text.splitlines()
    chars = len(text)
    if max_lines is not None and len(lines) > max_lines:
        warnings.append(
            f"[篇幅] {_rel(md_file, root)} 共 {len(lines)} 行，超过建议上限 {max_lines} 行"
        )
    if max_chars is not None and chars > max_chars:
        warnings.append(
            f"[篇幅] {_rel(md_file, root)} 共 {chars} 字，超过建议上限 {max_chars} 字"
        )


def check_single_project(
    root: Path,
    project_dir: Path,
    cfg: dict,
    include_archived: bool,
    reds: list[str],
    yellows: list[str],
    notes: list[str],
) -> dict:
    rel_proj = _rel(project_dir, root)
    parent_name = project_dir.parent.name
    in_archive_zone = parent_name == "99_归档区"
    is_standard = parent_name == "10_标准工程" or (
        in_archive_zone and (project_dir / "01_项目现状.md").is_file()
    )
    meta_file = project_dir / ("01_项目现状.md" if is_standard else "README.md")
    meta = parse_project_meta(meta_file)
    status = meta.get("status", "")

    if (in_archive_zone or status in ("Completed", "Archived")) and not include_archived:
        notes.append(f"[SKIP] {rel_proj}（状态/分区已结项或归档，默认免检）")
        return {"skipped": True, "meta": meta, "in_archive": in_archive_zone, "rel": rel_proj}

    # 1. 核心页与 5 行元信息检查
    required_files = (
        ["AGENTS.md", "README.md", "00_项目锚.md", "01_项目现状.md"]
        if is_standard
        else ["AGENTS.md", "README.md"]
    )
    for fname in required_files:
        if not (project_dir / fname).is_file():
            reds.append(f"[缺核心页] {rel_proj} 缺少 {fname}")

    missing_keys = [k for k in ("id", "mode", "status", "gate", "updated") if not meta.get(k)]
    if missing_keys:
        reds.append(
            f"[元信息] {_rel(meta_file, root)} 顶部 5 行元信息解析不全，缺少: {', '.join(missing_keys)}"
        )
    else:
        if status not in VALID_STATUSES:
            reds.append(
                f"[元信息] {_rel(meta_file, root)} 状态值非法: '{status}'（允许: {', '.join(sorted(VALID_STATUSES))}）"
            )
        expected_mode = "standard" if parent_name == "10_标准工程" else (
            "light" if parent_name == "20_轻量区" else None
        )
        if expected_mode and meta.get("mode") != expected_mode:
            reds.append(
                f"[元信息] {_rel(meta_file, root)} 模式为 '{meta.get('mode')}'，与所在区 '{parent_name}' 不匹配"
            )

    # 旧架构版本升版建议（黄灯）
    cur_ver = cfg.get("version", "V5.0")
    proj_arch = meta.get("arch", "")
    if proj_arch and proj_arch != cur_ver:
        yellows.append(
            f"[版本] {rel_proj} 架构版本为 {proj_arch}（当前骨架 {cur_ver}），可按需评估升级"
        )

    # 轻量区只查入口 AGENTS.md 与 README.md，内部完全免检
    if not is_standard:
        check_links(project_dir / "AGENTS.md", root, reds, "死链")
        check_links(project_dir / "README.md", root, reds, "死链")
        return {"skipped": False, "meta": meta, "in_archive": in_archive_zone, "rel": rel_proj}

    # 2. 标准工程：现役入口文档死链（红灯）
    for fname in ("AGENTS.md", "README.md", "00_项目锚.md", "01_项目现状.md"):
        check_links(project_dir / fname, root, reds, "死链")

    # 3. 决策记录与经验沉淀死链（仅黄灯）；04_排错过程.md 免检死链
    for fname in ("02_决策记录.md", "03_经验沉淀.md"):
        check_links(project_dir / fname, root, yellows, "参考死链")

    # 4. 根与五大一级治理目录 README 缺失及直接子项漏登（红灯）
    wsignore = sync_index._load_wsignore(project_dir)
    budgets = cfg.get("budget_warnings", {})
    area_max_chars = budgets.get("area_readme_chars", 6000)

    dirs_to_check = [project_dir]
    for dname in STANDARD_DIRS:
        sub = project_dir / dname
        if not sub.is_dir():
            reds.append(f"[缺目录] {rel_proj} 缺少标准一级目录 {dname}/")
        else:
            dirs_to_check.append(sub)

    for cdir in dirs_to_check:
        rm = cdir / "README.md"
        if not rm.is_file():
            reds.append(f"[缺索引] {_rel(cdir, root)} 缺少 README.md")
            continue
        if cdir != project_dir:
            check_links(rm, root, reds, "死链")
            _check_budget(rm, root, yellows, max_chars=area_max_chars)
        registered = _extract_registered_names(rm)
        for child in sorted(cdir.iterdir(), key=lambda p: p.name.lower()):
            rel_child = child.relative_to(project_dir).as_posix()
            if sync_index._is_ignored(child.name, rel_child, cfg, wsignore):
                continue
            if child.name not in registered:
                reds.append(
                    f"[漏登] {_rel(rm, root)} 未登记直接子项: {child.name}{'/' if child.is_dir() else ''}"
                )

    # 5. 活动 10_任务 检查（状态未归档红灯 + 死链红灯 + 篇幅黄灯；99_归档 免检）
    tasks_dir = project_dir / "10_任务"
    task_max_lines = budgets.get("task_lines", 25)
    if tasks_dir.is_dir():
        for child in sorted(tasks_dir.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir() or child.name == "99_归档":
                continue
            rel_child = child.relative_to(project_dir).as_posix()
            if sync_index._is_ignored(child.name, rel_child, cfg, wsignore):
                continue
            task_md = child / "TASK.md"
            if task_md.is_file():
                t_status = _parse_task_status(task_md)
                if t_status.lower() in CLOSED_TASK_STATUSES:
                    reds.append(
                        f"[未归档任务] {_rel(task_md, root)} 状态为 '{t_status}'，请整目录移入 10_任务/99_归档/"
                    )
                check_links(task_md, root, reds, "死链")
                _check_budget(task_md, root, yellows, max_lines=task_max_lines)
            if (child / "README.md").is_file():
                check_links(child / "README.md", root, reds, "死链")

    # 6. 20_交接 检查（仅文件名最大的一份查死链红灯 + 篇幅黄灯 + 同日多份黄灯）
    handoff_dir = project_dir / "20_交接"
    handoff_max_lines = budgets.get("handoff_lines", 60)
    handoff_per_day = budgets.get("handoff_per_day", 1)
    if handoff_dir.is_dir():
        handoff_files = sorted(
            [
                p
                for p in handoff_dir.iterdir()
                if p.is_file() and p.suffix.lower() == ".md" and p.name != "README.md"
            ],
            key=lambda p: p.name,
        )
        if handoff_files:
            latest = handoff_files[-1]
            check_links(latest, root, reds, "死链")
            _check_budget(latest, root, yellows, max_lines=handoff_max_lines)
            day_counter: Counter[str] = Counter()
            for hf in handoff_files:
                dm = HANDOFF_DATE_RE.match(hf.name)
                if dm:
                    day_counter[dm.group(1)] += 1
            for day, cnt in sorted(day_counter.items()):
                if cnt > handoff_per_day:
                    yellows.append(
                        f"[交接频次] {rel_proj}/20_交接 在 {day} 有 {cnt} 份交接（建议每日 <={handoff_per_day} 份）"
                    )

    # 7. 五层账篇幅预算黄灯
    for fname in ("00_项目锚.md", "01_项目现状.md", "02_决策记录.md", "03_经验沉淀.md", "04_排错过程.md"):
        rule = budgets.get(fname, {})
        _check_budget(
            project_dir / fname,
            root,
            yellows,
            max_lines=rule.get("lines"),
            max_chars=rule.get("chars"),
        )

    return {"skipped": False, "meta": meta, "in_archive": in_archive_zone, "rel": rel_proj}


def check_global_space(
    root: Path,
    cfg: dict,
    include_archived: bool,
    reds: list[str],
    yellows: list[str],
    notes: list[str],
) -> None:
    # 根级现役入口死链检查（00_工作台.md 不纳红灯）
    root_entries = [
        root / "AGENTS.md",
        root / "01_项目索引.md",
        root / "02_全局规范.md",
        root / "10_标准工程" / "README.md",
        root / "20_轻量区" / "README.md",
        root / "99_归档区" / "README.md",
        root / "90_骨架中心" / "README.md",
    ]
    for f in root_entries:
        check_links(f, root, reds, "根入口死链")
    check_links(root / "03_全局经验.md", root, yellows, "参考死链")

    # 扫描全部项目并检查编号冲突
    projects = sync_index.scan_projects(root, cfg)
    id_map: dict[str, list[str]] = defaultdict(list)
    for p in projects:
        if p["id"] != "-":
            id_map[p["id"].upper()].append(f"{p['zone_dir']}/{p['dir_name']}")
    for pid, paths in sorted(id_map.items()):
        if len(paths) > 1:
            reds.append(f"[编号冲突] 项目编号 {pid} 重复出现于: {', '.join(paths)}")

    # 检查 01_项目索引.md 中表格的编号重复
    idx_file = root / "01_项目索引.md"
    if idx_file.is_file():
        idx_ids: Counter[str] = Counter()
        for line in idx_file.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\|\s*(P\d{3,})\s*\|", line, re.IGNORECASE)
            if m:
                idx_ids[m.group(1).upper()] += 1
        for pid, cnt in sorted(idx_ids.items()):
            if cnt > 1:
                reds.append(f"[索引冲突] 01_项目索引.md 中编号 {pid} 出现 {cnt} 次")

    # 逐项目体检
    for p in projects:
        check_single_project(root, p["path"], cfg, include_archived, reds, yellows, notes)

    # 00_工作台.md 漂移提醒（仅黄灯）
    wb_file = root / "00_工作台.md"
    if wb_file.is_file():
        wb_text = wb_file.read_text(encoding="utf-8", errors="replace")
        for p in projects:
            pid = p["id"]
            if pid == "-":
                continue
            mentioned = bool(re.search(rf"\b{re.escape(pid)}\b", wb_text, re.IGNORECASE))
            if p["zone_dir"] != "99_归档区" and p["status"] == "Active" and not mentioned:
                yellows.append(
                    f"[工作台漂移] Active 项目 {pid}（{p['dir_name']}）未出现在 00_工作台.md"
                )
            elif (p["zone_dir"] == "99_归档区" or p["status"] == "Archived") and mentioned:
                yellows.append(
                    f"[工作台漂移] 已归档项目 {pid}（{p['dir_name']}）仍挂在 00_工作台.md"
                )


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="工作空间无状态只读三合一统一体检")
    parser.add_argument("--project", help="仅检查单个项目（绝不受其他项目连坐）")
    parser.add_argument("--all", action="store_true", help="检查全工作空间")
    parser.add_argument(
        "--include-archived",
        action="store_true",
        help="强制包含 99_归档区 及 Completed/Archived 项目",
    )
    args = parser.parse_args(argv)

    root = find_workspace_root()
    try:
        cfg = load_config(root)
    except (OSError, ValueError) as exc:
        print(f"[ERROR] 无法加载配置文件: {exc}", file=sys.stderr)
        return 2

    reds: list[str] = []
    yellows: list[str] = []
    notes: list[str] = []

    if args.project and not args.all:
        project_dir = sync_index.resolve_project_path(root, args.project)
        if not project_dir:
            print(f"[ERROR] 找不到项目目录: {args.project}", file=sys.stderr)
            return 2
        print(f"=== 单项目体检（隔离不连坐）: {_rel(project_dir, root)} ===")
        check_single_project(root, project_dir, cfg, args.include_archived, reds, yellows, notes)
    else:
        print(f"=== 全空间体检: {root} ===")
        check_global_space(root, cfg, args.include_archived, reds, yellows, notes)

    for n in notes:
        print(n)
    if reds:
        print(f"\n[红灯 x{len(reds)}] 必须修复:")
        for item in reds:
            print(f"  - {item}")
    if yellows:
        print(f"\n[黄灯 x{len(yellows)}] 提醒参考（不阻塞）:")
        for item in yellows:
            print(f"  - {item}")

    print(f"\n体检汇总: {len(reds)} 红灯, {len(yellows)} 黄灯")
    return 1 if reds else 0


if __name__ == "__main__":
    raise SystemExit(main())
