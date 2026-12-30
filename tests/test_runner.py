import json

from skrg_eta.ingestion.runner import Batcher
from skrg_eta.ingestion.sinks import LocalSink


class FailingSink:
    def __init__(self):
        self.calls = 0

    def write(self, relpath, data):
        self.calls += 1
        raise OSError("network down")


def test_batcher_writes_one_file_per_source(tmp_path):
    b = Batcher(LocalSink(str(tmp_path)), flush_every_s=0)
    b.add("metar", [{"icaoId": "SKRG"}], 1.0)
    b.add("readsb", {"ac": []}, 2.0)
    b.add("readsb", {"ac": []}, 3.0)
    b.flush()

    files = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*.jsonl"))
    assert [f.parts[0] for f in files] == ["metar", "readsb"]
    assert not list(tmp_path.rglob("*.tmp"))
    lines = (tmp_path / files[1]).read_text().splitlines()
    assert [json.loads(line)["fetched_at"] for line in lines] == [2.0, 3.0]
    assert b.pending() == 0


def test_batcher_keeps_buffer_on_failure():
    sink = FailingSink()
    b = Batcher(sink, flush_every_s=0)
    b.add("metar", [], 1.0)
    b.flush()
    assert b.pending() == 1 and sink.calls == 1
