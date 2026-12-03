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
	allData = [], // [id, name, normalized name]
	perPage = 60,
	filter = { key: '', terms: [], query: '', shown: 0, list: [], timer: null }
;

const zoomIcon = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/></svg>';

function showEl(sel) { $(sel).removeClass('hidden'); }
function hideEl(sel) { $(sel).addClass('hidden'); }

var lightbox = {
	token: 0,
	init: function(image, size, src) {
		let url = (typeof src !== 'undefined') ? src : image.src.replace('/250/', '/');
		if (image.naturalWidth > size || image.naturalHeight > size) {
			let token = ++lightbox.token;
			showWait();
			let full = new Image();
			full.alt = "";
			full.onload = function() {
				// ignore if closed or superseded meanwhile
				if (token !== lightbox.token || $('#lightbox').hasClass('hidden')) return;
				$('#lightbox').empty().append(full);
			};
			full.onerror = lightbox.unbox;
			full.src = url;
		}
	},
	unbox: function() {
		lightbox.token++;
		hideEl('#curtain');
		hideEl('#lightbox');
		$('#lightbox').empty();
	}
};

// hover preview: enlarged cover below (or above) the tile after a short rest of the mouse
var popin = {
	delay: 250, // ms
	min: 240, // px; smallest size when shrunk to fit above / below
	el: null,
	img: null,
	grace: 400, // ms the backdrop stays after leaving a cover
	cover: null,
	timer: null,
	bd: null,
	bdTimer: null,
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
	schedule: function(cover) {
		clearTimeout(popin.timer);
		clearTimeout(popin.bdTimer); // a backdrop still up from the last cover stays up
		popin.timer = setTimeout(function() { popin.show(cover); }, popin.delay);
	},
	show: function(cover) {
		let thumb = cover.querySelector('img');
		if (!thumb || thumb.classList.contains('lazy') // not loaded yet
			|| busy || !$('#lightbox').hasClass('hidden')) {
			popin.hide();
			return;
		}
		popin.cover = cover;
		$('.tile.popin-src').removeClass('popin-src');
		$(cover).closest('.tile').addClass('popin-src');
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

		// below the cover if there is room, else above; between the top bar and the action bar.
		// neither fits: the side with more room, shrunk to fit (not below popin.min)
		let el = popin.el;
		el.style.width = ''; // back to the css size
		let r = cover.getBoundingClientRect(),
			size = el.offsetWidth,
			m = 12,
			minTop = m,
			maxBottom = window.innerHeight - m,
			left, top
		;
		let bar = document.querySelector('.ctrl-container:not(.hidden)');
		if (bar) minTop = Math.max(minTop, bar.getBoundingClientRect().bottom + m);
		bar = document.querySelector('.foo-container:not(.hidden)');
		if (bar) maxBottom = Math.min(maxBottom, bar.getBoundingClientRect().top - m);

		let below = maxBottom - (r.bottom + m),
			above = (r.top - m) - minTop;
		if (below < size && above < size) {
			size = Math.max(popin.min, Math.min(size, Math.max(below, above)));
			el.style.width = `${size}px`;
		}
		if (below >= size || below >= above) top = r.bottom + m;
		else top = r.top - m - size;
		top = Math.min(Math.max(minTop, top), maxBottom - size);
		left = r.left + r.width / 2 - size / 2;
		left = Math.min(Math.max(m, left), window.innerWidth - size - m);

		el.classList.remove('show');
		el.style.left = `${left}px`;
		el.style.top = `${top}px`;
		// grow out of the hovered cover
		el.style.transformOrigin = `${r.left + r.width / 2 - left}px ${r.top + r.height / 2 - top}px`;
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
		$('.tile.popin-src').removeClass('popin-src');
	}
};

function onNavigate(act) {
	let prev = onpage;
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
	for (let [id, name] of pagedata[page]) {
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
		zoom.title = "Show cover";
		zoom.setAttribute("aria-label", "Show cover");
		zoom.innerHTML = zoomIcon;
		cover.appendChild(zoom);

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
	}
	if (n >= 2) hideEl('#foo-open');
	else showEl('#foo-open');
	updateSelectAll();
}

