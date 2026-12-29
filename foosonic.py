#!/usr/bin/env python3
'''
foosonic client by robot
	https://github.com/crustymonkey/py-sonic/blob/master/libsonic/connection.py
	https://github.com/kazhala/InquirerPy | https://inquirerpy.readthedocs.io/en/latest/index.html
'''

class _State:
	def __init__(self):
		self.call = deque([None])
		self.pool = deque(maxlen=2)
		self.procs = deque(maxlen=20)
		self.wndQs = deque()
		self.iter = tEvent()
		self.web = (None,) * 5
		self.remote = None
		self.seen = set()
		self.choices = []
		self.sessions = []
		self.alProp = []
		self.back = deque(maxlen=20)   # history: album list views, see histTrack()
		self.fwd = deque(maxlen=20)
		self.shown = None

class State:
	def __init__(self):
		self.ltype = 'album'
		self.type = 'album'
		self.numRes = 0
		self.selChoiceIdx = -1
		self.selChoice = None
		self.fuzzy = {'genre': None, 'artist': None, 'session': None, 'radio': None, 'album': None}
		self.alId = None
		self.sess = None
		self.sig = None
		self.typed = None   # filter text when leaving the album list via alt-left / alt-right
		self.note = None    # feedback shown once in the album list
		self.marked = False # entries were marked (tab) in the album list

class Page:
	def __init__(self, key, size, pbar=None):
		self._key = key
		self._size = size
		self._len = 0
		self.pbar = pbar

		with lock:
			if not self._key in _state._data:
				_state._data[self._key] = {}

	def fetch(self, fn, *args, **kwargs):
		_offset, _psize = 0, min(self._size, cfg.perf['pageSize'])
		'''
		don't use dict.update(), which introduces weird inconsistencies
		'''
		while not evTerm.is_set():
			_psize = min(_psize, self._size - _offset)
			match self._key:

				case 'albumList':
					_len, r = 0, fn(*args, **kwargs, size=_psize, offset=_offset)
					with lock:
						if not 'album' in _state._data[self._key]: _state._data[self._key]['album'] = []
						if 'album' in r[self._key]:
							_state._data[self._key]['album'].extend(r[self._key]['album'])
							_len = len(r[self._key]['album'])
					self._len += _len

				case 'searchResult2' | 'searchResult3':
					_len, r = 0, fn(*args, **kwargs, albumCount=_psize, albumOffset=_offset, songCount=_psize, songOffset=_offset, artistCount=_psize, artistOffset=_offset)
					with lock:
						for _key in ['album', 'artist', 'song']:
							if not _key in _state._data[self._key]: _state._data[self._key][_key] = []
							if _key in r[self._key]:
								_state._data[self._key][_key].extend(r[self._key][_key])
								_len = max(_len, len(r[self._key][_key]))
					self._len += _len

				case 'artist':
					r = fn(*args, **kwargs)
					with lock:
						if not 'album' in _state._data[self._key]: _state._data[self._key]['album'] = []
						_state._data[self._key]['album'].extend(r[self._key]['album'])
					break
				case _:
					break

			try: self.pbar.update(1)
			except: pass

			if (_len < _psize) or (self._len >= self._size): break
			_offset += _psize
	# end fetch()

class Choice(dict):
	def __init__(self, value, name=None, enabled=False):
		super().__init__(value=value, name=name, enabled=enabled)
		if 'name' not in self or self['name'] is None:
			self['name'] = str(value)

	def __getattr__(self, attr): return self[attr]

class Separator(Choice):
	''' workaround: fuzzy prompts raise on built-in sep usage. compact ex. f"{'~'*50}" '''
	def __init__(self, name=f"{'\u00B7'*49}\U0001F47B", kind='s'):
		super().__init__(value=None, name=name)
		self['kind'] = kind # what follows: 's' songs, 'k' albums found by keyword


''' --------------- helpers ---------------  '''

def opendir(path):
	if not path: return
	if os.name == 'nt': return os.startfile(path)
	if os.name == 'posix': return Popen(["xdg-open", path])

def clean():
	for f in glob(sd + './cache/*.m3u*'): os.remove(f)

def clear():
	_ = call('clear' if os.name =='posix' else 'cls', shell=True)


''' --------------- windows ---------------  '''

def tWndCoverArt():
	t = Thread(target=show, args=[window.coverArt])
	t.daemon = True
	t.start()

def tWndManual():
	t = Thread(target=show, args=[window.manual])
	t.daemon = True
	t.start()


''' --------------- remotes ---------------  '''

def tRemote(m3ufile, wait=False):
	def send():
		nonlocal error
		try: error = remote.run(cfg.server, m3ufile)
		except (Exception, SystemExit):
			error = "Cannot start remote playlist transfer"
			if not wait: print(error)

	error = "Remote playlist fetch not confirmed"
	_state.remote = Thread(target=send, daemon=True)
	_state.remote.start()
	if wait:
		_state.remote.join(16) # returns once fetched; gives up after 15 s
		return error


''' --------------- webapps ---------------  '''

def tWeb():
	(p, *_) = _state.web
	if p: return
	t = Thread(target=show, args=[web.app])
	t.daemon = True
	t.start()


''' --------------- dialogs ---------------  '''

def dlgBackToList():
	show(prompt.backToList)
	# the call stack is somewhat of a mess
	if not state.selChoice:
		return _state.call.reverse() # quit via pop None
	fn = listStations if state.type == "radio" else listAlbums
	_state.call.append(lambda: fn())
	clear()

def dlgMode():
	show(prompt.mode)
	if state.sig == "\x08":
		clear()
		return False
	if state.selChoice in ["stream", "file system"]:
		args['mode'] = state.selChoice
	return True

def dlgAction(ids=[]):
	if not ids: ids = state.selChoice

	if not len(ids) or ids[0] is None:
		state.sig = "\x08"
	else:
		show(prompt.action)

	back = listStations if state.type == 'radio' else listAlbums
	if state.sig == "\x08":
		clear()
		return _state.call.append(back)

	if state.sig == "\x05":
		clear()
		_state.call.append(lambda: dlgAction(ids))
		return _state.call.append(lambda: dlgMode())

	if state.selChoice == "print details":
		if state.type == 'radio': # just ignore it
			return _state.call.append(back)
		args['action'] = state.selChoice
		_state.call.append(lambda: dlgBackToList())
		return _state.call.append(lambda: getAlbumDetailsById(ids[0]))

	if state.selChoice.startswith("add to foobar"):
		action = state.selChoice
		if not args['mode'] and state.type != 'radio' and not dlgMode():
			return _state.call.append(back)
		args['action'] = args['foo'] = action
		_state.call.append(lambda: dlgBackToList())
		_state.call.append(lambda: add(ids))


''' --------------- history ---------------
album list views kept in memory, like a browser: alt-left back, alt-right forward (album list only) '''

def histEntry():
	return {'choices': _state.choices, 'numRes': state.numRes, 'type': state.type, 'ltype': state.ltype,
		'sess': state.sess, 'idx': state.selChoiceIdx, 'fuzzy': state.fuzzy.get(state.type)}

def histTrack():
	''' on entering listAlbums(): a different list than the one shown last is a new view '''
	if _state.shown is not None and _state.choices is _state.shown['choices']: return
	if _state.shown is not None:
		_state.back.append(_state.shown)
		_state.fwd.clear()
	_state.shown = histEntry()

def histLoad(e):
	''' sessions may have been trimmed meanwhile: re-read; False if removed or empty '''
	if e['type'] != 'session': return True
	try: e['choices'] = sessLoad(e['sess'])['choices']
	except Exception: return False
	e['numRes'] = len(e['choices'])
	return e['numRes'] > 0

def histSet(e):
	_state.choices, _state.shown = e['choices'], e
	state.numRes, state.type, state.ltype, state.sess = e['numRes'], e['type'], e['ltype'], e['sess']
	state.selChoiceIdx = min(e['idx'], len(e['choices']) - 1)
	state.fuzzy[e['type']] = e['fuzzy']

def histGo(src, dst):
	''' restore the latest view from src (back or forward), the current one goes to dst; False if there is none '''
	while len(src):
		e = src.pop()
		if not histLoad(e): continue
		if _state.shown is not None:
			_state.shown['fuzzy'] = state.typed # filter text as typed when leaving
			dst.append(_state.shown)
		histSet(e)
		return True
	return False

