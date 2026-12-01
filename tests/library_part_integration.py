"""Opt-in real-media gate for part of a library file and seeking it on air (2026-11-30).

Run from the repository root with /usr/bin/python3 tests/library_part_integration.py.
Uses a generated clip and an isolated MediaMTX, like library_integration.py. Checks: a part
(start 10 s, end 20 s) is cued at its start, plays from there and completes at its end; a whole
file seeks to 30 s and back by 20 s with master's timestamps never going backwards and the same
publisher throughout.
"""
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roku_stream.config import LibraryConfig, LibraryRoot, MasterConfig, MasterLowConfig, TvThingConfig
from roku_stream.master_worker import MasterWorker, MasterClient, control_socket
from roku_stream.publication import LocalMediaMtx
from tests.library_integration import clip, wait_for


def main():
    report = {"ok": False, "phases": []}
    executable = Path("vendor/mediamtx/1.21.0/mediamtx").resolve()
    with tempfile.TemporaryDirectory(prefix="vv-part-gate-") as directory:
        root = Path(directory)
        media = root / "media"
        (media / "Show").mkdir(parents=True)
        clip(media / "Show" / "long.mp4", 45, "green", 660)
        (root / "output").mkdir()
        with LocalMediaMtx(executable, root / "output") as output:
            config = SimpleNamespace(
                master=MasterConfig(enabled=True, socket_path=root / "master.sock", rtsp_url=output.rtsp_url,
                                    status_url=output.api_url + "paths/get/" + output.path,
                                    width=320, height=180, fps=10, bitrate=256, off_air_radio_info_url=None,
                                    # x264, and no low rendition: the default low one publishes to
                                    # production's MediaMTX (rtsp://127.0.0.1:18554/master_low).
                                    encoder="x264", low=MasterLowConfig(encoder="off")),
                tv_thing=TvThingConfig(enabled=False), library=LibraryConfig(True, (LibraryRoot("gate", "Gate", media),)))
            worker = MasterWorker(config)
            client = MasterClient(config.master)
            publishers = set()

            def observe():
                status = client.request()
                assert not any(t.get("backwards") for t in (status.get("tracks") or {}).values()), status
                return status

            def phase(value):
                print("phase:", json.dumps(value), file=sys.stderr, flush=True)
                report["phases"].append(value)

            with control_socket(worker):
                thread = threading.Thread(target=worker.run, daemon=True)
                thread.start()
                try:
                    wait_for(lambda: observe().get("can_prepare"), what="publisher")
                    publishers.add(worker.publisher_id)

                    def operation(action, body):
                        op = client.request(action, body)
                        return wait_for(lambda: (lambda s: s if (s.get("operation") or {}).get("id") == op["id"]
                                                 and s["operation"]["state"] != "pending" else None)(observe()),
                                        what=action)

                    file = {"source_id": "library", "channel_id": "gate/Show/long.mp4"}
                    state = operation("prepare", {**file, "start": 10, "end": 20})
                    assert state["operation"]["state"] == "succeeded", state
                    time.sleep(1)
                    cued = observe()["prepared"]
                    assert 9.5 <= cued["media"]["position_seconds"] < 10.5, cued
                    assert (cued["media"]["start_seconds"], cued["media"]["end_seconds"]) == (10.0, 20.0), cued
                    assert cued["media"]["duration_seconds"] == 20.0 and cued["media"]["file_seconds"] > 40, cued
                    phase({"phase": "part cued", "media": cued["media"]})
                    began = time.monotonic()
                    state = operation("take", {"prepared_id": cued["id"]})
                    assert state["on_air"]["media"]["position_seconds"] < 11.5, state
                    state = wait_for(lambda: (lambda s: s if s.get("state") == "fallback" and not s.get("on_air") else None)(observe()),
                                     timeout=25, what="the part's end")
                    took = time.monotonic() - began
                    assert state["last_completed"]["input_id"] == cued["id"], state
                    assert 8 < took < 14, took
                    phase({"phase": "part completed at its end", "seconds_on_air": round(took, 1)})

                    state = operation("prepare", file)
                    state = operation("take", {"prepared_id": state["prepared"]["id"]})
                    time.sleep(2)
                    assert client.request("seek", {"seconds": 30}) == {"accepted": True}
                    state = wait_for(lambda: (lambda s: s if (s["on_air"]["media"]["position_seconds"] or 0) >= 30 else None)(observe()),
                                     timeout=5, what="the seek to 30 s")
                    phase({"phase": "seek to 30 s", "media": state["on_air"]["media"]})
                    time.sleep(2)
                    assert client.request("seek", {"by": -20}) == {"accepted": True}
                    state = wait_for(lambda: (lambda s: s if (s["on_air"]["media"]["position_seconds"] or 99) < 20 else None)(observe()),
                                     timeout=5, what="the seek back by 20 s")
                    phase({"phase": "seek back 20 s", "media": state["on_air"]["media"]})
                    time.sleep(3)
                    state = observe()
                    assert state["state"] == "live" and 13 < state["on_air"]["media"]["position_seconds"] < 20, state
                    assert worker.output.healthy()
                    phase({"phase": "plays on after the seeks", "media": state["on_air"]["media"]})
                    operation("fallback", {})
                    publishers.add(worker.publisher_id)
                    assert len(publishers) == 1, publishers
                    report["publisher_unchanged"] = True
                    report["ok"] = True
                finally:
                    worker.stopping.set()
                    thread.join(timeout=20)
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
