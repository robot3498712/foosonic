/**
 * foosonic webapp
 */

var onpage = 0,
	lastpage = 0,
	pagedata = [],
	built = [],
	observer = null,
	albumIds = [],
	busy = false,
	allData = [], // [id, name, normalized name, kind ('a' album, 'k' album found by keyword, 's' song)]
	byId = new Map(), // id -> item of allData
	sess = null, // the session shown (page /s/<id>): {id, name, albums, songs, created}
	barMode = 'foo', // action bar: 'foo' foobar actions, 'sess' session actions
	starred = new Set(), // ids in the starlog (session id 0)
	perPage = 60,
	filter = { key: '', terms: [], query: '', shown: 0, list: [], timer: null }
;

const zoomIcon = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/></svg>';

function showEl(sel) { $(sel).removeClass('hidden'); }
function hideEl(sel) { $(sel).addClass('hidden'); }

var lightbox = {
	token: 0,
	tile: null,
	open: function(tile) {
		let token = ++lightbox.token, full = new Image();
		lightbox.tile = tile;
		popin.hide();
		showWait();
		document.getElementById('lightbox').focus({ preventScroll: true });
		full.alt = "";
		full.onload = function() {
			if (token === lightbox.token) $('#lightbox').empty().append(full);
		};
		full.onerror = function() {
			if (token === lightbox.token) lightbox.unbox();
		};
		full.src = tile.querySelector('img').dataset.src.replace('/250/', '/');
	},
	unbox: function() {
		if (busy) return;
		lightbox.token++;
		showWait(true);
		focusTile(lightbox.tile);
		lightbox.tile = null;
	}
};

// hover preview: enlarged cover beside the tile (right, else left) once the mouse rests on it
var popin = {
	delay: 150, // ms of rest
	warm: 60, // ms when moving on from an open pop-in
	min: 240, // px; smallest size when shrunk to fit
	el: null,
	img: null,
	grace: 100, // ms the backdrop stays after leaving a cover
	cover: null,
	timer: null,
	bd: null,
	bdTimer: null,
	x: null, // last mouse position over a cover
	y: null,
	init: function() {
		popin.bd = document.createElement("div");
		popin.bd.className = "popin-backdrop";
		popin.bd.setAttribute("aria-hidden", "true");
		document.body.appendChild(popin.bd);
		popin.el = document.createElement("div");
		popin.el.className = "popin";
		popin.el.setAttribute("aria-hidden", "true");
		popin.img = document.createElement("img");
		popin.img.alt = "";
		popin.el.appendChild(popin.img);
		document.body.appendChild(popin.el);
	},
	// mouse moved over a cover: (re)start the rest timer.
	// content scrolled under a resting mouse doesn't count; the star and zoom buttons open no pop-in (an open one stays)
	move: function(cover, ev) {
		if (ev.target.closest('.star, .zoom')) {
			if (cover !== popin.cover) clearTimeout(popin.timer);
			return;
		}
		if (ev.screenX === popin.x && ev.screenY === popin.y) return;
		popin.x = ev.screenX;
		popin.y = ev.screenY;
		if (cover === popin.cover) return; // shown already
		clearTimeout(popin.timer);
		clearTimeout(popin.bdTimer); // a backdrop still up from the last cover stays up
		popin.timer = setTimeout(function() { popin.show(cover); },
			popin.bd.classList.contains('show') ? popin.warm : popin.delay);
	},
	show: function(cover) {
		let thumb = cover.querySelector('img');
		if (!thumb || thumb.classList.contains('lazy') // not loaded yet
			|| busy || !$('#lightbox').hasClass('hidden')) {
			popin.hide();
			return;
		}
		popin.cover = cover;
		$('.tile.popin-src').removeClass('popin-src popin-flip');
		let tile = $(cover).closest('.tile').addClass('popin-src');
		clearTimeout(popin.bdTimer);
		popin.bd.classList.add('show');

		// show the thumbnail at once, swap in the full size image when loaded
		let full = thumb.src.replace('/250/', '/');
		popin.img.src = thumb.src;
		let pre = new Image();
		pre.onload = function() {
			if (popin.cover === cover) popin.img.src = full;
		};
		pre.src = full;

		// one edge on the cover's middle line: right of it if there is room, else the side with more;
		// vertically centered on the cover, between the top bar and the action bar; shrunk to fit (not below popin.min)
		let el = popin.el;
		el.style.width = ''; // back to the css size
		let r = cover.getBoundingClientRect(),
			size = el.offsetWidth,
			m = 12,
			minTop = m,
			maxBottom = window.innerHeight - m,
			midX = r.left + r.width / 2,
			midY = r.top + r.height / 2,
			right = window.innerWidth - m - midX,
			left = midX - m,
			x, y
		;
		let bar = document.querySelector('.ctrl-container:not(.hidden)');
		if (bar) minTop = Math.max(minTop, bar.getBoundingClientRect().bottom + m);
		bar = document.querySelector('.foo-container:not(.hidden)');
		if (bar) maxBottom = Math.min(maxBottom, bar.getBoundingClientRect().top - m);

		let toRight = right >= size || right >= left,
			fit = Math.max(popin.min, Math.min(size, toRight ? right : left, maxBottom - minTop));
		if (fit !== size) el.style.width = `${size = fit}px`;
		x = toRight ? midX : midX - size;
		tile.toggleClass('popin-flip', toRight); // star and zoom button to the uncovered left half
		x = Math.min(Math.max(m, x), window.innerWidth - size - m);
		y = Math.min(Math.max(minTop, midY - size / 2), maxBottom - size);

		el.classList.remove('show');
		el.style.left = `${x}px`;
		el.style.top = `${y}px`;
		// grow out of the hovered cover
		el.style.transformOrigin = `${midX - x}px ${midY - y}px`;
		void el.offsetWidth; // restart the transition
		el.classList.add('show');
	},
	// mouse left a cover: pop-in goes now, backdrop after the grace period
	leave: function() {
		popin.close();
		clearTimeout(popin.bdTimer);
		popin.bdTimer = setTimeout(popin.hide, popin.grace);
	},
	// pop-in and backdrop go now (click, scroll, page change, Esc, ...)
	hide: function() {
		popin.close();
		clearTimeout(popin.bdTimer);
		if (popin.bd) popin.bd.classList.remove('show');
	},
	close: function() {
		clearTimeout(popin.timer);
		popin.timer = null;
		popin.cover = null;
		if (popin.el) popin.el.classList.remove('show');
		$('.tile.popin-src').removeClass('popin-src popin-flip');
	}
};

