from libsonic import (Connection as libsoniConn, API_VERSION as libsonicApiVersion)
from base64 import b64decode
from _config import cfg
import http.client, ssl, threading, urllib.request, urllib.error

class KeepAlive(urllib.request.AbstractHTTPHandler):
	'''
	reuses open connections to the server: urllib opens one per request, with a TLS handshake (~0.2-0.4 s each).
	shared by all threads; a connection is free again once its last response was read in full.
	MAX are kept, more run as one-off connections. a connection gone stale while idle is retried once.
	no proxy support (urllib would use one from the environment)
	'''
	MAX = 8

	def __init__(self):
		super().__init__()
		self.lock, self.pool, self.ctx = threading.Lock(), [], ssl.create_default_context()

	def _take(self, key, timeout):
		''' a free connection for key, marked busy: (entry, reused) '''
		with self.lock:
			for e in self.pool:
				if e[0] == key and (e[2] is None or (e[2] != 'busy' and e[2].isclosed())):
					e[2] = 'busy'
					return e, True
			scheme, host = key
			conn = http.client.HTTPSConnection(host, timeout=timeout, context=self.ctx) if scheme == 'https' \
				else http.client.HTTPConnection(host, timeout=timeout)
			e = [key, conn, 'busy']
			if len(self.pool) < self.MAX: self.pool.append(e)
			return e, False

	def _open(self, req, scheme):
		# headers as urllib sends them, minus its "Connection: close"
		headers = dict(req.unredirected_hdrs)
		headers.update((k, v) for k, v in req.headers.items() if k not in headers)
		headers = {k.title(): v for k, v in headers.items()}
		e, reused = self._take((scheme, req.host), req.timeout)
		conn = e[1]
		def send():
			conn.request(req.get_method(), req.selector, req.data, headers)
			return conn.getresponse()
		try:
			try:
				r = send()
			except (ConnectionError, http.client.HTTPException):
				if not reused: raise
				conn.close() # closed by the server while idle: once more, on a new connection
				r = send()
		except BaseException as err:
			conn.close()
			e[2] = None
			if isinstance(err, OSError): raise urllib.error.URLError(err)
			raise
		e[2] = r
		r.url, r.msg = req.get_full_url(), r.reason # as urllib
		return r

	def http_open(self, req): return self._open(req, 'http')
	def https_open(self, req): return self._open(req, 'https')
	http_request = https_request = urllib.request.AbstractHTTPHandler.do_request_

def keepAliveOpener():
	o = urllib.request.OpenerDirector()
	for h in (KeepAlive(), urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPRedirectHandler(), urllib.request.HTTPErrorProcessor()):
		o.add_handler(h)
	return o

class LibSoniConn:
	def __init__(self):
		self._conn = None

	@property
	def conn(self):
		if not self._conn:
			self._conn = libsoniConn(cfg.server['subsonic']['url'],
				cfg.server['subsonic']['user'], b64decode(cfg.server['subsonic']['pswd']).decode("utf-8"),
				port=cfg.server['subsonic']['port'], appName='foosonic', legacyAuth=cfg.server['subsonic']['legacyAuth'],
				apiVersion=libsonicApiVersion if not cfg.server['subsonic']['apiVersion'] else cfg.server['subsonic']['apiVersion']
			)
			self._conn._opener = keepAliveOpener()
		return self._conn