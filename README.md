# Universal AI Workspace (V5.0)

[简体中文](#简体中文) | [English](#english)

---

## 简体中文

**一套纯文本优先、轻重双轨、跨客户端通用的 AI 协作工作空间架构（V5.0）。**  
只依赖人类可读的 Markdown 与零第三方依赖的 Python 3 标准库脚本，同时适配 **Antigravity**、**Codex**、**DeepSeek Harness (DSH)** 及其他支持 `AGENTS.md` / `.agents/skills/` 的本地 AI Agent。

### 为什么需要 V5.0（从 V1 到 V5 的真实痛点）

在实际用多个 AI 工具长期推进工程和日常任务时，很容易撞上三类问题：
1. **多客户端规则分裂**：不同 AI 工具有各自的私有目录与规则写法，换个客户端就得重新教一遍规矩，项目里还经常残留各种私有配置。
2. **文档失控与状态打架**：项目一多，总台账、看板、项目现状页三处状态不同步；一旦把“自动体检结果”回写进文档，或引入隐藏 JSON 状态机，往往一个文件出小错就引发连锁报红。
3. **黑盒过度设计**：为了管理项目堆出复杂的状态机、哈希校验或重型脚本，结果机器都未必每次算对，人更是看一眼就头疼。

V5.0 做的其实是**减法**：把所有隐形黑盒砍掉，回到“人一眼能看懂、能直接手改”的纯文本工作空间，再用极薄的 Python 标准库脚本把建项、同步索引和只读体检自动化。

---

### 核心特性与设计哲学

- **人读优先，拒绝黑盒**：项目权威身份只写在顶部 5 行纯文本元信息（`编号 / 模式 / 状态 / 当前门 / 更新日期`），不设 `.workspace-project.json` 之类的隐形状态文件，不把瞬时体检结果回写文档。
- **轻重双轨，按需治理**：
  - `10_标准工程/`（重轨）：适合长周期、多阶段、需要任务卡与验收证据的复杂工程，提供“五层账 + 五大一级治理目录”。
  - `20_轻量区/`（轻轨）：适合自动化流水线、实用脚本或知识库维护，只要求 `AGENTS.md` + `README.md`，内部结构自由生长。
  - `99_归档区/`（冷库）：已结项或停更项目整目录移入，保持原编号不变且默认免检。
- **单一数据源（SSOT）**：全局规则只在 [02_全局规范.md](02_全局规范.md)，配置、模板和脚本集中在 [90_骨架中心/](90_骨架中心/README.md)，通用技能真身在 `.agents/skills/`。子项目不复制全局规则正文，改总控即全局生效。
- **红黄灯无状态体检（绝不连坐）**：`check_workspace.py` 只读不写。现役入口断链、漏登、未归档任务卡报**红灯**；篇幅建议、工作台漂移等报**黄灯**提醒不阻塞；检查单个项目时绝不因其他项目异常受连坐；死链扫描会自动跳过代码块、行内反引号与外部 URL。
- **纯标准库 Python 3，零依赖开箱即用**：1 个不超过 80 行的 `_common.py` + 6 个独立脚本，不依赖任何 pip 第三方包，Windows（`py -3`）、macOS、Linux 均可直接运行。
- **跨 AI 通用适配**：通过根 [AGENTS.md](AGENTS.md)、子项目顶部“3 行指路条 + 4 条保底铁律”以及 `.agents/skills/` 标准化目录联接，兼顾 Antigravity、Codex、DSH 等多端协作。

---

### 目录架构与流转

```text
universal-ai-workspace/
├─ README.md                    # 中英双语开源说明
├─ LICENSE                      # MIT 开源协议
├─ docs/
│  └─ V5_架构设计蓝图.md          # V5.0 完整设计决策与脚本规格文档
├─ AGENTS.md                    # AI 自动入口总控（读序、触发词、硬红线、脚本命令）
├─ 00_工作台.md                  # 人类自由看板（记录当前关注事项，不纳红灯）
├─ 01_项目索引.md                # 全空间项目台账（AUTO-INDEX 锚点自动同步）
├─ 02_全局规范.md                # 唯一制度源文件
├─ 03_全局经验.md                # 跨项目可复用经验沉淀
├─ 10_标准工程/                  # 重轨项目区（五层账 + 五大治理目录）
├─ 20_轻量区/                    # 轻轨项目区（双入口 + 自由结构）
├─ 99_归档区/                    # 只读冷库（默认免检）
├─ 90_骨架中心/                  # 核心引擎：VERSION.md / config.json / templates / scripts
└─ .agents/skills/              # 跨 AI 通用技能真身（aiws-handoff, aiws-check）
```

```mermaid
flowchart LR
    A["本地 AI 客户端<br/>Antigravity / Codex / DSH"] --> B["总控入口<br/>AGENTS.md + 02_全局规范.md"]
    A --> C["跨 AI 技能层<br/>.agents/skills -> ~/.agents/skills"]
    B --> D["90_骨架中心<br/>模板 / 配置 / 7个标准库脚本"]
    D -->|"new_project --mode standard"| E["10_标准工程<br/>五层账 + 五大目录"]
    D -->|"new_project --mode light"| F["20_轻量区<br/>双入口 + 自由生长"]
    E -->|"archive_project"| G["99_归档区<br/>只读冷库（默认免检）"]
    F -->|"archive_project"| G
    F -.->|"复杂度上升（4步升格）"| E
```

---

### 3 步快速上手

> **前置条件**：本地已安装 Python 3.10+ 与 Git。Windows 下推荐把仓库放在无空格的纯英文路径下（例如 `C:\dev\universal-ai-workspace`），并用 `py -3` 执行脚本（macOS/Linux 使用 `python3`）。

#### 第 1 步：克隆或下载工作空间

```bash
git clone https://github.com/2576172800yy-png/universal-ai-workspace.git
cd universal-ai-workspace
```

#### 第 2 步：安全挂载通用技能（推荐）

将 `.agents/skills/` 中的通用技能（`aiws-handoff`、`aiws-check`）以目录联接/软链接挂载到全局 `~/.agents/skills/`。脚本自带同名防覆盖保护，绝不会动外部已有真实目录或失效链接：

```bash
# 先预览（Dry-Run，不改任何文件）
py -3 90_骨架中心/scripts/mount_skills.py --dry-run

# 确认无冲突后执行挂载
py -3 90_骨架中心/scripts/mount_skills.py
```

#### 第 3 步：直接对 AI 说人话，开始建项与收工

用 Antigravity / Codex / DSH 打开本目录后，AI 会自动读取根目录的 [AGENTS.md](AGENTS.md)。你可以直接下达自然语言指令，或手动运行对应脚本：

- **新建重轨标准工程**：对 AI 说“新建一个标准工程项目”，或执行：
  ```bash
  py -3 90_骨架中心/scripts/new_project.py --mode standard --name "项目简称" --goal "一句话目标"
  ```
- **新建轻量区项目**：对 AI 说“在轻量区建一个新项目”，或执行：
  ```bash
  py -3 90_骨架中心/scripts/new_project.py --mode light --name "脚本工具" --goal "一句话目标"
  ```
- **阶段收工与交接**：对 AI 说“阶段收工，生成交接并做一次体检”（触发 `aiws-handoff` 技能），或手动运行：
  ```bash
  py -3 90_骨架中心/scripts/sync_index.py --all --apply
  py -3 90_骨架中心/scripts/check_workspace.py --all
  ```

---

### 深入阅读

- **完整架构设计蓝图**：[docs/V5_架构设计蓝图.md](docs/V5_架构设计蓝图.md)（含全部拍板决策、标准工程五层账结构、元信息宽容解析规则、全部 Python 脚本规格与存量项目迁移示例）
- **唯一全局制度文件**：[02_全局规范.md](02_全局规范.md)
- **骨架中心与脚本清单**：[90_骨架中心/README.md](90_骨架中心/README.md)

---

## English

**A plain-text-first, dual-track, client-agnostic workspace architecture (V5.0) for collaborating with local AI coding agents.**  
Built purely with human-readable Markdown and zero-dependency Python 3 standard library scripts, compatible with **Antigravity**, **Codex**, **DeepSeek Harness (DSH)**, and any agent supporting `AGENTS.md` and `.agents/skills/`.

### Overview

Working across multiple AI coding clients over months often leads to fragmented rule files, out-of-sync project tables, and fragile JSON/hash state machines that break on trivial edits.

**Universal AI Workspace V5.0** solves this by removing black-box machinery and keeping everything transparent:
- **Plain text as the single source of truth** — Project identity lives in a 5-line Markdown header, never in hidden state files.
- **Minimal automation** — Seven small Python 3 standard-library scripts handle project scaffolding, task cards, anchor-based index synchronization, read-only health checks, archiving, and safe skill mounting.

### Key Features

- **Human-Readable First**: Every rule, index, status page, and handoff note is plain Markdown that humans can inspect and edit directly.
- **Dual-Track Governance**:
  - `10_标准工程/` (Standard Track): Structured 5-layer docs + 5 top-level directories (`10_任务/` to `50_交付/`) for complex, multi-stage engineering projects.
  - `20_轻量区/` (Light Track): Requires only `AGENTS.md` and `README.md`; internal layout grows organically without bureaucracy.
  - `99_归档区/` (Archive): Cold storage for completed/paused projects with consistent `P###_` IDs, skipped by default during checks.
- **Single Source of Truth**: Global conventions stay in [02_全局规范.md](02_全局规范.md) and [90_骨架中心/](90_骨架中心/README.md). Child projects never duplicate global rules—they only carry a 3-line pointer and 4 invariant fallback guardrails.
- **Stateless Read-Only Linting (`check_workspace.py`)**: Reports actionable **Red** errors (broken active links, unregistered subdirectories, unarchived finished tasks) and non-blocking **Yellow** warnings (size budgets, workbench drift). Single-project checks are strictly isolated and never fail due to unrelated projects.
- **Zero External Dependencies**: Pure Python 3 standard library (`_common.py` ≤ 80 lines + 6 standalone CLI tools). Works on Windows (`py -3`), macOS, and Linux (`python3`).

### Architecture

- **Root Entry**: [AGENTS.md](AGENTS.md) guides any AI agent through reading order, trigger phrases, guardrails, and CLI commands.
- **Core Engine**: `90_骨架中心/` contains `VERSION.md`, `config.json`, `templates/` (`standard` & `light`), and `scripts/`.
- **Cross-Agent Skills**: `.agents/skills/` hosts `aiws-handoff` (session wrap-up & handoff) and `aiws-check` (indexing & health checks), safely mountable to `~/.agents/skills/`.
- **Deep Dive**: See [docs/V5_架构设计蓝图.md](docs/V5_架构设计蓝图.md) (in Chinese) for complete specifications and design rationale.

### Quick Start

1. **Clone the repository** (use an ASCII path without spaces on Windows):
   ```bash
   git clone https://github.com/2576172800yy-png/universal-ai-workspace.git
   cd universal-ai-workspace
   ```
2. **Mount shared skills (optional, safe dry-run first)**:
   ```bash
   # Use `py -3` on Windows or `python3` on macOS/Linux
   py -3 90_骨架中心/scripts/mount_skills.py --dry-run
   py -3 90_骨架中心/scripts/mount_skills.py
   ```
3. **Create a project & verify**:
   ```bash
   py -3 90_骨架中心/scripts/new_project.py --mode standard --name "demo-app" --goal "Build a minimal prototype"
   py -3 90_骨架中心/scripts/check_workspace.py --all
   ```

---

## License

Released under the [MIT License](LICENSE).
