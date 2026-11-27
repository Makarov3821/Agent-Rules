# 仓库维护说明

- 在 `.rulesync/rules/overview.md` 维护分发给所有 Harness 的指令。在 `.rulesync/permissions.yaml` 维护公共权限策略。
- 使用 `./scripts/build.sh` 生成 `dist/`，使用 `./scripts/validate.sh` 核对产物。修改源文件与产物时一起检查差异。
- 将测试和构建的中间文件放在仓库内忽略的 `work/`。使用隔离的 HOME 运行生成和加载测试。
- 安装路径、配置格式或规则语义发生变化时，核对目标版本的官方文档和实现，同步更新安装规范与 manifest 元数据。
- 遵循本次会话提供的语言与行为规则。保留用户在工作目录中的修改。只有在用户明确要求时才提交、推送或更改本机全局配置。
