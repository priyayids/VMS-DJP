#!/usr/bin/env python3
"""Replay vendor USB traffic captured from the Windows driver against the D600 Plus (07b3:1808).

extract: pull the vendor control + bulk transfers of one device in a time window out of a usbmon pcap
    python3 -I tools/replay.py extract captures/session1.pcap 7 02:10:29.95 02:10:36 > ops/scan.jsonl
run: play op files in order (WAIT_PAPER = block until a card is inserted), append bulk-IN data to a raw file
    sudo .venv/bin/python tools/replay.py run ops/init.jsonl WAIT_PAPER ops/prefeed.jsonl ops/scan.jsonl -o out/scan.raw

Only captured writes are replayed (never invented ones). Original inter-op timing is kept,
because the driver waits for the motor between some writes.
"""
import json
import struct
import sys
import time
from datetime import datetime

HDR = struct.Struct("<QcBBBHccqiiII8siiII")  # usbmon mmapped header, same as usbtrace.py


def extract(pcap, dev, t0, t1):
    pending = {}
    with open(pcap, "rb") as f:
        f.read(24)
        while rec := f.read(16):
            pkt = f.read(struct.unpack("<IIII", rec)[2])
            uid, typ, xt, ep, dn, _, _, _, sec, usec, status, length, cap, setup, *_ = HDR.unpack_from(pkt)
            if dn != dev or xt not in (2, 3):
                continue
            ts = datetime.fromtimestamp(sec)
            hms = ts.strftime("%H:%M:%S") + f".{usec:06d}"
            data = pkt[64 : 64 + cap]
            if typ == b"S":
                if not (t0 <= hms < t1):
                    continue
                if xt == 2:
                    rt, rq, v, i, n = struct.unpack("<BBHHH", setup)
                    if rt & 0x60 != 0x40:  # vendor requests only; skip standard descriptor traffic
                        continue
                    op = {"k": "c", "rt": rt, "rq": rq, "v": v, "i": i}
                    op.update({"n": n} if rt & 0x80 else {"d": data.hex()})
                else:
                    op = {"k": "b", "ep": ep}
                    op.update({"n": length} if ep & 0x80 else {"d": data.hex()})
                op["t"] = sec + usec / 1e6
                pending[uid] = op
            elif typ == b"C" and uid in pending:
                op = pending.pop(uid)
                if op.get("rt", 0) & 0x80:
                    op["r"] = data.hex()  # recorded response, for divergence logging
                if status:
                    op["status"] = status
                print(json.dumps(op))


WAIT_PAPER = "WAIT_PAPER"  # pseudo op-file: block until a card is detected


def read_reg(dev, reg):
    b = dev.ctrl_transfer(0xC0, 0x04, 0x018E if reg > 0xFF else 0x008E, 0x22 | ((reg & 0xFF) << 8), 2)
    assert b[1] == 0x55, f"bad register-read ack {bytes(b).hex()}"
    return b[0]


def run(files, out, card_timeout=None):
    """Returns number of bulk-IN bytes. Raises LookupError (no scanner), TimeoutError (no card), usb.core.USBError."""
    import usb.core

    dev = usb.core.find(idVendor=0x07B3, idProduct=0x1808)
    if dev is None:
        raise LookupError("scanner not on USB")
    dev.set_configuration()
    ops = [json.loads(line) for fn in files if fn != WAIT_PAPER for line in open(fn)]
    diverged = total_in = 0
    with open(out, "wb") as raw:
        for fn in files:
            if fn == WAIT_PAPER:
                print("waiting for card in the slot...", flush=True)
                deadline = card_timeout and time.monotonic() + card_timeout
                while read_reg(dev, 0x101) & 0x08:  # bit 3 clears when the paper sensor sees a card
                    if deadline and time.monotonic() > deadline:
                        raise TimeoutError("no card inserted")
                    time.sleep(0.1)
                time.sleep(0.5)  # same settle delay the driver used before its pre-feed
                continue
            seq = [json.loads(line) for line in open(fn)]
            start, t_first = time.monotonic(), seq[0]["t"]
            for op in seq:
                # keep at least the original spacing (we may already be slower due to blocking reads)
                delay = (op["t"] - t_first) - (time.monotonic() - start)
                if delay > 0:
                    time.sleep(delay)
                if op.get("status"):
                    continue  # failed/cancelled in the original run (e.g. aborted URB), don't repeat
                if op["k"] == "c":
                    if "n" in op:
                        got = bytes(dev.ctrl_transfer(op["rt"], op["rq"], op["v"], op["i"], op["n"]))
                        if got.hex() != op.get("r"):
                            diverged += 1
                    else:
                        dev.ctrl_transfer(op["rt"], op["rq"], op["v"], op["i"], bytes.fromhex(op["d"]))
                elif "n" in op:
                    got = bytes(dev.read(op["ep"], op["n"], timeout=10000))
                    raw.write(got)
                    total_in += len(got)
                else:
                    dev.write(op["ep"], bytes.fromhex(op["d"]), timeout=10000)
    print(f"ops={len(ops)} bulk_in_bytes={total_in} reads_differing_from_capture={diverged} -> {out}")
    return total_in


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5])
    elif sys.argv[1] == "run":
        args = sys.argv[2:]
        out = args[args.index("-o") + 1]
        run([a for a in args if a not in ("-o", out)], out)