function pageTiles() {
	return Array.from(document.querySelectorAll('#page-' + onpage + ' .tile'));
}

function revealTile(tile) {
	let rect = tile.getBoundingClientRect(),
		top = document.querySelector('.ctrl-container').getBoundingClientRect().bottom + 4,
		bar = document.querySelector('.foo-container:not(.hidden)'),
		bottom = (bar ? bar.offsetTop : window.innerHeight) - 4;
	if (rect.top < top || rect.height > bottom - top) window.scrollBy(0, rect.top - top);
	else if (rect.bottom > bottom) window.scrollBy(0, rect.bottom - bottom);
}

function focusTile(tile) {
	if (!tile) return;
	tile.focus({ preventScroll: true });
	revealTile(tile);
}

// the tile one row up (-1) or down (1), nearest in x; rows differ around the headings
function rowTile(tiles, tile, step) {
	let rows = [...new Set(tiles.map(t => t.offsetTop))],
		top = rows[rows.indexOf(tile.offsetTop) + step],
		dist = t => Math.abs(t.offsetLeft - tile.offsetLeft);
	return tiles.filter(t => t.offsetTop === top).sort((a, b) => dist(a) - dist(b))[0];
}

function onNavigate(act) {
	let prev = onpage,
		inGrid = document.activeElement.closest('.tile');
	switch(true) {
		case act == 'f':
			onpage = 0;
			break;
		case act == 'p':
			onpage = Math.max(0, onpage - 1);
			break;
		case act == 'n':
			onpage = Math.min(lastpage, onpage + 1);
			break;
		case act == 'l':
			onpage = lastpage;
			break;
		default: // selected
			onpage = Math.min(lastpage, Math.max(0, parseInt(act) || 0));
	}
	if (onpage == prev) return;
	popin.hide();
	hideEl(`div#page-${prev}`);
	updateNav();
	window.scrollTo(0, 0);
	buildPage(onpage);
	showEl(`div#page-${onpage}`);
	if (inGrid) focusTile(pageTiles()[0]);
}

function updateNav() {
	let count = filter.terms.length ? `${filter.shown} of ${allData.length} albums` : `${allData.length} albums`;
	if (lastpage > 0) count += ` · page ${onpage+1} of ${lastpage+1}`;
	$('#ctrl-select').val(onpage);
	$('div.ctrl span.label').text(count);
	$('.ctrlf, .ctrlp').prop('disabled', onpage == 0);
	$('.ctrln, .ctrll').prop('disabled', onpage == lastpage);
	$('.ctrl .nav').toggleClass('hidden', lastpage == 0);
}

// lower case, accents removed: "Mötley" -> "motley", "Ágætis" -> "agaetis", "Altın" -> "altin"
// foldMap: latin letters that NFKD doesn't reduce to ascii; keep in sync with foosonic/query.py
const foldMap = { 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'ø': 'o', 'ł': 'l', 'đ': 'd', 'ð': 'd', 'þ': 'th',
	'ı': 'i', 'ħ': 'h', 'ŧ': 't', 'ŋ': 'n', '·': '' };
function norm(s) {
	return String(s ?? '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
		.replace(/[æœßøłđðþıħŧŋ·]/g, c => foldMap[c]);
}

// words must all appear, in any order; "quoted text" must appear as is
function parseQuery(q) {
	let terms = [], m, re = /"([^"]*)"?|(\S+)/g;
	while ((m = re.exec(q)) !== null) {
		let t = norm(m[1] ?? m[2]).trim();
		if (t) terms.push(t);
	}
	return terms;
}

function applyFilter() {
	clearTimeout(filter.timer);
	let q = document.getElementById('search').value,
		terms = parseQuery(q),
		key = terms.join('\u0000')
	;
	$('#search-clear').toggleClass('hidden', q === '');
	if (key === filter.key) return;
	filter.key = key;
	filter.terms = terms;
	filter.query = q.trim();
	render(terms.length ? allData.filter(item => terms.every(t => item[2].includes(t))) : allData);
}