def histReturn():
	''' alt-left in genres / artists / radio / sessions: back to the last album list; False if there is none '''
	if _state.shown is None: return False
	if histLoad(_state.shown):
		histSet(_state.shown)
	else:
		_state.shown = None
		if not histGo(_state.back, _state.fwd): return False
	_state.call.append(lambda: listAlbums())
	return True


''' --------------- list views ---------------  '''

def listSessions():
	state.type = 'session'
	if not len(_state.sessions):
		_state.sessions = sessList()
	if not len(_state.sessions):
		print("no sessions")
		histReturn()
	else:
		show(prompt.listSessions)
		if state.sig == "\x08":
			if histReturn(): return clear()
			if not len(_state.choices): return
			state.type = state.ltype
			clear()
			return _state.call.append(lambda: listAlbums())

		if state.sig == "\x2B":
			print("can't make empty list. use c-s to select and store")
			return _state.call.append(lambda: listSessions())

		if state.sig == "\x15":
			fp = state.selChoice
			show(prompt.confRmSession)
			if state.selChoice:
				_state.sessions = []
				os.remove(fp)
			clear()
			return _state.call.append(lambda: listSessions())

		if state.sig == "\x26":
			fp = state.selChoice
			_state.call.append(lambda: listSessions())
			if sessIsStar(fp): return clear() # fixed name
			sess = sessLoad(fp)
			state.fuzzy['session'] = sess['name']
			show(prompt.nameSession)
			state.fuzzy['session'] = None
			if state.sig != "\x08":
				_state.sessions = []
				sessSave(fp, state.selChoice, sess['choices'])
			return clear()

		_state.choices = sessLoad(state.selChoice)['choices']
		if numRes := len(_state.choices):
			state.numRes = numRes
			state.sess = state.selChoice
			_state.call.append(lambda: listAlbums())
			clear()

def listStations():
	state.type = state.ltype = 'radio'
	show(prompt.listAlbums)

	if state.sig == "\x06":
		urls = state.selChoice
		if not args['foo']:
			return _state.call.append(lambda: dlgAction(urls))
		_state.call.append(listStations)
		return _state.call.append(lambda: add(urls))

	if state.sig == "\x08":
		histReturn()
		return clear()

	if state.sig == "\x1D":
		return _state.call.append(lambda: listGenres())

	if state.sig == "\x2D":
		return _state.call.append(lambda: listArtists())

	if state.sig == "\x1F":
		return _state.call.append(lambda: listSessions())

	_state.call.append(lambda: dlgAction())

def listAlbums():
	histTrack()
	tWeb()
	show(prompt.listAlbums)
	state.note = None
	_state.shown.update(idx=state.selChoiceIdx, fuzzy=state.fuzzy.get(state.type))

	if state.sig == "\x06":
		alIDs = state.selChoice
		if not args['foo']:
			return _state.call.append(lambda: dlgAction(alIDs))
		_state.call.append(listAlbums)
		if args['mode'] or dlgMode():
			_state.call.append(lambda: add(alIDs))
		return

	if state.sig == "\x08": # back; without history: reload
		clear()
		if not histGo(_state.back, _state.fwd) and state.type == 'session':
			if not histLoad(_state.shown):
				_state.shown = None
				return _state.call.append(listSessions)
			histSet(_state.shown)
		return _state.call.append(lambda: listAlbums())

	if state.sig == "\x18": # forward
		clear()
		histGo(_state.fwd, _state.back)
		return _state.call.append(lambda: listAlbums())

	if state.sig == "\x1D":
		return _state.call.append(lambda: listGenres())

	if state.sig == "\x2D":
		return _state.call.append(lambda: listArtists())

	if state.sig == "\x1E":
		return _state.call.append(lambda: getStations())

	if state.sig == "\x1F":
		return _state.call.append(lambda: listSessions())

	if state.sig == "\x14":
		return _state.call.append(lambda: getSessions())

	if state.sig == "\x15":
		if trimSession():
			_state.shown['choices'] = _state.choices # same view, not a new history entry
			return _state.call.append(lambda: listAlbums())
		return _state.call.append(lambda: listSessions())

	_state.call.append(lambda: dlgAction())

def listGenres():
	state.type, state.ltype, _state.choices = 'album', 'genre', []
	genrescache = os.path.join(sd, './cache/genres.obj')
	if not os.path.isfile(genrescache) or (time() - os.path.getmtime(genrescache)) > 2592000:
		print("updating genres..")
		updateGenres()
	with open(genrescache, mode="rb") as f: _state.choices = pickle.load(f)
	if _len := len(_state.choices):
		state.numRes = _len
		clear()
		show(prompt.listGenres)

		if state.sig == "\x08":
			if histReturn(): return clear()
			return _state.call.append(lambda: listGenres())

		if state.sig == "\x2D":
			return _state.call.append(lambda: listArtists())

		if state.sig == "\x1E":
			return _state.call.append(lambda: getStations())

		if state.sig == "\x1F":
			return _state.call.append(lambda: listSessions())

		# always the whole genre: -l applies to the startup list and cli searches; a cut here would keep an alphabetical slice
		_state.call.append(lambda: getAlbumsByGenres(sys.maxsize))

def listArtists():
	state.type, state.ltype, _state.choices = 'album', 'artist', []
	artistscache = os.path.join(sd, './cache/artists.obj')
	if not os.path.isfile(artistscache) or (time() - os.path.getmtime(artistscache)) > 2592000:
		print("updating artists..")
		updateArtists()
	with open(artistscache, mode="rb") as f: _state.choices = pickle.load(f)
	if _len := len(_state.choices):
		state.numRes = _len
		clear()
		show(prompt.listArtists)

		if state.sig == "\x08":
			if histReturn(): return clear()
			return _state.call.append(lambda: listArtists())

		if state.sig == "\x1D":
			return _state.call.append(lambda: listGenres())

		if state.sig == "\x1E":
			return _state.call.append(lambda: getStations())

		if state.sig == "\x1F":
			return _state.call.append(lambda: listSessions())

		_state.call.append(lambda: getAlbumsByArtists(state._size))


''' --------------- search & fetch sets ---------------  '''

# @size unlimited
def getAlbums(ltype, _size):
	_state._data, _state.choices = {}, []
	with tqdm(desc=ltype.title()) as pbar:
		Page('albumList', _size, pbar=pbar).fetch(_state.connector.conn.getAlbumList, ltype)
	for album in _state._data['albumList']['album']:
		_state.choices.append(Choice(album['id'], name=f"{album['artist']}/{album['title']}"))
	del _state._data
	if numRes := len(_state.choices):
		state.numRes = numRes
		_state.call.append(lambda: listAlbums())
		clear()
	else: print("no result")

# @size unlimited
def getAlbumsByYear(query, _size):
	_state._data, alDict, _fromYear, _toYear, query = {}, {}, None, None, query.strip()
	if '-' in query and (_q := query.split('-')):
		_fromYear, _toYear = _q[0].strip(), _q[1].strip()
	else:
		_fromYear = _toYear = query
	with tqdm(desc='Year') as pbar:
		Page('albumList', _size, pbar=pbar).fetch(_state.connector.conn.getAlbumList, 'byYear', fromYear=_fromYear, toYear=_toYear)
	for album in _state._data['albumList']['album']:
		alDict[(f"{album['artist']}/{album['title']}", album['id'])] = album['id']
	del _state._data
	_state.choices.extend(joinChoices(alDict, {}))
	if numRes := len(_state.choices):
		state.numRes = numRes
		_state.call.append(lambda: listAlbums())
		clear()
	else: print("no result")

# threadpool dispatch
def tGetAlbumsByGenre(genreQuery, _size):
	Page('albumList', _size).fetch(_state.connector.conn.getAlbumList, 'byGenre', genre=genreQuery)

