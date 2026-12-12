# Static server for ../frontend (python's http.server, with a bigger listen backlog so parallel browsers don't get resets).
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

ThreadingHTTPServer.request_queue_size = 256
ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), partial(Quiet, directory='../frontend')).serve_forever()
