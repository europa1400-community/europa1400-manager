"""Play routes through the native bridge, preserving renderer and Wine paths."""

from pathlib import Path
from unittest.mock import Mock
import subprocess

import pytest

from europa1400_manager.core.detection import GameExe, GameInfo
from europa1400_manager.core.errors import ManagerError
from europa1400_manager.core.game import Game


@pytest.fixture
def game(game_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Game:
    game = Game(
        GameInfo(
            game_dir,
            executables=[
                GameExe(game_dir / "GildeGold_TL.exe", "d3d8", ""),
                GameExe(game_dir / "GildeGold.exe", "dx6", ""),
            ],
        )
    )
    monkeypatch.setattr(Game, "ensure_not_running", lambda self: None)
    return game


def install_launcher(game: Game) -> Path:
    path = game.path / "e1400patch" / "e1400patch-launch.exe"
    path.parent.mkdir(exist_ok=True)
    path.touch()
    return path


@pytest.mark.parametrize("renderer,exe", [("d3d8", "GildeGold_TL.exe"), ("dx6", "GildeGold.exe")])
def test_windows_bridge(game: Game, monkeypatch: pytest.MonkeyPatch, renderer: str, exe: str) -> None:
    launcher = install_launcher(game)
    run = Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
    monkeypatch.setattr("europa1400_manager.core.game.sys.platform", "win32")
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(subprocess, "run", run)
    game.launch(renderer)
    assert run.call_args.args[0] == [str(launcher), str(game.path / exe)]
    assert run.call_args.kwargs["cwd"] == game.path


def test_wine_bridge(game: Game, monkeypatch: pytest.MonkeyPatch) -> None:
    launcher = install_launcher(game)
    run = Mock(
        side_effect=[
            subprocess.CompletedProcess([], 0, "Z:\\game\\GildeGold_TL.exe\n", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ]
    )
    monkeypatch.setattr("europa1400_manager.core.game.sys.platform", "linux")
    monkeypatch.setattr(subprocess, "run", run)
    game.launch()
    assert run.call_args.args[0] == ["wine", str(launcher), "Z:\\game\\GildeGold_TL.exe"]


def test_bridge_failure_is_reported(game: Game, monkeypatch: pytest.MonkeyPatch) -> None:
    install_launcher(game)
    run = Mock(
        side_effect=[
            subprocess.CompletedProcess([], 0, "Z:\\game.exe\n", ""),
            subprocess.CompletedProcess([], 1, "", "initialization failed"),
        ]
    )
    monkeypatch.setattr("europa1400_manager.core.game.sys.platform", "linux")
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ManagerError, match="initialization failed"):
        game.launch()


def test_missing_bridge_blocks_enabled_game_mod(game: Game, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = game.path / "mods" / "example"
    folder.mkdir(parents=True)
    (folder / "patch.ini").write_text("[patch]\nid=example\ntargets=server, game\n")
    start = Mock()
    monkeypatch.setattr(subprocess, "Popen", start)
    with pytest.raises(ManagerError, match="newer patch loader"):
        game.launch()
    start.assert_not_called()


def test_disabled_game_mod_keeps_legacy_launch(game: Game, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = game.path / "mods" / "example"
    folder.mkdir(parents=True)
    (folder / "patch.ini").write_text("[patch]\nid=example\ntargets=game\n")
    config = game.path / "e1400patch"
    config.mkdir()
    (config / "e1400patch.ini").write_text("[patches]\nexample=0\n")
    start = Mock()
    monkeypatch.setattr("europa1400_manager.core.game.sys.platform", "linux")
    monkeypatch.setattr(subprocess, "Popen", start)
    game.launch()
    assert start.call_args.args[0] == ["wine", str(game.info.exe_d3d8)]
