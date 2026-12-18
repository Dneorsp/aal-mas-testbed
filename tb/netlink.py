"""TCP link emulator: forwards a local port to a target adding one-way delay and jitter,
and can be partitioned (link down) by creating a flag file.

Used to emulate (a) the LAN link edge->core and (b) the WAN link home->cloud.
Order of bytes is preserved per direction (FIFO with due times).

usage: python -m tb.netlink --listen 2883 --target 1883 --delay-ms 20 --jitter-ms 5 \
           --down-flag /tmp/link.down
"""
import argparse
import asyncio
import os
import random
import time


class Link:
    def __init__(self, delay_ms, jitter_ms, down_flag):
        self.forced_down = False  # set through the control port (multi-machine experiment P2)
        self.delay = delay_ms / 1000.0
        self.jitter = jitter_ms / 1000.0
        self.down_flag = down_flag
        self.conns = set()

    def is_down(self):
        return self.forced_down or (bool(self.down_flag) and os.path.exists(self.down_flag))

    async def control(self, reader, writer):
        """Control port: a line 'down' cuts the link, 'up' restores it, 'state' reports it."""
        try:
            cmd = (await reader.readline()).decode().strip().lower()
            if cmd == "down":
                self.forced_down = True
            elif cmd == "up":
                self.forced_down = False
            writer.write(("down" if self.is_down() else "up").encode() + b"\n")
            await writer.drain()
        finally:
            writer.close()

    def sample_delay(self):
        if self.jitter <= 0:
            return self.delay
        return max(0.0, random.gauss(self.delay, self.jitter))

    async def pipe(self, reader, writer):
        queue = asyncio.Queue()
        last_due = 0.0

        async def sender():
            while True:
                due, data = await queue.get()
                if data is None:
                    break
                wait = due - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                writer.write(data)
                await writer.drain()

        task = asyncio.create_task(sender())
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                # keep FIFO: a later chunk is never delivered before an earlier one
                due = max(time.monotonic() + self.sample_delay(), last_due)
                last_due = due
                queue.put_nowait((due, data))
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            queue.put_nowait((0, None))
            try:
                await asyncio.wait_for(task, timeout=self.delay * 4 + 1)
            except Exception:
                task.cancel()
            try:
                writer.close()
            except Exception:
                pass

    async def handle(self, creader, cwriter, host, port):
        if self.is_down():
            cwriter.close()
            return
        try:
            sreader, swriter = await asyncio.open_connection(host, port)
        except OSError:
            cwriter.close()
            return
        pair = (cwriter, swriter)
        self.conns.add(pair)
        try:
            await asyncio.gather(self.pipe(creader, swriter), self.pipe(sreader, cwriter))
        finally:
            self.conns.discard(pair)

    async def watchdog(self):
        """When the link goes down, cut every open connection (abrupt loss)."""
        while True:
            if self.is_down():
                for cw, sw in list(self.conns):
                    for w in (cw, sw):
                        try:
                            w.transport.abort()
                        except Exception:
                            pass
                self.conns.clear()
            await asyncio.sleep(0.05)


async def main(args):
    link = Link(args.delay_ms, args.jitter_ms, args.down_flag)
    server = await asyncio.start_server(
        lambda r, w: link.handle(r, w, args.target_host, args.target),
        args.bind, args.listen)
    if args.ctl_port:
        await asyncio.start_server(link.control, args.bind, args.ctl_port)
    asyncio.create_task(link.watchdog())
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--listen", type=int, required=True)
    p.add_argument("--target", type=int, required=True)
    p.add_argument("--target-host", default="127.0.0.1")
    p.add_argument("--delay-ms", type=float, default=0.0)
    p.add_argument("--jitter-ms", type=float, default=0.0)
    p.add_argument("--down-flag", default="")
    p.add_argument("--bind", default="127.0.0.1", help="0.0.0.0 to accept connections from other machines")
    p.add_argument("--ctl-port", type=int, default=0, help="TCP control port (down/up/state)")
    asyncio.run(main(p.parse_args()))
