# 通用 AI 工作空间（V5.0）总控入口

> **定位**：全平台 AI（Antigravity / Codex / DSH / 未来本地 Agent）统一工作空间总控。  
> **详细规范**：见 [02_全局规范.md](02_全局规范.md)；全局脚本与模板位于 [90_骨架中心/](90_骨架中心/README.md)；日常协作提示词见 [04_高频协作提示词.md](04_高频协作提示词.md)。

## 一、开局默认读序
1. 本页 [AGENTS.md](AGENTS.md)（总控红线与命令速查）。
2. [00_工作台.md](00_工作台.md)（人类当前关注看板）与 [01_项目索引.md](01_项目索引.md)（全量权威台账）。
3. 进入具体项目后：标准工程先读 `AGENTS.md` → `00_项目锚.md` → `01_项目现状.md`；轻量区先读 `AGENTS.md` → `README.md`。
4. 涉及规则细节或升级打包，再读 [02_全局规范.md](02_全局规范.md) 与 [03_全局经验.md](03_全局经验.md)。

## 二、常用触发词与对应动作
- **“新建项目 / 开新项目”** → 运行 `new_project.py`（先确认 `standard` 还是 `light`）。
- **“开任务卡 / 建任务”** → 运行 `new_task.py`（仅标准工程）。
- **“同步索引 / 补登目录”** → 先 Dry-Run 再 `--apply` 运行 `sync_index.py`，或调用 `aiws-check` 技能。
- **“体检 / 查死链 / 检查工作空间”** → 运行 `check_workspace.py`，或调用 `aiws-check` 技能。
- **“收工 / 交接 / 切会话”** → 按 `aiws-handoff` 技能更新现状、落交接、同步索引并体检。
- **“归档项目 / 删除项目”** → 先 Dry-Run 再 `--execute` 运行 `archive_project.py`。

## 三、不可违背的硬红线
1. **纯文本唯一真源**：项目身份只写在顶部 5 行纯文本元信息（标准工程 `01_项目现状.md` / 轻量区 `README.md`），严禁引入 JSON 状态机、隐形身份文件或把瞬时体检结果回写文档。
2. **规则单一数据源**：全局规则只改 [02_全局规范.md](02_全局规范.md) 与 `90_骨架中心/`，严禁向子项目复制全局规则正文。
3. **只读保护与免连坐**：`99_归档区/` 与已结项项目默认免检；严禁越权修改未授权的外部只读目录或第三方原件。
4. **实事求是与先预览**：严禁编造未实测的命令输出或结论；改写索引、归档、删除、挂载技能前均先预览确认。
5. **中文路径敏感代码外置**：Windows 本机直接跑 Qt / OpenCV / CMake / ARM GCC 等路径敏感工具链时，源码放纯英文路径（如 `D:\dev\<英文名>\`）独立建仓，`40_工作区/README.md` 只写路径指针。

## 四、核心脚本命令（统一用 `py -3`）
```powershell
# 新建项目（标准工程 / 轻量区）
py -3 90_骨架中心/scripts/new_project.py --mode standard --name "项目简称" --goal "一句话目标"
py -3 90_骨架中心/scripts/new_project.py --mode light --name "项目简称" --goal "一句话目标"

# 标准工程开六行任务卡
py -3 90_骨架中心/scripts/new_task.py --project 10_标准工程/P001_项目简称 --title "本轮动作" --gate G1

# 同步索引（默认 Dry-Run 预览，加 --apply 写盘）
py -3 90_骨架中心/scripts/sync_index.py --all
py -3 90_骨架中心/scripts/sync_index.py --all --apply
py -3 90_骨架中心/scripts/sync_index.py --project 10_标准工程/P001_项目简称 --apply

# 只读体检（单项目不连坐；退出码 0 无红灯 / 1 有红灯 / 2 参数错）
py -3 90_骨架中心/scripts/check_workspace.py --all
py -3 90_骨架中心/scripts/check_workspace.py --project 10_标准工程/P001_项目简称

# 归档或受控删除项目（默认 Dry-Run，加 --execute 执行）
py -3 90_骨架中心/scripts/archive_project.py --id P001
py -3 90_骨架中心/scripts/archive_project.py --id P001 --execute

# 挂载或卸载全局共享技能（~/.agents/skills/）
py -3 90_骨架中心/scripts/mount_skills.py --dry-run
py -3 90_骨架中心/scripts/mount_skills.py
```
