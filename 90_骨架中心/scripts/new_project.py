"""一键新建标准工程（standard）或轻量项目（light），初始化本地 Git 并同步索引。"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

from _common import find_workspace_root, load_config
import sync_index

INVALID_NAME_RE = re.compile(r'[\s<>:"/\\|?*\x00-\x1f]')
PID_RE = re.compile(r"\bP(\d{3,})\b", re.IGNORECASE)
DIR_PID_RE = re.compile(r"^P(\d{3,})_", re.IGNORECASE)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def validate_name(name: str) -> str | None:
    if not name or not name.strip():
        return "项目简称不能为空"
    if INVALID_NAME_RE.search(name):
        return '项目简称禁止包含空格或 Windows 非法字符（<>:"/\\|?*）'
    if name.startswith(".") or name.endswith("."):
        return "项目简称不能以点号开头或结尾"
    if len(name) > 50:
        return "项目简称过长（建议 <=50 字符）"
    return None


def next_project_id(root: Path) -> str:
    max_num = 0
    for zone in ("10_标准工程", "20_轻量区", "99_归档区"):
        zpath = root / zone
        if not zpath.is_dir():
            continue
        for child in zpath.iterdir():
            if child.is_dir():
                m = DIR_PID_RE.match(child.name)
                if m:
                    max_num = max(max_num, int(m.group(1)))

    index_file = root / "01_项目索引.md"
    if index_file.is_file():
        text = index_file.read_text(encoding="utf-8", errors="replace")
        for m in PID_RE.finditer(text):
            max_num = max(max_num, int(m.group(1)))

    return f"P{max_num + 1:03d}"


def render_template(src: Path, dst: Path, mapping: dict[str, str]) -> None:
    content = src.read_text(encoding="utf-8")
    for k, v in mapping.items():
        content = content.replace(f"{{{{{k}}}}}", v)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content, encoding="utf-8", newline="\n")


def init_git(project_dir: Path) -> None:
    r1 = subprocess.run(
        ["git", "init"],
        cwd=project_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if r1.returncode != 0:
        raise RuntimeError(f"git init 失败: {r1.stderr.strip() or r1.stdout.strip()}")

    r2 = subprocess.run(
        ["git", "config", "core.autocrlf", "false"],
        cwd=project_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if r2.returncode != 0:
        raise RuntimeError(f"git config core.autocrlf 失败: {r2.stderr.strip()}")


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="一键新建标准工程或轻量项目")
    parser.add_argument("--mode", choices=("standard", "light"), required=True, help="项目模式")
    parser.add_argument("--name", required=True, help="项目简短名（不含空格及非法字符）")
    parser.add_argument("--goal", default="待补充项目一句话目标", help="项目一句话目标")
    parser.add_argument("--gate", default="", help="初始阶段门（standard 默认 G0，light 默认 -）")
    args = parser.parse_args(argv)

    err = validate_name(args.name)
    if err:
        print(f"[ERROR] {err}", file=sys.stderr)
        return 2

    root = find_workspace_root()
    cfg = load_config(root)
    arch_version = cfg.get("version", "V5.0")
    pid = next_project_id(root)
    zone_dir = "10_标准工程" if args.mode == "standard" else "20_轻量区"
    zone_label = "标准工程" if args.mode == "standard" else "轻量区"
    dir_name = f"{pid}_{args.name}"
    project_dir = root / zone_dir / dir_name

    if project_dir.exists():
        print(f"[ERROR] 目标目录已存在，拒绝覆盖: {project_dir}", file=sys.stderr)
        return 2

    today = dt.date.today().isoformat()
    gate = args.gate.strip() or ("G0" if args.mode == "standard" else "-")
    mapping = {
        "PROJECT_ID": pid,
        "PROJECT_NAME": args.name,
        "PROJECT_DIR": dir_name,
        "GOAL": args.goal.strip(),
        "DATE": today,
        "GATE": gate,
        "ARCH_VERSION": arch_version,
    }

    tpl_root = root / "90_骨架中心" / "templates" / args.mode
    project_dir.mkdir(parents=True, exist_ok=False)

    if args.mode == "standard":
        root_files = [
            ".gitignore",
            "AGENTS.md",
            "README.md",
            "00_项目锚.md",
            "01_项目现状.md",
            "02_决策记录.md",
            "03_经验沉淀.md",
            "04_排错过程.md",
        ]
        for fname in root_files:
            render_template(tpl_root / fname, project_dir / fname, mapping)

        area_map = {
            "10_任务": "10_任务_README.md",
            "20_交接": "20_交接_README.md",
            "30_证据": "30_证据_README.md",
            "40_工作区": "40_工作区_README.md",
            "50_交付": "50_交付_README.md",
        }
        for adir, tpl_name in area_map.items():
            (project_dir / adir).mkdir(parents=True, exist_ok=True)
            render_template(tpl_root / tpl_name, project_dir / adir / "README.md", mapping)

        # 建立固定子目录并放入简明说明
        (project_dir / "10_任务" / "99_归档").mkdir(parents=True, exist_ok=True)
        (project_dir / "10_任务" / "99_归档" / "README.md").write_text(
            "# 99_归档\n\n> **定位**：已完工或作废任务卡的归档目录，体检默认跳过。\n",
            encoding="utf-8",
            newline="\n",
        )
        (project_dir / "50_交付" / "00_外部原件").mkdir(parents=True, exist_ok=True)
        (project_dir / "50_交付" / "00_外部原件" / "README.md").write_text(
            "# 00_外部原件\n\n> **定位**：第三方只读原始资料目录，严禁原地修改。\n",
            encoding="utf-8",
            newline="\n",
        )
    else:
        for fname in (".gitignore", "AGENTS.md", "README.md"):
            render_template(tpl_root / fname, project_dir / fname, mapping)

    try:
        init_git(project_dir)
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(f"[CREATED] {zone_dir}/{dir_name}（mode={args.mode}, arch={arch_version}）")
    print("[GIT] 已初始化本地仓库并设置 core.autocrlf=false")

    sync_index.sync_all(root, cfg, apply=True)
    if args.mode == "standard":
        sync_index.sync_project(root, project_dir, cfg, apply=True)

    entry_doc = "01_项目现状.md" if args.mode == "standard" else "README.md"
    print("\n[提示] 00_工作台.md 为人类自由看板，脚本未自动改写。如需上墙，可手动追加以下一行：")
    print(
        f"| {pid} | {dir_name} | {zone_label} | {args.goal.strip()} | "
        f"[{entry_doc}]({zone_dir}/{dir_name}/{entry_doc}) |"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
