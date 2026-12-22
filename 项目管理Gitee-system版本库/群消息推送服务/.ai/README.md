# 团队级 AI Coding 规范库（.ai/）

> 版本：v1.1.0 ｜ 生效日期：2026-10-06 ｜ Owner：Zenyth ｜ 复审周期：每季度
> 变更记录见文末。规范自身必须版本化、有 owner、有变更流程——否则它只是一份文档。

---

## 文档地图与权威顺序（必读）

本库有多份文档。**先明确谁是正文、谁是派生**，否则会出现"多份规范各说各话"。

| 文件 | 定位 | 权威性 | 读者 |
| --- | --- | --- | --- |
| `.ai/AI-CODING-RULES.md` | **条文母版**：CR-1…CR-16，语言无关的工程约束 | **最高**，冲突以本文件为准 | 人（评审、自评） |
| `.ai/AI-CODE-REVIEW.md` / `AI-SECURITY-RULES.md` / `AI-TESTING-RULES.md` | 专项规范，母版的展开 | 同母版 | 人 |
| `AI_CODE_RULES.md`（仓库根） | **提示词版**：母版的 AI 执行形态（角色 + 分步工作流 + 自检） | **派生**，只转述与编排，不新增 `MUST` | AI 工具 |
| `AI_RULES.md`（仓库根） | **单文件精简版**：10 条红线速查 | **派生** | 人与 AI 速查 |
| `.ai/templates/*` | 各 AI 工具的**薄适配层**（30–60 行） | 派生，只写摘要 + 指向 | 各工具 |
| `.ai/stacks/*` | **技术栈映射**：把母版里的手段换成各栈等价物 | 派生；**只能替换手段，不得降低约束** | 各栈开发者 |
| `.ai/templates/project-profile.md` | **单系统适配卡**：每个系统一页差异声明 | 派生，按系统填写 | 系统 owner |

**三条优先规则**

1. **正文唯一**：只有 `.ai/AI-CODING-RULES.md` 及其专项文件能新增 `MUST`；其余文件只能转述、映射或声明差异。
2. **冲突倒序裁决**：`project-profile.md`（本系统差异）→ `stacks/*`（栈适配）→ 提示词版 / 精简版 → **母版**。越靠后越权威；任何派生文件都改不掉母版的 `MUST`。
3. **例外必须落纸**：任何系统偏离母版，**MUST** 写进该系统的 `project-profile.md`（条款编号 + 原因 + 期限），**MUST NOT** 通过修改适配层或 `stacks/` 文件"就地豁免"。

**变更传播**：母版改一条，`stacks/*`、提示词版、精简版 **MUST** 在一次变更里同步，否则派生文档立刻开始漂移。

---

## 0. 这套规范解决什么问题

过去团队只有"代码长什么样"的形态规范（行数、分层、命名）。实际审计 `E:\ZY2026` 的 312 个目录后得到的结论是：

- 形态规范**靠人自觉**可以做到，但**无法阻止退化**：`exceptions.py` 覆盖率 1%、真实重试库使用率 1%、62% 的项目没有任何自动化测试；
- 真正决定项目能否被接手、能否上生产的，是**工程能力**（可安装、可构建、可测、可观测、可回滚、可审计），这部分普遍缺失。

因此本规范分两半：

| 半区 | 内容 | 靠什么保证 |
| --- | --- | --- |
| **形态**（怎么写） | 分层、导入、类型、错误、日志、配置 | lint / 类型检查 / 评审阻断 |
| **能力**（工程化） | 10 项企业级能力（见 §3） | CI 门禁 + 上线检查表 |

**与 CLAUDE.md 的关系**：CLAUDE.md 面向"让 AI 生成像样的代码"；本规范面向"让产物达到企业生产标准"。二者不冲突，本规范是其上位与补充。

---

## 1. 三条基本原则

1. **规则必须可验证**：每条规则都要能回答"谁、在什么时候、用什么方式判定它被违反"。不可验证的条目是建议，不写进规范。
2. **分级而非绝对**：统一使用 `MUST / SHOULD / MAY`。
   - `MUST` 违反即阻断合并（自动化门禁或评审 P0/P1）；
   - `SHOULD` 默认遵守，偏离需在 PR 说明；
   - `MAY` 推荐，团队自选。
   "禁止全局状态""函数不得超过 50 行"这类绝对条款是错误示范：会连配置单例、模块级 logger、连接池、缓存一起否掉，也会诱导"为拆而拆"。
