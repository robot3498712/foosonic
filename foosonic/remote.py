from threading import Thread

server = None

'''
https://tedboy.github.io/flask/_modules/werkzeug/serving.html
https://github.com/colour-science/flask-compress
https://stackoverflow.com/a/45017691
https://stackoverflow.com/questions/14888799/disable-console-messages-in-flask-server
'''
class Server(Thread):
	def __init__(self, state, e):
		Thread.__init__(self)
		import logging, click
		from flask import Flask, send_file, after_this_request
		from werkzeug.serving import make_server

		self.state, self.e = state, e
		self.after_this_request, self.send_file = after_this_request, send_file

		app = Flask(__name__)
		app.route('/cache/playlist.m3u8')(self._serve)

		# compression disabled: foobar2000 (2.1.4) sends no Accept-Encoding and does not decode a gzip playlist sent anyway.
		# should a client support it: config must be set before Compress() reads it, and send_file streams, which excludes gzip by default
		# from flask_compress import Compress
		# app.config['COMPRESS_MIMETYPES'] = ['application/mpegurl']
		# app.config['COMPRESS_ALGORITHM_STREAMING'] = ['gzip', 'deflate']
		# Compress(app)
		self.server = make_server(host=state.server['remote']['listen'], port=state.server['remote']['port'], app=app)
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
			Thread(target=self.server.shutdown).start()
			return response

		return self.send_file(
			self.state.serve,
			as_attachment=True,
			mimetype='application/mpegurl; charset=utf-8'
		)

	def run(self):
		self.e.set()
		self.server.serve_forever()

	def shutdown(self): self.server.shutdown()
# end Server()

def _request(s, q, e):
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	from urllib.parse import urlencode
	from base64 import b64decode, b64encode
	try:
		e.wait()    # wait for startup
		_ = q.get() # wait for playlist
	except:
		return
	try:
		c = s['foo_httpcontrol']
		auth = b64encode(f"{c['user']}:{b64decode(c['pswd']).decode('utf-8')}".encode('latin1')).decode('ascii')
		query = urlencode({
			'cmd': 'CmdLine',
			'param1': f"/add http://{s['remote']['ip']}:{s['remote']['port']}/cache/playlist.m3u8",
		})
		req = Request(f"{c['url']}{'&' if '?' in c['url'] else '?'}{query}", headers={'Authorization': f"Basic {auth}"})
		with urlopen(req, timeout=3): pass
	except HTTPError: pass # an error status as before (requests didn't raise on it): only no answer counts as failed
	except: # shut down the server gracefully
		print("adding playlist failed")
		server.shutdown()

# define
def playlist(): pass

def run(qout, qin, evParent, evChild):
	global server
	try:
		evChild.wait()
	except KeyboardInterrupt:
		return

	_ = qin.get()
	state = qin.get()

	req = Thread(target=_request, args=[state.server, qin, evChild])
	req.daemon = True
	req.start()

	server = Server(state, evChild)
	server.start()
	server.join()

	qout.put("\x00")
	evParent.set()
