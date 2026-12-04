import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
LIB_DIR = REPO_ROOT / "lib"


def _create_fake_flow_env(base_dir: Path):
    local_app_dir = base_dir / "Local" / "FlowLauncher" / "app-2.1.4"
    local_app_dir.mkdir(parents=True)
    (local_app_dir / "plugin.json").write_text(
        json.dumps({"ID": "b64d0a79-329a-48b0-b53f-d658318a1bf6", "Name": "Process Killer"}),
        encoding="utf-8",
    )

    roaming_flow_dir = base_dir / "Roaming" / "FlowLauncher"
    settings_root = roaming_flow_dir / "Settings"
    settings_root.mkdir(parents=True)
    (settings_root / "Settings.json").write_text(
        json.dumps({"PluginSettings": {"Plugins": {}}}),
        encoding="utf-8",
    )

    plugin_dir = roaming_flow_dir / "Plugins" / "GoogleKeepFlow-test"
    plugin_dir.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "plugin.json", plugin_dir / "plugin.json")
    shutil.copy2(REPO_ROOT / "main.py", plugin_dir / "main.py")
    shutil.copytree(
        REPO_ROOT / "googlekeepflow",
        plugin_dir / "googlekeepflow",
        ignore=shutil.ignore_patterns("__pycache__"),
    )

    env = os.environ.copy()
    env["APPDATA"] = str(base_dir / "Roaming")
    env["LOCALAPPDATA"] = str(base_dir / "Local")
    return local_app_dir, roaming_flow_dir, plugin_dir, env


class KeepPluginBaseTests(unittest.TestCase):
    def test_keep_flox_plugin_ignores_decoy_cwd_manifest_and_creates_nested_settings_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp).resolve()
            local_app_dir, roaming_flow_dir, plugin_dir, env = _create_fake_flow_env(base_dir)

            entry = plugin_dir / "entry.py"
            entry.write_text(
                "\n".join([
                    "import json, os",
                    "from googlekeepflow.keep_plugin_base import KeepFloxPlugin",
                    "class DemoPlugin(KeepFloxPlugin):",
                    "    pass",
                    "plugin = DemoPlugin()",
                    "loaded = plugin.settings",
                    "print(json.dumps({",
                    "    'cwd': os.getcwd(),",
                    "    'plugindir': plugin.plugindir,",
                    "    'name': plugin.name,",
                    "    'settings_path': plugin.settings_path,",
                    "    'settings_exists': os.path.exists(plugin.settings_path),",
                    "    'settings': dict(loaded),",
                    "    'log_max_bytes': plugin.logger.handlers[0].maxBytes,",
                    "    'log_path': plugin.logger.handlers[0].baseFilename,",
                    "}))",
                ]),
                encoding="utf-8",
            )

            runner = (
                f"import sys, runpy\n"
                f"sys.path.insert(0, r'{plugin_dir}')\n"
                f"sys.path.insert(0, r'{LIB_DIR}')\n"
                f"runpy.run_path(r'{entry}', None, '__main__')\n"
            )
            completed = subprocess.run(
                [sys.executable, "-c", runner],
                cwd=str(local_app_dir),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            payload = json.loads(completed.stdout.strip())
            expected_settings_path = str(
                roaming_flow_dir / "Settings" / "Plugins" / "GoogleKeepFlow" / "Settings.json"
            )
            self.assertEqual(Path(payload["cwd"]).resolve(), local_app_dir)
            self.assertEqual(Path(payload["plugindir"]).resolve(), plugin_dir)
            self.assertEqual(payload["name"], "GoogleKeepFlow")
            self.assertEqual(Path(payload["settings_path"]).resolve(), Path(expected_settings_path).resolve())
            self.assertTrue(payload["settings_exists"])
            self.assertEqual(payload["settings"], {})
            self.assertEqual(payload["log_max_bytes"], 20 * 1024)
            self.assertEqual(Path(payload["log_path"]).resolve(), (plugin_dir / "plugin.log").resolve())

    def test_keep_flox_plugin_returns_rpc_settings_without_touching_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp).resolve()
            local_app_dir, roaming_flow_dir, plugin_dir, env = _create_fake_flow_env(base_dir)

            entry = plugin_dir / "entry_rpc.py"
            entry.write_text(
                "\n".join([
                    "import json, os",
                    "from googlekeepflow.keep_plugin_base import KeepFloxPlugin",
                    "class DemoPlugin(KeepFloxPlugin):",
                    "    pass",
                    "plugin = DemoPlugin()",
                    "plugin._settings = {'max_notes_to_show': '20'}",
                    "loaded = plugin.settings",
                    "print(json.dumps({",
                    "    'settings': loaded,",
                    "    'settings_exists': os.path.exists(plugin.settings_path),",
                    "}))",
                ]),
                encoding="utf-8",
            )

            runner = (
                f"import sys, runpy\n"
                f"sys.path.insert(0, r'{plugin_dir}')\n"
                f"sys.path.insert(0, r'{LIB_DIR}')\n"
                f"runpy.run_path(r'{entry}', None, '__main__')\n"
            )
            completed = subprocess.run(
                [sys.executable, "-c", runner],
                cwd=str(local_app_dir),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            payload = json.loads(completed.stdout.strip())
            self.assertEqual(payload["settings"], {"max_notes_to_show": "20"})
            self.assertFalse(payload["settings_exists"])

    def test_main_lightweight_entrypoint_works_from_decoy_app_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp).resolve()
            local_app_dir, roaming_flow_dir, plugin_dir, env = _create_fake_flow_env(base_dir)

            request_json = json.dumps({"method": "context_menu", "parameters": [{"type": "keep_launcher"}]})
            runner = (
                f"import sys, runpy\n"
                f"sys.path.insert(0, r'{LIB_DIR}')\n"
                f"runpy.run_path(r'{plugin_dir / 'main.py'}', None, '__main__')\n"
            )
            completed = subprocess.run(
                [sys.executable, "-c", runner, request_json],
                cwd=str(local_app_dir),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            response = json.loads(completed.stdout.strip())
            titles = [item["Title"] for item in response["result"]]
            self.assertIn("Open Google Keep", titles)
            expected_settings = roaming_flow_dir / "Settings" / "Plugins" / "GoogleKeepFlow" / "Settings.json"
            self.assertTrue(expected_settings.exists())
            self.assertFalse((base_dir / "Local" / "Settings").exists())

    def test_main_query_entrypoint_works_from_decoy_app_cwd_without_rpc_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp).resolve()
            local_app_dir, roaming_flow_dir, plugin_dir, env = _create_fake_flow_env(base_dir)

            request_json = json.dumps({"method": "query", "parameters": [""]})
            runner = (
                f"import sys, runpy\n"
                f"sys.path.insert(0, r'{LIB_DIR}')\n"
                f"runpy.run_path(r'{plugin_dir / 'main.py'}', None, '__main__')\n"
            )
            completed = subprocess.run(
                [sys.executable, "-c", runner, request_json],
                cwd=str(local_app_dir),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            response = json.loads(completed.stdout.strip())
            self.assertTrue(response["result"])
            expected_settings = roaming_flow_dir / "Settings" / "Plugins" / "GoogleKeepFlow" / "Settings.json"
            self.assertTrue(expected_settings.exists())
            self.assertFalse((base_dir / "Local" / "Settings").exists())


if __name__ == "__main__":
    unittest.main()
