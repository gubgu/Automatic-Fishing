from __future__ import annotations

from pathlib import Path

import cv2

from automatic_fishing.config import OutcomeConfig
from automatic_fishing.vision import FishVisionDetector, TemplateOutcomeClassifier


def _classifier(path: Path) -> TemplateOutcomeClassifier:
    return TemplateOutcomeClassifier(path, OutcomeConfig())


def test_detects_all_four_targets_and_marker_inside(game, default_config) -> None:
    detector = FishVisionDetector(default_config.vision)
    observation = detector.detect(game.frame(marker="inside"), 7, 1.25)

    assert observation.frame_id == 7
    assert observation.width == 720
    assert observation.height == 1280
    assert observation.fish_float is not None
    assert observation.purple_button is not None
    assert observation.red_marker is not None
    assert observation.yellow_zone is not None
    assert observation.marker_in_zone is True
    assert observation.purple_button.center == (360, 1055)
    assert observation.purple_button.confidence > 0.45


def test_marker_outside_yellow_is_not_in_zone(game, default_config) -> None:
    detector = FishVisionDetector(default_config.vision)
    observation = detector.detect(game.frame(marker="outside"), 8, 1.3)
    assert observation.red_marker is not None
    assert observation.yellow_zone is not None
    assert observation.marker_in_zone is False


def test_missing_button_stays_unrecognized(game, default_config) -> None:
    detector = FishVisionDetector(default_config.vision)
    observation = detector.detect(game.frame(button=False), 9, 1.4)
    assert observation.red_marker is not None
    assert observation.yellow_zone is not None
    assert observation.purple_button is None


def test_detects_dedicated_green_next_round_button(game, default_config) -> None:
    detector = FishVisionDetector(default_config.vision)
    observation = detector.detect(game.result_frame("success", button=True), 11, 1.6)
    assert observation.next_button is not None
    assert observation.next_button.center == (361, 1042)
    assert observation.has_judgement_gauge is False


def test_resized_input_maps_boxes_back_to_original_coordinates(game, default_config) -> None:
    small = cv2.resize(game.frame(marker="inside"), (360, 640))
    detector = FishVisionDetector(default_config.vision)
    observation = detector.detect(small, 10, 1.5)
    assert observation.width == 360
    assert observation.height == 640
    assert observation.purple_button is not None
    assert abs(observation.purple_button.center[0] - 180.0) <= 3
    assert abs(observation.purple_button.center[1] - 527.5) <= 3
    assert observation.red_marker is not None
    assert abs(observation.red_marker.center[0] - 185) <= 3
    assert observation.marker_in_zone is True


def test_template_classifier_recognizes_success_and_failure(game, template_paths: Path) -> None:
    classifier = _classifier(template_paths)
    assert classifier.summary.ready
    assert classifier.summary.success_count == 1
    assert classifier.summary.failure_count == 1

    success = classifier.classify(game.result_frame("success"))
    failure = classifier.classify(game.result_frame("failure"))
    assert success is not None and success.label.value == "success"
    assert failure is not None and failure.label.value == "failure"
    assert success.confidence > 0.98
    assert failure.confidence > 0.98
    assert classifier.classify(game.frame(marker="inside")) is None


def test_template_classifier_is_disabled_without_both_classes(tmp_path: Path, game) -> None:
    classifier = _classifier(tmp_path)
    assert not classifier.summary.ready
    assert classifier.classify(game.result_frame("success")) is None


def test_public_repo_ships_no_game_picture_templates() -> None:
    templates = Path(__file__).resolve().parents[1] / "assets" / "templates"
    classifier = TemplateOutcomeClassifier(templates, OutcomeConfig())
    assert list(templates.rglob("*.png")) == []
    assert classifier.summary.success_count == 0
    assert classifier.summary.failure_count == 0
    assert not classifier.summary.ready
