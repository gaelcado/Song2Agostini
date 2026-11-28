import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip('torch')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import adtof_frame_rnn as adtof  # noqa: E402


def test_filterbank_has_84_unit_area_bands():
    bank = adtof.filterbank()
    assert bank.shape == (84, adtof.WINDOW // 2) and bank.dtype == np.float32
    assert np.allclose(bank.sum(axis=1), 1.0, atol=1e-6)


def test_checkpoint_names_cover_every_parameter(tmp_path):
    model = adtof.FrameRNN(84)
    stored = {adtof._checkpoint_name(k): v.double() for k, v in model.state_dict().items()
              if not k.endswith('num_batches_tracked')}
    torch.save({'model_weights': stored}, tmp_path / 'w.pth')
    loaded = adtof.load_model(tmp_path / 'w.pth')
    assert all(torch.equal(v, loaded.state_dict()[k]) for k, v in model.state_dict().items())
    assert loaded(torch.zeros(1, 50, 84)).shape == (1, 50, 5)


def test_incomplete_checkpoint_is_refused(tmp_path):
    torch.save({'model_weights': {'output_layer.bias': torch.zeros(5)}}, tmp_path / 'w.pth')
    with pytest.raises(ValueError):
        adtof.load_model(tmp_path / 'w.pth')


def test_peak_picking_merges_close_maxima_and_respects_threshold():
    curve = np.zeros(300, dtype=np.float32)
    curve[[50, 52, 200]] = [0.9, 0.95, 0.1]
    # 50 and 52 are both local maxima within 20 ms: only the stronger after mean subtraction (50) is kept.
    assert adtof.pick_onsets(curve, 0.3) == [0.5]