// ids of the albums currently shown (filter result, all pages)
function shownIds() {
	return (filter.list || []).map(item => String(item[0]));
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
	let sel = new Set(albumIds);
	$('.tile').each(function() {
		let on = sel.has(String(this.dataset.id));
		this.classList.toggle('highlight', on);
		this.setAttribute('aria-pressed', on ? 'true' : 'false');
	});
	updateSelection();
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
	let albumId = String(tile.dataset.id),
		selected = tile.classList.toggle('highlight')
	;
	tile.setAttribute('aria-pressed', selected ? 'true' : 'false');
	if (selected) {
		if (!albumIds.includes(albumId)) albumIds.push(albumId);
	} else {
		albumIds = albumIds.filter(item => item !== albumId);
	}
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

	allData = data.map(item => [item[0], item[1], norm(item[1])]);

	if (!data.length) {
		let p = document.createElement("p");
		p.className = "empty";
		p.textContent = "Nothing to show. Pick a list in foosonic, then reload this page.";
		container.appendChild(p);
	} else {
		showEl('div.ctrl-container');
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
	search.addEventListener('keydown', function(ev) {
		if (ev.key == 'Escape') {
			ev.preventDefault();
			ev.stopPropagation(); // keep the selection
			if (search.value) {
				search.value = '';
				applyFilter();
			} else {
				search.blur();
			}
		} else if (ev.key == 'Enter') {
			applyFilter();
		}
	});
	$('#search-clear').click(function() {
		search.value = '';
		applyFilter();
		search.focus();
	});

	render(allData);

	if ('IntersectionObserver' in window) {
		observer = new IntersectionObserver(function(entries, obs) {
			entries.forEach(function(entry) {
				if (!entry.isIntersecting) return;
				obs.unobserve(entry.target);
				loadImage(entry.target);
			});
		}, { rootMargin: "300px 0px" });
	}

	// album tiles: one delegated handler for all pages
	$(container).on('click', '.zoom', function(ev) {
		ev.stopPropagation();
		let img = $(this).closest('.cover').find('img')[0];
		popin.hide();
		if (img && !img.classList.contains('lazy')) lightbox.init(img, 100); // px guess
	});
	$(container).on('click', '.tile', function() {
		popin.hide();
		onClickAlbum(this);
	});

	// pop-in only where a real mouse can hover
	if (window.matchMedia("(hover: hover)").matches) {
		popin.init();
		$(container).on('mouseenter', '.cover', function() { popin.schedule(this); });
		$(container).on('mouseleave', '.cover', popin.leave);
		window.addEventListener('scroll', popin.hide, { passive: true });
		window.addEventListener('blur', popin.hide);
	}
	$(container).on('keydown', '.tile', function(ev) {
		if (ev.target !== this) return;
		if (ev.key == 'Enter' || ev.key == ' ') {
			ev.preventDefault();
			onClickAlbum(this);
		}
	});

	$('#lightbox, #curtain').click(lightbox.unbox);

	document.addEventListener('keydown', function(ev) {
		if (ev.ctrlKey || ev.altKey || ev.metaKey) return;
		if (ev.key == 'Escape') {
			popin.hide();
			if (!$('#lightbox').hasClass('hidden')) { if (!busy) lightbox.unbox(); }
			else if (albumIds.length) onCloseFoo();
			return;
		}
		// leave arrow keys to form controls
		if (/^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName)) return;
		if (!$('#lightbox').hasClass('hidden')) return;
		if (ev.key == '/' && allData.length) {
			ev.preventDefault();
			search.focus();
			search.select();
		}
		else if (ev.key == 'ArrowLeft') onNavigate('p');
		else if (ev.key == 'ArrowRight') onNavigate('n');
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

	$('#foo-open').click(function() {
		if (busy || !albumIds.length) return;
		(async function() {
			busy = true;
			showWait();
			const controller = new AbortController();
			const timer = setTimeout(() => controller.abort(), 15000); // server gives up after 10s
			try {
				let r = await fetch(`open/${encodeURIComponent(albumIds[0])}`, {signal: controller.signal});
				if (!r.ok) alert(`open dir failed: ${r.status} ${await r.text()}`);
			} catch (error) {
				alert("request error or timeout");
			}
			clearTimeout(timer);
			showWait(true);
			busy = false;
		})();
	});

	$('#foo-close').click(onCloseFoo);
	$('#select-all').click(onSelectAll);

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
			let fd = new FormData(), ok = false;
			fd.append('ids', albumIds.join(','));
			try {
				let r = await fetch(`add/${client}/${mode}`, {
					method: 'POST', body: fd, signal: controller.signal
				});
				ok = r.ok;
				if (!ok) alert(`add failed: ${r.status} ${await r.text()}`);
			} catch (error) {
				alert("request error or timeout");
			}
			clearTimeout(timer);
			if (ok) onCloseFoo(); // keep the selection on failure, for a retry
			showWait(true);
			busy = false;
		})();
	});
});