def getAlbumsByGenres(_size):
	state.selChoiceIdx, _state.choices, _state.seen, alDict, _state._data = -1, [], set(), {}, {}
	tGetAlbumsByGenreP = partial(tGetAlbumsByGenre, _size=_size)
	shuffle(state.selChoice)
	with ThreadPoolExecutor(cfg.perf["searchThreads"]) as _state.tpe:
		list(tqdm(_state.tpe.map(tGetAlbumsByGenreP, state.selChoice), total=len(state.selChoice), desc='Genre'))
	for album in _state._data['albumList']['album']:
		if album['id'] in _state.seen: continue
		alDict[(f"{album['artist']}/{album['title']}", album['id'])] = album['id']
		_state.seen.add(album['id'])
	del _state._data
	_state.choices.extend(joinChoices(alDict, {}))
	if numRes := len(_state.choices):
		state.numRes = numRes
		_state.call.append(lambda: listAlbums())
		clear()
	else:
		_state.call.append(lambda: listGenres())

def artistIds(item):
	''' ids of the (album) artists of an album or song '''
	return {str(item.get('artistId'))} | {str(a.get('id')) for a in item.get('artists', [])}

def tGetAlbum(id):
	try: return _state.connector.conn.getAlbum(id)['album']
	except Exception: return {}

def getAlbumsByArtists(_size):
	'''
	albums of the picked artists; after the separator their tracks on other albums (compilations, guest spots),
	labelled album / year / artist - title like the songs of a search; an album without such a track is listed itself
	'''
	state.selChoiceIdx, _state.choices, _state.seen, alDict, songDict, other, _state._data = -1, [], set(), {}, {}, [], {}
	arIds = {str(id) for id in state.selChoice}

	tGetArtistP = partial(tGetArtist, _size=_size)
	with ThreadPoolExecutor(cfg.perf["searchThreads"]) as _state.tpe:
		list(tqdm(_state.tpe.map(tGetArtistP, state.selChoice), total=len(state.selChoice), desc='Artist'))

	for album in _state._data['artist']['album']:
		if album['id'] in _state.seen: continue
		_state.seen.add(album['id'])
		if not arIds & artistIds(album):
			other.append(album)
			continue
		title = [album['artist']]
		if 'year' in album and album['year']: title.append(f"{album['year']}")
		title.append(album['name'])
		alDict[(' / '.join(title), album['id'])] = album['id'] # label + id: equal labels are kept both
	del _state._data

	if len(other):
		with ThreadPoolExecutor(cfg.perf["searchThreads"]) as _state.tpe:
			details = list(tqdm(_state.tpe.map(tGetAlbum, [a['id'] for a in other]), total=len(other), desc='Appears on'))
		for album, full in zip(other, details):
			songs = [s for s in full.get('song', []) if arIds & artistIds(s)]
			year = f"{album['year']}" if 'year' in album and album['year'] else None
			if not songs:
				songDict[(' / '.join(x for x in (album.get('artist'), year, album['name']) if x), album['id'])] = album['id']
			for s in songs:
				songDict[(' / '.join(x for x in (album['name'], year, f"{s.get('artist') or 'Unknown Artist'} - {s.get('title', '')}") if x), album['id'])] = album['id']

	_state.choices.extend(joinChoices(alDict, songDict))

	if numRes := len(_state.choices):
		state.numRes = numRes
		_state.call.append(lambda: listAlbums())
		clear()
	else: print("no result")

# @size unlimited
# @query exact genre needed, and no combinations
def getAlbumsByGenre(query, _size):
	genrescache = os.path.join(sd, './cache/genres.obj')
	if not os.path.isfile(genrescache):
		print("update the genre cache first: -ug")
		return
	# tbd: show warning if genre cache is outdated, say older than 1 month
	with open(genrescache, mode="rb") as f: choices = pickle.load(f)
	alDict, _state._data = {}, {}
	if choices:
		genreQueryList = []
		for choice in choices:
			if query.lower() in choice.name.lower():
				genreQueryList.append(choice.value)
		if _len := len(genreQueryList):
			tGetAlbumsByGenreP = partial(tGetAlbumsByGenre, _size=_size)
			shuffle(genreQueryList)
			with ThreadPoolExecutor(cfg.perf["searchThreads"]) as _state.tpe:
				list(tqdm(_state.tpe.map(tGetAlbumsByGenreP, genreQueryList), total=_len, desc='Genre'))
			for album in _state._data['albumList']['album']:
				if album['id'] in _state.seen: continue
				alDict[(f"{album['artist']}/{album['title']}", album['id'])] = album['id']
				_state.seen.add(album['id'])
	del _state._data
	_state.choices.extend(joinChoices(alDict, {}))
	if numRes := len(_state.choices):
		state.numRes = numRes
		_state.call.append(lambda: listAlbums())
		clear()
	else: print("no result")

# threadpool dispatch
def tGetSearch(fn, _key, _query, _size, pbar=None):
	Page(_key, _size, pbar=pbar).fetch(fn, _query)

def tGetArtist(id, _size):
	Page('artist', _size).fetch(_state.connector.conn.getArtist, id)

def serverText(s):
	''' for server searches: accents folded, so either spelling finds both; other scripts stay as typed '''
	n = query.norm(s)
	return n if n.isascii() else s

def searchPages(text, withAlbums=False):
	''' songs (up to 2000) and, if asked for, albums (up to 10000) the server finds; both in the same requests '''
	songs, albums = [], []
	more = {'song': True, 'album': withAlbums}
	for offset in range(0, 10000, 500):
		try:
			r = _state.connector.conn.search3(text, artistCount=0, albumCount=500 if more['album'] else 0, albumOffset=offset,
				songCount=500 if more['song'] else 0, songOffset=offset)
		except Exception as e:
			print(f"song search failed ({type(e).__name__})")
			break
		r = r.get('searchResult3', {})
		for key, found in (('song', songs), ('album', albums)):
			if not more[key]: continue
			page = r.get(key, [])
			found.extend(page)
			more[key] = len(page) == 500
		if offset >= 1500: more['song'] = False
		if not any(more.values()): break
	return songs, albums

# typographic characters the server reads as ascii
_typo = str.maketrans({'\u2018': "'", '\u2019': "'", '\u201C': '"', '\u201D': '"', '\u2013': '-', '\u2014': '-', '\u200B': None})

def keywordIds(text, albums):
	'''
	ids of the albums the server found for text although their title doesn't have it: found by keyword
	(or by a non-latin title, which the server also matches in latin transcription)
	'''
	plain = lambda s: query.norm(s).translate(_typo)
	# as the server matches: other text between the words, * at the end, SQL wildcards
	pattern = '.*'.join(re.escape(w) for w in plain(text).removesuffix('*').split())
	title = re.compile(pattern.replace('%', '.*').replace('_', '.'))
	return {str(a['id']) for a in albums if not title.search(plain(a.get('name') or a.get('title')))}

def searchSongs(q, phrase=True, keywords=False):
	'''
	songs for a query: the phrase as the server matches it (title or track artist), and its words in any order
	across track artist, title and album; without words the tracks of the artists asked for
	keywords: a word may also be a keyword of the album; returns (songs, tagged, ids) then,
		tagged(id, hay): True if album id has each word in hay (normalized) or as a keyword
		ids: albums with a keyword for any of the words
	'''
	words = [serverText(w) for w in q.raw]
	texts = [' '.join(words)] if q.text else list(q.artists[0])
	if len(words) > 1:
		texts += [w for w in dict.fromkeys(words) if len(w) > 2 and w.lower() not in ('the', 'and')]
	if not phrase: del texts[0]
	with ThreadPoolExecutor(cfg.perf["searchThreads"]) as ex:
		results = list(ex.map(partial(searchPages, withAlbums=keywords and bool(q.text)), texts))
	# albums by keyword: for the whole phrase, and for each word
	byKeyword = {query.norm(t).strip(): keywordIds(t, albums) for t, (_, albums) in zip(texts, results)} if keywords else {}
	whole = byKeyword.get(query.norm(texts[0]).strip(), ()) if phrase and texts else ()
	def tagged(id, hay):
		return id in whole or all(t in hay or id in byKeyword.get(t, ()) for t in q.text)
	found = {}
	for i, (songs, _) in enumerate(results):
		single = i or not phrase # matched one word only: check that the others are there too
		for song in songs:
			if not q.text:
				if not any(a in query.norm(song.get('artist')) for a in q.artists[0]): continue
			elif single:
				hay = query.norm(f"{song.get('artist', '')} {song.get('title', '')} {song.get('album', '')}")
				if not tagged(str(song.get('albumId') or song.get('parent') or ''), hay): continue
			found.setdefault(str(song.get('id')), song)
	songs = list(found.values())
	return (songs, tagged, set().union(*byKeyword.values())) if keywords else songs

