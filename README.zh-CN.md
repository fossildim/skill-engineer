# Skill Engineer

> **用来打造任何可复用 Skill 的工程化母机 —— 写得对、查得严、测得明，跨 Antigravity、Codex、ChatGPT、Cursor、WorkBuddy 与 Claude Code 通用。**

[English](README.md) · [简体中文](README.zh-CN.md)

<p align="center">
  <img src="docs/images/skill-engineer-one-pager-zh-CN.png" alt="Skill Engineer v2.2.0 一页纸介绍" width="760">
</p>

---

## 一、设计目的：我为什么做这个 Skill？

写一段“刚好能跑通一次”的 prompt 并不难。但当我真的想把一段高频工作流沉淀成**以后能反复用、也能安心开源给别人用的 Skill** 时，事情很快就不只是“把话写清楚”了：

- **该触发的时候不触发**，不该触发的时候又乱抢活；
- **带脚本的工具不知道安不安全**，有没有写删文件、漏密钥、偷偷联网；
- **换个环境缺了 CLI 或 MCP 就直接崩**，而不是老老实实降级提示；
- **改了一版之后**，靠感觉说“好像更好用了”，其实根本没法验证。

最早（`v1.2.0`），我把 **Anthropic `skill-creator`** 的评测/查看器思路，和 **`skill-writer`** 的写法规范、**`skill-crafting`** 的多闸口审查与依赖降级做法合在了一起。日常跑起来挺顺手，但准备把它当成长期作品开源时，问题也很明显：绑定了单一客户端、做个简单纯文本 Skill 也要走一遍繁琐流程、没有单元测试、中英文混杂，脚本里还藏着几处边界 Bug。

所以有了现在的 **`v2.2.0`**：在零第三方依赖、跨平台通用的基础上，补上了 **`init` 一键脚手架**、**描述长度预算告警**、**`paths:` 列表解析**、**Outcome Contract / Gotchas 等现代写作范式**以及模块化 CLI 拆分——轻重任务都能顺手用，既是我自己的“造技能母机”，也希望能帮到同样在做 Skill 的朋友。

---

## 二、Skill 介绍：`skill-engineer` 到底能做什么？

一句话概括：**它是一个自足的元技能（meta-Skill），只依赖 Python 3.9+ 标准库，把 Skill 的制作、体检、安全预检、依赖降级与行为评测收进一个干净包里。**

### 轻 / 中 / 重三档快车道（不用杀鸡用牛刀）

不是每个 Skill 都需要跑完整 A/B 评测。`SKILL.md` 会先帮你判断档位：

```mermaid
flowchart LR
    Start["新建或优化一个 Skill"] --> Tier{"按复杂度选档位"}
    Tier -->|"纯指令 / 参考资料"| Lite["Lite：init 或直写 SKILL.md → validate → 触发抽查"]
    Tier -->|"带确定性脚本"| Std["Standard：render → doctor + 隔离实测 → 打包"]
    Tier -->|"外部依赖 / 评测 / 开源"| Full["Full：三闸口 → 依赖套件 → 五阶段审查 → A/B 评测 → 安装"]
```

### 和原版 Anthropic `skill-creator` 比，多了什么？

