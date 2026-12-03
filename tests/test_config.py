import yaml
from pathlib import Path


def test_command_phrases_are_unique():
    config = yaml.safe_load(Path("config/commands.yaml").read_text())
    seen = {}
    for name, spec in config["commands"].items():
        for phrase in spec["phrases"]:
            assert phrase not in seen, f"duplicate phrase {phrase}: {seen[phrase]} and {name}"
            seen[phrase] = name


def test_launch_commands_are_argv_lists():
    config = yaml.safe_load(Path("config/commands.yaml").read_text())
    for name, spec in config["commands"].items():
        action = spec.get("action", {})
        if action.get("type") == "launch":
            assert isinstance(action["command"], list), name
