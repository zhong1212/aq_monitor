"""Run the C fast path against the published, frozen INT8 model on the laptop."""

import argparse
import _ctypes
import ctypes as c
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import tensorflow as tf

FIRMWARE = Path(__file__).resolve().parents[1]
ASSETS = FIRMWARE.parent / "models/edge_candidate"
MODEL = ASSETS / "anomaly_int8.tflite"
P97 = json.loads((ASSETS / "anomaly_config.json").read_text())["threshold"]
RAW = c.c_float * 6
FLOAT_P = c.POINTER(c.c_float)
SCORE = c.CFUNCTYPE(c.c_int, c.c_void_p, FLOAT_P, FLOAT_P)
BOOT, NORMAL, WATCH, CONFIRMED = range(4)


class Input(c.Structure):
    _fields_ = [("slot", c.c_uint64), ("raw", FLOAT_P), ("minute", FLOAT_P),
                ("raw_valid", c.c_bool), ("minute_valid", c.c_bool), ("threshold", c.c_float)]


class Result(c.Structure):
    _fields_ = [("state", c.c_int), ("scored", c.c_bool), ("minute_score", c.c_bool),
                ("new_confirmation", c.c_bool), ("error", c.c_float),
                ("threshold", c.c_float), ("ratio", c.c_float)]


class State(c.Structure):
    _fields_ = [("minutes", RAW * 80), ("samples", RAW * 12), ("last_slot", c.c_uint64),
                ("last_minute_slot", c.c_uint64)] + [
                    (name, c.c_uint8) for name in ("minute_head", "minute_count", "sample_head",
                                                   "sample_count", "hot_minutes", "quiet_fast", "quiet_minutes")
                ] + [("state", c.c_int), ("have_slot", c.c_bool)]


def load_core(filename):
    src = FIRMWARE / "components/aq_ai"
    exports = ["-Wl,--export-all-symbols"] if os.name == "nt" else ["-fPIC"]
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-shared", *exports,
                    "-I", str(src / "include"), str(src / "aq_fast_ai.c"), str(src / "aq_features.c"),
                    "-o", str(filename)], check=True)
    lib = c.CDLL(str(filename))
    lib.aq_fast_ai_init.argtypes = [c.POINTER(State)]
    lib.aq_fast_ai_init.restype = None
    lib.aq_fast_ai_step.argtypes = [c.POINTER(State), c.POINTER(Input), SCORE, c.c_void_p, c.POINTER(Result)]
    lib.aq_fast_ai_step.restype = c.c_bool
    lib.aq_fast_ai_seed.argtypes = [c.POINTER(State), c.POINTER(RAW)]
    lib.aq_fast_ai_seed.restype = c.c_bool
    lib.aq_fast_ai_step_guarded.argtypes = [c.POINTER(State), c.POINTER(Input), SCORE, c.c_void_p,
                                          c.c_bool, c.POINTER(Result)]
    lib.aq_fast_ai_step_guarded.restype = c.c_bool
    return lib


def replay(lib, callback, duration, peak=300.0, start_second=5, broken_slot=None):
    ai = State()
    lib.aq_fast_ai_init(c.byref(ai))
    event_start = 95 * 60 + start_second
    observed = []
    frame = []
    for slot in range(1, 110 * 12 + 1):
        elapsed = slot * 5
        pm25 = peak if event_start <= elapsed < event_start + duration else 20.0
        raw = RAW(12, pm25, 28, 500, 27, 60)
        frame.append(list(raw))
        minute = RAW(*np.mean(frame, axis=0)) if slot % 12 == 0 else None
        if minute is not None:
            frame.clear()
        result = Result()
        valid = slot != broken_slot
        event = Input(slot, raw, minute, valid, valid, P97)
        assert lib.aq_fast_ai_step(c.byref(ai), c.byref(event), callback, None, c.byref(result))
        observed.append((elapsed, result))
    out = {"first_score_s_from_boot": next(t for t, r in observed if r.scored),
           "minute_scores_before_80_min": sum(r.minute_score for t, r in observed if t < 4800),
           "minute_scores": sum(r.minute_score for _, r in observed),
           "watch_s": next((t-event_start for t, r in observed if t >= event_start and r.state == WATCH), None),
           "confirmed_s": next((t-event_start for t, r in observed if t >= event_start and r.new_confirmation), None)}
    if out["watch_s"] is not None:
        out["first_normal_after_watch_s"] = next(
            (t-event_start for t, r in observed if t-event_start > out["watch_s"] and r.state == NORMAL), None)
    assert not any(r.minute_score and t % 60 for t, r in observed)
    if broken_slot:
        assert observed[broken_slot - 1][1].state == BOOT and not observed[broken_slot - 1][1].scored
        assert not any(r.scored for _, r in observed[broken_slot - 1:broken_slot + 10])
    return out


