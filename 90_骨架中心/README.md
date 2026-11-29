# 90_骨架中心（总控核心·单一数据源）

> **定位**：工作空间的唯一机制中枢，集中存放版本记录、配置表、双轨模板与纯标准库 Python 3 脚本。剥离业务分区即可直接抽取为可复用的通用母版。

## 一、核心目录清单
- [VERSION.md](VERSION.md)：当前骨架版本号（`V5.0`）与变更日志。
- [config.json](config.json)：唯一配置表（母版 `core_skills` 白名单、篇幅黄灯阈值、默认忽略目录与前缀）。
- `templates/standard/`：标准工程（`10_标准工程/`）全套模板。
- `templates/light/`：轻量区（`20_轻量区/`）极简模板。
- `scripts/`：1 个极薄公共模块（`_common.py`）+ 6 个独立脚本。

## 二、脚本速查（统一用 `py -3` 执行）

| 脚本 | 用途 | 常用命令 |
| :--- | :--- | :--- |
| `_common.py` | 动态定位根路径、宽容解析 5 行元信息、读取 `config.json` | 内部公共模块（≤80 行） |
| `new_project.py` | 一键创建标准/轻量项目并初始化本地 `.git` 与索引 | `py -3 90_骨架中心/scripts/new_project.py --mode standard --name "简称" --goal "目标"` |
| `new_task.py` | 为标准工程创建六行任务卡并登记 `10_任务/README.md` | `py -3 90_骨架中心/scripts/new_task.py --project <项目路径> --title "动作" --gate G1` |
| `sync_index.py` | 按 `AUTO-INDEX` 锚点自动同步总索引、分区与一级目录清单 | `py -3 90_骨架中心/scripts/sync_index.py --all --apply` |
| `check_workspace.py` | 无状态只读三合一统一体检（绝不回写文档） | `py -3 90_骨架中心/scripts/check_workspace.py --all` |
| `archive_project.py` | 一键移入 `99_归档区/` 或受控删除（默认 Dry-Run） | `py -3 90_骨架中心/scripts/archive_project.py --id P001 --execute` |
| `mount_skills.py` | 以目录联接挂载/卸载 `.agents/skills/*` 至 `~/.agents/skills/` | `py -3 90_骨架中心/scripts/mount_skills.py --dry-run` |

## 三、一键抽取干净通用母版步骤
1. 复制根 5 份 `.md`（清空 `00_工作台.md` 项目表、`01_项目索引.md` 项目行与 `03_全局经验.md` 业务条目）。
2. 完整复制本目录 `90_骨架中心/`。
3. 按 `config.json` 中 `core_skills` 白名单，仅复制 `.agents/skills/` 中列出的通用技能（自动剥离业务专属技能）及空目录 `.agents/rules/`。
4. 复制 `10_标准工程/`、`20_轻量区/`、`99_归档区/` 三个空壳分区及其空白 `README.md`。
