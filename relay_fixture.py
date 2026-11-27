from argparse import ArgumentParser
import json
import signal
from tempfile import TemporaryDirectory
from threading import Event

from shifts.workbench import serve_shifts
from tests.fixtures import FestivalFixture, request, sample


SCREENS = {"main": "original", "side": "translation"}
SHIFT_ID = "relay-evening"


def call(festival, target, path, body=None, *, status=200, form=False):
    actual, payload = request(festival.url(target), path, body, form=form)
    if actual != status:
        raise RuntimeError(f"{target} {path}: expected {status}, got {actual}: {payload}")
    return payload


def start_desk(festival, host="127.0.0.1", port=0):
    clients = {}
    for screen in SCREENS:
        endpoint = screen + "-gate" if screen in festival.gates else screen
        clients[screen] = festival.url(endpoint)
    server = serve_shifts(festival.path / "shifts.sqlite", clients, (host, port))
    return festival.start("shifts", server)


def seed_pair(festival, host="127.0.0.1", port=0):
    festival.editor()
    revision = call(festival, "editor", "/api/revision", sample(), status=201)
    proof = call(festival, "editor", "/api/proof", {"revision_id": revision["revision_id"]}, status=201)
    bundle = call(festival, "editor", "/api/release", {"proof_id": proof["proof_id"]}, status=201)
    for screen, column in SCREENS.items():
        festival.screen(screen)
        call(festival, screen, "/api/load", {"bundle": bundle, "column": column})
        call(festival, screen, "/api/display", {
            "operation_id": screen + "-page-one", "release_id": bundle["release_id"], "page": 1,
        })
    start_desk(festival, host, port)
    shift = call(festival, "shifts", "/api/open", {
        "shift_id": SHIFT_ID, "primary": "main", "secondary": "side",
    })
    return bundle, shift


def check_pair(festival, bundle, shift):
    expected_starts = dict.fromkeys(SCREENS, 1)
    if shift["starts"] != expected_starts:
        raise RuntimeError(f"Unexpected opening: {shift}")
    observed = []
    for screen, column in SCREENS.items():
        view = call(festival, screen, "/api/frame")
        frame = view["frame"]
        receipt = call(festival, screen, f"/api/receipt?operation_id={screen}-page-one")
        if (view["screen"] != screen or view["available_pages"] != [1, 2]
                or frame["page"] != 1 or frame["column"] != column
                or frame["edition"]["digest"] != bundle["digest"]
                or [row["line"] for row in frame["rows"]] != [10, 20, 40, 90]
                or receipt["sequence"] != expected_starts[screen] or receipt["frame"] != frame):
            raise RuntimeError(f"Unexpected display or receipt on {screen}: {view}, {receipt}")
        observed.append({"screen": screen, "sequence": receipt["sequence"], "frame": frame})
    print(json.dumps({"shift_id": SHIFT_ID, "starts": shift["starts"], "screens": observed}, ensure_ascii=False))


def main():
    parser = ArgumentParser(description="河岸影展开场样例")
    parser.add_argument("mode", choices=("serve", "check"))
    parser.add_argument("--host", default="127.0.0.1", choices=("127.0.0.1",))
    parser.add_argument("--port", default=0, type=int)
    args = parser.parse_args()
    stop = Event()

    def request_stop(_signal, _frame):
        stop.set()

    if args.mode == "serve":
        signal.signal(signal.SIGINT, request_stop)
        signal.signal(signal.SIGTERM, request_stop)
    with TemporaryDirectory(prefix="festival-relay-") as directory:
        festival = FestivalFixture(directory)
        try:
            bundle, shift = seed_pair(festival, args.host, args.port)
            if args.mode == "check":
                check_pair(festival, bundle, shift)
            else:
                for target in ("shifts", *SCREENS, "editor"):
                    print(f"{target} {festival.url(target)}/", flush=True)
                stop.wait()
        finally:
            festival.stop_all()


if __name__ == "__main__":
    main()
