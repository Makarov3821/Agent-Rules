# Personal Harness Configuration

集中维护 Codex CLI、Kiro CLI、OpenCode、Crush 和 Claude Code 的个人全局指令与默认权限。主控机器使用 Rulesync 生成原生配置。其他机器通过 GitHub 获取已生成的文件，使用 Harness 自身和现有的 Git、curl 或文件编辑工具完成安装。

## 让 Agent 安装或更新

在新机器和已安装过的机器上，都可以把以下请求发给一个能访问本机配置目录的 Agent。

> 请读 GitHub 仓库 `Makarov3821/Agent-Rules` 的 README.md，按其中的规范安装或更新当前 Harness。

需要一次处理全部配置时，把“当前 Harness”改为“本机所有已安装的 Harness”。使用多个 Codex 账号时，可以在请求中[列出各自的 Codex 家目录](#多个-codex-家目录)。需要固定到某次发布时，在请求中附上完整 commit SHA。

## Source → Build → Distribution

| 阶段 | 文件 | 用途 |
| --- | --- | --- |
| Source | [overview.md](.rulesync/rules/overview.md) | 公共指令。原始指令正文完整保留，末尾提供中央配置更新入口。 |
| Source | [permissions.yaml](.rulesync/permissions.yaml) | 公共权限。保留原始 Kiro YAML，包含 `exclude` 和六种能力的默认授权。 |
| Build | [rulesync.jsonc](rulesync.jsonc)、[scripts/](scripts/) | Rulesync 目标、权限适配、安装元数据与验证。 |
| Distribution | [dist/](dist/)、[manifest.json](dist/manifest.json) | 五种 Harness 的全局配置、版本、安装动作、受管理字段和 SHA-256。 |

根目录的 [AGENTS.md](AGENTS.md) 提供本仓库的开发说明。Rulesync 的公共权限格式缺少 Kiro 的 `exclude`，全局导入会跳过包含它的规则。构建直接分发 Kiro YAML，为其他目标生成所需的临时 Rulesync 权限输入，并补充 OpenCode 2.x 原生的 `tool.use` 策略。构建使用空白输出目录，避免 Rulesync 合并已有权限时保留已删除的旧规则。 [Rulesync 43.16.0 文件格式](https://github.com/dyoshikawa/rulesync/blob/v43.16.0/docs/reference/file-formats.md) · [Kiro 导入与合并实现](https://github.com/dyoshikawa/rulesync/blob/v43.16.0/src/features/permissions/kiro-capability-permissions.ts)

## 主控机器构建与发布

主控机器使用 Linux、macOS 或 WSL，需要 Bash、Git、Python 3.9 或更新版本、PyYAML、jq 和 Rulesync **43.16.0**。可以使用已安装的独立可执行文件。若 Rulesync 位于交互式 Shell 的专用路径，可设置 `RULESYNC` 为可执行文件的绝对路径。

完整测试需要 `shfmt`。缺少该工具时，验证脚本仍检查原生审批回退，并显示跳过的解析测试。

```bash
./scripts/build.sh
./scripts/validate.sh
```

构建从 `origin` 或唯一的 Git remote 获取中央仓库地址，并写入五份分发指令和 manifest。支持无凭证的 GitHub HTTPS、SSH 和 SCP 格式。公共指令中的地址可填写实际仓库，也可使用 `https://github.com/OWNER/REPOSITORY`。填写实际地址后，构建会检查它与 Git remote 是否指向同一仓库。没有 remote 时使用公共指令中的地址。发布前核对 manifest 的 `repository` 字段。

每次构建在仓库内已忽略的 `work/` 创建独立的 HOME、XDG 目录和临时目录。构建逐字节核对五份公共指令正文，验证权限字段，记录文件哈希，并更新完整的 `dist/`。验证命令重新生成并逐文件比较内容，使用 Rulesync、sh 和 jq 测试 Hook 的授权、排除、敏感路径拒绝及删除规则后的生成结果。测试将命令文本作为 JSON 数据传入 Hook。 [Rulesync 全局模式](https://rulesync.dyoshikawa.com/guide/global-mode.html)

发布前检查公共源文件、脚本、README 和生成产物，确认没有凭证、会话、私人 MCP 配置和机器专用设置。将源文件与整个 `dist/` 纳入同一 Git commit，再手动推送到自己的 GitHub 仓库。发布稳定版本时可使用 Git tag，消费端仍以 tag 对应的完整 commit SHA 校验安装来源。

增加 Harness 时，先确认全局加载路径、语法、优先级及目标版本。在 `rulesync.jsonc` 注册 Rulesync 规则目标，在 `scripts/build.py` 映射指令与实际可表达的权限，在 `scripts/targets.json` 登记安装元数据和兼容性。权限出现新形状时，构建会要求明确适配；经过核对后再更新映射与验证。

## 安装与更新

收到明确的安装或更新请求后才执行以下操作。消费端直接使用预生成产物。启动时禁止自动访问仓库，安装时禁止执行远程脚本、安装或运行 Rulesync、重新生成产物及修改中央仓库。

1. **确定范围和版本。** 默认只处理当前 Harness。用户要求处理本机全部 Harness 时，检测并依次处理所有已安装的目标。通过 manifest 的 `versions` 核对实际运行版本，其他版本先核对官方配置语义。
2. **固定发布版本。** 使用用户提供的 commit。用户未指定时，从可信 GitHub 仓库解析 README 链接所指分支或仓库默认分支的完整 commit SHA。从该 commit 读取 README、`dist/manifest.json` 和所选产物，并核对文件的 SHA-256。
3. **检查本机配置。** 根据实际启动环境和 manifest 定位有效配置。对 `${VAR:-默认值}`，变量为空或未设置时使用默认值。manifest 的 `targetSelection.variable` 指定可由请求中的目录覆盖的变量，`multiple: true` 表示可以指定多个目录。对每个已选目录分别展开 `destination` 和 `inspect`。检查路径重定向、符号链接、替代文件、高优先级旧配置和管理设置。保留本机独立配置、现有更严格的权限和所有项目级文件。存在安装路径、版本、权限或合并冲突时，暂停受影响的文件并报告原因，继续处理其他目标。
4. **备份并安装。** 先准备和校验新内容，再按[同目录备份规则](#同目录备份与恢复)备份会改动的现有文件，按 manifest 和[合并规则](#字段合并)执行安装。初次安装可根据用户明确请求配置本仓库公布的默认权限。备份和安装过程中避免输出本机凭证。
5. **验证并报告。** 使用对应格式的解析器检查写入结果与实际加载路径。验证成功后按备份规则清理超出的历史副本。报告此次 commit、修改及新建文件、备份位置、重启要求和任何冲突。保留安装报告的 commit，用于下次识别中央规则。按 manifest 开启新会话。

验证 OpenCode V1 的实际合并时，在独立工作目录中运行 `opencode --pure debug config` 或 `opencode --pure debug agent build`。该版本读取配置时可能自动补写 `$schema`，应在隔离目录内使用项目配置副本进行验证。

### 字段合并

用 JSON Pointer 指向 manifest 中的字段。已有 JSONC 文件用支持 JSONC 的编辑工具保留注释及尾逗号。安装所选版本的文件时，可以在已确认的同名替代配置文件中合并同样的字段。

| 策略 | 安装动作 |
| --- | --- |
| `replace` | 完整替换独立指令文件。发现内容不同的现有个人指令时，按安装步骤处理冲突。 |
| `managed-list-entries` | 用上次安装的同一文件和字段识别旧中央条目，只移除仍相等的旧条目。保留本地条目的内容与顺序，依新产物顺序将中央条目附加到字段末尾。新产物缺少字段时，只进行旧中央条目的移除。 |
| `managed-map-entries` | 用上次安装的字段识别旧中央键，只移除值未改变的旧键。保留其他键与顺序，然后加入新中央键。如果父级是标量，或同键存在不同值，暂停并核对。保留 OpenCode V1 规则的顺序。 |

第一次安装没有旧中央产物时，保留现有条目，仅添加缺少的内容。完全相同的条目可去重；仅在来源明确时认定为以后由中央管理。更新时发现旧中央条目被本地修改、匹配项有重复来源、存在难以判定的通配符重叠或会受更高优先级规则影响时，暂停对应权限安装。OpenCode 从 V1 升级到 V2 时，依据上次安装产物清理旧中央字段，保留并逐项核对本地权限。已知中央旧规则仍在而上次产物无法取得时，先恢复来源证据再更新权限。

Kiro 的 `permissions.yaml` 保留其它顶层字段和本地规则，包括 `policies` 和工作区规则。若已有全局 Shell allow 或批准策略会让排除项直接通过，请先核对用户期望。Kiro V3 内置保护会拒绝 Agent 文件工具写入自己的 settings 目录，遇到该限制时报告并在具备授权的其他 Harness 或用户侧完成安装。OpenCode、Crush、Claude Code 的共享配置只合并表列字段，保留模型、认证、代理、MCP、Hook 和其他独立设置。

### Crush 和 Claude Code 的 Hook

安装前检查同一 commit 下的 `hooks.PreToolUse`。这些条目会在工具调用时自动运行内联命令，审批 MCP 工具和普通 Shell 命令，Crush 还会检查读取路径。只合并 manifest 管理的完整数组条目，保留本地 Hook。核对已有工具授权、输入改写、禁用 Hook 的设置和组织策略。存在冲突时暂停对应权限文件的合并。安装时不要执行分发文件中的命令。

Hook 使用 POSIX Shell、`printf` 和 `jq`。Crush 可以使用[内置 jq](https://github.com/charmbracelet/crush/blob/v0.104.0/internal/shell/jq.go)，Claude Code 需要运行环境中已有 jq。无法确认对应环境可用时，保留原权限文件，报告缺少的条件，仍可安装指令。无需安装 Rulesync 或同步程序。

Crush 和 Claude Code 的 Shell 自动授权使用可选的 [shfmt](https://github.com/mvdan/sh/blob/v3.12.0/cmd/shfmt/main.go)。在实际启动环境中检查 `command -v shfmt` 和 `shfmt --version`，确认来自可信安装目录。Hook 按功能兼容 3.x，不设最低版本门槛。每次调用先用空输入探测 `shfmt -ln bash --to-json`，探测失败时使用旧参数 `--tojson`。实际命令只解析一次。缺少工具或功能不兼容时照常合并配置，报告 Shell 沿用原生审批，其他 Hook 仍可使用。

安装配置时不要自动安装依赖。用户需要管道自动授权时，可通过系统软件包管理器安装，例如 Ubuntu 使用 `sudo apt install shfmt`，macOS 使用 `brew install shfmt`。确保 Agent 的 PATH 可以找到它，重新启动会话即可。

两套 Hook 已使用以下 shfmt 版本进行独立测试，覆盖管道、复合命令、排除规则和解析失败的情况。实测版本包括 3.0.0、3.0.2、3.1.2、3.2.4、3.3.1、3.4.3、3.5.1、3.6.0、3.7.0、3.8.0、3.9.0、3.10.0、3.11.0、3.12.0、3.13.0、3.14.1、3.15.0。

升级时保留本机 Claude Code 的 `permissions.defaultMode`。若上次中央配置包含该字段，报告当前生效模式，由用户决定是否恢复原有模式。合并时按旧版本来源清理已移除的中央数组条目。没有来源证据时保留本地内容并报告。

### 多个 Codex 家目录

Codex 启动时从 `CODEX_HOME` 加载全局指令。变量未设置时使用 `~/.codex`。一次更新可以为多个账号安装同一份 `AGENTS.md`。

> 请读 GitHub 仓库 `Makarov3821/Agent-Rules` 的 README.md，更新 Codex 家目录 `~/.codex` 和 `~/.codex-work`。

- 显式指定目录时，只处理列出的目录。接受绝对路径或以 `~/` 开头的路径，解析后去重。需要同时更新默认目录时，把 `~/.codex` 也列入请求。
- 省略目录时，只处理当前 Codex 启动环境的 `CODEX_HOME`。变量为空或未设置时使用 `~/.codex`。请求更新本机所有 Harness 时，也按此规则决定 Codex 的安装目录。
- 逐个目录检查、备份、安装和验证 `AGENTS.md`。全局非空 `AGENTS.override.md` 会遮盖同目录的 `AGENTS.md`。确认旧文件只包含本仓库管理的指令后，按同目录备份规则将其改名停用。旧文件包含独立指令时，先确认如何保留这些指令。
- 按目录报告结果和备份位置，完成后用各账号原有的启动方式开启新会话。

### 同目录备份与恢复

备份放在原文件旁边，使用 `原文件名.agent-rules.YYYYMMDDTHHMMSSZ.bak`。时间使用 UTC，例如 `settings.json.agent-rules.20261202T103000Z.bak`。同一秒再次备份时，在 `.bak` 前加上递增序号，例如 `-01`、`-02`。备份的访问权限与原文件相同或更严格，并检查自定义加载规则不会读取备份路径。

文件内容无需改变时，跳过写入和备份。对实际更新的文件，更新前的内容和原始权限与最近一份备份相同时，直接复用该备份。安装并验证成功后，按时间及同秒序号为每个文件保留最近三份不同版本的备份。同一内容与原始权限的副本保留最新一份。只清理能确认由本仓库安装流程生成的普通文件，保留来源不明的文件和符号链接。验证失败时保留备份供恢复。

原本不存在的文件在安装报告中标记为新建。对于有备份的文件，报告实际使用的备份路径、原始文件权限和可确认的上次安装 commit。

需要恢复时，关闭受影响的会话，根据安装报告选择对应的同目录备份，恢复原文件内容和权限，移除本次新建的文件，将停用的旧指令恢复到原文件名，然后重启并验证。

## 加载路径与兼容性

下表使用默认目录。自定义目录和精确的安装操作见 [manifest](dist/manifest.json)。安装后统一开启新会话。OpenCode 也应重启已有的服务进程。Claude Code 支持重新加载多数权限设置，指令与初始权限模式以新会话验证。

| Harness | 核对版本 | 全局指令 | 全局权限 |
| --- | --- | --- | --- |
| Codex CLI | 0.172.0、0.173.0 | `~/.codex/AGENTS.md` | `~/.codex/config.toml`、`~/.codex/rules/*.rules`，沿用本机设置 |
| Kiro CLI | 3.5.0，V3 引擎 | `~/.kiro/steering/personal-harness.md` | `~/.kiro/settings/permissions.yaml` 的 `rules` |
| OpenCode | 1.19.5 | `~/.config/opencode/AGENTS.md` | `~/.config/opencode/opencode.json(c)` 的 `permission` |
| OpenCode | 2.4.2 | `~/.config/opencode/AGENTS.md` | `~/.config/opencode/opencode.json(c)` 的 `permissions` 和 `policies` |
| Crush | 0.104.0 | `~/.config/crush/CRUSH.md` | `~/.config/crush/crush.json` 的 `permissions.allowed_tools` 和 `hooks.PreToolUse` |
| Claude Code | 2.1.332 | `~/.claude/CLAUDE.md` | `~/.claude/settings.json` 的 `permissions.allow`、`permissions.deny` 和 `hooks.PreToolUse` |

Codex CLI 和 OpenCode 1.19.5 已使用本机 CLI 在隔离目录验证加载。Kiro CLI 3.5.0 已确认版本，权限和 Steering 使用静态验证，未登录的隔离会话无法验证实际权限判定。OpenCode 2.4.2、Crush 和 Claude Code 配置使用静态验证。Crush 和 Claude Code 的 Hook 已通过独立 Shell 测试，尚未使用对应 CLI 验证会话行为。

| Harness | 公共和项目级配置的关系 |
| --- | --- |
| Codex CLI | 每个目录只选一份指令。全局和项目指令按目录层级拼接，受信任项目可提供配置与命令规则。匹配的命令规则按 `forbidden > prompt > allow` 决定。 |
| Kiro CLI | 工作区 Steering 优先。用户权限与项目对应的 `~/.kiro/workspace-roots/<hash>/permissions.yaml`、代理、会话和组织策略共同生效。工具权限效果为 `deny > ask > allow > evaluate`，`exclude` 只取消所属规则的匹配。 |
| OpenCode | 项目指令可与全局指令合用。普通权限最后匹配生效，后续项目或代理规则可重新许可 Shell。V1 的读取拒绝同样可能被覆盖。V2 的 `tool.use` 拒绝在普通权限与会话批准后执行，全局 policy 优先于项目 policy，管理配置和 Console 可进一步决定结果。 |
| Crush | 同目录 `crushrc` 覆盖旧 JSON 的同一字段，更接近工作目录的项目配置优先。检查 `global-context-path` 是否替换默认指令路径，以及通用全局 `AGENTS.md` 是否包含重复内容。 |
| Claude Code | 用户指令与项目指令共同载入。权限按 `deny > ask > allow` 判定，项目级授权可补充默认审批，但无法取消用户级 deny。现有管理设置、启动参数、模式、Hook 或 Mod 都可能影响实际行为。 |

加载路径和规则依据来自 [Codex 指令](https://developers.openai.com/codex/guides/agents-md)、[Codex 命令规则](https://developers.openai.com/codex/rules)、[Kiro Steering](https://kiro.dev/docs/steering/)、[Kiro 权限](https://kiro.dev/docs/cli/chat/permissions/)、[Kiro CLI 命令与 KIRO_HOME](https://kiro.dev/docs/cli/reference/cli-commands/)、[OpenCode 1.19.5 实现](https://github.com/anomalyco/opencode/tree/v1.19.5/packages/opencode/src)、[OpenCode 2.x 权限](https://opencode.ai/docs/permissions/)、[OpenCode 2.x 策略](https://opencode.ai/docs/policies/)、[Crush 0.104.0 配置](https://github.com/charmbracelet/crush/blob/v0.104.0/docs/config/README.md)、[Claude Code 权限](https://code.claude.com/docs/en/permissions)、[Claude Code 审批模式](https://code.claude.com/docs/en/permission-modes)和 [Claude Code 配置加载](https://code.claude.com/docs/en/settings)。

## 权限语义

公共策略中的 **Default Allow** 让日常工具减少询问。**Project Configurable** 表示 Shell 排除项未获公共自动授权，项目可以另行授权。**Hard Deny** 要求文件工具拒绝匹配的敏感路径。只有在对应机制支持时才分发该约束。文件工具的路径规则仅约束相应工具检查，Shell、MCP 和其他入口可能仍能访问这些文件。

| Harness | 兼容性 | 实际效果 |
| --- | --- | --- |
| Codex CLI | Native Default / Unsupported | 沿用沙箱、自动审批和现有权限策略。公共敏感路径及 Shell 排除项没有对应产物，避免改动既有权限配置或通过前缀规则授权沙箱外运行。 |
| Kiro CLI | Exact | 保留 `fs_read`、`fs_write`、`shell`、`mcp`、`web_fetch`、`web_search`。按原文处理三项 `exclude` 与四项路径 deny。Shell 会检查解析后的子命令，内置保护和组织权限优先。 |
| OpenCode | Native Default / Approximate | V1 在公共读写和 Shell 都允许时放行外部目录，V2 默认允许。普通 Shell 命令默认允许，排除项使用可被项目覆盖的 `ask`。OpenCode 的 `*` 能跨目录，读取拒绝可能匹配更多路径，包含任意层级的 `secrets/`。 |
| Crush | Native Default / Approximate / Unsupported | 自动授权列举目录、文件修改、符号修改、网页抓取、下载和 MCP 资源。网页搜索沿用原生行为。Hook 检查 `view` 路径，匹配公共敏感模式时拒绝，其他读取按公共授权处理。子代理、路径别名和未触发 Hook 的读取仍可能访问敏感文件。 |
| Claude Code | Exact / Approximate / Native Default / Unsupported | 按公共规则授权 WebFetch、WebSearch、Read、Edit、Write、NotebookEdit，包含工作目录外路径。Read 拒绝优先，目录模式覆盖任意层级。保留本地审批模式和原生保护。 |

[Crush](https://github.com/charmbracelet/crush/blob/v0.104.0/docs/hooks/README.md) 和 [Claude Code](https://code.claude.com/docs/en/hooks) 的 PreToolUse 由 Rulesync 生成。公共 MCP 授权覆盖匹配原生名称的所有服务工具，包括以后新增的工具。Shell Hook 将命令作为数据交给 shfmt 解析，由 [shell.jq](scripts/shell.jq) 检查语法树中的各条命令。管道、逻辑组合、分号、引号、重定向和命令替换均可参与检查。全部通过时才自动授权，例如 `pytest -q | sort | head`。任何一条命中公共排除项时，整条请求交回原生审批，项目授权仍可生效。

解析失败、动态命令名、无法确认的命令前缀及控制结构交回原生审批。`eval`、`exec`、`command`、`env`、`xargs` 和常见 Shell 解释器调用也交回原生审批，因为参数可能包含另一条待执行命令。Hook 无法检查脚本内部操作、别名和全部包装命令。所有项目都会获得公共授权，包括执行构建脚本和调用 MCP 服务的能力。原有模式也可能自动批准排除项，例如 Claude Code 的 `acceptEdits` 对部分工作目录内的 `rm`。安装前核对实际生效的配置。