| 维度 | 原版 `skill-creator` | `skill-engineer` v2.2.0 |
|---|---|---|
| 制作与触发优化 | ✅ | ✅ + `Lite` / `Standard` / `Full` 三档快车道 + `skill_ops.py init` 脚手架 |
| 平台兼容 | 偏单一客户端 | ✅ 默认开放标准 `generic`（含 ChatGPT 便携 ZIP），内置 Antigravity / Codex / Cursor / WorkBuddy / Claude Code 预设 |
| 静态校验 & 一键体检 | 基础 | ✅ 支持 YAML `>`/`\|` 多行标量、一级 `metadata:` 与 `paths:` 列表，描述超 350 字符给预算提醒，拦截断链、嵌套引用、占位符；内置一键 `skill_ops.py doctor` |
| 全包安全预检 | ❌ | ✅ 扫 `.py` AST（准确区分 `str.replace` 与 `Path.replace`/`os.replace`）、shell、JS/TS、HTML/SVG 内联及外链脚本，配 `checksums.txt` 信任锚 |
| 依赖与降级套件 | ❌ | ✅ `check_environment.py` 四态检查（`ready`/`partial`/`needs_setup`/`unavailable`）+ 路径防探测隔离 |
| 评测设计与聚合 | 基础 | ✅ `check_eval_design.py`（断言密度、`capability` 专属断言、区分性占比）；`aggregate_benchmark.py`（保留真实与显式 `0` Token、防差值符号反转、全量 UTF-8） |
| 评审查看器 | 需起本地 HTTP 服务 | ✅ **100% 离线静态 HTML**：触发词集评审页（`render_trigger_review.py`）+ 基准对比评审页（`render_eval_viewer.py`），无外链、无端口、防 `</script>` 注入 |
| 运行依赖 | Python + 可选依赖 | ✅ Python 3.9+ **纯标准库** |

### 几个值得留意的细节

- **极简 Lite 档示例**：[`examples/pr-risk-brief/`](examples/pr-risk-brief/README.md)（约 60 行纯指令），直观演示 Outcome Contract、先推断后提问（Question Budget）、Gotchas 避坑表以及带 `Not for ...` 负面边界的精简触发描述。
- **自带真实 Standard 档自举示例**：[`examples/env-example-sync/`](examples/env-example-sync/README.md) 只比对 `.env` 和 `.env.example` 的键名、绝不打印敏感值。其评测工作区已诚实标注为**确定性夹具回放（非真实 LLM 运行）**，你可以直接用浏览器打开里面的 `eval-workspace/iteration-1/review.html` 体验离线查看器。
- **中英文兼顾、模块化零依赖**：核心文档、脚本（已拆分为 `_ops_validate.py` / `_ops_preflight.py` / `skill_ops.py`）与 HTML 查看器统一用英文；`SKILL.md` 的精简 `description`（277 字符）末尾附带 3 个常用中文触发短语（`「做个技能」「检查或优化已有 Skill」「给 Skill 跑评测」`），中文对话里也能稳定触发。

---

## 三、如何使用

### 1. 安装（推荐顺序：Antigravity → Codex → ChatGPT → Cursor → WorkBuddy → Claude Code）

**方式 A：零门槛安装（不用手动 clone）**
- **`skills` CLI**：`npx skills add fossildim/skill-engineer`
- **便携 ZIP 包（最适合 ChatGPT 与离线环境）**：在 GitHub Releases 下载 `skill-engineer-v2.2.0.zip` 和 `SHA256SUMS.txt`（由 `.github/workflows/release.yml` 自动打包）
- **插件市场清单**：仓库根目录已附带 `.claude-plugin/plugin.json` 与 `.claude-plugin/marketplace.json`

**方式 B：从源码预览并安装**（`install` 默认是 **dry-run 预览**，不会直接写盘；确认无误后再加 `--apply --install-confirmed --risk-ack "<复核说明>"`）：

```bash
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform antigravity
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform codex
# ChatGPT：使用 `package` 导出便携 ZIP，或用 `--platform generic --install-root <dir>`
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform cursor
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform workbuddy
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform claude
```

> **为什么需要 `--risk-ack`？** 因为 `skill_ops.py` 自己要清理临时 staging 目录和锁文件，代码里有 8 处 `shutil.rmtree` / `unlink`。`preflight` 会老老实实把这 8 处 `file_delete` 标成 `high` 让你知情复核——这不是报错，是安全门禁在正常工作。

### 2. 装好后怎么在对话里用？

直接说需求就行，不用背命令：

