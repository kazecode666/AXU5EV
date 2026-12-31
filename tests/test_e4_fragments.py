"""One request per connection. Drive the production deadline with controlled recv boundaries."""
import json
import unittest
from unittest.mock import patch

from scripts.motor_control_studio.worker import ObservedClient


class Fragments(unittest.TestCase):
    def exercise(self, total, chunks, error=None):
        prefix = b'{"id":9802,"data":"'
        line = prefix + b"x"*(total-len(prefix)-3) + b'"}\n'
        now, sends, offset = 0., [], 0
        sock = self

        def receive(limit):
            nonlocal now, offset
            delay, size = next(parts)
            if delay > sock.remaining:
                now += sock.remaining
                raise TimeoutError("timed out")
            now += delay
            assert size <= limit
            start = offset
            offset += size
            return line[start:offset]

        parts = iter(chunks)
        with patch("socket.create_connection") as create, patch("time.monotonic", lambda: now), \
                patch("scripts.motor_control_studio.worker.monotonic", lambda: now):
            create.return_value.settimeout.side_effect = lambda t: setattr(sock, "remaining", t)
            create.return_value.sendall.side_effect = sends.append
            create.return_value.recv.side_effect = receive
            client = ObservedClient("127.0.0.1", timeout=.35)
            client._reply_size, client._request_id = 12288, 9801
            rows = []
            client.publish = lambda topic, row: rows.append(row)
            if error:
                with self.assertRaises(error):
                    client.request("drive-heartbeat")
                create.return_value.close.assert_called_once()
            else:
                self.assertEqual(client.request("drive-heartbeat"), json.loads(line))
            row, = rows
            self.assertEqual(sends, [b"9802 drive-heartbeat\n"])
            self.assertEqual(row["rx_bytes"], offset)
            self.assertEqual(row["first_byte"] is None, not offset)
            self.assertEqual(bool(row["error"]), bool(error))
            if error is TimeoutError:
                self.assertAlmostEqual(now, .35)
                self.assertIsNone(row["received"])
            if "rx_reads" in row:
                self.assertEqual(row["rx_reads"], sum(1 for t,n in chunks if n and t < .35))
                self.assertEqual(row["last_byte"] is None, not offset)
            print(total, offset, round(now*1000, 3), row.get("rx_reads"), row["error"] or "OK")

    def test_stream(self):
        self.exercise(2726, [(.001,1460),(.001,1266)])
        self.exercise(2726, [(.001,1460),(.34,1266)])
        self.exercise(2726, [(.001,1460),(.5,1266)], TimeoutError)
        self.exercise(2726, [(.5,2726)], TimeoutError)
        self.exercise(2726, [(.001,1460),(.001,0)], ConnectionError)
        self.exercise(2726, [(.1,500)]*3+[(.5,1)], TimeoutError)
        for n in (840, 6022, 12288):
            self.exercise(n, [(0,1),(.001,12),(.001,n-14),(.001,1)])
        self.exercise(12289, [(.001,12288)], ConnectionError)
