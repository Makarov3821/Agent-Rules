import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

import build


def decision(hooks, tool, **params):
    matches = [hook for hook in hooks if re.search(hook["matcher"], tool)]
    if not matches:
        return None
    hook, = matches
    command = hook["hooks"][0]["command"] if "hooks" in hook else hook["command"]
    event = {"tool_name": tool, "tool_input": params, "cwd": "/project", "hook_event_name": "PreToolUse"}
    with TemporaryDirectory(dir=build.WORK) as home:
        result = subprocess.run(["sh", "-c", command], input=json.dumps(event), cwd=home,
                                env={"HOME": home, "PATH": os.environ["PATH"], "TMPDIR": home},
                                capture_output=True, text=True, check=True)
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
            for command in ["make -j8", "pytest tests/中文", "go build -o app", "tool-a check --all"]:
                self.assertEqual(decision(hooks, tool, command=command), "allow", command)
            for command in ["rm x", "sudo x", "git push", "git  push origin", "custom check",
                            "ls && rm x", "ls;sudo x", "ls\ngit push", "ls | rm x", "echo $(rm x)"]:
                self.assertIsNone(decision(hooks, tool, command=command), command)
            if target == "crush":
                for path in [".env", "src/.env.local", "secrets/key", r"dir\key.pem", "/x/.env"]:
                    self.assertEqual(decision(hooks, "view", file_path=path), "deny", path)
                self.assertEqual(decision(hooks, "view", file_path="docs/intro.md"), "allow")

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