// (re)build paging and the page containers for a list of [id, name, normalized name]
function render(list) {
	let container = document.getElementById("container"),
		sel = document.getElementById("ctrl-select")
	;
	popin.hide();
	$(container).children('.page, #no-results').remove();
	sel.innerHTML = '';

	pagedata = [];
	for (let k=0; k<list.length; k+=perPage) {
		pagedata.push(list.slice(k, k + perPage));
	}
	built = [];
	onpage = 0;
	lastpage = Math.max(0, pagedata.length - 1);
	filter.shown = list.length;
	filter.list = list;

	for (let page=0; page<pagedata.length; page++) {
		let opt = document.createElement("option");
		opt.value = page;
		opt.textContent = `${page+1}: ` + String(pagedata[page][0][1] ?? '').split(' ', 3).join(' ');
		sel.appendChild(opt);

		let cp = document.createElement("div");
		cp.id = `page-${page}`;
		cp.className = page ? "page hidden" : "page";
		container.appendChild(cp);
	}

	if (!list.length && allData.length) {
		let p = document.createElement("p");
		p.id = "no-results";
		p.className = "empty";
		p.textContent = `No albums match “${filter.query}”.`;
		container.appendChild(p);
	}

	updateNav();
	updateSelectAll();
	window.scrollTo(0, 0);
	buildPage(0);
}

function loadImage(img) {
	img.onload = function() {
		img.onload = null;
		img.classList.remove('lazy');
	};
	img.src = img.dataset.src;
}

function lazyload(img) {
	if (observer) observer.observe(img);
	else loadImage(img); // no IntersectionObserver support
}

function buildPage(page) {
	if (built[page] || !pagedata[page]) return;
	built[page] = true;

	let cp = document.getElementById(`page-${page}`),
		frag = document.createDocumentFragment()
	;
	let first = page * perPage;
	for (let [k, [id, name, , kind]] of pagedata[page].entries()) {
		let prev = filter.list[first + k - 1];
		if (kind != 'a' && (!prev || prev[3] != kind)) {
			let h = document.createElement("div");
			h.className = "divider";
			h.textContent = kind == 'k' ? "Keywords" : "Songs";
			frag.appendChild(h);
		}
		let tile = document.createElement("div");
		tile.className = "tile";
		tile.dataset.id = id;
		tile.tabIndex = 0;
		tile.setAttribute("role", "button");
		tile.setAttribute("aria-pressed", "false");
		if (albumIds.includes(String(id))) {
			tile.classList.add("highlight");
			tile.setAttribute("aria-pressed", "true");
		}

		let cover = document.createElement("div");
		cover.className = "cover";
		tile.appendChild(cover);

		let img = document.createElement("img");
		img.className = "lazy";
		img.alt = "";
		img.dataset.src = `/coverart/250/${encodeURIComponent(id)}`;
		cover.appendChild(img);
		lazyload(img);

		let check = document.createElement("span");
		check.className = "check";
		check.setAttribute("aria-hidden", "true");
		check.textContent = "✓";
		cover.appendChild(check);

		let zoom = document.createElement("button");
		zoom.type = "button";
		zoom.className = "zoom";
		zoom.title = "Show cover (I)";
		zoom.setAttribute("aria-label", "Show cover");
		zoom.innerHTML = zoomIcon;
		cover.appendChild(zoom);

		let star = document.createElement("button");
		star.type = "button";
		star.className = "star";
		setStar(star, starred.has(String(id)));
		cover.appendChild(star);

		let p = document.createElement("p");
		p.className = "name";
		p.textContent = name;
		p.title = name;
		tile.appendChild(p);

		frag.appendChild(tile);
	}
	cp.appendChild(frag);
}

function updateSelection() {
	let n = albumIds.length;
	if (n) {
		$('#foo-count').text(n == 1 ? '1 album' : `${n} albums`);
		showEl('.foo-container');
		document.body.classList.add('selecting');
	} else {
		hideEl('.foo-container');
		document.body.classList.remove('selecting');
		sessMenu.close();
	}
	$('#foo-details').toggleClass('hidden', n !== 1);
	if (n >= 2) hideEl('#foo-open');
	else showEl('#foo-open');
	updateSelectAll();
}

// ids of the albums currently shown (filter result, all pages)
function shownIds() {
	return [...new Set(filter.list.map(item => String(item[0])))];
}

// "Select all" / "Deselect all", depending on whether everything shown is selected
function updateSelectAll() {
	let ids = shownIds(),
		sel = new Set(albumIds),
		all = ids.length > 0 && ids.every(id => sel.has(id))
	;
	$('#select-all')
		.text(all ? 'Deselect all' : (filter.terms.length && ids.length ? `Select all ${ids.length}` : 'Select all'))
		.attr('title', all ? 'Deselect all albums shown' : 'Select all albums shown (all pages)')
		.prop('disabled', ids.length == 0)
		.data('all', all);
}

function onSelectAll() {
	let ids = shownIds(),
		shown = new Set(ids)
	;
	if ($('#select-all').data('all')) {
		albumIds = albumIds.filter(id => !shown.has(id));
	} else {
		let sel = new Set(albumIds);
		for (let id of ids) if (!sel.has(id)) albumIds.push(id);
	}
	syncSelection();
}

function syncSelection() {
	let sel = new Set(albumIds);
	$('.tile').each(function() {
		let on = sel.has(String(this.dataset.id));
		this.classList.toggle('highlight', on);
		this.setAttribute('aria-pressed', on ? 'true' : 'false');
	});
	updateSelection();
}

let detailsTile = null, detailsLoad = null;

