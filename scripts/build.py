import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import yaml


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".rulesync"
WORK = ROOT / "work"
PLACEHOLDER = "https://github.com/OWNER/REPOSITORY"
VERSION = "43.16.0"
CAPABILITIES = {"fs_read", "fs_write", "shell", "mcp", "web_fetch", "web_search"}
INSTRUCTIONS = {
    "codex/AGENTS.md": ".codex/AGENTS.md",
    "kiro/personal-harness.md": ".kiro/steering/product.md",
    "opencode/AGENTS.md": ".config/opencode/AGENTS.md",
    "crush/CRUSH.md": ".config/crush/CRUSH.md",
    "claudecode/CLAUDE.md": ".claude/CLAUDE.md",
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_github_url(url, source):
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
        r"([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9_.-]+?)(?:\.git)?/?",
        url,
    )
    require(match is not None, f"{source}必须使用无凭证的 GitHub 地址。")
    owner, repo = match.groups()
    require(repo not in {".", ".."}, f"{source}的 GitHub 仓库名称无效。")
    return f"https://github.com/{owner}/{repo}"


def github_repository(configured):
    remotes = subprocess.check_output(["git", "remote"], cwd=ROOT, text=True).splitlines()
    if not remotes:
        return configured
    remote = "origin" if "origin" in remotes else remotes[0]
    require("origin" in remotes or len(remotes) == 1, "存在多个 Git remote，请指定 origin。")
    url = subprocess.check_output(["git", "remote", "get-url", remote], cwd=ROOT, text=True).strip()
    repo = normalize_github_url(url, f"Git remote {remote} ")
    require(
        configured == PLACEHOLDER or configured.casefold() == repo.casefold(),
        f"公共指令的仓库地址 {configured} 与 Git remote {remote} 的地址 {repo} 不一致。",
    )
    return repo


def load_policy(path):
    policy = yaml.safe_load(path.read_text(encoding="utf-8"))
    require(isinstance(policy, dict) and policy.keys() == {"rules"} and isinstance(policy["rules"], list),
            "权限源须包含 rules 数组。")
    allowed, excluded, denied = set(), [], []
    for rule in policy["rules"]:
        require(isinstance(rule, dict), "权限规则必须是 YAML 映射。")
        capability, effect = rule.get("capability"), rule.get("effect")
        if effect == "allow" and capability in CAPABILITIES:
            require(capability not in allowed, f"重复的权限规则 {capability}。")
            allowed.add(capability)
            if capability == "shell":
                excluded = rule.get("exclude")
                require(rule.keys() == {"capability", "effect", "exclude"} and isinstance(excluded, list)
                        and excluded and all(isinstance(value, str) and re.fullmatch(
                            r"[A-Za-z0-9_-]+(?: [A-Za-z0-9_-]+)* ?\*", value
                        ) for value in excluded), "Shell 授权需要受支持的命令前缀排除规则。")
            else:
                require(rule.keys() == {"capability", "effect"}, f"请为 {capability} 的限制增加目标适配。")
        elif effect == "deny" and capability == "fs_read":
            patterns = rule.get("match")
            require(rule.keys() == {"capability", "effect", "match"} and isinstance(patterns, list)
                    and patterns and all(isinstance(value, str) and re.fullmatch(
                        r"(?:\*\*/)?\*?[A-Za-z0-9_.-]+(?:\.\*|/\*\*)?", value
                    ) for value in patterns), "请为新的 fs_read 拒绝模式增加目标适配。")
            denied.extend(patterns)
        else:
            raise SystemExit(f"请为 {capability} / {effect} 增加目标适配。")
    return allowed, excluded, denied


def generate(binary, stage, source, *options):
    home = stage / "home"
    home.mkdir(parents=True)
    shutil.copyfile(ROOT / "rulesync.jsonc", stage / "rulesync.jsonc")
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "USERPROFILE": str(home)}
    for name, relative in {
        "XDG_CONFIG_HOME": ".config",
        "XDG_CACHE_HOME": ".cache",
        "XDG_DATA_HOME": ".local/share",
        "XDG_STATE_HOME": ".local/state",
        "TMPDIR": "temp",
    }.items():
        location = home / relative
        location.mkdir(parents=True)
        env[name] = str(location)
    subprocess.run(
        [binary, "generate", "--global", "--config", "rulesync.jsonc",
         "--input-roots", source.name, *options],
        cwd=stage, env=env, check=True,
    )
    return home