3. **度量看原因指标**：文件/函数长度是结果；真正要控的是**圈复杂度、参数个数、嵌套深度、重复率、跨层依赖**。

---

## 2. 目录结构

```
.ai/
├── README.md                  总说明（本文件）：用法、能力清单、成熟度分级、治理
├── AI-CODING-RULES.md         编码规范（主文件）
├── AI-CODE-REVIEW.md          代码审查规范
├── AI-SECURITY-RULES.md       安全规范
├── AI-TESTING-RULES.md        测试规范
├── templates/                 各工具适配文件（拷到项目对应位置）
│   ├── copilot-instructions.md → .github/copilot-instructions.md
│   ├── .cursorrules            → 项目根目录
│   ├── CLAUDE.md               → 项目根目录
│   ├── AI_RULES.md             → 项目根目录（单文件精简版）
│   ├── AGENTS.md               → 项目根目录
│   ├── project-profile.md      → 单系统适配卡（每个系统一份，只填差异）
│   └── deliverables/           L3 交付物骨架（运行手册 / 上线检查表 / 迁移基线）
│                               → 拷到 <project>/docs/ 与 <project>/alembic/
├── stacks/                    技术栈映射（只替换手段，不降低约束）
│   ├── python-fastapi.md
│   ├── python-stdlib-sync.md
│   ├── nextjs-typescript.md
│   └── postgresql.md
└── examples/                  正反例代码（含 CI 与 pyproject 参考实现）
    ├── good-examples/
    └── bad-examples/
```

**为什么要 templates**：AI 工具各自只认一个文件名。`templates/` 是**薄适配层**（30-60 行，只写红线摘要 + 指向 `.ai/`），规范正文只有一份，避免"五份规范各说各话"。

---

## 3. 企业级能力清单（核心）

这 10 项是"真正企业级"的判定依据。任一项为 ❌，都只能算内部工具，不能称企业生产级。

| # | 能力 | MUST 验收标准 | 验证方式 |
| --- | --- | --- | --- |
| 1 | **可安装包 / 版本元数据** | `pyproject.toml`（`[project]` 含 name/version/requires-python/dependencies）；`pip install -e .` 成功；运行时可读版本；有 CHANGELOG 与语义化 tag | `pip install -e .` + `python -c "import pkg;print(pkg.__version__)"` |
| 2 | **CI/CD 门禁** | 仓库内有流水线，至少执行 lint → 类型检查 → 测试 → 覆盖率 → 构建，失败即阻断 | 干净环境 `git clone && <一条命令>` 可复现 |
| 3 | **依赖锁定与可信来源** | 有 lock 文件；来源为 HTTPS；私有包锁 commit hash 而非 tag；无明文 HTTP 依赖 | 检查 lock 与源地址 + `pip-audit` |
| 4 | **契约 / 集成测试** | 外部接口有契约测试或录制回放；接口形状变化时测试会红 | 改 schema 快照 → 测试必须失败 |
| 5 | **可观测性** | 结构化日志；每次运行有 `run_id`；错误带 `exc_info`；日志轮转与保留；关键路径有指标或健康检查 | 用 `run_id` 能否串起全部日志与产物 |
| 6 | **并发与幂等保护** | 共享资源有跨进程锁或事务；文件写入原子替换；批量任务可重入 | 并行两实例无重复损坏；kill 后重跑一致 |
| 7 | **数据可追溯** | 产出带 `run_id`/时间/规则版本；结构变更走迁移工具且 `versions/` 真实存在 | 任取一条数据能回答"谁、何时、按哪版规则生成" |
| 8 | **运维开关** | `--dry-run`；长任务可取消/优雅退出；限速、并发、超时可配 | 演练 dry-run 与中途取消，无残留副作用 |
| 9 | **敏感面治理** | 密钥不入库不入镜像；日志与异常脱敏；导出物有保留策略；`.env.example` + `.gitignore` 齐备 | 密钥扫描 + 构造密码填错看日志 |
| 10 | **文档** | README 必含：定位/结构/安装/配置项表/运行/输出/测试/部署/限制 | 新人照 README 从零跑通，无需口头补充 |

---

## 4. 成熟度分级（用来自评与准入）

