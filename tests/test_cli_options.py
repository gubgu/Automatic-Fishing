from __future__ import annotations

from automatic_fishing.app import _parser
from automatic_fishing.single_instance import instance_server_name


def test_cli_exposes_direct_run_instance_and_limit_overrides() -> None:
    args = _parser().parse_args(
        [
            "--direct-run",
            "--instance",
            "altslot",
            "--duration",
            "120",
            "--max-rounds",
            "4",
            "--allow-multiple",
            "--dev",
        ]
    )
    assert args.direct_run is True
    assert args.instance == "altslot"
    assert args.duration == 120
    assert args.max_rounds == 4
    assert args.allow_multiple is True
    assert args.dev is True


def test_single_instance_name_is_stable_and_config_scoped() -> None:
    first = instance_server_name("default:E:/a/config.json")
    second = instance_server_name("default:E:/a/config.json")
    other = instance_server_name("default:E:/b/config.json")
    assert first == second
    assert first != other
    assert first.startswith("automatic-fishing-")