def permissions(binary, stage, target, canonical, output):
    source = stage / "source"
    write_json(source / "permissions.jsonc", canonical)
    home = generate(binary, stage, source, "--targets", target, "--features", "permissions")
    result = home / output
    return json.loads(result.read_text(encoding="utf-8")) if result.is_file() else {}


def generate_permissions(binary, stage, dist):
    source = SOURCE / "permissions.yaml"
    allowed, excluded, denied = load_policy(source)
    shutil.copyfile(source, dist / "kiro/permissions.yaml")

    # OpenCode 的通配符可以跨目录，根目录和嵌套路径需要分别匹配。
    read = {}
    for pattern in denied:
        relative = pattern.removeprefix("**/")
        read[relative] = "deny"
        if not relative.startswith("*"):
            read["*/" + relative] = "deny"
    shell = dict.fromkeys(excluded, "ask")
    v1 = {"bash": shell, "read": read}
    expected_v1 = {key: value for key, value in v1.items() if value}
    result = permissions(binary, stage / "open-v1", "opencodev1",
                         {"permission": expected_v1}, ".config/opencode/opencode.jsonc")
    require(result.get("permission", {}) == expected_v1, "OpenCode 1.x 权限生成结果不匹配。")
    write_json(dist / "opencode/v1/opencode.json", {"permission": result.get("permission", {})})

    result = permissions(binary, stage / "open-v2", "opencode",
                         {"permission": {"bash": shell} if shell else {}}, ".config/opencode/opencode.jsonc")
    expected_v2 = [{"action": "shell", "resource": value, "effect": "ask"} for value in shell]
    # V2 使用 tool.use，使项目权限或会话批准无法取消读取拒绝。
    policies = [{"action": "tool.use", "resource": f"read:{value}", "effect": "deny"} for value in read]
    require(result.get("permissions", []) == expected_v2, "OpenCode 2.x 权限生成结果不匹配。")
    write_json(dist / "opencode/v2/opencode.jsonc", {"permissions": result.get("permissions", []), "policies": policies})

    # Claude 的 acceptEdits 可以自动批准范围内的 rm。使用 Manual 和独立的文件工具授权。
    claude_rules = {}
    claude_allows = []
    for capability, category, tool in [("web_fetch", "webfetch", "WebFetch"),
                                       ("web_search", "websearch", "WebSearch")]:
        if capability in allowed:
            claude_rules[category] = {"*": "allow"}
            claude_allows.append(tool)
    if "fs_write" in allowed:
        claude_rules["edit"] = {"./**": "allow"}
        claude_allows.append("Edit(./**)")
    if denied:
        claude_rules["read"] = {f"//{pattern if pattern.startswith('**/') else '**/' + pattern}": "deny"
                                for pattern in denied}
    result = permissions(binary, stage / "claude", "claudecode",
                         {"permission": claude_rules, "claudecode": {"permissions": {"defaultMode": "default"}}},
                         ".claude/settings.json")
    claude = result["permissions"]
    require(claude.get("defaultMode") == "default" and claude.keys() <= {"defaultMode", "allow", "deny"}
            and sorted(claude.get("allow", [])) == sorted(claude_allows)
            and sorted(claude.get("deny", [])) == sorted(f"Read({p})" for p in claude_rules.get("read", {})),
            "Claude Code 权限生成结果不匹配。")
    write_json(dist / "claudecode/settings.json", {"permissions": claude})

    crush_rules = {key: {"*": "allow"} for capability, key in [("fs_write", "edit"), ("web_fetch", "webfetch")]
                   if capability in allowed}
    result = permissions(binary, stage / "crush", "crush",
                         {"permission": crush_rules}, ".config/crush/crush.json")
    crush = result.get("permissions", {})
    expected_tools = [tool for key, tool in [("edit", "edit"), ("webfetch", "fetch")] if key in crush_rules]
    require(crush.keys() <= {"allowed_tools"} and sorted(crush.get("allowed_tools", [])) == sorted(expected_tools),
            "Crush 权限生成结果不匹配。")
    write_json(dist / "crush/crush.json", {"permissions": {"allowed_tools": crush.get("allowed_tools", [])}})


