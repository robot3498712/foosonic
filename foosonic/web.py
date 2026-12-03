from foosonic import connection

class Server():
	def __init__(self, state, qout, qin, evParent):
		import json, logging, click, threading
		from io import BytesIO
		from flask import Flask, send_file, request, render_template
		from flask_compress import Compress

		self.state, self.connector = state, connection.LibSoniConn()
		self.qout, self.qin, self.evParent = qout, qin, evParent
		self.BytesIO, self.json = BytesIO, json
		self.send_file, self.request, self.render_template = send_file, request, render_template
		# one request/reply exchange with the main thread at a time;
		# replies of timed out requests are counted and discarded later
		self.lock, self.stale = threading.Lock(), 0

		app = Flask(__name__)
		Compress(app)

		app.route('/coverart/<id>')(self._coverart)
		app.route('/coverart/<size>/<id>')(self._coverart)
		app.route('/open/<id>')(self._open)
		app.route('/add/<client>/<mode>', methods=['POST'])(self._add)
		app.route('/')(self._index)

		log = logging.getLogger('werkzeug')
		log.disabled = True
		click.echo = self._echo
		click.secho = self._secho

		app.run(debug=False, port=self.state.server['web']['port'], host=self.state.server['web']['listen'])

	@staticmethod
	def _secho(text=None, file=None, nl=None, err=None, color=None, **styles): pass
	@staticmethod
	def _echo(text=None, file=None, nl=None, err=None, color=None, **styles): pass

	def _ask(self, msg, timeout=30):
		'''send msg to the main thread and wait for its reply; returns (ok, reply)'''
		with self.lock:
			# drop replies that arrived after their request timed out
			while self.stale:
				try: _ = self.qin.get(timeout=timeout)
				except Exception: return False, None
				self.stale -= 1
			self.qout.put(msg)
			self.evParent.set()
			try: return True, self.qin.get(timeout=timeout)
			except Exception:
				self.stale += 1
				return False, None

	def _coverart(self, id, size=None):
		data, mimetype = None, 'image/jpeg'
		try:
			r = self.connector.conn.getCoverArt(id, size=size)
			data = r.read()
			mimetype = r.info().get_content_type() or mimetype
		except: pass
		if data:
			return self.send_file(
				self.BytesIO(data),
				mimetype=mimetype,
				download_name=id,
				max_age=604800)
		# placeholder must not be cached, so the cover is tried again later
		r = self.send_file(
			'./static/lazyload.png',
			mimetype='image/png',
			download_name='lazyload.png',
			max_age=0)
		r.headers['Cache-Control'] = 'no-store'
		return r

	def _open(self, id):
		ok, found = self._ask(f"\x02\0{id}", timeout=10)
		if not ok: return 'timeout', 504
		if not found: return 'album directory not found', 404
		return 'OK'

	def _add(self, client, mode):
		ids = self.request.form.get('ids', '')
		if not ids: return 'no ids', 400
		ok, _ = self._ask(f"\x20\0{client}\0{mode}\0{ids}")
		if not ok: return 'timeout', 504
		return 'OK'

	def _index(self):
		ok, choices = self._ask("\x30")
		if not ok or choices is None: return 'busy, try again', 503
		d = []
		for choice in choices:
			try:
				if not choice.value: raise ValueError
				d.append([choice.value, choice.name])
			except: pass
		# list of [id, name] keeps the order; escape to be safe inside <script>
		data = self.json.dumps(d).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
		return self.render_template('index.html', data=data)
# end Server()

# define
def app(): pass

def run(qout, qin, evParent, evChild):
	try: 
		evChild.wait()
	except KeyboardInterrupt:
		return

	_ = qin.get()
	serve_forever = Server(qin.get(), qout, qin, evParent)

	qout.put("\x00")
	evParent.set()
