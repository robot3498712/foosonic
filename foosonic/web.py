from foosonic import connection

class Server():
	def __init__(self, state, qout, qin, evParent):
		import json, logging, click, threading
		from io import BytesIO
		from flask import Flask, send_file, request, render_template, jsonify
		from flask_compress import Compress

		self.state, self.connector = state, connection.LibSoniConn()
		self.qout, self.qin, self.evParent = qout, qin, evParent
		self.BytesIO, self.json = BytesIO, json
		self.send_file, self.request, self.render_template, self.jsonify = send_file, request, render_template, jsonify
		# one request/reply exchange with the main thread at a time;
		# replies of timed out requests are counted and discarded later
		self.lock, self.stale = threading.Lock(), 0

		app = Flask(__name__)
		Compress(app)

		app.route('/coverart/<id>')(self._coverart)
		app.route('/coverart/<size>/<id>')(self._coverart)
		app.route('/open/<id>')(self._open)
		app.route('/album-details/<id>')(self._albumDetails)
		app.route('/add/<client>/<mode>', methods=['POST'])(self._add)
		app.route('/')(self._index)
		app.route('/s/<int:sid>')(self._session)
		app.route('/sessions')(self._sessions)
		app.route('/sessions', methods=['POST'])(self._sessNew)
		app.route('/sessions/<int:sid>/<op>', methods=['POST'])(self._sessOp)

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

	def _albumDetails(self, id):
		ok, details = self._ask(f"\x03\0{id}", timeout=10)
		if not ok: return 'timeout', 504
		if not isinstance(details, dict): return 'album details unavailable', 502
		return self.jsonify(details)

	def _add(self, client, mode):
		items = self.request.form.get('items')
		if not items: return 'no albums', 400
		ok, result = self._ask(f"\x20\0{client}\0{mode}\0{items}")
		if not ok: return 'timeout', 504
		if not result or 'error' in result: return (result or {}).get('error', 'add failed'), 500
		return self.jsonify(result)

	def _index(self):
		ok, choices = self._ask("\x30")
		if not ok or choices is None: return 'busy, try again', 503
		return self._page(choices)

	def _js(self, v):
		# escaped to be safe inside <script>
		return self.json.dumps(v).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')

	def _page(self, choices, session=None):
		# list of [id, name, kind] keeps the order; kind 'k' / 's': keyword matches / songs (after their separator), else 'a'
		d, kind = [], 'a'
		for choice in choices:
			value = getattr(choice, 'value', None)
			if not value:
				kind = choice.get('kind', 's')
				continue
			d.append([value, choice.name, kind])
		# the starlog's ids, to show their stars
		r, err = self._sess({'op': 'starred'})
		starred = r['ids'] if r else []
		return self.render_template('index.html', data=self._js(d), session=self._js(session), starred=self._js(starred),
			popin=self.state.server['web'].get('popin', True))

	# --- sessions: handled by the main process (foosonic.webSess)

	def _sess(self, req):
		''' returns (reply dict, None) or (None, error response) '''
		ok, r = self._ask("\x40\0" + self.json.dumps(req), timeout=10)
		if not ok: return None, ('timeout', 504)
		if not isinstance(r, dict): return None, ('bad reply', 500)
		if 'error' in r: return None, (r['error'], r.get('status', 400))
		return r, None

	def _body(self):
		b = self.request.get_json(silent=True)
		return b if isinstance(b, dict) else {}

	def _session(self, sid):
		r, err = self._sess({'op': 'get', 'id': sid})
		if err: return err
		choices = r.pop('choices')
		return self._page(choices, session=r)

	def _sessions(self):
		r, err = self._sess({'op': 'list'})
		return err or self.jsonify(r)

	def _sessNew(self):
		b = self._body()
		r, err = self._sess({'op': 'new', 'name': b.get('name'), 'items': b.get('items')})
		return err or self.jsonify(r)

	def _sessOp(self, sid, op):
		if op not in ('add', 'remove', 'rename', 'delete'): return 'not found', 404
		b = self._body()
		r, err = self._sess({'op': op, 'id': sid, 'name': b.get('name'), 'items': b.get('items'), 'ids': b.get('ids')})
		return err or self.jsonify(r)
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
