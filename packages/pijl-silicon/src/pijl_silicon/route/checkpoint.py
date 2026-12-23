"""Deterministic, atomic, fail-closed per-net negotiated-route checkpoints.

A negotiated iteration over a large placed design can take far longer than
any single external time bound.  This module persists, after every routed
net, exactly the state needed to continue the *same* deterministic
negotiation in a later process: the current iteration, the next net index
in document order, the accepted candidate for every net processed so far,
its emitted geometry and canonical resources, the PathFinder history and
present-factor state, and the completed-iteration report.

Format rules (fail closed, never restart silently):

* JSON only.  No pickle or other opaque binary serialisation anywhere.
* Content-addressed by an identity hash over the product source bytes,
  PDK name, seed, algorithm parameters, layer/via model, the canonical
  placed+supply-expanded DEF text and the net order.  A checkpoint whose
  identity does not match the current run exactly is rejected.
* A payload checksum (SHA-256 over the canonical payload encoding) is
  verified before any state is trusted.  Corrupt, truncated or tampered
  files raise :class:`~pijl_silicon.route.RouteError`.
* Writes are atomic: the complete document is written to a temporary file
  in the same directory, fsynced, then ``os.replace``-ed over the
  destination, and the directory is fsynced where supported.  A killed
  process therefore leaves either the previous complete checkpoint or the
  new one, never a partial file.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

CHECKPOINT_FORMAT = 2
_CHECKPOINT_SUFFIX = ".json"


def _canonical(obj) -> bytes:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False,
                      allow_nan=False).encode("utf-8") + b"\n"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _product_identity() -> dict:
    """Hash the route product sources that determine negotiation behaviour."""
    here = Path(__file__).resolve().parent
    parts = {}
    for name in ("__init__.py", "negotiate.py", "checkpoint.py", "grid.py",
                 "geometry.py", "supplies.py"):
        path = here / name
        parts[name] = _sha256(path.read_bytes())
    return parts


def compute_identity(doc, pdk_name, seed, layers, via_defs, unit, die,
                     axes, *, history_factor, present_growth,
                     physical_history_limit, source_track_access,
                     def_text) -> dict:
    layer_spec = [[layer.name, layer.index, layer.direction, layer.pitch,
                   layer.offset, layer.width, layer.spacing]
                  for layer in layers]
    via_spec = [[key[0], key[1], model.name, model.lower, model.upper,
                 model.cut, [[name, list(rect)] for name, rect in model.rectangles]]
                for key, model in sorted(via_defs.items())]
    return {
        "format": CHECKPOINT_FORMAT,
        "product": _product_identity(),
        "pdk": pdk_name,
        "seed": seed,
        "history_factor": history_factor,
        "present_growth": present_growth,
        "physical_history_limit": physical_history_limit,
        "source_track_access": bool(source_track_access),
        "unit": unit,
        "die": list(die),
        "axes": [list(axes[0]), list(axes[1])],
        "layers": layer_spec,
        "via_defs": via_spec,
        "def_sha256": _sha256(def_text.encode("utf-8")),
        "net_order": [net.name for net in doc.nets],
        "connections": [[[instance, pin] for instance, pin in net.connections]
                        for net in doc.nets],
    }


def identity_for(doc, pdk, seed, layers, via_defs, unit, die,
                 history_factor=3.0, present_growth=1.4,
                 physical_history_limit=None, source_track_access=False) -> dict:
    """Identity for a live negotiate() call (canonical DEF text via dumps)."""
    import importlib
    _def_io = importlib.import_module("pijl_silicon.io.def")
    from .negotiate import _track_axes
    return compute_identity(doc, pdk.name, seed, layers, via_defs, unit,
                            tuple(die), _track_axes(layers, unit, tuple(die)),
                            history_factor=history_factor,
                            present_growth=present_growth,
                            physical_history_limit=physical_history_limit,
                            source_track_access=bool(source_track_access),
                            def_text=_def_io.dumps(doc))


def identity_hash(identity: dict) -> str:
    return _sha256(_canonical(identity))


def checkpoint_path(checkpoint_dir, identity: dict) -> Path:
    return Path(checkpoint_dir) / (identity_hash(identity) + _CHECKPOINT_SUFFIX)


def _encode_resources(resources) -> list:
    return sorted([list(r) for r in resources])


def _encode_shape(shape) -> list:
    return [shape.x0, shape.y0, shape.x1, shape.y1, shape.net, shape.layer,
            shape.layer_name, shape.history, shape.present, shape.soft]


def _encode_route(net) -> dict:
    return {
        "name": net.name,
        "connections": [[instance, pin] for instance, pin in net.connections],
        "points": [[point.layer, point.x, point.y] for point in net.points],
        "vias": [{"name": via.name, "lower": via.lower, "upper": via.upper,
                  "cut": via.cut, "x": via.x, "y": via.y} for via in net.vias],
    }


def encode_payload(state: dict) -> dict:
    """Encode an in-memory mid-iteration state as JSON-native data."""
    return {
        "iteration": state["iteration"],
        "next_net_index": state["next_net_index"],
        "history": sorted([[list(k), v] for k, v in state["history"].items()]),
        "report": state["report"],
        "physical_counts": sorted(
            [[k[0], k[1], list(k[2]), float(v)] for k, v in state["physical_counts"].items()],
            key=lambda item: (item[0], item[1], item[2])),
        "present_factor": state["present_factor"],
        "previous": {name: [_encode_shape(s) for s in shapes]
                     for name, shapes in sorted(state["previous"].items())},
        "previous_resources": {name: _encode_resources(v)
                               for name, v in sorted(state["previous_resources"].items())},
        "retained_resources": {name: _encode_resources(v)
                               for name, v in sorted(state["retained_resources"].items())},
        "iteration_start_resources": {name: _encode_resources(v)
                                      for name, v in sorted(state["iteration_start_resources"].items())},
        "previous_routes": {name: _encode_route(net)
                            for name, net in sorted(state["previous_routes"].items())},
        "congested": sorted(state["congested"]),
    }


def save_per_net_checkpoint(checkpoint_dir, identity, doc, iteration, net_index,
                            candidates, resources, shapes_by_net, previous,
                            previous_resources, previous_routes, history,
                            physical_counts, present_factor, report,
                            congested, retained_resources):
    """Persist state after ``net_index`` nets of ``iteration`` are routed."""
    state = {
        "iteration": iteration,
        "next_net_index": net_index,
        "history": history,
        "report": report,
        "physical_counts": physical_counts,
        "present_factor": present_factor,
        "previous": previous,
        "previous_resources": previous_resources,
        "retained_resources": retained_resources,
        "iteration_start_resources": retained_resources,
        "previous_routes": previous_routes,
        "congested": congested,
    }
    return write_checkpoint(checkpoint_dir, identity, state)


def _decode_resource(value, what):
    if not isinstance(value, list) or not value or not all(
            isinstance(x, (int, float, str)) and not isinstance(x, bool) for x in value):
        raise ValueError(f"bad {what} resource: {value!r}")
    if value[0] == "wire" and len(value) == 6:
        if not all(isinstance(x, int) for x in value[1:]):
            raise ValueError(f"bad wire resource: {value!r}")
    elif value[0] == "via" and len(value) == 4:
        if not all(isinstance(x, int) for x in value[1:]):
            raise ValueError(f"bad via resource: {value!r}")
    else:
        raise ValueError(f"bad {what} resource: {value!r}")
    return tuple(value)


def _decode_resources(value, what):
    if not isinstance(value, list):
        raise ValueError(f"bad {what} resources")
    return {_decode_resource(item, what) for item in value}


def _decode_shape(value):
    from . import RouteBox
    if (not isinstance(value, list) or len(value) != 10
            or not all(isinstance(x, int) for x in value[:4])
            or not (value[4] is None or isinstance(value[4], str))
            or not (value[5] is None or isinstance(value[5], int))
            or not (value[6] is None or isinstance(value[6], str))
            or not isinstance(value[7], int) or not isinstance(value[8], int)
            or not isinstance(value[9], bool)):
        raise ValueError(f"bad shape encoding: {value!r}")
    return RouteBox(*value)


def _decode_route(value):
    from . import Point, RoutedNet, Via
    if not isinstance(value, dict) or set(value) != {"name", "connections", "points", "vias"}:
        raise ValueError("bad route encoding")
    if not isinstance(value["name"], str) or not isinstance(value["connections"], list) \
            or not isinstance(value["points"], list) or not isinstance(value["vias"], list):
        raise ValueError("bad route encoding")
    connections = []
    for item in value["connections"]:
        if not isinstance(item, list) or len(item) != 2 or not all(isinstance(x, str) for x in item):
            raise ValueError("bad route connection")
        connections.append(tuple(item))
    points = []
    for item in value["points"]:
        if not isinstance(item, list) or len(item) != 3 or not all(isinstance(x, int) for x in item):
            raise ValueError("bad route point")
        points.append(Point(*item))
    vias = []
    for item in value["vias"]:
        if not isinstance(item, dict) or set(item) != {"name", "lower", "upper", "cut", "x", "y"} \
                or not all(isinstance(item[k], str) for k in ("name", "lower", "upper", "cut")) \
                or not isinstance(item["x"], int) or not isinstance(item["y"], int):
            raise ValueError("bad route via")
        vias.append(Via(item["name"], item["lower"], item["upper"], item["cut"],
                        item["x"], item["y"]))
    return RoutedNet(value["name"], tuple(connections), tuple(points), tuple(vias))


def decode_payload(payload) -> dict:
    """Validate and decode a checkpoint payload.  Raises ValueError on any defect."""
    if not isinstance(payload, dict) or set(payload) != {
            "iteration", "next_net_index", "history", "report", "physical_counts",
            "present_factor", "previous", "previous_resources", "retained_resources",
            "iteration_start_resources", "previous_routes", "congested"}:
        raise ValueError("checkpoint payload has unexpected keys")
    if not isinstance(payload["iteration"], int) or isinstance(payload["iteration"], bool) \
            or not isinstance(payload["next_net_index"], int) or isinstance(payload["next_net_index"], bool):
        raise ValueError("checkpoint iteration/index must be integers")
    if not isinstance(payload["present_factor"], (int, float)) \
            or isinstance(payload["present_factor"], bool) \
            or not payload["present_factor"] > 0:
        raise ValueError("checkpoint present_factor must be positive")
    if not isinstance(payload["report"], list) or not all(isinstance(x, dict) for x in payload["report"]):
        raise ValueError("checkpoint report must be a list of objects")
    if not isinstance(payload["congested"], list) or not all(isinstance(x, str) for x in payload["congested"]):
        raise ValueError("checkpoint congested must be a list of net names")
    history = {}
    if not isinstance(payload["history"], list):
        raise ValueError("checkpoint history must be a list")
    for item in payload["history"]:
        if not isinstance(item, list) or len(item) != 2 or not isinstance(item[1], (int, float)) or isinstance(item[1], bool):
            raise ValueError("bad history entry")
        history[_decode_resource(item[0], "history")] = item[1]
    physical_counts = {}
    if not isinstance(payload["physical_counts"], list):
        raise ValueError("checkpoint physical_counts must be a list")
    for item in payload["physical_counts"]:
        if not isinstance(item, list) or len(item) != 4 \
                or not isinstance(item[0], int) or not isinstance(item[1], str) \
                or not isinstance(item[2], list) or len(item[2]) != 4 \
                or not all(isinstance(x, int) for x in item[2]) \
                or not isinstance(item[3], (int, float)) or isinstance(item[3], bool):
            raise ValueError("bad physical_counts entry")
        physical_counts[(item[0], item[1], tuple(item[2]))] = item[3]

    def _map(value, decoder, what):
        if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
            raise ValueError(f"checkpoint {what} must be an object keyed by net name")
        return {k: decoder(v, what) for k, v in value.items()}

    previous = _map(payload["previous"],
                    lambda v, w: ([_decode_shape(x) for x in v] if isinstance(v, list)
                                  else (_ for _ in ()).throw(ValueError(f"bad {w} shapes"))),
                    "previous")
    previous_resources = _map(payload["previous_resources"], _decode_resources, "previous_resources")
    retained_resources = _map(payload["retained_resources"], _decode_resources, "retained_resources")
    iteration_start_resources = _map(payload["iteration_start_resources"], _decode_resources,
                                     "iteration_start_resources")
    previous_routes = _map(payload["previous_routes"], lambda v, w: _decode_route(v), "previous_routes")
    return {
        "iteration": payload["iteration"],
        "next_net_index": payload["next_net_index"],
        "history": history,
        "report": payload["report"],
        "physical_counts": physical_counts,
        "present_factor": payload["present_factor"],
        "previous": previous,
        "previous_resources": previous_resources,
        "retained_resources": retained_resources,
        "iteration_start_resources": iteration_start_resources,
        "previous_routes": previous_routes,
        "congested": set(payload["congested"]),
    }


def write_checkpoint(checkpoint_dir, identity: dict, state: dict) -> Path:
    """Atomically write one per-net checkpoint.  Returns the destination path."""
    payload = encode_payload(state)
    envelope = {
        "format": CHECKPOINT_FORMAT,
        "identity": identity,
        "identity_sha256": identity_hash(identity),
        "payload_sha256": _sha256(_canonical(payload)),
        "payload": payload,
    }
    data = _canonical(envelope)
    destination = checkpoint_path(checkpoint_dir, identity)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp-{os.getpid()}")
    try:
        with temporary.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        try:
            dir_fd = os.open(destination.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass  # directory fsync is best-effort on some platforms
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return destination


def load_checkpoint(checkpoint_dir, identity: dict, *, doc=None, layers=None,
                    via_defs=None, unit=None, die=None):
    """Load and fully validate a checkpoint, or return None if none exists.

    Returns the raw envelope (``format``/``identity``/``payload``) that
    negotiate() resumes from.  When ``doc``/``layers``/``via_defs`` are
    given, the stored candidate geometry is additionally re-emitted and
    compared against the stored candidate.  Any present-but-invalid file
    (bad JSON, checksum mismatch, identity mismatch, structural defect, or
    geometry that does not reproduce the stored candidate) raises
    RouteError: a resume must never silently restart or trust damaged
    state.
    """
    from . import RouteError
    path = checkpoint_path(checkpoint_dir, identity)
    if not path.exists():
        return None
    try:
        envelope = json.loads(path.read_bytes().decode("utf-8"))
    except Exception as exc:
        raise RouteError(f"negotiation checkpoint {path} is not valid JSON: {exc}") from exc
    try:
        if not isinstance(envelope, dict) or set(envelope) != {
                "format", "identity", "identity_sha256", "payload_sha256", "payload"}:
            raise ValueError("checkpoint envelope has unexpected keys")
        if envelope["format"] != CHECKPOINT_FORMAT:
            raise ValueError("checkpoint format mismatch")
        if envelope["identity"] != identity or envelope["identity_sha256"] != identity_hash(identity):
            raise ValueError("checkpoint identity does not match this run")
        if envelope["payload_sha256"] != _sha256(_canonical(envelope["payload"])):
            raise ValueError("checkpoint payload checksum mismatch")
        state = decode_payload(envelope["payload"])
    except RouteError:
        raise
    except Exception as exc:
        raise RouteError(f"negotiation checkpoint {path} failed validation: {exc}") from exc
    net_order = identity["net_order"]
    if not 0 <= state["next_net_index"] <= len(net_order):
        raise RouteError("negotiation checkpoint next_net_index is outside the net order")
    if state["next_net_index"] and state["iteration"] < 0:
        raise RouteError("negotiation checkpoint has an invalid iteration")
    if len(state["report"]) > state["iteration"]:
        raise RouteError("negotiation checkpoint report does not match its iteration")
    if set(state["previous_routes"]) - set(net_order) or set(state["previous"]) - set(net_order):
        raise RouteError("negotiation checkpoint references unknown nets")
    if doc is not None and layers is not None and via_defs is not None and unit is not None and die is not None:
        from . import _path_geometry
        for name, route in state["previous_routes"].items():
            if name not in state["previous"]:
                raise RouteError(f"negotiation checkpoint route {name} has no geometry")
            expected = _path_geometry(route, layers, via_defs, unit, die)
            stored = state["previous"][name]
            if len(expected) != len(stored) or any(
                    (e.x0, e.y0, e.x1, e.y1, e.net, e.layer, e.layer_name)
                    != (s.x0, s.y0, s.x1, s.y1, s.net, s.layer, s.layer_name)
                    for e, s in zip(expected, stored)):
                raise RouteError(f"negotiation checkpoint geometry for {name} does not match its candidate")
    return envelope


__all__ = ["CHECKPOINT_FORMAT", "compute_identity", "identity_hash", "identity_for",
           "save_per_net_checkpoint", "checkpoint_path", "encode_payload",
           "decode_payload", "write_checkpoint", "load_checkpoint", "load_checkpoint_file"]


def load_checkpoint_file(path):
    """Load one explicit checkpoint file (PIJL_NEGOTIATION_RESUME).

    Returns the decoded envelope state (``format``/``identity``/``payload``)
    that negotiate() resumes from.  Any defect raises RouteError.
    """
    from . import RouteError
    path = Path(path)
    try:
        envelope = json.loads(path.read_bytes().decode("utf-8"))
    except Exception as exc:
        raise RouteError(f"negotiation checkpoint {path} is not valid JSON: {exc}") from exc
    try:
        if not isinstance(envelope, dict) or set(envelope) != {
                "format", "identity", "identity_sha256", "payload_sha256", "payload"}:
            raise ValueError("checkpoint envelope has unexpected keys")
        if envelope["format"] != CHECKPOINT_FORMAT:
            raise ValueError("checkpoint format mismatch")
        if envelope["identity_sha256"] != identity_hash(envelope["identity"]):
            raise ValueError("checkpoint identity checksum mismatch")
        if envelope["payload_sha256"] != _sha256(_canonical(envelope["payload"])):
            raise ValueError("checkpoint payload checksum mismatch")
        decode_payload(envelope["payload"])  # structural validation only
    except RouteError:
        raise
    except Exception as exc:
        raise RouteError(f"negotiation checkpoint {path} failed validation: {exc}") from exc
    return envelope