- **从零做个 Skill**：“帮我把每周整理会议纪要并检查待办项的流程做成一个可复用 Skill，先按 Lite 档位出方案。”
- **把现有脚本沉淀成 Skill**：“我这里有个清理 CSV 的 Python 脚本，帮我用 Standard 档位封装成 Skill 并跑一下安全预检。”
- **给旧 Skill 体检和排雷**：“帮我检查一下这个 Skill 写得怎么样、有没有安全隐患，顺便给个修复清单。”
- **想知道改完到底有没有用**：“帮我给新版和旧版跑一轮 A/B 行为评测，出个离线查看器给我看。”

### 3. 常用 CLI 与本地测试

```bash
# 一键生成干净骨架（lite | standard | full）
python3 -B skills/skill-engineer/scripts/skill_ops.py init my-skill --tier lite --out ./tmp-skills

# 一键综合体检（validate + checksums + preflight）
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor skills/skill-engineer --text --risk-ack "<人工复核说明>"

# 单独执行各步骤
python3 -B skills/skill-engineer/scripts/skill_ops.py validate <skill-dir> [--platform <name>]
python3 -B skills/skill-engineer/scripts/skill_ops.py preflight <skill-dir>
python3 -B skills/skill-engineer/scripts/skill_ops.py checksums <skill-dir> [--write-confirmed]
python3 -B skills/skill-engineer/scripts/skill_ops.py package <skill-dir> --output <out.zip> --write-confirmed

# 触发词集评审页与行为评测流水线
python3 -B skills/skill-engineer/scripts/render_trigger_review.py <queries.json> --output <trigger_review.html> --skill-dir <skill-dir>
python3 -B skills/skill-engineer/scripts/record_timing.py <run-dir> --duration-ms <ms> [--total-tokens <n>]
python3 -B skills/skill-engineer/scripts/check_eval_design.py <iteration-dir> [--discriminating-gap 0.5] --json
python3 -B skills/skill-engineer/scripts/aggregate_benchmark.py <iteration-dir> [--primary <cfg>] [--baseline <cfg>]
python3 -B skills/skill-engineer/scripts/render_eval_viewer.py <iteration-dir> --output <review.html> --benchmark <benchmark.json>

# 运行全部 24 项标准库单元测试
python3 -B -m unittest discover -s tests -v
```

CI 矩阵覆盖 Python `3.9`、`3.11`、`3.12` 以及 Ubuntu（3.9 运行于 `ubuntu-24.04`）/ macOS / Windows。

---

## 四、欢迎反馈与一起迭代

`skill-engineer` 会随着真实使用场景持续演进，非常欢迎提 Issue 或 PR：

- **遇到不好用的地方**：哪个客户端路径不对、哪条校验太死板或漏报了什么，直接把现象丢过来；
- **触发词翻车现场**：欢迎分享真实漏触发或误触发的提问样例；
- **好玩的示例 Skill**：如果你用它做出了顺手的可复用 Skill，欢迎投稿到 `examples/`。

参与贡献前可以先看一眼 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

### 后续想做的事（也守住三条底线）

接下来优先考虑：**真实多模型评测样例 + 查看器截图**、补齐 `Full` 档位依赖型示例，以及“什么该做成 Skill vs Rule vs Hook”的归层判别矩阵。同时坚持三条不变的底线：**Python 3.9+ 纯标准库、HTML 查看器 100% 离线静态、`SKILL.md` 保持精炼。**

---

## 致谢与灵感参考

以下项目在思路上给了很多启发（已在 `v2.0–v2.2` 中独立重写，**与正式法律许可分开标注**）：

- **`skill-writer`** —— 启发了 `SKILL.md` 写作规范、触发描述句式与按任务组织结构的方式。
- **`skill-crafting`** —— 启发了三闸口操作状态、五阶段审查/安全预检、依赖就绪路由与功能级降级设计。

## 开源许可与署名

采用 **Apache License 2.0** —— Copyright 2026 **JohnXJohn**。对保留并改编自 Anthropic [`skill-creator`](https://github.com/anthropics/claude-plugins-official)（Apache-2.0）的组件与修改明细，详见 [`LICENSE`](LICENSE) 与 [`NOTICE`](NOTICE)。