def getSearch(text, _size, _all=False):
	_state._data, alDict, songDict, arIDs = {}, {}, {}, set()
	sent = serverText(text)
	with tqdm(desc='Search') as pbar:
		with ThreadPoolExecutor(2) as _state.tpe:
			_state.tpe.submit(tGetSearch, _state.connector.conn.search2, 'searchResult2', sent, _size, pbar)
			_state.tpe.submit(tGetSearch, _state.connector.conn.search3, 'searchResult3', sent, _size, pbar)

	if 'album' in _state._data['searchResult2']:
		for album in _state._data['searchResult2']['album']:
			if album['id'] in _state.seen: continue
			alDict[(album['title'], album['id'])] = album['id']
			_state.seen.add(album['id'])
	if 'song' in _state._data['searchResult2']:
		for song in _state._data['searchResult2']['song']:
			if song['parent'] in _state.seen: continue
			title = [song['album']]
			title.append(f"{song['artist'] if 'artist' in song else 'Unknown Artist'} - {song['title']}")
			title = ' / '.join(title)
			songDict[(title, song['parent'])] = song['parent']
			_state.seen.add(song['parent'])
	if 'artist' in _state._data['searchResult2']:
		for artist in _state._data['searchResult2']['artist']:
			if not artist['id'] in arIDs: arIDs.add(artist['id'])

	# words in any order, after the phrase matches
	try: q = query.build(text)
	except ValueError: q = None
	if q and q.textOnly and len(q.raw) > 1:
		_state._data['searchResult3'].setdefault('song', []).extend(searchSongs(q, phrase=False))

	# tag lookup
	if 'album' in _state._data['searchResult3']:
		for album in _state._data['searchResult3']['album']:
			if album['id'] in _state.seen: continue
			title = [album['name']]
			if 'year' in album and album['year']: title.append(f"{album['year']}")
			if 'artist' in album and album['artist']: title.append(album['artist'])
			title = ' / '.join(title)
			alDict[(title, album['id'])] = album['id']
			_state.seen.add(album['id'])
	if 'song' in _state._data['searchResult3']:
		for song in _state._data['searchResult3']['song']:
			if song['parent'] in _state.seen: continue
			title = [song['album']]
			if 'year' in song and song['year']: title.append(f"{song['year']}")
			title.append(f"{song['artist'] if 'artist' in song else 'Unknown Artist'} - {song['title']}")
			title = ' / '.join(title)
			songDict[(title, song['parent'])] = song['parent']
			_state.seen.add(song['parent'])
	if 'artist' in _state._data['searchResult3']:
		for artist in _state._data['searchResult3']['artist']:
			if not artist['id'] in arIDs: arIDs.add(artist['id'])

	if _all and (_len := len(arIDs)):
		tGetArtistP = partial(tGetArtist, _size=_size)
		with ThreadPoolExecutor(cfg.perf["searchThreads"]) as _state.tpe:
			list(tqdm(_state.tpe.map(tGetArtistP, arIDs), total=_len, desc='Artist'))

		for album in _state._data['artist']['album']:
			if album['id'] in _state.seen: continue
			title = []
			if query.norm(text) in query.norm(album['artist']):
				title.append(album['artist'])
				if 'year' in album and album['year']: title.append(f"{album['year']}")
				title.append(album['name'])
				alDict[(' / '.join(title), album['id'])] = album['id']
			else:
				title.append(album['name'])
				if 'year' in album and album['year']: title.append(f"{album['year']}")
				title.append(album['artist'])
				songDict[(' / '.join(title), album['id'])] = album['id']
			_state.seen.add(album['id'])

	del _state._data
	_state.choices.extend(joinChoices(alDict, songDict))

	if numRes := len(_state.choices):
		state.numRes = numRes
		_state.call.append(lambda: listAlbums())
		clear()
	else: print("no result")

def getCatalog():
	return catalog.AlbumCatalog(_state.connector.conn, os.path.join(sd, 'cache', 'albums.obj'), cfg.perf['searchThreads'],
		maxAge=float(cfg.perf.get('catalogDays', 7)) * 86400)

def refreshCatalog(cat, force=False):
	''' returns True if the catalog can be used; never prints exception text (may contain the request url) '''
	try:
		with tqdm(desc='Albums', unit=' pages', bar_format='{desc}: {n_fmt}{unit} [{elapsed}]') as pbar:
			res = cat.refresh(force=force, pbar=pbar)
	except Exception as e:
		if not cat.data:
			print(f"album catalog unavailable ({type(e).__name__})")
			return False
		print(f"album catalog refresh failed ({type(e).__name__}), using the cached albums")
		return True
	if res == 'stale':
		print("note: the server is scanning, results may be incomplete; search again when the scan is done")
	return True

def updateAlbums():
	cat = getCatalog()
	if refreshCatalog(cat, force=True):
		print(f"{len(cat.data['albums'])} albums")

# combined search over the local album catalog: text AND year AND genre AND artist
def getRefined(q, _size, fallback=None):
	_state.choices, alList, kwList, songList, alIds, songIds = [], [], [], [], set(), set()
	cat = getCatalog()
	if not refreshCatalog(cat):
		if fallback: return fallback()
		return

	def entry(r):
		(id, name, artist, year, *_) = r
		return (' / '.join(x for x in (artist, str(year) if year else None, name) if x), id)

	for r in cat.search(q):
		alList.append(entry(r))
		alIds.add(r[0])
	alList.sort(key=lambda x: x[0].lower())
	if _size < len(alList): alList = alList[:_size]

	# songs: titles and track artists (guests on compilations etc.); their albums must pass the other filters,
	# where the artist filter counts the track artist as well
	if q.text or q.artists[0]:
		songs, tagged, ids = searchSongs(q, keywords=True)
		# albums by keyword, or by keyword for some words and artist or title for the others
		for id in ids - alIds:
			if not (rec := cat.get(id)): continue
			artist = query.norm(rec[2])
			if not tagged(id, f"{artist} {query.norm(rec[1])}") or not q.filters(artist, rec[3], query.norm(rec[4])): continue
			kwList.append(entry(rec))
			alIds.add(id)
		kwList.sort(key=lambda x: x[0].lower())
		for song in songs:
			alId = str(song.get('albumId') or song.get('parent') or '')
			if alId in alIds or alId in songIds: continue
			if not (rec := cat.get(alId)): continue
			if not q.filters(f"{query.norm(rec[2])} {query.norm(song.get('artist'))}", rec[3], query.norm(rec[4])): continue
			title = [rec[1]]
			if rec[3]: title.append(str(rec[3]))
			title.append(f"{song['artist'] if 'artist' in song else 'Unknown Artist'} - {song.get('title', '')}")
			songList.append((' / '.join(title), alId))
			songIds.add(alId)
		songList.sort(key=lambda x: x[0].lower())

	for kind, entries in (('a', alList), ('k', kwList), ('s', songList)):
		if kind != 'a' and len(entries): _state.choices.append(Separator(kind=kind))
		for name, id in entries:
			_state.choices.append(Choice(id, name=name))

	if numRes := len(_state.choices):
		state.numRes = numRes
		_state.call.append(lambda: listAlbums())
		clear()
	else: print("no result")

def getAlbumPathById(id):
	r = _state.connector.conn.getAlbum(id)
	if 'songCount' in r['album'] and r['album']['songCount'] > 0:
		for song in r['album']['song']:
			p = song['path']
			path = None
			for k, v in cfg.pathmap.items():
				if p.startswith(k):
					path = f"{v}{p}"
					break
			if not path:
				path = f'{cfg.pathmap["\0"]}{p}'
			return os.path.dirname(os.path.abspath(path))
	return None

def formatAlbumCreated(value):
	if not isinstance(value, str): return value
	# Python 3.10 accepts microseconds and numeric offsets.
	iso = re.sub(r'(?<=\d)[.,](\d+)', lambda match: '.' + match[1][:6].ljust(6, '0'), value)
	if iso.endswith('Z'): iso = iso[:-1] + '+00:00'
	try:
		created = datetime.fromisoformat(iso)
		if created.tzinfo is None: return value
		created = created.astimezone(timezone.utc)
	except (ValueError, OverflowError):
		return value
	months = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
	return f"{created.day} {months[created.month - 1]} {created.year}, {created:%H:%M} UTC"

