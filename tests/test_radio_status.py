import asyncio
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKEND = ROOT / "src" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import server


def _server_with_messages():
    s = server.SDRServer()
    sent = []
    s._broadcast = lambda msg, audio=False: sent.append(json.loads(msg))
    return s, sent


def _start(s):
    asyncio.run(s.handle_message(None, json.dumps({"type": "START_STREAM"})))


def test_start_stream_is_refused_without_a_radio():
    s, sent = _server_with_messages()
    _start(s)
    assert s.streaming is False
    assert sent == [{"type": "STREAM_STATE", "streaming": False}]


def test_start_stream_works_with_a_radio():
    s, sent = _server_with_messages()
    s.rtl.connected = True
    _start(s)
    assert s.streaming is True
    assert sent == [{"type": "STREAM_STATE", "streaming": True}]


class _Writer:
    def __init__(self, closing):
        self.closing = closing

    def is_closing(self):
        return self.closing


def _run_reader_until_eof(s, closing):
    async def run():
        s.rtl.reader = asyncio.StreamReader()
        s.rtl.reader.feed_eof()
        s.rtl.writer = _Writer(closing)
        s.rtl.connected = True
        s.streaming = True
        task = asyncio.create_task(s.reader_loop())
        await asyncio.sleep(0.02)
        s.running = False
        await task

    asyncio.run(run())


def test_lost_radio_stops_stream_and_notifies_clients():
    s, sent = _server_with_messages()
    _run_reader_until_eof(s, closing=False)
    assert s.rtl.connected is False
    assert s.streaming is False
    assert [m["type"] for m in sent] == ["STREAM_STATE", "CONNECTION_CHANGED"]
    assert sent[0]["streaming"] is False
    assert sent[1]["connected"] is False
    assert sent[1]["reason"] == "connection lost"


def test_requested_disconnect_is_not_reported_as_lost():
    s, sent = _server_with_messages()
    _run_reader_until_eof(s, closing=True)
    assert sent == []
