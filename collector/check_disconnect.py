"""Exercise the failure path by closing the actual serial handle mid-record."""
import argparse
from hashlib import sha256
import json

from collect import acquire, connect, metadata
from protocol import ROOT, require


class Interrupted:
    def __init__(self, port):
        self.dev = connect(port)
        self.received = bytearray()

    def read(self, n):
        data = self.dev.read(n)
        self.received.extend(data)
        if self.received.endswith(b'TML3 {"kind":"sample","seq":2,'):
            self.close()
        return data

    def write(self, data):
        return self.dev.write(data)

    def close(self):
        self.dev.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    args = parser.parse_args()
    exp = "load-003-disconnect"
    meta = metadata(args.port, exp, None)
    meta["fault"] = "host closes serial port during sample 2"
    devices = []

    def open_test():
        devices.append(Interrupted(args.port))
        return devices[-1]

    folder = acquire(open_test, ROOT/"data/raw"/exp, meta)
    saved = json.loads((folder/"manifest.json").read_bytes())
    raw = (folder/"serial.log").read_bytes()
    print(folder, saved["reason"])
    require(saved["status"] == "failed" and saved["sha256"] == sha256(raw).hexdigest(),
            "failure or checksum not recorded")
    require(raw.endswith(b'"seq":2,') and raw == devices[0].received, "unexpected interruption")