def formatDuration(seconds):
	if not isinstance(seconds, (int, float)) or seconds < 0: return None
	m, s = divmod(int(seconds), 60)
	h, m = divmod(m, 60)
	if h: return f"{h}h {m}m {s}s"
	return f"{m}m {s}s" if m else f"{s}s"

def albumDetails(id):
	album = _state.connector.conn.getAlbum(id)['album']
	details = {key: album.get(key) for key in (
		'artist', 'album', 'name', 'title', 'year', 'genre', 'songCount', 'duration',
		'created', 'artistId', 'id', 'coverArt')}
	details['created'] = formatAlbumCreated(details['created'])
	details['durationText'] = formatDuration(details['duration'])
	details['tracks'] = [{key: song.get(key) for key in ('track', 'artist', 'title')}
		for song in (album.get('song') or [])]
	if details['songCount'] is None: details['songCount'] = len(details['tracks'])
	return details

def getAlbumDetailsById(id):
	if not id: return _state.call.pop()
	try:
		details = albumDetails(id)
	except Exception:
		return print("album details unavailable")
	if not details['songCount']:
		return print("invalid album or songcount is zero")

	prop = []
	for key in ('artist', 'album', 'name', 'title', 'year', 'genre', 'songCount'):
		value = details[key]
		if value and (key not in ('name', 'title') or value != details['album']):
			prop.append(f"{key.ljust(10)}: {value}")

	prop.append(f"{'tracks'.ljust(10)}:")
	for song in details['tracks']:
		artist = song['artist']
		title = song['title'] or ''
		if artist and details['artist'] != artist: title = f"{artist} - {title}"
		prop.append(f"{str(song['track'] or 0).rjust(3)} - {title}")

	prop.append('')
	if duration := details['duration']:
		prop.append(f"{'duration'.ljust(10)}: {duration} ({details['durationText']})")
	for key, label in (('created', 'created'), ('artistId', 'artistId'), ('id', 'albumId'), ('coverArt', 'coverArt')):
		if value := details[key]: prop.append(f"{label.ljust(10)}: {value}")

	_state.alProp = prop
	state.alId = id
	clear()
	show(prompt.getAlbumDetailsById)

	if state.sig == "\x06":
		_state.call.append(lambda: getAlbumDetailsById(id))
		_state.call.append(lambda: add([id]))
		if not args['mode']:
			return _state.call.append(lambda: dlgMode())
		return clear()

	if state.sig == "\x08" and state.numRes:
		_state.call.append(lambda: listAlbums())
		clear()


''' --------------- store & pipe ---------------  '''

def replacement(cat, old, label, missing):
	# Compare complete labels: artist and album names can themselves contain slashes.
	prefix, _, track = label.rpartition(' / ')
	found = []
	for id, name, artist, year, *_ in cat.data['albums'].values():
		if id in missing: continue
		if old:
			if (name, artist, year) == old[1:4]: found.append((id, None))
		elif label in (name, f"{artist}/{name}", f"{artist} / {name}", f"{name} / {artist}"):
			found.append((id, None))
		elif year and label in (f"{artist} / {year} / {name}", f"{name} / {year} / {artist}", f"{name} / {year}"):
			found.append((id, None))
		elif ' - ' in track and prefix in (name, f"{name} / {year}"):
			found.append((id, track))
	if len(found) == 1: return found[0]
	return None, None

def updateReferences(repaired):
	def update(choices):
		changed = False
		for c in choices:
			if str(c.value) in repaired:
				c['value'] = repaired[str(c.value)]
				changed = True
		return changed

	update(_state.choices)
	for fname in glob(os.path.join(sd, 'cache', 'sess.*.obj')):
		sess = sessLoad(fname)
		if update(sess['choices']):
			mtime = os.path.getmtime(fname)
			sessSave(fname, sess['name'], sess['choices'])
			os.utime(fname, (mtime, mtime)) # keep the place in the session list

def repairAlbums(missing, labels, entries, mode):
	cat = getCatalog()
	old = (cat.load() or {}).get('albums', {})
	# Direct CLI adds (-a) have no open list to supply the labels.
	if missing.difference(labels):
		for fname in glob(os.path.join(sd, 'cache', 'sess.*.obj')):
			for c in sessLoad(fname)['choices']:
				if str(c.value) in missing: labels.setdefault(str(c.value), c.name)
		for id in missing.intersection(old):
			labels.setdefault(id, f"{old[id][2]}/{old[id][1]}")
	# A rename can leave both the scan count and the newest page unchanged.
	if cat.refresh(force=True) == 'stale': return {}
	repaired = {}
	for id in missing:
		new, track = replacement(cat, old.get(id), labels.get(id, ''), missing)
		if not new: continue
		try: entry = playlistEntry(new, mode, track)
		except Exception: continue
		if entry:
			entries[id] = entry
			repaired[id] = new
	return repaired

def add(ids, silent=False, foo=None, mode=None, labels=None):
	if foo is None: foo = args['foo']
	if mode is None: mode = args['mode']
	ids = [str(x) for x in ids if x is not None]
	if labels is None: labels = {str(c.value): c.name for c in _state.choices}
	entries, missing, repaired, error = {}, set(), {}, None
	with ThreadPoolExecutor(cfg.perf["addThreads"]) as _state.tpe:
		tasks = {_state.tpe.submit(playlistEntry, id, mode): id for id in dict.fromkeys(ids)}
		for task in tqdm(as_completed(tasks), total=len(tasks), desc='Add', disable=silent):
			id = tasks[task]
			try: entries[id] = task.result()
			except MissingAlbum: missing.add(id)
			except Exception: pass # listed below with the other failed entries

	if missing:
		try:
			repaired = repairAlbums(missing, labels, entries, mode)
			if repaired: updateReferences(repaired)
		except Exception as e:
			error = f"Session repair failed ({type(e).__name__})"

	failed = [id for id in ids if not entries.get(id)]
	lines = [entries[id] for id in ids if entries.get(id)]
	delivery = None
	if not lines:
		delivery = "Empty playlist"
	else:
		try:
			m3ufile = os.path.join(sd, 'cache', f"{time_ns()}.m3u8")
			with open(m3ufile, mode="w", encoding="utf8") as fh:
				if mode == 'stream' or any('://' in id for id in ids): fh.write("#EXTM3U\n")
				for line in lines: fh.write(line + "\n")
			if foo and "remote" in foo:
				delivery = tRemote(m3ufile, wait=silent)
			else:
				Popen([cfg.foo, '/add', m3ufile])
		except Exception as e:
			delivery = f"Cannot send playlist to {'remote' if foo and 'remote' in foo else 'local'} foobar ({type(e).__name__})"

	def names(l):
		return ", ".join(labels.get(id, id) for id in l[:3]) + (f" and {len(l) - 3} more" if len(l) > 3 else "")

	notes = []
	if repaired: notes.append("Repaired: " + names(list(repaired)))
	if failed: notes.append("Failed: " + names(failed))
	if error: notes.append(error)
	if delivery: notes.append(delivery)
	if notes and not silent:
		state.note = " | ".join(notes)
		print(state.note)
	return {'repaired': repaired, 'failed': ids if delivery else failed, 'message': '\n'.join(notes)}

class MissingAlbum(Exception): pass

def playlistEntry(id, mode, track=None):
	if evTerm.is_set(): return
	if '://' in id:
		label = next((k for k, v in cfg.radio.items() if v == id), None)
		return f"#EXTINF:-1,{label} - {id}\n{id}"
	try: album = _state.connector.conn.getAlbum(id)['album']
	except DataNotFoundError: raise MissingAlbum
	# On compilations the saved track artist can differ from the album artist.
	if track and not any(track == f"{s.get('artist') or 'Unknown Artist'} - {s.get('title', '')}" for s in album['song']):
		return
	lines = []
	if mode == 'stream':
		name = album.get('name') or album.get('title') or ''
		name = (name if len(name) <= 30 else name[:30].strip()) + " ~ "
		for song in album['song']:
			lines.append(f"#EXTINF:{song['duration'] or '-1'},{name}{song['artist']} - {song['title']}")
			lines.append(_state.connector.conn.stream(song['id'], maxBitRate=192))
	else:
		for song in album['song']:
			p = song['path']
			root = next((v for k, v in cfg.pathmap.items() if p.startswith(k)), None)
			if root is None: root = cfg.pathmap["\0"]
			lines.append(f"{root}{p}")
	return "\n".join(lines)