| 级别 | 名称 | 判定 | 适用 |
| --- | --- | --- | --- |
| **L0** | 脚本级 | 能跑通；无版本、无测试、无配置管理 | 一次性数据处理、个人验证 |
| **L1** | 可交付 | 第 1、10 项满足；有自动化测试；有 code review | 部门内部工具、单人维护 |
| **L2** | 工程化 | 第 1、2、3、4、10 项满足；有 CI 与覆盖率要求 | 多人协作、对外提供能力 |
| **L3** | 企业级 | 10 项**全部**满足 + 通过上线检查表 + 有 owner 与运行手册 | 生产系统、财务/资金/对外数据链路 |

**准入原则**

- 涉及资金、对外交付、他人依赖的项目 **MUST** 达到 L2，目标 L3；
- 内部一次性工具允许 L0/L1，但 **MUST NOT** 接生产数据、**MUST NOT** 持有长期凭据；
- 任何项目 **MUST NOT** 把"无 CI、无锁文件、测试直连生产库"的状态带进生产。

---

## 5. 怎么用

### 5.1 新项目（10 分钟接入）

```bash
cp .ai/templates/CLAUDE.md                ./CLAUDE.md
cp .ai/templates/AGENTS.md                ./AGENTS.md
cp .ai/templates/.cursorrules             ./.cursorrules
cp .ai/templates/AI_RULES.md              ./AI_RULES.md
mkdir -p .github && cp .ai/templates/copilot-instructions.md ./.github/copilot-instructions.md
# 再按 examples/good-examples/ 里的 pyproject.toml 与 ci.yml 建工程骨架
```

### 5.2 老项目（按收益排序的渐进路线）

1. **先加门禁**：CI 跑 lint + 类型 + 现有测试（哪怕只有 5 个用例），资产立刻可量化；
2. **再补隔离**：测试不连生产库、不用真实凭据；
3. **再补可追溯**：产出加 `run_id`，数据库接 Alembic；
4. **再补可靠性**：原子写 + 跨进程锁 + dry-run；
5. **最后补包化**：`pyproject.toml` + 绝对导入统一（顺带解决打包脆弱）。

### 5.3 评审时

评审者 **MUST** 以 `AI-CODE-REVIEW.md` 的清单与严重度为准；AI 生成代码额外适用"作者必须能解释、必须有证据"条款。

---

## 6. 规范自身的治理

| 项 | 要求 |
| --- | --- |
| 版本 | 语义化：破坏性变更 major，新增规则 minor，措辞修订 patch |
| Owner | 必须明确（当前：Zenyth），负责答疑与例外审批 |
| 变更流程 | 修改 `.ai/*` 需 PR + 至少 2 人评审；重大变更写 ADR |
| 例外 | 无法遵守时在 PR 写「条款编号 + 理由 + 影响面 + 补偿措施 + 期限」，由 owner 批准；禁止静默违规 |
| 复审 | 每季度回顾：哪些规则从未触发（可能不适用）、哪些反复豁免（可能不合理） |

---

## 7. 五分钟自检

```bash
test -f pyproject.toml && pip install -e . && python -c "import <pkg>;print(<pkg>.__version__)"   # 1 可安装
ls .github/workflows .gitlab-ci.yml Jenkinsfile 2>/dev/null                                        # 2 有门禁
ls uv.lock poetry.lock requirements.lock pdm.lock 2>/dev/null                                      # 3 依赖锁定
grep -rn "DATABASE_URL\|localhost:5432\|prod" tests/ | head                                        # 4 测试隔离
grep -rn "except\s*:" --include=*.py . ; grep -rn "print(" --include=*.py src/                     # 5 异常与日志
grep -rniE "(password|secret|token|api_key)\s*=\s*[\"'][^\"']{8,}" --include=*.py .               # 6 密钥
grep -rn "os.replace\|tempfile\|portalocker\|filelock\|fcntl\|msvcrt" --include=*.py .             # 7 原子写/锁
grep -rn "run_id" --include=*.py src/ | head                                                       # 8 可追溯
```

---

## 变更历史

| 版本 | 日期 | 变更 | 作者 |
| --- | --- | --- | --- |
| v1.1.0 | 2026-10-06 | 新增 `stacks/` 技术栈映射层（FastAPI / 标准库同步栈 / Next.js+TS / PostgreSQL）与 `templates/project-profile.md` 单系统适配卡；新增「文档地图与权威顺序」，明确母版 / 提示词版 / 适配层 / 映射层的权威关系与例外登记规则 | Zenyth |
| v1.0.0 | 2026-10-06 | 首版：确立 10 项企业级能力清单、L0-L3 成熟度分级、MUST/SHOULD/MAY 分级原则与四份子规范 | Zenyth |
