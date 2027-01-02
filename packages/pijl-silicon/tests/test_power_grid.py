"""Power grid (row rails + strap via stacks) on the synthetic 4-metal PDK."""
from importlib import import_module
from pathlib import Path
import sys

import pytest

from pijl_silicon.route import route

sys.path.insert(0, str(Path(__file__).parent))
from _synthetic_route import placed_def, write_pdk  # noqa: E402

defio = import_module("pijl_silicon.io.def")


@pytest.fixture(scope="module")
def synthetic_pdk(tmp_path_factory):
    return write_pdk(tmp_path_factory.mktemp("synthetic-pdk-pg"))


def _supply_points(result, name):
    net = next(n for n in result.nets if n.name == name)
    return net


def test_power_grid_routes_supplies_as_rails_and_straps(synthetic_pdk, monkeypatch):
    monkeypatch.setenv("PIJL_STRAP_PITCH_UM", "10")
    doc = defio.parse(placed_def(4, 4, seed=1, max_fanout=2, reach=2, supplies=True))
    result = route(doc, synthetic_pdk, global_route=True, power_grid=True)
    names = {n.name for n in result.nets}
    assert {"VDD", "VSS"} <= names
    assert result.metrics["unrouted_nets"] == 0
    assert result.metrics["routing_algorithm"].endswith("+power-grid-v1+gcell-global-v1")
    grid = result.metrics["power_grid"]
    # 4 N/FS rows: VSS rails at rows 0/2/4 boundaries, VDD at 1/3.
    assert grid["VSS"]["bands"] == 3 and grid["VDD"]["bands"] == 2
    for name in ("VDD", "VSS"):
        assert grid[name]["strap_layer"] == "Metal4"
        assert grid[name]["rail_layer"] == "Metal1"
        assert grid[name]["straps"] >= 1
        net = _supply_points(result, name)
        # Every supply terminal is in the connectivity-proven walk.
        assert len(net.connections) == 16 + 1
        layers = {p.layer for p in net.points}
        assert layers == {0, 1, 2, 3}
        # Straps drop a full Metal1->Metal4 via stack at each rail they touch.
        uppers = sorted({v.upper for v in net.vias})
        assert uppers == ["Metal2", "Metal3", "Metal4"]


def test_power_grid_rails_stay_on_their_cells(synthetic_pdk):
    doc = defio.parse(placed_def(2, 3, seed=2, max_fanout=1, reach=1, supplies=True))
    result = route(doc, synthetic_pdk, power_grid=True)
    for name in ("VDD", "VSS"):
        net = _supply_points(result, name)
        rail_x = [p.x for p in net.points if p.layer == 0]
        pin = next(p for p in result.document.pins if p.name == name)
        # The rail spans its cells; only the boundary pin's own band reaches x=0.
        assert min(rail_x) == 0
        assert max(rail_x) <= 2 * 8960 + 2240 + 4480


def test_power_grid_is_opt_in(synthetic_pdk, monkeypatch):
    monkeypatch.delenv("PIJL_POWER_GRID", raising=False)
    doc = defio.parse(placed_def(2, 2, seed=3, max_fanout=1, reach=1))
    result = route(doc, synthetic_pdk)
    assert "power_grid" not in result.metrics
    monkeypatch.setenv("PIJL_POWER_GRID", "1")
    supplied = defio.parse(placed_def(2, 2, seed=3, max_fanout=1, reach=1, supplies=True))
    assert "power_grid" in route(supplied, synthetic_pdk).metrics