''' --------------- misc. tasks ---------------  '''

def scan(start=True, progr=False):
	r = _state.connector.conn.getScanStatus()
	sc = r['scanStatus']['count']
	if start:
		if not r['scanStatus']['scanning']: r = _state.connector.conn.startScan()
		# a scan may retag albums without changing the item count: rebuild the album catalog on next use
		getCatalog().invalidate()
		# and the genre and artist lists (new genres, artists, album counts)
		staleCache('genres.obj', 'artists.obj')
		if progr:
			fc = lambda r: f"{r['scanStatus']['count']} <- {r['scanStatus']['count']-sc}" if r['scanStatus']['count'] > sc else sc
			fs = lambda r: f"scanning: {r['scanStatus']['scanning']} | count: {fc(r)}"
			with tqdm(desc=fs(r), bar_format='{desc} [{elapsed}]', position=0) as pbar:
				while True:
					sleep(1)
					pbar.update(1)
					if not pbar.n % 30:
						r = _state.connector.conn.getScanStatus()
						if not r['scanStatus']['scanning']: return pbar.set_description_str(fs(r))
	from pprint import pprint
	pprint(r, indent=1, sort_dicts=False)

''' --------------- sessions ---------------
a session file cache/sess.<created>.obj holds {'name', 'choices'}: albums, then optionally a Separator and song matches.
within each part an entry (label + id) is kept once, sorted by label; equal labels with different ids are kept both
the starlog is the session sess.0.obj: filled by the star button of the web app, listed first, fixed name, no file while empty '''

STARLOG = 'starlog'

def sessIsStar(fname):
	return os.path.basename(fname) == 'sess.0.obj'

def sessLoad(fname):
	with open(fname, mode="rb") as f: return pickle.load(f)

def sessSave(fname, name, choices):
	with open(fname, mode="wb") as f: pickle.dump({'name': name, 'choices': choices}, f)

def sessLabel(fname, name):
	if sessIsStar(fname): return f"\u2605 {name}"
	return f"{name.ljust(70)}{strftime('%Y-%m-%d %H:%M:%S', localtime(int((fname.split('.'))[-2])))}"

def sessList():
	''' all sessions, newest first; the starlog on top '''
	files = sorted(glob(sd + './cache/sess.*'), key=os.path.getmtime, reverse=True)
	files = [f for f in files if sessIsStar(f)] + [f for f in files if not sessIsStar(f)]
	return [Choice(fname, name=sessLabel(fname, sessLoad(fname)['name'])) for fname in files]

def splitChoices(choices, keep=None):
	''' (label, id) entries of the albums (with those found by keyword) and of the songs (after the separator); keep: filter '''
	albums, songs = set(), set()
	part = albums
	for c in choices:
		if not c.value: # the separator
			part = albums if c.get('kind') == 'k' else songs
			continue
		if keep is None or keep(c): part.add((c.name, c.value))
	return albums, songs

def joinChoices(albums, songs):
	''' (label, id) entries (a set, or the keys of a dict) to list choices sorted by label, songs after a separator; used by all album lists '''
	choices = [Choice(id, name=name) for name, id in sorted(albums)]
	if len(songs): choices.append(Separator())
	return choices + [Choice(id, name=name) for name, id in sorted(songs)]

def getSessions():
	''' c-s in the album list: store all or the selected albums as a new session, or add them to one '''
	_state.sessions, alIds = [], state.selChoice

	_state.call.append(lambda: listAlbums())
	args['sessmode'] = 'selected' if state.marked else 'all' # preselect
	show(prompt.modeSession)
	if state.sig == "\x08":
		return clear()
	selected = True if state.selChoice == 'selected' else False
	args['sessmode'] = state.selChoice

	_state.sessions = sessList()
	if len(_state.sessions):
		show(prompt.pickSession)
		if state.sig == "\x08":
			return clear()
		if state.sig != "\x2B" and state.selChoice: # a session picked; c-a or the first entry: new one
			return expandSession(selected, alIds)
	show(prompt.nameSession)
	if state.sig == "\x08":
		return clear()
	makeSession(selected, alIds)

def trimSession():
	''' delete in a session: remove the selected entries; False if nothing is left (the session is removed) '''
	sess = sessLoad(state.sess)
	albums, songs = splitChoices(sess['choices'], keep=lambda c: c.value not in state.selChoice)
	if not len(albums) and not len(songs):
		_state.sessions = []
		os.remove(state.sess)
		return False
	_state.choices = joinChoices(albums, songs)
	sessSave(state.sess, sess['name'], _state.choices)
	return True

def expandSession(selected=False, alIds=[]):
	''' add the list shown (all or the selected) to the session picked '''
	sess = sessLoad(state.selChoice)
	old = splitChoices(sess['choices'])
	new = getSessionChoices(*old, selected, alIds)
	sessSave(state.selChoice, sess['name'], new)
	added = countChoices(new) - sum(map(len, old))
	known = countChoices(getSessionChoices(selected=selected, alIds=alIds)) - added
	state.note = f"{added} added to '{sess['name']}'" + (f", {known} already there" if known else "")

def countChoices(choices):
	return sum(1 for c in choices if c.value)

def getSessionChoices(albums=frozenset(), songs=frozenset(), selected=False, alIds=[]):
	''' the list shown (all, or the selected only) merged with albums / songs (entries of a session) '''
	keep = (lambda c: c.value in alIds) if selected else None
	al, so = splitChoices(_state.choices, keep)
	return joinChoices(albums | al, songs | so)

def makeSession(selected=False, alIds=[]):
	fname = os.path.join(sd, f"./cache/sess.{int(time())}.obj")
	_state.sessions.insert(0, Choice(fname, name=sessLabel(fname, state.selChoice)))
	byKeyword = any(c.get('kind') == 'k' for c in _state.choices) # stored with the other albums
	choices = getSessionChoices(selected=selected, alIds=alIds) if selected or byKeyword else _state.choices
	sessSave(fname, state.selChoice, choices)
	state.note = f"{countChoices(choices)} stored in '{state.selChoice}'"

def sessPath(sid):
	return os.path.join(sd, f"./cache/sess.{int(sid)}.obj")

def sessInfo(fname):
	sess = sessLoad(fname)
	albums, songs = splitChoices(sess['choices'])
	created = int((fname.split('.'))[-2])
	return {'id': created, 'name': sess['name'], 'albums': len(albums), 'songs': len(songs),
		'created': strftime('%Y-%m-%d %H:%M', localtime(created)) if created else ''}

def starInfo():
	''' the starlog, also while empty (no file) '''
	fname = sessPath(0)
	if os.path.isfile(fname): return sessInfo(fname)
	return {'id': 0, 'name': STARLOG, 'albums': 0, 'songs': 0, 'created': ''}

