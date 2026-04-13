"""Install must merge into existing settings.json, not clobber it."""
import json
from pathlib import Path

import pytest

import claude_scored_memory.install as install_mod


@pytest.fixture(autouse=True)
def patch_paths(tmp_path, monkeypatch):
    fake_home = tmp_path / "home"
    (fake_home / ".claude").mkdir(parents=True)
    monkeypatch.setattr(install_mod, "SETTINGS_PATH", fake_home / ".claude" / "settings.json")
    yield fake_home


def test_merge_into_existing_unrelated_hooks(patch_paths):
    settings_path = install_mod.SETTINGS_PATH
    settings_path.write_text(
        json.dumps(
            {
                "hooks": {
                    "UserPromptSubmit": [
                        {
                            "matcher": "",
                            "hooks": [
                                {"type": "command", "command": "some-other-hook"}
                            ],
                        }
                    ]
                }
            }
        )
    )

    upsub_added, stop_added = install_mod._merge_hooks_into_settings()
    assert upsub_added is True
    assert stop_added is True

    result = json.loads(settings_path.read_text())
    upsub = result["hooks"]["UserPromptSubmit"]
    stop = result["hooks"]["Stop"]

    # Existing hook preserved
    assert any(
        any("some-other-hook" in h.get("command", "") for h in e.get("hooks", []))
        for e in upsub
    )
    # Our hook added
    assert any(
        any("claude-scored-memory hook user-prompt-submit" in h.get("command", "") for h in e.get("hooks", []))
        for e in upsub
    )
    assert any(
        any("claude-scored-memory hook stop" in h.get("command", "") for h in e.get("hooks", []))
        for e in stop
    )


def test_install_is_idempotent(patch_paths):
    upsub1, stop1 = install_mod._merge_hooks_into_settings()
    assert upsub1 and stop1

    upsub2, stop2 = install_mod._merge_hooks_into_settings()
    assert not upsub2
    assert not stop2

    settings = json.loads(install_mod.SETTINGS_PATH.read_text())
    upsub_commands = [
        h.get("command", "")
        for e in settings["hooks"]["UserPromptSubmit"]
        for h in e.get("hooks", [])
    ]
    assert sum("claude-scored-memory hook user-prompt-submit" in c for c in upsub_commands) == 1


def test_uninstall_removes_only_our_entries(patch_paths):
    settings_path = install_mod.SETTINGS_PATH
    settings_path.write_text(
        json.dumps(
            {
                "hooks": {
                    "UserPromptSubmit": [
                        {
                            "matcher": "",
                            "hooks": [
                                {"type": "command", "command": "some-other-hook"},
                                {"type": "command", "command": "claude-scored-memory hook user-prompt-submit"},
                            ],
                        }
                    ],
                    "Stop": [
                        {
                            "matcher": "",
                            "hooks": [
                                {"type": "command", "command": "claude-scored-memory hook stop"}
                            ],
                        }
                    ],
                }
            }
        )
    )
    install_mod.uninstall()

    settings = json.loads(settings_path.read_text())
    upsub_commands = [
        h.get("command", "")
        for e in settings["hooks"]["UserPromptSubmit"]
        for h in e.get("hooks", [])
    ]
    assert "some-other-hook" in upsub_commands
    assert all("claude-scored-memory" not in c for c in upsub_commands)

    stop_entries = settings["hooks"]["Stop"]
    # Entry should be gone since its only hook was ours
    assert stop_entries == []


def test_refuses_to_touch_invalid_settings(patch_paths):
    install_mod.SETTINGS_PATH.write_text("{not json")
    with pytest.raises(SystemExit):
        install_mod._merge_hooks_into_settings()
