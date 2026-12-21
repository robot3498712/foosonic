from threading import Thread, Timer

'''
https://tedboy.github.io/flask/_modules/werkzeug/serving.html
https://github.com/colour-science/flask-compress
https://stackoverflow.com/a/45017691
https://stackoverflow.com/questions/14888799/disable-console-messages-in-flask-server
'''
class Server(Thread):
	def __init__(self, s, m3ufile):
		Thread.__init__(self)
		import logging, click
		from flask import Flask, send_file, after_this_request
		from werkzeug.serving import make_server

		self.m3ufile = m3ufile
		self.fetched = False
		self.error = None
		self.after_this_request, self.send_file = after_this_request, send_file

		app = Flask(__name__)
		app.route('/cache/playlist.m3u8')(self._serve)

		# compression disabled: foobar2000 (2.1.4) sends no Accept-Encoding and does not decode a gzip playlist sent anyway.
		# should a client support it: config must be set before Compress() reads it, and send_file streams, which excludes gzip by default
		# from flask_compress import Compress
		# app.config['COMPRESS_MIMETYPES'] = ['application/mpegurl']
		# app.config['COMPRESS_ALGORITHM_STREAMING'] = ['gzip', 'deflate']
		# Compress(app)
		self.server = make_server(host=s['remote']['listen'], port=s['remote']['port'], app=app)
		self.ctx = app.app_context()
		self.ctx.push()

		log = logging.getLogger('werkzeug')
		log.disabled = True
		click.echo = self._echo
		click.secho = self._secho

	def _secho(self, text, file=None, nl=None, err=None, color=None, **styles): pass
	def _echo(self, text, file=None, nl=None, err=None, color=None, **styles): pass

	def _serve(self):
		@self.after_this_request
		def shutdown(response):
			self.fetched = response.status_code in (200, 206)
			Thread(target=self.server.shutdown).start()
			return response

		return self.send_file(
			self.m3ufile,
			as_attachment=True,
			mimetype='application/mpegurl; charset=utf-8'
		)

	def run(self):
		self.server.serve_forever()

	def shutdown(self): self.server.shutdown()
# end Server()

def _request(s, server):
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	from urllib.parse import urlencode
	from base64 import b64decode, b64encode
	try:
		c = s['foo_httpcontrol']
		auth = b64encode(f"{c['user']}:{b64decode(c['pswd']).decode('utf-8')}".encode('latin1')).decode('ascii')
		query = urlencode({
			'cmd': 'CmdLine',
			'param1': f"/add http://{s['remote']['ip']}:{s['remote']['port']}/cache/playlist.m3u8",
		})
		req = Request(f"{c['url']}{'&' if '?' in c['url'] else '?'}{query}", headers={'Authorization': f"Basic {auth}"})
		with urlopen(req, timeout=3): pass
	except HTTPError as e:
		# HTTP control may still have queued the command. Allow the fetch until the deadline.
		server.error = f"Remote foobar returned HTTP {e.code}"
	except Exception:
		server.error = "Remote foobar unreachable"
		server.shutdown()

def run(s, m3ufile):
	server = Server(s, m3ufile)
	server.start()
	deadline = Timer(15, server.shutdown)
	deadline.start()
	Thread(target=_request, args=[s, server], daemon=True).start()
	try:
		server.join()
	finally:
		deadline.cancel()
		server.server.server_close()
	if not server.fetched:
		error = server.error or "Remote foobar did not fetch the playlist in time"
		print(error)
		return error
