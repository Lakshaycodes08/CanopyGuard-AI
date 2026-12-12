import pathlib
import sys

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import cells
import common as C
import lock_predict
import numpy as np
import pandas as pd
import pytest
import score


def synth(n, seed, signal, years):
    r = np.random.default_rng(seed)
    d = pd.DataFrame({c: r.normal(size=n) for c in C.SET_B})
    d["start_h"] = r.uniform(3, 30, n)
    cls = r.integers(0, 4, n)
    for i, c in enumerate(C.NLCD_CLASSES):
        d[f"nlcd_{c}"] = (cls == i).astype(float)
    d["x"] = r.uniform(0, 60000, n)
    d["y"] = r.uniform(0, 60000, n)
    d["tile_id"] = (d.x // 5000).astype(int).astype(str)
    d["hansen_clean"] = r.random(n) > 0.2
    d["_g"] = (
        0.1 * years * signal * d["ndvi_trend12"] + 0.05 * years * cls
    )  # growth signal
    d["target_change_m"] = d["_g"] + r.normal(0, 0.6, n)
    return d


def test_end_to_end_signal_passes(tmp_path):
    son = synth(6000, 1, 1.0, C.SONOMA_YEARS)
    mai = synth(6000, 2, 1.0, C.MAINE_YEARS)
    truth = mai[["tile_id", "x", "y"]].copy()
    truth["change_m"] = mai["target_change_m"]
    mai_pred = mai.drop(columns=["target_change_m", "_g"])
    lock_predict.run(son.drop(columns="_g"), mai_pred, tmp_path)
    r = score.score(tmp_path, truth)
    assert r["populations"]["primary_unscreened"]["primary_comparison"]["decision"] in (
        "PASS",
        "WEAK",
    )


def test_no_signal_is_not_a_pass(tmp_path):
    son = synth(6000, 3, 0.0, C.SONOMA_YEARS)
    mai = synth(6000, 4, 0.0, C.MAINE_YEARS)
    son["target_change_m"] = np.random.default_rng(5).normal(0, 0.6, len(son))
    truth = mai[["tile_id", "x", "y"]].copy()
    truth["change_m"] = np.random.default_rng(6).normal(0, 0.6, len(mai))
    lock_predict.run(
        son.drop(columns="_g"), mai.drop(columns=["target_change_m", "_g"]), tmp_path
    )
    assert score.score(tmp_path, truth)["populations"]["primary_unscreened"][
        "primary_comparison"
    ]["decision"] in ("FAIL", "WEAK")


def test_tampered_predictions_refused(tmp_path):
    son = synth(3000, 7, 1.0, C.SONOMA_YEARS)
    mai = synth(3000, 8, 1.0, C.MAINE_YEARS)
    lock_predict.run(
        son.drop(columns="_g"), mai.drop(columns=["target_change_m", "_g"]), tmp_path
    )
    p = tmp_path / "maine_predictions.csv"
    p.write_text(p.read_text() + "\n")
    with pytest.raises(RuntimeError):
        score.score(
            tmp_path, mai.assign(change_m=0.0)[["tile_id", "x", "y", "change_m"]]
        )


def test_committed_lock_hash_mismatch_refused(tmp_path):
    son = synth(3000, 7, 1.0, C.SONOMA_YEARS)
    mai = synth(3000, 8, 1.0, C.MAINE_YEARS)
    lock_predict.run(
        son.drop(columns="_g"), mai.drop(columns=["target_change_m", "_g"]), tmp_path
    )
    with pytest.raises(RuntimeError):
        score.score(
            tmp_path,
            mai.assign(change_m=0.0)[["tile_id", "x", "y", "change_m"]],
            expected_sha256="0" * 64,
        )


def test_label_columns_rejected(tmp_path):
    son = synth(2000, 9, 1.0, C.SONOMA_YEARS)
    mai = synth(2000, 10, 1.0, C.MAINE_YEARS)
    with pytest.raises(ValueError):
        lock_predict.run(
            son.drop(columns="_g"), mai.drop(columns="_g"), tmp_path
        )  # target_change_m left in


def test_decision_rule():
    assert score.decide(0.12, 0.2, 40) == "PASS"
    assert score.decide(0.02, 0.2, 40) == "WEAK"
    assert score.decide(-0.01, 0.05, 40) == "FAIL"
    assert score.decide(0.5, 0.6, 29) == "UNDERPOWERED"


def test_bootstrap_ci_contains_known_improvement():
    r = np.random.default_rng(0)
    b = np.repeat(np.arange(60), 50)
    base = np.abs(r.normal(1.0, 0.3, b.size))
    model = base - 0.2 + r.normal(0, 0.05, b.size)
    pt, lo, hi = score.paired_block_bootstrap(base, model, b, n_boot=2000)
    assert lo < 0.2 < hi


def test_cells_epoch_a_only():
    chm_a = np.random.default_rng(0).uniform(0, 20, (90, 90))
    dtm = np.add.outer(np.arange(90.0), np.arange(90.0))
    g = cells.predictors_epoch_a(chm_a, dtm)
    assert g["start_h"].shape == (3, 3) and set(g) == {
        "start_h",
        "start_p95",
        "canopy_fraction",
        "elevation",
        "slope_deg",
        "northness",
        "eastness",
        "tpi",
    }
    C.assert_no_label_columns(list(g))


def test_other_nlcd_class_is_separate():
    import modelling as M

    df = pd.DataFrame({f"nlcd_{c}": 0.0 for c in C.NLCD_CLASSES}, index=range(4))
    df.loc[0, "nlcd_41"] = 1.0
    df.loc[1, "nlcd_90"] = 1.0
    assert M.nlcd_class(df).tolist() == [41, 90, 0, 0]
    y = np.array([1.0, 2.0, 5.0, 7.0])
    assert M.ClassMedian().fit(df, y).predict(df).tolist() == [1.0, 2.0, 6.0, 6.0]


def test_v2_underpowered_below_60_blocks():
    import score_v2

    assert (
        score.decide(0.2, 0.3, 0 if score_v2.MIN_BLOCKS_V2 > 59 else 59)
        == "UNDERPOWERED"
    )
    assert score.decide(0.2, 0.3, 60) == "PASS"