def build(binary, stage, dist):
    source = stage / "rules" / "source"
    instructions = source / "rules"
    shutil.copytree(SOURCE / "rules", instructions)
    overview = instructions / "overview.md"
    body = overview.read_text(encoding="utf-8")
    entries = list(re.finditer(r"从中央 GitHub 仓库 `([^`\n]+)`", body))
    require(len(entries) == 1, "公共指令必须包含一个中央 GitHub 仓库地址。")
    entry = entries[0]
    configured = normalize_github_url(entry.group(1), "公共指令中的中央仓库地址")
    repo = github_repository(configured)
    start, end = entry.span(1)
    overview.write_text(body[:start] + repo + body[end:], encoding="utf-8")
    home = generate(binary, stage / "rules", source)
    for target, native in INSTRUCTIONS.items():
        output = dist / target
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(home / native, output)
    generate_permissions(binary, stage, dist)

    metadata = json.loads((ROOT / "scripts/targets.json").read_text(encoding="utf-8"))
    artifacts = set()
    for harness in metadata:
        for entry in harness["files"]:
            path = entry["source"]
            require(path not in artifacts, f"重复的分发文件 {path}。")
            entry["sha256"] = hashlib.sha256((dist / path).read_bytes()).hexdigest()
            artifacts.add(path)
    require(set(snapshot(dist)) == artifacts, "分发文件与 manifest 声明不一致。")
    write_json(dist / "manifest.json", {
        "schemaVersion": 1, "repository": repo, "rulesyncVersion": VERSION, "harnesses": metadata,
    })
    for harness in metadata:
        for level, notes in harness["permissions"].items():
            if level in {"Approximate", "Unsupported", "Native Default"}:
                print(f"{harness['name']} / {level} / {notes}")


def snapshot(path):
    require(not path.is_symlink(), f"分发目录不能是符号链接 {path}。")
    require(not path.exists() or path.is_dir(), f"分发路径必须是目录 {path}。")
    files = {}
    for item in path.rglob("*"):
        require(not item.is_symlink(), f"分发产物不能是符号链接 {item}。")
        if item.is_file():
            files[item.relative_to(path).as_posix()] = item.read_bytes()
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    candidate = os.environ.get("RULESYNC") or shutil.which("rulesync")
    require(candidate, f"请将 Rulesync {VERSION} 加入 PATH，或设置 RULESYNC 为可执行文件路径。")
    binary = str(Path(candidate).resolve(strict=True))
    require(not WORK.is_symlink(), "work/ 不能是符号链接。")
    WORK.mkdir(exist_ok=True)
    with (WORK / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with TemporaryDirectory(prefix="build-", dir=WORK) as directory:
            stage = Path(directory)
            pending = stage / "dist"
            version = subprocess.check_output([binary, "--version"], cwd=stage,
                                              env={"PATH": os.environ["PATH"], "HOME": directory,
                                                   "TMPDIR": directory}, text=True).strip()
            require(version == VERSION, f"需要 Rulesync {VERSION}，当前版本为 {version}。")
            build(binary, stage, pending)
            current = ROOT / "dist"
            before, after = snapshot(current), snapshot(pending)
            if before != after:
                changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
                require(not args.check, "以下产物需要重新构建\n" + "\n".join(changed))
                previous = stage / "previous"
                if current.exists():
                    current.rename(previous)
                try:
                    pending.rename(current)
                except OSError:
                    if previous.exists():
                        previous.rename(current)
                    raise
            print("分发产物验证通过。")


if __name__ == "__main__":
    main()