def check_state_machine(lib):
    ai = State()
    lib.aq_fast_ai_init(c.byref(ai))
    raw = RAW(12, 20, 28, 500, 27, 60)
    calls = 0
    formal = 0
    error = 0.0

    @SCORE
    def callback(_ctx, _features, out):
        nonlocal calls
        calls += 1
        out[0] = error
        return 0

    def step(slot, valid=True):
        nonlocal formal
        out = Result()
        sample = Input(slot, raw, raw if slot % 12 == 0 else None, valid, valid, P97)
        accepted = lib.aq_fast_ai_step(c.byref(ai), c.byref(sample), callback, None, c.byref(out))
        formal += out.minute_score
        return accepted, out

    for slot in range(1, 961):
        _, out = step(slot)
        assert out.scored == (slot == 960)
    assert calls == formal == 1
    error = P97 * 2
    for slot in range(961, 965):
        _, out = step(slot)
        assert out.state == WATCH and not out.minute_score and not out.new_confirmation
    error = P97 * .5
    assert step(965)[1].state == WATCH
    assert step(966)[1].state == NORMAL
    error = P97 * 2
    for slot in range(967, 997):
        assert step(slot)[1].new_confirmation == (slot == 996)
    error = P97 * .5
    for slot in range(997, 1021):
        assert step(slot)[1].state == (CONFIRMED if slot < 1020 else NORMAL)
    assert step(1020)[0] is False
    before = calls
    assert step(1022, False)[1].state == BOOT
    assert step(1023)[1].state == BOOT and calls == before
    history = (RAW * 80)(*(raw for _ in range(80)))
    assert lib.aq_fast_ai_seed(c.byref(ai), history)
    error = P97 * 2
    for slot in range(1, 157):
        out = Result()
        sample = Input(slot, raw, raw if slot % 12 == 0 else None, True, True, P97)
        assert lib.aq_fast_ai_step_guarded(c.byref(ai), c.byref(sample), callback, None, slot > 120, c.byref(out))
        if 12 <= slot <= 120:
            assert out.state == WATCH and ai.hot_minutes == 0
        assert out.new_confirmation == (slot == 156)
    return {"fast_watch_clear": "PASS", "three_distinct_minutes": "PASS",
            "ten_minute_guard_then_three_distinct_minutes": "PASS",
            "two_official_minutes_clear_confirmed": "PASS", "invalid_and_missing_data_skip_invoke": "PASS"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--require-pulse-rejection", action="store_true")
    args = parser.parse_args()
    interpreter = tf.lite.Interpreter(model_path=str(MODEL), num_threads=1,
                                     experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
    interpreter.allocate_tensors()
    source = interpreter.get_input_details()[0]
    target = interpreter.get_output_details()[0]
    ins, inz = source["quantization"]
    outs, outz = target["quantization"]

    def infer(quantized):
        interpreter.set_tensor(source["index"], quantized.reshape(1, 60))
        interpreter.invoke()
        return interpreter.get_tensor(target["index"])[0]

    @SCORE
    def model_score(_ctx, features, out):
        x = np.ctypeslib.as_array(features, shape=(60,)).copy()
        y = infer(np.clip(np.rint(x / ins) + inz, -128, 127).astype("int8"))
        residual = (y.astype("float32") - outz) * outs - x
        out[0] = np.mean(residual.astype("float64") ** 2)
        return 0

    # Use the OTA binary, including its expected INT8 outputs.
    smoke = (ASSETS / "anomaly_smoke_vectors.bin").read_bytes()
    assert len(smoke) == 10 + 20 * 120
    q, expected = np.frombuffer(smoke[10:], dtype="int8").reshape(2, 20, 60)
    errors = np.stack([infer(row) for row in q]).astype(int) - expected.astype(int)
    assert (errors == 0).all()
    with tempfile.TemporaryDirectory() as temporary:
        lib = load_core(Path(temporary) / "aq_fast.dll")
        try:
            units = check_state_machine(lib)
            plateau = replay(lib, model_score, 300)
            pulse = replay(lib, model_score, 20)
            invalid = replay(lib, model_score, 0, broken_slot=1001)
            assert plateau["watch_s"] is not None and plateau["confirmed_s"] is not None
            assert plateau["minute_scores_before_80_min"] == 0
            assert pulse["watch_s"] is not None
        finally:
            if os.name == "nt":
                _ctypes.FreeLibrary(lib._handle)
    report = {"model_sha256": hashlib.sha256(MODEL.read_bytes()).hexdigest(),
              "p97": P97, "units": units, "ota_vectors_host": 20, "ota_max_lsb_host": int(np.abs(errors).max()),
              "pm25_20_to_300_5min": plateau, "pm25_20_to_300_20s": pulse,
              "strict_pulse_acceptance_passed": pulse["confirmed_s"] is None,
              "sensor_invalid_run": invalid}
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    if args.require_pulse_rejection and not report["strict_pulse_acceptance_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
