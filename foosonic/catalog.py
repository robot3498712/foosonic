'''
local album catalog: all albums (id, name, artist, year, genres, created), cached in cache/albums.obj

kept current on every refresh():
	- full rebuild if missing, invalidated (after --scan), older than MAX_AGE,
	  or the server's scan count changed (albums/tracks added or removed)
	- otherwise new albums are merged from the "newest" list (sorted by date added)
	- a build during a running server scan is kept, but marked stale, so the next refresh rebuilds
'''
import os, pickle
from time import time
from concurrent.futures import ThreadPoolExecutor
from foosonic.query import norm

MAX_AGE = 604800  # s (1 week), default; full rebuild when older (catches retagged albums; -ual for at once); cfg.perf['catalogDays']
PAGE = 500        # albums per request
VERSION = 2       # 2: all genres of an album, not just the first

class CatalogError(Exception): pass

class AlbumCatalog:
	def __init__(self, conn, path, threads=4, maxAge=MAX_AGE):
		self.conn, self.path, self.threads = conn, path, max(1, int(threads or 1))
		self.maxAge = maxAge
		self.data = None    # {'v', 'built', 'count', 'albums': {id: (id, name, artist, year, genres, created)}}
		self.index = None   # [(record, artist_n, name_n, genre_n)]

	# --- storage

	def load(self):
		try:
			with open(self.path, mode="rb") as f: data = pickle.load(f)
			if data.get('v') == VERSION: self.data = data
		except Exception:
			self.data = None
		return self.data

	def save(self):
		tmp = self.path + '.tmp'
		with open(tmp, mode="wb") as f: pickle.dump(self.data, f)
		os.replace(tmp, self.path)

	def invalidate(self):
		''' force a full rebuild on the next refresh (e.g. after a library scan) '''
		if self.load():
			self.data['built'] = 0
			self.save()

	# --- server

	@staticmethod
	def _record(a):
		# all genres (OpenSubsonic), else the single one
		genres = [g['name'] for g in a.get('genres') or [] if isinstance(g, dict) and g.get('name')]
		return (str(a['id']), a.get('name') or a.get('title') or '', a.get('artist') or '',
			int(a.get('year') or 0), '; '.join(genres) or a.get('genre') or '', a.get('created') or '')

	def _scanStatus(self):
		r = self.conn.getScanStatus()['scanStatus']
		return int(r.get('count', -1)), bool(r.get('scanning'))

	def _page(self, ltype, offset, size=PAGE):
		r = self.conn.getAlbumList2(ltype, size=size, offset=offset)
		return r.get('albumList2', {}).get('album', []) if isinstance(r, dict) else []

	def build(self, pbar=None):
		''' fetch all albums, PAGE per request, self.threads requests at a time '''
		count, scanning = self._scanStatus()
		albums, offset = {}, 0
		with ThreadPoolExecutor(self.threads) as ex:
			while True:
				offsets = [offset + i * PAGE for i in range(self.threads)]
				pages = list(ex.map(lambda o: self._page('alphabeticalByName', o), offsets))
				for p in pages:
					for a in p: albums[str(a['id'])] = self._record(a)
					if pbar is not None: pbar.update(1)
				if any(len(p) < PAGE for p in pages): break
				offset += self.threads * PAGE
		if not albums:
			raise CatalogError("server returned no albums")
		# the server scan may change the album list while we page through it: keep, but rebuild next time
		count2, scanning2 = self._scanStatus()
		stale = scanning or scanning2 or count2 != count
		self.data = {'v': VERSION, 'built': 0 if stale else time(), 'count': count2, 'albums': albums}
		self.index = None
		self.save()
		return stale

	def update(self):
		''' merge albums added since the last build; returns the number added '''
		known, added, offset = self.data['albums'], 0, 0
		while True:
			page = self._page('newest', offset, size=50)
			reachedKnown = False
			for a in page:
				id = str(a['id'])
				if id in known:
					reachedKnown = True
				else:
					known[id] = self._record(a)
					added += 1
			if reachedKnown or len(page) < 50: return added
			offset += 50

	def refresh(self, force=False, pbar=None):
		'''
		make the catalog current; returns 'built', 'stale' (built during a scan) or 'updated'
		raises CatalogError / connection errors when the server can't be reached and there is no usable cache
		'''
		self.load()
		count, scanning = self._scanStatus()
		if force or not self.data or scanning \
				or (time() - self.data.get('built', 0)) > self.maxAge \
				or self.data.get('count') != count:
			return 'stale' if self.build(pbar=pbar) else 'built'
		if self.update():
			self.index = None
			self.save()
		return 'updated'

	# --- query

	def records(self):
		if self.index is None:
			self.index = [(r, norm(r[2]), norm(r[1]), norm(r[4])) for r in self.data['albums'].values()]
		return self.index

	def search(self, q):
		''' albums matching query q (foosonic.query.Query) '''
		return [r for r, artist, name, genre in self.records() if q.match(artist, name, r[3], genre)]

	def get(self, id):
		return self.data['albums'].get(str(id)) if self.data else None
