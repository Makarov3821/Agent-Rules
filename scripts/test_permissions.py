import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

import build


def decision(hooks, tool, *, path=None, **params):
    matches = [hook for hook in hooks if re.search(hook["matcher"], tool)]
    if not matches:
        return None
    hook, = matches
    command = hook["hooks"][0]["command"] if "hooks" in hook else hook["command"]
    event = {"tool_name": tool, "tool_input": params, "cwd": "/project", "hook_event_name": "PreToolUse"}
    with TemporaryDirectory(dir=build.WORK) as home:
        result = subprocess.run(["sh", "-c", command], input=json.dumps(event), cwd=home,
                                env={"HOME": home, "PATH": path or os.environ["PATH"], "TMPDIR": home},
                                capture_output=True, text=True)
        build.require(result.returncode == 0, f"{params} Hook 执行失败 {result.stderr}")
    data = json.loads(result.stdout or "{}")
    return data.get("decision") or data.get("hookSpecificOutput", {}).get("permissionDecision")


class Permissions(unittest.TestCase):
    def setUp(self):
        build.WORK.mkdir(exist_ok=True)
        self.binary = os.environ.get("RULESYNC") or shutil.which("rulesync")
        self.assertTrue(self.binary)
        self.binary = str(Path(self.binary).resolve(strict=True))

    def test_native_hooks(self):
        for target, tool, mcp in [("crush", "bash", "mcp_docs_search"),
                                  ("claudecode", "Bash", "mcp__docs__search")]:
            rules = build.permission_hooks(target, {"shell", "mcp", "fs_read"},
                                          ["rm *", "git push*", "sudo *", "custom *"],
                                          ["**/.env", "**/.env.*", "secrets/**", "**/*.pem"])
            path = ".config/crush/crush.json" if target == "crush" else ".claude/settings.json"
            with TemporaryDirectory(dir=build.WORK) as stage:
                result = build.permissions(self.binary, Path(stage), target, {"permission": {}}, path, rules)
            hooks = result["hooks"]["PreToolUse"]
            self.assertEqual(decision(hooks, mcp), "allow")
            with TemporaryDirectory(dir=build.WORK) as path:
                Path(path, "sh").symlink_to(shutil.which("sh"))
                Path(path, "jq").symlink_to(shutil.which("jq"))
                self.assertIsNone(decision(hooks, tool, path=path, command="ls | head"))
            if target == "crush":
                for path in [".env", "src/.env.local", "secrets/key", r"dir\key.pem", "/x/.env"]:
                    self.assertEqual(decision(hooks, "view", file_path=path), "deny", path)
                self.assertEqual(decision(hooks, "view", file_path="docs/intro.md"), "allow")
            if not shutil.which("shfmt"):
                with self.subTest(target=target):
                    self.skipTest("缺少 shfmt，已验证缺少解析器时交回原生审批。")
                continue
            for command in ["make -j8", "pytest tests/中文", "go build -o app", "tool-a check --all",
                            "pytest -q | head", "pytest -q | sort | head", "ls | sort | head",
                            "printf 'rm x | sudo' | grep 'rm x' | wc -l > result",
                            'echo "$HOME" && git status || echo "git push"', "echo $(ls | head)",
                            "ls; pwd", "ls\npwd", "(ls | sort) | head", "echo rm x"]:
                self.assertEqual(decision(hooks, tool, command=command), "allow", command)
            for command in ["rm x", "sudo x", "git push", "git  push origin", "custom check",
                            "ls && rm x", "ls;sudo x", "ls\ngit push", "ls | rm x", "echo $(rm x)",
                            "ls | git push | head", "sudo x | head | sort", "ls | sort | custom check",
                            'ls | g"it" "push"', "cat <(rm x)", 'echo "$(ls | sudo x)"',
                            "git -C project push", "env rm x", "bash -c 'rm x'", "ls | xargs rm",
                            "ls | /bin/rm x", "ls | $tool x", "ls |", "echo 'unfinished",
                            "", "# comment", "ls | head; echo 'unfinished"]:
                self.assertIsNone(decision(hooks, tool, command=command), command)

    def test_removed_rules(self):
        with TemporaryDirectory(dir=build.WORK) as home:
            root = Path(home)
            for index, caps in enumerate([{"fs_read", "fs_write", "shell", "mcp"}, {"web_fetch"}, set()]):
                build.generate_crush(self.binary, root / str(index), root, caps,
                                     ["rm *"] if "shell" in caps else [], ["**/.env"] if "fs_read" in caps else [])
                config = json.loads((root / "crush/crush.json").read_text())
                if index == 0:
                    self.assertEqual(len(config["hooks"]["PreToolUse"]), 3)
                elif index == 1:
                    self.assertEqual(config, {"permissions": {"allowed_tools": ["fetch"]}})
                else:
                    self.assertFalse(config.get("hooks") or config.get("permissions"))


if __name__ == "__main__":
    unittest.main()
