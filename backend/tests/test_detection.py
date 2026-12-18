from sentry.risk import Detector, evaluate
from sentry.train import train

BASELINE = dict(samples=8, browsers=["Chrome"], exported=False, p95=6)
WINDOW = dict(
    actions=20,
    categories=2,
    error_ratio=0,
    elapsed=55,
    changes=0,
    new_browser=0,
    new_export=1,
    direct_export=1,
)


def test_train_calibrate_and_fallback(tmp_path):
    file = tmp_path / "sample.sentrymodel"
    key = "a" * 32
    train(file, key)
    model = Detector(file, key)
    assert Detector(file, "b" * 32).artifact is None
    result = evaluate(WINDOW, BASELINE, model)
    assert result["decision"] == "challenge"
    assert result["model_version"] == "iforest-1"
    assert 0 <= result["model_percentile"] <= 1
    assert result["model_points"] in (0, 5, 10)
    file.write_bytes(b"bad artifact")
    for fallback in (Detector(file, key), Detector(None, key)):
        result = evaluate(WINDOW, BASELINE, fallback)
        assert result["model_version"] is None and result["score"] == 65


class MaximumBonus:
    def bonus(self, features):
        return 10, 1.0


def test_bonus_cannot_make_a_critical_decision():
    result = evaluate(dict(WINDOW, changes=2), BASELINE, MaximumBonus())
    assert result["score"] == 95 and result["decision"] == "challenge"
    result = evaluate(
        dict(WINDOW, actions=2, new_export=0, direct_export=0, new_browser=1),
        BASELINE,
        MaximumBonus(),
    )
    assert result["score"] == 25 and result["decision"] == "allow"