async function showAlbumDetails(id, tile) {
	if (busy) return;
	detailsTile = tile;
	detailsLoad?.abort();

	let dialog = document.getElementById('album-details'),
		status = dialog.querySelector('.details-status'),
		meta = dialog.querySelector('.details-meta'),
		tracks = dialog.querySelector('.details-tracks'),
		controller = new AbortController();
	detailsLoad = controller;
	popin.hide();
	status.textContent = 'Loading…';
	meta.replaceChildren();
	tracks.replaceChildren();
	if (!dialog.open) dialog.showModal();
	dialog.scrollTop = 0;
	let timer = setTimeout(() => controller.abort(), 15000);
	try {
		let response = await fetch(`/album-details/${encodeURIComponent(id)}`, { signal: controller.signal });
		if (!response.ok) throw new Error();
		let album = await response.json();
		if (detailsLoad !== controller || !dialog.open) return;
		if (controller.signal.aborted) throw new Error();

		for (let [label, value] of [
			['Artist', album.artist], ['Album', album.album || album.name || album.title],
			['Year', album.year], ['Genre', album.genre], ['Songs', album.songCount],
			['Duration', album.durationText], ['Created', album.created]
		]) {
			let term = document.createElement('dt'), description = document.createElement('dd');
			term.textContent = label;
			description.textContent = value == null || value === '' ? '—' : value;
			meta.append(term, description);
		}
		let heading = document.createElement('h3');
		heading.textContent = 'Tracks';
		tracks.append(heading);
		if (album.tracks.length) {
			let list = document.createElement('ul');
			for (let track of album.tracks) {
				let row = document.createElement('li'), number = document.createElement('span'),
					title = document.createElement('span');
				number.textContent = track.track ?? '—';
				title.textContent = [track.artist, track.title].filter(Boolean).join(' - ') || '—';
				row.append(number, title);
				list.append(row);
			}
			tracks.append(list);
		} else {
			let empty = document.createElement('p');
			empty.textContent = 'No tracks listed.';
			tracks.append(empty);
		}
		status.textContent = '';
	} catch {
		if (dialog.open && detailsLoad === controller) status.textContent = 'Album details unavailable.';
	} finally {
		clearTimeout(timer);
	}
}

function applyAddResult({repaired, failed, message}) {
	let changes = new Map(Object.entries(repaired));
	if (changes.size) {
		for (let item of allData) {
			let id = String(item[0]);
			if (changes.has(id)) item[0] = changes.get(id);
		}
		setData(allData);
		for (let [id, next] of changes) if (starred.delete(id)) starred.add(next);
		$('.tile').each(function() {
			let next = changes.get(this.dataset.id);
			if (!next) return;
			this.dataset.id = next;
			let img = this.querySelector('img');
			img.dataset.src = '/coverart/250/' + encodeURIComponent(next);
			loadImage(img);
		});
	}
	albumIds = failed.map(id => changes.get(id) || id);
	syncSelection();
	if (message) {
		if (failed.length) alert(message);
		else toast.show(message);
	}
}

function onCloseFoo() {
	$('.tile.highlight').removeClass('highlight').attr('aria-pressed', 'false');
	albumIds = [];
	updateSelection();
}

function showWait(hide=false) {
	if (hide) {
		hideEl('#curtain');
		hideEl('#lightbox');
		$('#lightbox').empty();
		return;
	}
	$('#lightbox').html('<p class="loading">Loading&hellip;</p>');
	showEl('#lightbox');
	showEl('#curtain');
}

function onClickAlbum(tile) {
	let albumId = tile.dataset.id,
		selected = !albumIds.includes(albumId);
	if (selected) albumIds.push(albumId);
	else albumIds = albumIds.filter(id => id !== albumId);
	$('.tile').each(function() {
		if (this.dataset.id !== albumId) return;
		this.classList.toggle('highlight', selected);
		this.setAttribute('aria-pressed', String(selected));
	});
	updateSelection();
}

// eased scroll to the top: 350ms for short distances up to 800ms for long ones;
// stops when the user scrolls or touches meanwhile
function scrollToTop() {
	let start = window.scrollY;
	if (start <= 0) return;
	let duration = Math.min(800, Math.max(350, 250 + start / 10)),
		t0 = null,
		stopped = false,
		stop = function() { stopped = true; },
		opts = { passive: true, once: true }
	;
	window.addEventListener('wheel', stop, opts);
	window.addEventListener('touchstart', stop, opts);
	window.addEventListener('keydown', stop, { once: true });
	function step(now) {
		if (stopped) return;
		if (t0 === null) t0 = now;
		let p = Math.min(1, (now - t0) / duration),
			ease = p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2 // ease-in-out cubic
		;
		window.scrollTo(0, Math.round(start * (1 - ease)));
		if (p < 1) requestAnimationFrame(step);
		else {
			window.removeEventListener('wheel', stop);
			window.removeEventListener('touchstart', stop);
			window.removeEventListener('keydown', stop);
		}
	}
	requestAnimationFrame(step);
}

