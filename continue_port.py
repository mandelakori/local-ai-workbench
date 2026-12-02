"""Keep the existing Continue localhost completion address on the same CPU model."""

from contextlib import contextmanager
import logging
import select
import socket
from socketserver import BaseRequestHandler, ThreadingTCPServer
import threading


class CompletionConnection(BaseRequestHandler):
    def handle(self):
        try:
            with socket.create_connection(('127.0.0.1', self.server.target_port), timeout=3) as target:
                self.request.settimeout(15)
                target.settimeout(15)
                peers = {self.request: target, target: self.request}
                while peers:
                    readable, _, _ = select.select(list(peers), [], [], 30)
                    if not readable:
                        return
                    for source in readable:
                        destination = peers[source]
                        data = source.recv(65536)
                        if data:
                            destination.sendall(data)
                        else:
                            del peers[source]
                            destination.shutdown(socket.SHUT_WR)
        except OSError:
            return


class CompletionPort(ThreadingTCPServer):
    daemon_threads = True

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


@contextmanager
def continue_port(enabled, target_port):
    """Forward the old OpenAI-compatible port without loading a second model."""
    server = None
    if enabled and target_port != 8081:
        log = logging.getLogger('manager')
        try:
            server = CompletionPort(('127.0.0.1', 8081), CompletionConnection)
        except OSError as exc:
            log.warning('Continue port 8081 could not be opened. Existing listeners were preserved: %s', exc)
        else:
            server.target_port = target_port
            threading.Thread(target=server.serve_forever, daemon=True).start()
            log.info('Continue OpenAI autocomplete compatibility port 8081 -> %s', target_port)
    try:
        yield
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