def webSess(req):
	'''
	web app session requests (web.py): {'op': list | starred | get | new | add | remove | rename | delete, 'id', 'name', 'items', 'ids'}
		items: [[id, label, kind]], kind 's' for songs (after the separator), else albums; ids: [id]
		the starlog (id 0) is always listed and found; emptied or deleted it is cleared, not gone; no rename
	returns a dict; {'error', 'status'} on failure
	the CLI keeps showing what it shows; its session list is re-read on next use
	'''
	import json
	def name(v):
		v = str(v or '').strip()
		if not v or len(v) > 200: raise ValueError('invalid name')
		return v
	def items(v):
		albums, songs = set(), set()
		for e in v or []:
			id, label, kind = (list(e) + [None, None, None])[:3]
			if not isinstance(id, str) or not id or not isinstance(label, str): raise ValueError('invalid items')
			(songs if kind == 's' else albums).add((label, id))
		if not albums and not songs: raise ValueError('no items')
		return albums, songs
	try:
		req = json.loads(req)
		op = req.get('op')
		if op == 'list':
			return {'sessions': [starInfo()] + [sessInfo(c.value) for c in sessList() if not sessIsStar(c.value)]}
		if op == 'starred':
			fname = sessPath(0)
			return {'ids': [c.value for c in sessLoad(fname)['choices'] if c.value] if os.path.isfile(fname) else []}
		if op == 'new':
			n, (albums, songs) = name(req.get('name')), items(req.get('items'))
			sid = int(time())
			while os.path.exists(sessPath(sid)): sid += 1
			sessSave(sessPath(sid), n, joinChoices(albums, songs))
			_state.sessions = []
			return sessInfo(sessPath(sid))
		fname = sessPath(req.get('id'))
		star = sessIsStar(fname)
		if os.path.isfile(fname): sess = sessLoad(fname)
		elif star: sess = {'name': STARLOG, 'choices': []}
		else: return {'error': 'session not found', 'status': 404}
		match op:
			case 'get':
				return {**(starInfo() if star else sessInfo(fname)), 'choices': sess['choices']}
			case 'add':
				albums, songs = splitChoices(sess['choices'])
				al, so = items(req.get('items'))
				sessSave(fname, sess['name'], joinChoices(albums | al, songs | so))
			case 'remove':
				ids = set(str(i) for i in req.get('ids') or [])
				albums, songs = splitChoices(sess['choices'], keep=lambda c: c.value not in ids)
				_state.sessions = []
				if not albums and not songs:
					if os.path.isfile(fname): os.remove(fname)
					return starInfo() if star else {'deleted': True}
				sessSave(fname, sess['name'], joinChoices(albums, songs))
			case 'rename':
				if star: raise ValueError("the starlog can't be renamed")
				sessSave(fname, name(req.get('name')), sess['choices'])
			case 'delete':
				if os.path.isfile(fname): os.remove(fname)
				_state.sessions = []
				return starInfo() if star else {'deleted': True}
			case _:
				return {'error': 'unknown request', 'status': 400}
		_state.sessions = []
		return sessInfo(fname)
	except (ValueError, TypeError, AttributeError) as e:
		return {'error': str(e) or 'invalid request', 'status': 400}
	except Exception as e:
		return {'error': type(e).__name__, 'status': 500}

def getStations():
	_state.choices = []
	for k, v in cfg.radio.items():
		_state.choices.append(Choice(v, name=k))
	state.type = 'radio'
	state.numRes = len(cfg.radio)
	_state.call.append(lambda: listStations())
	clear()

def updateGenres():
	r = _state.connector.conn.getGenres()
	if 'genre' in r['genres']:
		_r = []
		for itm in r['genres']['genre']:
			if not 'albumCount' in itm: itm['albumCount'] = 0
			_r.append(itm)
		for itm in sorted(_r, key=lambda d: d['albumCount'], reverse=True):
			_state.choices.append(Choice(itm['value'], name=f"{itm['value']} ({itm['albumCount']})"))	
		with open(os.path.join(sd, './cache/genres.obj'), mode="wb") as f:
			pickle.dump(_state.choices, f)
		staleIfScanning('genres.obj')

def updateArtists():
	r = _state.connector.conn.getArtists()
	for index in r['artists']['index']:
		for artist in index['artist']:
			_state.choices.append(Choice(artist['id'], name=f"{artist['name']}"))
	with open(os.path.join(sd, './cache/artists.obj'), mode="wb") as f:
		pickle.dump(_state.choices, f)
	staleIfScanning('artists.obj')

def staleCache(*names):
	''' mark genre/artist caches outdated (mtime 0): used until then, updated on next use (listGenres, listArtists) '''
	for name in names:
		path = os.path.join(sd, 'cache', name)
		if os.path.isfile(path): os.utime(path, (0, 0))

def staleIfScanning(name):
	''' an update during a server scan may miss what is still being scanned: update again on next use '''
	try:
		if _state.connector.conn.getScanStatus()['scanStatus']['scanning']: staleCache(name)
	except Exception: pass


''' --------------- processing ---------------
prompt_toolkit is leaking memory, so we create a new process for each prompt
- pool used to minimize latency
	1) event loop using threading: dispatch()->pman()->show()
	2) child process pool (size=2), waiting for prompt tasks '''

def wndPopper():
	while True: 
		try: q = _state.wndQs.pop()
		except IndexError: break
		else:
			try: q.put(None)
			except: pass

def qCloser(qin, qout):
	if not hasattr(qin, 'cancel_join_thread'): return # in-process queues
	qin.close()
	qout.close()
	qin.cancel_join_thread()
	qout.cancel_join_thread()

def show(fn):
	shareState = copy(state)
	if fn in {prompt.listAlbums, prompt.listArtists, prompt.listGenres}:
		shareState.choices = _state.choices
	elif fn in {prompt.listSessions, prompt.pickSession}:
		shareState.sessions = _state.sessions
	elif fn in {prompt.getAlbumDetailsById}:
		shareState.alProp = _state.alProp
	elif fn == web.app:
		shareState.server = cfg.server
	else:
		shareState.mode = args['mode']
		shareState.action = args['action'] if 'action' in args else None
		shareState.sessmode = args['sessmode'] if 'sessmode' in args else None

	# threaded modules spin up on demand
	match fn:
		case web.app:
			_state.web = p = tmake(web.run, local=True)
			p[0].start()

		case window.coverArt | window.manual:
			p = pmake(window.run)
			p[0].start()
			_state.wndQs.append(p[2])
			shareState.sd = sd

		case _:
			while True:
				try: p = _state.pool.popleft()
				except IndexError: sleep(0.05)
				else: break
			_state.iter.set()

	(_, qin, qout, evParent, evChild) = p
	qout.put(fn)
	qout.put(shareState)
	evChild.set()
	del shareState

	while not evTerm.is_set():
		try:
			evParent.wait()
			r = qin.get()
		except Exception:
			return qCloser(qin, qout)

		# on state object (i.e. prompt returning)
		if isinstance(r, State):
			wndPopper()
			break

		# instructions not requiring a new prompt
		if r == "\x00":
			if len(_state.wndQs): wndPopper()
			return qCloser(qin, qout)
		elif r.startswith("\x01"):
			try:
				alId = (r.split("\0"))[1]
				opendir(getAlbumPathById(alId))
			except:
				opendir(getAlbumPathById(state.alId))
		elif r.startswith("\x02\0"):
			# web app: open dir and reply whether it was found
			try:
				path = getAlbumPathById((r.split("\0"))[1])
				ok = bool(path) and os.path.isdir(path)
				if ok: opendir(path)
			except Exception:
				ok = False
			qout.put(ok)
		elif r.startswith("\x03\0"):
			# web app: look up details using the main thread's connection
			try:
				details = albumDetails(r.split("\0", 1)[1])
			except Exception:
				details = None
			qout.put(details)
		elif r.startswith("\x07"):
			try:
				alId = (r.split("\0"))[1]
				if len(_state.wndQs) and alId == state.alId:
					wndPopper()
				else:
					state.alId = alId
					tWndCoverArt()
			except:
				if len(_state.wndQs): wndPopper()
				else: tWndCoverArt()
		elif r == "\x10":
			import webbrowser
			webbrowser.open(f"http://{cfg.server['web']['ip']}:{cfg.server['web']['port']}", new=2, autoraise=True)
		elif r.startswith("\x20\0"):
			_, foo, mode, payload = r.split("\0")
			try:
				labels = {id: label for id, label, kind in json.loads(payload)}
				qout.put(add(labels, silent=True, foo=foo, mode=mode, labels=labels))
			except Exception as e:
				qout.put({'error': f"Add failed ({type(e).__name__})"})
		elif r == "\x30":
			qout.put(list(_state.choices)) # shallow copy: the web thread reads it while this one goes on
		elif r.startswith("\x40\0"):
			# web app: session request (json), reply a dict
			qout.put(webSess(r[2:]))
		elif r == "\x42":
			tWndManual()

	qCloser(qin, qout)
	if r.sig == KeyboardInterrupt: raise KeyboardInterrupt

	state.selChoice, state.selChoiceIdx = r.selChoice, r.selChoiceIdx
	state.sig, state.fuzzy = r.sig, r.fuzzy
	state.typed = getattr(r, 'typed', None)
	state.marked = getattr(r, 'marked', False)
# end show()

def pmake(target, tty=None):
	qe = (mpQueue(), mpQueue(), mpEvent(), mpEvent())
	if tty is not None:
		return (Process(target=target, daemon=True, args=(*qe, evTerm, tty)), *qe)
	return (Process(target=target, daemon=True, args=(*qe, evTerm)), *qe)