function isDark() {
	let cl = document.documentElement.classList;
	if (cl.contains('dark')) return true;
	if (cl.contains('light')) return false;
	return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

// --- sessions

function setData(list) {
	allData = list;
	byId = new Map(list.map(item => [String(item[0]), item]));
}

function plural(n, word) { return `${n} ${word}${n == 1 ? '' : 's'}`; }

function sessMeta(s) {
	let parts = [plural(s.albums, 'album')];
	if (s.songs) parts.push(plural(s.songs, 'song'));
	if (s.created) parts.push(s.created); // the starlog has none
	return parts.join(' · ');
}

// the starlog (id 0) with its star
function sessName(s) {
	return s.id == 0 ? `★ ${s.name}` : s.name;
}

function updateSessBar() {
	if (!sess) return;
	$('#sess-title').text(sessName(sess));
	$('#sess-meta').text(sessMeta(sess));
	document.title = `${sessName(sess)} · foosonic`;
}

// --- starlog: star button on the tiles

function setStar(btn, on) {
	btn.classList.toggle('on', on);
	btn.textContent = on ? '★' : '☆';
	btn.title = on ? 'Remove from starlog' : 'Add to starlog';
	btn.setAttribute('aria-label', btn.title);
	btn.setAttribute('aria-pressed', on ? 'true' : 'false');
}

function refreshStars() {
	document.querySelectorAll('.tile').forEach(function(tile) {
		setStar(tile.querySelector('.star'), starred.has(String(tile.dataset.id)));
	});
}

// star / unstar at once; back on failure
async function toggleStar(tile) {
	let id = String(tile.dataset.id),
		item = byId.get(id),
		btn = tile.querySelector('.star'),
		on = !starred.has(id)
	;
	if (!item || btn.disabled) return;
	if (on) starred.add(id);
	else starred.delete(id);
	refreshStars();
	btn.disabled = true;
	let r = on
		? await sessApi('/sessions/0/add', { items: [[id, item[1], item[3]]] })
		: await sessApi('/sessions/0/remove', { ids: [id] });
	btn.disabled = false;
	if (!r) {
		if (on) starred.delete(id);
		else starred.add(id);
		refreshStars();
		return;
	}
	if (sess && sess.id == 0) {
		Object.assign(sess, r);
		updateSessBar();
		if (!on) {
			setData(allData.filter(entry => String(entry[0]) !== id));
			albumIds = albumIds.filter(selected => selected !== id);
			filter.key = null;
			applyFilter();
			updateSelection();
		}
	}
	if (drawer.isOpen()) drawer.load();
}

// json request to the session api (GET without body, else POST); the reply, or null after an alert
async function sessApi(url, body) {
	const controller = new AbortController();
	const timer = setTimeout(() => controller.abort(), 15000); // server gives up after 10s
	try {
		let opts = { signal: controller.signal };
		if (body !== undefined) {
			opts.method = 'POST';
			opts.headers = { 'Content-Type': 'application/json' };
			opts.body = JSON.stringify(body);
		}
		let r = await fetch(url, opts);
		if (!r.ok) {
			alert(`session request failed: ${r.status} ${await r.text()}`);
			return null;
		}
		return await r.json();
	} catch (error) {
		alert("request error or timeout");
		return null;
	} finally {
		clearTimeout(timer);
	}
}

var toast = {
	timer: null,
	show: function(text, href) {
		let el = document.getElementById('toast');
		el.textContent = text;
		if (href) {
			let a = document.createElement('a');
			a.href = href;
			a.textContent = 'open';
			el.append(' ', a);
		}
		showEl(el);
		clearTimeout(toast.timer);
		toast.timer = setTimeout(() => hideEl(el), 5000);
	}
};

// action bar: foobar or session actions
function setBarMode(mode) {
	barMode = mode == 'sess' ? 'sess' : 'foo';
	$('.foo-container').toggleClass('mode-sess', barMode == 'sess');
	let label = barMode == 'sess' ? 'Switch to foobar actions' : 'Switch to session actions';
	$('#mode-switch').text(barMode == 'sess' ? '⇄ foo' : '⇄ sess').attr({ title: label + ' (B to focus action bar)', 'aria-label': label });
	try { localStorage.barMode = barMode; } catch (e) {}
	sessMenu.close();
}

// selected entries as [id, label, kind], for the session api
function selectedItems() {
	return albumIds.map(id => byId.get(id)).filter(Boolean).map(item => [String(item[0]), item[1], item[3]]);
}

// "add to ..." menu above the action bar: a new session, or one of the others
var sessMenu = {
	isOpen: function() { return !$('#sess-menu').hasClass('hidden'); },
	open: async function() {
		if (busy) return;
		let menu = document.getElementById('sess-menu'),
			list = document.getElementById('sess-menu-list'),
			input = document.getElementById('sess-new-name')
		;
		list.innerHTML = '<p class="sess-note">Loading&hellip;</p>';
		input.value = '';
		showEl(menu);
		$('#sess-add').attr('aria-expanded', 'true');
		input.focus();
		let r = await sessApi('/sessions');
		if (!sessMenu.isOpen()) return;
		if (!r) return sessMenu.close();
		list.innerHTML = '';
		let others = r.sessions.filter(s => !sess || s.id != sess.id);
		if (!others.length) {
			list.innerHTML = '<p class="sess-note">No other sessions yet.</p>';
			return;
		}
		for (let s of others) {
			let b = document.createElement('button'),
				n = document.createElement('span'),
				m = document.createElement('span')
			;
			b.type = 'button';
			b.className = 'sess-item';
			b.setAttribute('role', 'menuitem');
			b.dataset.id = s.id;
			n.className = 'sess-item-name';
			n.textContent = sessName(s);
			m.className = 'sess-item-meta';
			m.textContent = sessMeta(s);
			b.append(n, m);
			list.appendChild(b);
		}
	},
	close: function() {
		hideEl('#sess-menu');
		$('#sess-add').attr('aria-expanded', 'false');
	}
};

// add the selection to session id, or to a new session named name (id null)
async function sessAdd(id, name) {
	if (busy || !albumIds.length) return;
	let items = selectedItems();
	sessMenu.close();
	busy = true;
	showWait();
	let r = id === null
		? await sessApi('/sessions', { name: name, items: items })
		: await sessApi(`/sessions/${id}/add`, { items: items });
	showWait(true);
	busy = false;
	if (!r) return; // keep the selection, for a retry
	onCloseFoo();
	if (id === 0) {
		items.forEach(item => starred.add(item[0]));
		refreshStars();
	}
	toast.show(`${plural(items.length, 'album')} ${id === null ? 'stored in new session' : 'added to'} “${sessName(r)}”.`, `/s/${r.id}`);
	if (drawer.isOpen()) drawer.load();
}

// remove the selection from the session shown; the last one removed deletes the session
async function sessRemove() {
	if (busy || !sess || !albumIds.length) return;
	let ids = albumIds.slice(),
		gone = new Set(ids),
		all = allData.every(item => gone.has(String(item[0]))),
		q = `Remove ${plural(ids.length, 'album')} from “${sessName(sess)}”?`
	;
	if (all && sess.id != 0) q += '\n\nNothing will be left, so the session is deleted.';
	if (!confirm(q)) return;
	busy = true;
	showWait();
	let r = await sessApi(`/sessions/${sess.id}/remove`, { ids: ids });
	showWait(true);
	busy = false;
	if (!r) return;
	if (r.deleted) {
		location.href = '/';
		return;
	}
	Object.assign(sess, r);
	updateSessBar();
	if (sess.id == 0) ids.forEach(id => starred.delete(id));
	setData(allData.filter(item => !gone.has(String(item[0]))));
	albumIds = [];
	filter.key = null; // re-render, keeping the filter
	applyFilter();
	updateSelection();
	toast.show(`${plural(ids.length, 'album')} removed.`);
	if (drawer.isOpen()) drawer.load();
}

// session list: open, rename, delete
var drawer = {
	isOpen: function() { return !$('#drawer').hasClass('hidden'); },
	open: function() {
		popin.hide();
		sessMenu.close();
		showEl('#drawer');
		drawer.load();
	},
	close: function() { hideEl('#drawer'); },
	load: async function() {
		let list = document.getElementById('drawer-list');
		list.innerHTML = '<p class="sess-note">Loading&hellip;</p>';
		let r = await sessApi('/sessions');
		list.innerHTML = '';
		if (!r) return;
		if (!r.sessions.length) {
			list.innerHTML = '<p class="sess-note">No sessions yet. Select albums, then <b>sess</b> &rarr; <b>add to</b> in the action bar.</p>';
			return;
		}
		for (let s of r.sessions) list.appendChild(drawer.row(s));
	},
	row: function(s) {
		let row = document.createElement('div'),
			a = document.createElement('a'),
			m = document.createElement('span'),
			acts = document.createElement('span')
		;
		row.className = 'sess-row' + (sess && s.id == sess.id ? ' current' : '');
		row._s = s;
		a.className = 'sess-name';
		a.href = `/s/${s.id}`;
		a.textContent = a.title = sessName(s);
		m.className = 'sess-meta';
		m.textContent = sessMeta(s);
		acts.className = 'sess-acts';
		if (s.id == 0) {
			row.classList.add('star-row');
			if (s.albums || s.songs) acts.innerHTML = '<button type="button" class="btn" data-act="clear">clear</button>';
		} else {
			acts.innerHTML = '<button type="button" class="btn" data-act="rename">rename</button>'
				+ '<button type="button" class="btn" data-act="delete">delete</button>';
		}
		row.append(a, m);
		if (acts.innerHTML) row.append(acts);
		return row;
	},
	rename: function(row) {
		let s = row._s,
			a = row.querySelector('.sess-name'),
			input = document.createElement('input'),
			done = false
		;
		if (!a) return; // already editing
		input.type = 'text';
		input.className = 'sess-rename';
		input.value = s.name;
		input.maxLength = 200;
		input.spellcheck = false;
		input.setAttribute('aria-label', 'Session name');
		a.replaceWith(input);
		input.focus();
		input.select();
		let finish = async function(save) {
			if (done) return;
			done = true;
			let name = input.value.trim();
			if (save && name && name !== s.name) {
				let r = await sessApi(`/sessions/${s.id}/rename`, { name: name });
				if (r) {
					s.name = r.name;
					if (sess && sess.id == s.id) {
						sess.name = r.name;
						updateSessBar();
					}
				}
			}
			a.textContent = a.title = s.name;
			input.replaceWith(a);
		};
		input.addEventListener('keydown', function(ev) {
			if (ev.key == 'Enter') {
				ev.preventDefault();
				finish(true);
			} else if (ev.key == 'Escape') {
				ev.preventDefault();
				ev.stopPropagation(); // keep the drawer open
				finish(false);
			}
		});
		input.addEventListener('blur', function() { finish(true); });
	},
	remove: async function(row) {
		let s = row._s;
		if (s.id == 0) return drawer.clearStar(s);
		if (!confirm(`Delete session “${s.name}” (${sessMeta(s)})?\n\nThis cannot be undone.`)) return;
		let r = await sessApi(`/sessions/${s.id}/delete`, {});
		if (!r) return;
		if (sess && sess.id == s.id) {
			location.href = '/';
			return;
		}
		row.remove();
		if (!document.querySelector('#drawer-list .sess-row')) drawer.load();
	},
	clearStar: async function(s) {
		if (!confirm(`Clear the starlog (${sessMeta(s)})?\n\nThis cannot be undone.`)) return;
		let r = await sessApi('/sessions/0/delete', {});
		if (!r) return;
		if (sess && sess.id == 0) {
			location.reload();
			return;
		}
		starred.clear();
		refreshStars();
		drawer.load();
	}
};

document.addEventListener("DOMContentLoaded", function(event) {
	let data = [];
	try { data = JSON.parse(document.getElementById("data").textContent) || []; }
	catch (e) { data = []; }

	let container = document.getElementById("container");

	// as many columns as the grid will show, times 10 rows per page
	let cs = getComputedStyle(document.documentElement),
		tile = parseFloat(cs.getPropertyValue('--tile')) || 180,
		gap = parseFloat(cs.getPropertyValue('--gap')) || 12,
		width = container.clientWidth - 2 * gap,
		perRow = Math.max(1, Math.floor((width + gap) / (tile + gap)))
	;
	perPage = perRow * 10;

	setData(data.map(item => [item[0], item[1], norm(item[1]), ['k', 's'].includes(item[2]) ? item[2] : 'a']));

	try { sess = JSON.parse(document.getElementById("session").textContent); }
	catch (e) { sess = null; }
	try { starred = new Set((JSON.parse(document.getElementById("starred").textContent) || []).map(String)); }
	catch (e) { starred = new Set(); }
	if (sess) {
		showEl('.sess-bar');
		updateSessBar();
	} else {
		hideEl('#sess-remove');
	}
	try { setBarMode(localStorage.barMode); }
	catch (e) { setBarMode('foo'); }

	if (!data.length) {
		let p = document.createElement("p");
		p.className = "empty";
		p.textContent = "Nothing to show. Pick a list in foosonic, then reload this page.";
		container.appendChild(p);
		hideEl('.ctrl .search, #select-all, .ctrl .label');
	}

	$('.ctrlf').click(function() { onNavigate('f'); });
	$('.ctrlp').click(function() { onNavigate('p'); });
	$('.ctrln').click(function() { onNavigate('n'); });
	$('.ctrll').click(function() { onNavigate('l'); });
	$('#ctrl-select').change(function() { onNavigate(this.value); });

	// filter: live while typing, after a short pause
	let search = document.getElementById('search');
	search.value = ''; // browsers may restore old input on reload
	search.addEventListener('input', function() {
		$('#search-clear').toggleClass('hidden', search.value === '');
		clearTimeout(filter.timer);
		filter.timer = setTimeout(applyFilter, 150);
	});
	$('#search-clear').click(function() {
		search.value = '';
		applyFilter();
		search.focus();
	});

	if ('IntersectionObserver' in window) {
		observer = new IntersectionObserver(function(entries, obs) {
			entries.forEach(function(entry) {
				if (!entry.isIntersecting) return;
				obs.unobserve(entry.target);
				loadImage(entry.target);
			});
		}, { rootMargin: "300px 0px" });
	}

	render(allData);

	// album tiles: one delegated handler for all pages
	$(container).on('click', '.zoom', function(ev) {
		ev.stopPropagation();
		let tile = this.closest('.tile'),
			img = tile.querySelector('img');
		popin.hide();
		if (!busy && (img.naturalWidth > 100 || img.naturalHeight > 100)) lightbox.open(tile);
	});
	$(container).on('click', '.star', function(ev) {
		ev.stopPropagation(); // not a selection
		popin.hide();
		toggleStar($(this).closest('.tile')[0]);
	});
	$(container).on('click', '.tile', function() {
		popin.hide();
		onClickAlbum(this);
	});

	// pop-in only where a real mouse can hover, and unless turned off (popin in the web config)
	if (document.body.dataset.popin !== 'off' && window.matchMedia("(hover: hover)").matches) {
		popin.init();
		$(container).on('mousemove', '.cover', function(ev) { popin.move(this, ev.originalEvent); });
		$(container).on('mouseleave', '.cover', popin.leave);
		window.addEventListener('scroll', popin.hide, { passive: true });
		window.addEventListener('blur', popin.hide);
	}
	$(container).on('focusin', '.tile', function(ev) {
		let tile = this, target = ev.target;
		requestAnimationFrame(function() {
			if (document.activeElement === target && target.matches(':focus-visible')) revealTile(tile);
		});
	});

	$('#lightbox, #curtain').click(lightbox.unbox);

	let details = document.getElementById('album-details'),
		help = document.getElementById('shortcut-help'),
		openHelp = function() {
			if (busy || lightbox.tile) return;
			popin.hide();
			help.showModal();
		};

	$('#help-btn').click(openHelp);
	details.addEventListener('close', function() {
		detailsLoad?.abort();
		detailsLoad = null;
		focusTile(detailsTile);
		detailsTile = null;
	});

	document.addEventListener('keydown', function(ev) {
		if (ev.defaultPrevented || ev.ctrlKey || ev.altKey || ev.metaKey) return;
		let key = ev.key, target = ev.target;
		if (key === 'Escape') {
			ev.preventDefault();
			if (ev.repeat) return;
			let preview = popin.cover;
			popin.hide();
			if (help.open || details.open) (help.open ? help : details).close();
			else if (busy) return;
			else if (lightbox.tile) lightbox.unbox();
			else if (sessMenu.isOpen()) {
				sessMenu.close();
				document.getElementById('sess-add').focus();
			} else if (drawer.isOpen()) {
				drawer.close();
				document.getElementById('sessions-btn').focus();
			} else if (target === search) {
				if (search.value) {
					search.value = '';
					applyFilter();
				} else search.blur();
			} else if (!preview && albumIds.length) onCloseFoo();
			return;
		}
		if (busy || help.open || sessMenu.isOpen() || drawer.isOpen()) return;
		let direction = key === 'ArrowRight' ? 1 : key === 'ArrowLeft' ? -1 : 0,
			preview = lightbox.tile || details.open,
			tile = target.closest('.tile');
		if (lightbox.tile && key === 'Tab') ev.preventDefault();
		if (target === search && key === 'Enter' && !preview) {
			ev.preventDefault();
			applyFilter();
			onNavigate('f');
			focusTile(pageTiles()[0]);
			return;
		}
		if (target.matches('input, select, textarea') || target.isContentEditable) return;
		if (direction && !ev.shiftKey) {
			ev.preventDefault();
			let tiles = pageTiles(),
				index = tiles.indexOf(preview ? lightbox.tile || detailsTile : tile),
				next = tiles[index < 0 && direction < 0 ? tiles.length - 1 : index + direction];
			if (!next) return;
			if (lightbox.tile) lightbox.open(next);
			else if (details.open) showAlbumDetails(next.dataset.id, next);
			else {
				popin.hide();
				focusTile(next);
			}
			return;
		}
		if (preview) return;
		if (tile === target && (key === 'Enter' || key === ' ')) {
			ev.preventDefault();
			onClickAlbum(tile);
			return;
		}
		if (direction) { // with shift: pages
			if (!window.getSelection().isCollapsed) return;
			ev.preventDefault();
			onNavigate(direction < 0 ? 'p' : 'n');
			return;
		}
		if (key === '/' && allData.length) { // shift+7 on some layouts
			ev.preventDefault();
			search.focus();
			search.select();
			return;
		}
		if (ev.shiftKey) return;
		if (tile && (key === 'ArrowUp' || key === 'ArrowDown')) {
			ev.preventDefault();
			popin.hide();
			focusTile(rowTile(pageTiles(), tile, key === 'ArrowUp' ? -1 : 1));
		} else if (key.toLowerCase() === 'h') openHelp();
		else if (key.toLowerCase() === 'b') document.querySelector('.foo-container:not(.hidden) #mode-switch')?.focus();
		else if (tile && key.toLowerCase() === 'd') showAlbumDetails(tile.dataset.id, tile);
		else if (tile && key.toLowerCase() === 'i') lightbox.open(tile);
		else if (!ev.repeat && key.toLowerCase() === 'o') {
			if (tile || albumIds.length === 1) openDir(tile ? tile.dataset.id : albumIds[0]);
		}
	});

	$('#to-top').click(function(ev) {
		ev.preventDefault();
		scrollToTop();
	});

	$('#dark-mode').click(function() {
		let dark = !isDark(),
			cl = document.documentElement.classList
		;
		cl.toggle('dark', dark);
		cl.toggle('light', !dark);
		localStorage.scheme = dark ? "dark" : "light";
	});

	async function openDir(id) {
		if (busy || !id) return;
		busy = true;
		showWait();
		const controller = new AbortController();
		const timer = setTimeout(() => controller.abort(), 15000); // server gives up after 10s
		try {
			let r = await fetch(`/open/${encodeURIComponent(id)}`, {signal: controller.signal});
			if (!r.ok) alert(`open dir failed: ${r.status} ${await r.text()}`);
		} catch (error) {
			alert("request error or timeout");
		}
		clearTimeout(timer);
		showWait(true);
		busy = false;
	}

	$('#foo-open').click(() => openDir(albumIds[0]));

	$('#foo-details').click(function() {
		if (albumIds.length !== 1) return;
		let id = albumIds[0];
		showAlbumDetails(id, pageTiles().find(tile => tile.dataset.id === id));
	});
	$('#foo-close').click(onCloseFoo);
	$('#select-all').click(onSelectAll);

	// sessions
	$('#mode-switch').click(function() { setBarMode(barMode == 'sess' ? 'foo' : 'sess'); });
	$('#sess-add').click(function() {
		if (sessMenu.isOpen()) sessMenu.close();
		else sessMenu.open();
	});
	$('#sess-menu-list').on('click', '.sess-item', function() { sessAdd(Number(this.dataset.id)); });
	$('#sess-new').on('submit', function(ev) {
		ev.preventDefault();
		let input = document.getElementById('sess-new-name'),
			name = input.value.trim()
		;
		if (name) sessAdd(null, name);
		else input.focus();
	});
	$('#sess-remove').click(sessRemove);
	$('#sessions-btn').click(function() {
		if (drawer.isOpen()) drawer.close();
		else drawer.open();
	});
	$('#drawer-close').click(drawer.close);
	$('#drawer-list').on('click', '[data-act]', function() {
		let row = $(this).closest('.sess-row')[0];
		if (this.dataset.act == 'rename') drawer.rename(row);
		else drawer.remove(row);
	});
	// a click elsewhere closes the menu and the drawer
	document.addEventListener('mousedown', function(ev) {
		let t = ev.target;
		if (sessMenu.isOpen() && !t.closest('#sess-menu, #sess-add')) sessMenu.close();
		if (drawer.isOpen() && !t.closest('#drawer, #sessions-btn')) drawer.close();
	});

	$('.foo-ctrl').click(function(ev) {
		if (busy || !albumIds.length) return;
		let client = $(this).attr('data-client'),
			mode = $(this).attr('data-mode')
		;
		(async function() {
			busy = true;
			showWait();
			const controller = new AbortController();
			const timer = setTimeout(() => controller.abort(), 35000); // server gives up after 30s
			let fd = new FormData();
			fd.append('items', JSON.stringify(selectedItems()));
			try {
				let r = await fetch(`/add/${client}/${mode}`, {
					method: 'POST', body: fd, signal: controller.signal
				});
				if (r.ok) applyAddResult(await r.json());
				else alert(`add failed: ${r.status} ${await r.text()}`);
			} catch (error) {
				alert("request error or timeout");
			}
			clearTimeout(timer);
			showWait(true);
			busy = false;
		})();
	});
});
