'''
search query parsing and matching for the local album catalog

	text words   all must appear in "artist name", any order:   floyd wall
	"a phrase"   must appear as is:                             "the wall"
	year:        1979 | 1975-1985 | 1990- | -1969 | 90s | 1970s, comma = or
	genre:       part of the genre name, comma = or, ! = not:  genre:rock,!psych
	artist:      part of the artist name, comma = or, ! = not:  artist:floyd
	-genre:x     same as genre:!x (also -artist:)
	short keys:  y: g: a:
'''
import re, unicodedata

# latin letters that NFKD doesn't reduce to ascii; keep in sync with static/script.js
_fold = {'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'ø': 'o', 'ł': 'l', 'đ': 'd', 'ð': 'd', 'þ': 'th',
	'ı': 'i', 'ħ': 'h', 'ŧ': 't', 'ŋ': 'n', '·': ''}
_foldRe = re.compile('[' + ''.join(_fold) + ']')
_keys = {'year': 'year', 'y': 'year', 'genre': 'genre', 'g': 'genre', 'artist': 'artist', 'a': 'artist', 'ar': 'artist'}
_token = re.compile(r'(-?)([A-Za-z]+):("([^"]*)"?|\S*)|"([^"]*)"?|(\S+)')

def norm(s):
	''' lower case, accents removed: "Mötley Crüe" -> "motley crue", "Ágætis" -> "agaetis", "Altın" -> "altin" '''
	s = str(s or '')
	if s.isascii(): return s.lower() # nothing to fold
	s = unicodedata.normalize('NFKD', s)
	s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
	return _foldRe.sub(lambda m: _fold[m.group(0)], s)

def parseYears(s):
	''' "1979,1990-,90s" -> [(1979, 1979), (1990, 9999), (1990, 1999)]; raises ValueError '''
	ranges = []
	for part in str(s).split(','):
		part = part.strip().lower()
		if not part: continue
		if m := re.fullmatch(r'(\d{2}|\d{4})s', part):
			d = int(m.group(1))
			if d < 100: d += 2000 if d < 30 else 1900
			if d % 10: raise ValueError(f"not a decade: {part}")
			ranges.append((d, d + 9))
		elif m := re.fullmatch(r'(\d{4})?\s*-\s*(\d{4})?', part):
			if not (m.group(1) or m.group(2)): raise ValueError(f"invalid year range: {part}")
			lo, hi = int(m.group(1) or 0), int(m.group(2) or 9999)
			if lo > hi: lo, hi = hi, lo
			ranges.append((lo, hi))
		elif re.fullmatch(r'\d{4}', part):
			ranges.append((int(part), int(part)))
		else:
			raise ValueError(f"invalid year: {part}")
	return ranges

def parseList(s):
	''' "rock,!psych" -> (['rock'], ['psych']), normalized '''
	inc, exc = [], []
	for part in str(s).split(','):
		part = part.strip()
		neg = part.startswith('!')
		part = norm(part.lstrip('!').strip())
		if part: (exc if neg else inc).append(part)
	return inc, exc

class Query:
	def __init__(self):
		self.text = []          # normalized terms, all must match artist + name
		self.raw = []           # text terms as typed (for the server side song search)
		self.years = []         # [(lo, hi)], any
		self.genres = ([], [])  # (include any, exclude all)
		self.artists = ([], [])

	def add(self, key, value, neg=False):
		if key == 'year':
			self.years += parseYears(value)
		else:
			inc, exc = parseList(value)
			target = self.genres if key == 'genre' else self.artists
			if neg: inc, exc = [], inc + exc
			target[0].extend(inc)
			target[1].extend(exc)

	def addText(self, s):
		for m in _token.finditer(str(s or '')):
			neg, key, val, qval, phrase, word = m.groups()
			if key is not None and key.lower() in _keys:
				self.add(_keys[key.lower()], qval if qval is not None else val, neg == '-')
				continue
			t = phrase if phrase is not None else m.group(0)
			if t.strip():
				self.raw.append(t.strip())
				if n := norm(t).strip(): self.text.append(n)

	@property
	def empty(self):
		return not (self.text or self.years or any(self.genres) or any(self.artists))

	@property
	def textOnly(self):
		return bool(self.text) and not (self.years or any(self.genres) or any(self.artists))

	def filters(self, artist, year, genre):
		''' all criteria except free text '''
		if self.years and not (year and any(lo <= year <= hi for lo, hi in self.years)): return False
		inc, exc = self.genres
		if inc and not any(g in genre for g in inc): return False
		if exc and any(g in genre for g in exc): return False
		inc, exc = self.artists
		if inc and not any(a in artist for a in inc): return False
		if exc and any(a in artist for a in exc): return False
		return True

	def match(self, artist, name, year, genre):
		''' artist, name, genre normalized (see norm()) '''
		if self.text:
			hay = f"{artist} {name}"
			if not all(t in hay for t in self.text): return False
		return self.filters(artist, year, genre)

def build(search=None, year=None, genre=None, artist=None):
	''' combine cli flags and keyword text into one query; raises ValueError '''
	q = Query()
	if search: q.addText(search)
	if year: q.add('year', year)
	if genre: q.add('genre', genre)
	if artist: q.add('artist', artist)
	return q