def tmake(target, local=False):
	''' local: in-process queues and events, nothing pickled (the web app) '''
	qe = (Queue(), Queue(), tEvent(), tEvent()) if local else (mpQueue(), mpQueue(), mpEvent(), mpEvent())
	return (Thread(target=target, daemon=True, args=(*qe,)), *qe)

def pman():
	tty = True if os.name == 'posix' else False
	while not evTerm.is_set():
		p = pmake(prompt.run, tty)
		_state.pool.append([*p])
		_state.procs.append(p[0])
		p[0].start()
		_state.iter.wait()
		_state.iter.clear()

	try: _state.tpe.shutdown(wait=True, cancel_futures=True)
	except: pass

	for p in _state.procs:
		p.terminate()
		p.join()

def dispatch(man=True, exit=True):
	if man:
		t = Thread(target=pman)
		t.start()
	try:
		while True:
			try:
				_call = _state.call.pop()
				if not _call: raise IndexError
			except IndexError: break
			_call()
		if _state.remote is not None: _state.remote.join()
	except KeyboardInterrupt: pass
	except Exception as e: raise e
	finally:
		if man:
			evTerm.set()
			_state.iter.set()
			t.join()
	if exit: sys.exit(0)


def main():
	global args, _state, state, lock, evTerm
	clean()

	parser = ArgumentParser(description='foosonic client')
	parser.add_argument('-v', '--version', action='version', version='0.4.3')
	parser.add_argument('-a', '--add', help='add to foobar, such as <id1>[,<id2>]', required=False)
	parser.add_argument('-f', '--foo', help='set foo: local | remote', required=False)
	parser.add_argument('-l', '--size', help='list size, such as 50: start list (newest, random; default 25) and -s -y -g -ar results (default all); genres and artists picked in the app are always listed in full', required=False)
	parser.add_argument('-s', '--search', help='search albums: words match artist + album in any order, "exact phrase"; also albums by keyword (needs server support) and songs by track artist, title and album; filters year: genre: artist: (see -y -g -ar); combinable with -y -g -ar', required=False)
	parser.add_argument('-sa', '--searchall', help='issue search query with artist lookup', required=False)
	parser.add_argument('-y', '--year', help='albums by year: 1979 | 1975-1985 | 1990- | -1969 | 90s, comma = or', required=False)
	parser.add_argument('-g', '--genre', help='albums by *genre*: comma = or, ! = not, such as "rock,!psych"', required=False)
	parser.add_argument('-ar', '--artist', help='albums by *artist* and their tracks on other albums: comma = or, ! = not', required=False)
	parser.add_argument('-i', '--details', help='print details via id', required=False)
	parser.add_argument('-m', '--mode', help='set mode: stream | fs', required=False)
	parser.add_argument('-r', '--radio', help='select radio station', action='store_true', required=False)
	parser.add_argument('-ug', '--updategenres', help='update genre cache (otherwise updated monthly and after --scan)', action='store_true', required=False)
	parser.add_argument('-uar', '--updateartists', help='update artist cache (otherwise updated monthly and after --scan)', action='store_true', required=False)
	parser.add_argument('-ual', '--updatealbums', help='rebuild the album catalog used by -s -y -g -ar (run after retagging; otherwise rebuilt after --scan and every catalogDays in _config.py, default 7)', action='store_true', required=False)
	parser.add_argument('-uall', '--updateall', help='update all of the above: genres, artists, albums', action='store_true', required=False)
	parser.add_argument('-gg', '--genres', help='list genres', action='store_true', required=False)
	parser.add_argument('-aa', '--artists', help='list artists', action='store_true', required=False)
	parser.add_argument('-ss', '--sessions', help='list sessions', action='store_true', required=False)
	parser.add_argument('-rand', '--random', help='list random albums', action='store_true', required=False)
	parser.add_argument('--scan', help='initiate rescan. --scan <argv> to check done', nargs='?', const=True, default=False)
	parser.add_argument('--status', help='print status', action='store_true', required=False)
	args = vars(parser.parse_args())
	# end argparse

	_state, state, _state.connector = _State(), State(), connection.LibSoniConn()
	lock, evTerm = Lock(), mpEvent()

	try:
		args['size'] = _size = int(args['size'])
		if args['size'] <= 0: raise ValueError
	except:
		args['size'] = 25
		_size = sys.maxsize
	finally:
		state.size = args['size']
		state._size = _size

	if args['searchall']:
		args['search'] = args['searchall']
		searchall = True
	else:
		searchall = False

	if args['mode']:
		if (args['mode'] == 'stream' or args['mode'] == 'fs'): pass
		else: args['mode'] = 'fs'

	if args['radio']:
		_state.call.append(lambda: getStations())
		dispatch()

	# combined search: -s -y -g -ar (and keywords in -s); -sa keeps the server search with artist lookup
	if not searchall and (args['search'] or args['year'] or args['genre'] or args['artist']):
		try:
			q = query.build(args['search'], args['year'], args['genre'], args['artist'])
		except ValueError as e:
			print(e)
			sys.exit(1)
		# without a catalog (server unreachable on first use) fall back to the single criterion searches
		fallback, used = None, [k for k in ('search', 'year', 'genre', 'artist') if args[k]]
		if used == ['search'] and q.textOnly:
			fallback = lambda: getSearch(args['search'], state._size)
		elif used == ['year'] and re.fullmatch(r'\s*\d{4}\s*(-\s*\d{4}\s*)?', args['year']):
			fallback = lambda: getAlbumsByYear(args['year'], state._size)
		elif used == ['genre'] and not re.search(r'[,!]', args['genre']):
			fallback = lambda: getAlbumsByGenre(args['genre'], state._size)
		_state.call.append(lambda: getRefined(q, state._size, fallback))
		dispatch()

	if args['genres']:
		_state.call.append(lambda: listGenres())
		dispatch()

	if args['artists']:
		_state.call.append(lambda: listArtists())
		dispatch()

	if args['sessions']:
		_state.call.append(lambda: listSessions())
		dispatch()

	if args['search']: # -sa
		_state.call.append(lambda: getSearch(args['search'], state._size, _all=searchall))
		dispatch()

	if args['scan'] or args['status']:
		_state.call.append(lambda: scan(start=args['scan'], progr=(args['scan'] is not True)))
		dispatch(man=False)

	if args['add']:
		_state.call.append(lambda: add(args['add'].split(',')))
		dispatch(man=False, exit=True)

	# cache updates: any combination of -ug -uar -ual, or -uall; runs all requested, then exits
	updates = [(label, fn) for key, label, fn in (('updategenres', 'genres', updateGenres), ('updateartists', 'artists', updateArtists), ('updatealbums', 'albums', updateAlbums)) if args[key] or args['updateall']]
	if updates:
		for label, fn in updates:
			print(f"updating {label}..")
			_state.choices = [] # updateGenres/updateArtists append to it
			_state.call.append(fn)
			dispatch(man=False, exit=False)
		print("done")
		sys.exit(0)

	if args['details']:
		if not "://" in args['details']:
			_state.call.append(lambda: getAlbumDetailsById(args['details']))
			dispatch()

	if args['random']:
		_state.call.append(lambda: getAlbums('random', state.size))
		dispatch()

	# default mode
	_state.call.append(lambda: getAlbums('newest', state.size))
	dispatch()

# end main()

if __name__ == "__main__":
	import sys, os, re, pickle, json
	from libsonic.errors import DataNotFoundError
	from multiprocessing import (Event as mpEvent, Queue as mpQueue, Process)
	from threading import (Event as tEvent, Thread, Lock)
	from queue import Queue
	from concurrent.futures import ThreadPoolExecutor, as_completed
	from functools import partial
	from glob import glob
	from subprocess import call, Popen
	from argparse import ArgumentParser
	from copy import copy
	from collections import deque
	from time import time, time_ns, strftime, localtime, sleep
	from datetime import datetime, timezone
	from random import shuffle
	from tqdm import tqdm
	from foosonic import prompt, window, remote, web, connection, query, catalog
	from _config import cfg

	sd = os.path.dirname(os.path.realpath(__file__))
	args, _state, state, lock, evTerm = (None,) * 5

	main()
	sys.exit(0)
