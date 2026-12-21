sig, inquirer, style = None, None, None

r'''
on topic of overrides see https://github.com/kazhala/InquirerPy/issues/42
for keys consult Python3\Lib\site-packages\prompt_toolkit\keys.py

inquirer style overrides
border=True : rendering bugged, and poor performance

each prompt runs once in its own process (see run): main sends the function and a state copy,
the prompt sends the state back with selChoice and sig (the key that ended the prompt, see onKey)
'''
from functools import wraps

def run(qout, qin, evParent, evChild, evTerm, tty):
	global inquirer, style
	from InquirerPy import inquirer, get_style

	style = get_style({
		"question": "#ff9d00 bold",
		"marker": "#ff9d00 bold",
		"fuzzy_match": "green",
		"fuzzy_border": "#ff9d00",
		"fuzzy_info": "#ff9d00",
		"instruction": "#ff9d00",
		"long_instruction": "#ff9d00",
		"separator": "#ff9d00 bold"
	}, style_override=False)

	if tty:
		import sys
		sys.stdin = open('/dev/tty', 'r')
	try: # handle search abort
		evChild.wait()
	except KeyboardInterrupt:
		return evTerm.set()

	fn = qin.get()
	fn(qin, qout, evParent, evChild)


''' --------------- helpers ---------------  '''

def task(*clear):
	'''
	decorator for a prompt: fn(state, qout, e) builds and returns the prompt; the wrapper reads the state,
	runs the prompt, stores the answer and sig, empties the state lists named in clear (no need to send them back)
	and returns the state to main. keeps the name: main picks and sends prompts by function
	'''
	def deco(fn):
		@wraps(fn)
		def wrapper(qin, qout, e, _):
			state = qin.get()
			prompt = fn(state, qout, e)
			try:
				state.selChoice = prompt.execute()
			except KeyboardInterrupt:
				state.sig = KeyboardInterrupt
			else:
				state.sig = sig
			for name in clear: setattr(state, name, [])
			qout.put(state)
			e.set()
		return wrapper
	return deco

def onKey(prompt, key, code, when=None, save=None, result=None, enter=False):
	'''
	key ends the prompt with signal code
		when    condition, the key does nothing otherwise
		save    called first, e.g. to keep the cursor position
		result  answer to return (callable), default None
		enter   answer like {enter} does (the selection)
	'''
	@prompt.register_kb(key)
	def _handle(event):
		global sig
		if when is not None and not when(): return
		sig = code
		if save is not None: save()
		if enter: prompt._handle_enter(event)
		else: event.app.exit(result=result() if result is not None else None)

def onKeySend(prompt, key, qout, e, msg):
	''' key sends msg (str, or callable) to main; the prompt stays '''
	@prompt.register_kb(key)
	def _handle(event):
		qout.put(msg() if callable(msg) else msg)
		e.set()

def pager(prompt, last=None):
	''' pageup / pagedown (also left / right), home, end; last: highest index to stay within (None: not limited) '''
	cc = prompt.content_control

	@prompt.register_kb("pagedown")
	@prompt.register_kb("right")
	def _handle_pagedown(event):
		i = cc.selected_choice_index + prompt._dimmension_height - 1
		cc.selected_choice_index = i if last is None else min(i, last)

	@prompt.register_kb("pageup")
	@prompt.register_kb("left")
	def _handle_pageup(event):
		i = cc.selected_choice_index - (prompt._dimmension_height - 1)
		cc.selected_choice_index = i if last is None else max(i, 0)

	@prompt.register_kb("home")
	def _handle_home(event): cc.selected_choice_index = 0

	@prompt.register_kb("end")
	def _handle_end(event): cc.selected_choice_index = 999999 if last is None else last

def _confirm(message):
	return inquirer.confirm(message=message, default=True, confirm_letter="y", reject_letter="n", style=style)

_fuzzyKeys = {"answer": [], "toggle": [], "toggle-all": [{"key": "c-r"}], "toggle-all-true": [], "toggle-exact": [{"key": "c-t"}]}


''' --------------- prompts ---------------  '''

@task()
def confRmSession(state, qout, e):
	return _confirm("Confirm delete session")

@task()
def backToList(state, qout, e):
	return _confirm("Back to list")

@task()
def modeSession(state, qout, e):
	prompt = inquirer.select(message='Add to session', choices=['all', 'selected'],
		default=state.sessmode, show_cursor=False, style=style, height="100%")
	onKey(prompt, "alt-left", "\x08")
	return prompt

@task('choices')
def nameSession(state, qout, e):
	prompt = inquirer.text(message="Enter descriptive name for this session:",
		default=state.fuzzy['session'] if state.fuzzy['session'] else ''
	)
	onKey(prompt, "alt-left", "\x08")
	return prompt

@task('sessions', 'choices')
def listSessions(state, qout, e):
	return _sessionList(state, qout, e, True)

@task('sessions', 'choices')
def pickSession(state, qout, e):
	return _sessionList(state, qout, e, False)

def _sessionList(state, qout, e, manage):
	new = [] if manage else [{"name": "+ new session", "value": ""}]
	prompt = inquirer.select(message="Select session", choices=new + state.sessions,
		long_instruction="rm: delete / ren: c-r" if manage else "new: c-a",
		keybindings={"toggle": [], "toggle-all": [], "toggle-all-true": []},
		default=None, show_cursor=False, style=style, height="100%")
	selected = lambda: prompt.content_control.selection["value"]
	onKey(prompt, "alt-left", "\x08")
	if manage:
		onKey(prompt, "delete", "\x15", result=selected)
		onKey(prompt, "c-r", "\x26", result=selected)
	else:
		onKey(prompt, "c-a", "\x2B")
	onKeySend(prompt, "alt-h", qout, e, "\x42")
	return prompt

def _pickList(state, qout, e):
	''' genres or artists (state.ltype) '''
	prompt = inquirer.fuzzy(message=f"Select {state.ltype}", long_instruction="toggle down: tab / up: s-tab / all: c-r / exact: c-t",
		choices=state.choices, match_exact=True, multiselect=True, keybindings=_fuzzyKeys,
		default=state.fuzzy[state.ltype], style=style, height="100%", transformer=lambda result: f"({len(result)})",
	)
	pager(prompt)

	@prompt.register_kb("c-m") # override {enter} to store input text
	def _handle_enter(event):
		state.fuzzy[state.ltype] = prompt._get_current_text().strip()
		prompt._handle_enter(event)

	onKey(prompt, "alt-left", "\x08")
	onKey(prompt, "alt-r", "\x1E")
	onKey(prompt, "alt-s", "\x1F")
	onKey(prompt, "alt-g", "\x1D", when=lambda: state.ltype != "genre")
	onKey(prompt, "alt-a", "\x2D", when=lambda: state.ltype != "artist")
	onKeySend(prompt, "alt-h", qout, e, "\x42")
	return prompt

@task('choices')
def listGenres(state, qout, e):
	return _pickList(state, qout, e)

@task('choices')
def listArtists(state, qout, e):
	return _pickList(state, qout, e)

@task('choices')
def listAlbums(state, qout, e):
	''' albums, sessions (state.type 'session') and radio stations (state.type 'radio') '''
	message = f"Select {'session/album' if state.type == 'session' else state.type}"
	if state.note: message += f"  [{state.note}]"
	prompt = inquirer.fuzzy(message=message, choices=state.choices,
		long_instruction="+foo: c-space / open: a-o / cover: a-i / genres: a-g / artists: a-a / radio: a-r / web: a-w / sess: a-s / store: c-s",
		keybindings=_fuzzyKeys, match_exact=True, multiselect=True, default=state.fuzzy[state.type], style=style, height="100%",
		transformer=lambda result: f"({len(result)})"
	)
	prompt.content_control.selected_choice_index = state.selChoiceIdx if state.selChoiceIdx > -1 else 0
	pager(prompt, last=state.numRes - 1)

	def keepIdx():
		state.fuzzy[state.type] = prompt._get_current_text().strip()
		state.selChoiceIdx = prompt.content_control.selected_choice_index
		state.marked = bool(prompt.selected_choices)
	def keepView(): # for history: cursor and filter text as typed
		keepIdx()
		state.typed = prompt._get_current_text().strip()
	selected = lambda: prompt.content_control.selection["value"]

	@prompt.register_kb("c-m") # override {enter} to store selected index
	def _handle_enter(event):
		keepIdx()
		prompt._handle_enter(event)

	onKey(prompt, "alt-g", "\x1D", save=keepIdx)
	onKey(prompt, "alt-r", "\x1E", when=lambda: state.type != "radio", save=keepIdx)
	onKey(prompt, "alt-s", "\x1F", save=keepIdx)
	onKey(prompt, "alt-a", "\x2D", save=keepIdx)
	onKey(prompt, "c-space", "\x06", save=keepIdx, enter=True)
	onKey(prompt, "alt-left", "\x08", save=keepView)
	onKey(prompt, "c-s", "\x14", save=keepIdx, enter=True)
	onKeySend(prompt, "alt-h", qout, e, "\x42")

	if state.type == 'session':
		onKey(prompt, "delete", "\x15", enter=True)

	if state.type != "radio":
		onKey(prompt, "alt-right", "\x18", save=keepView)
		onKeySend(prompt, "alt-o", qout, e, lambda: f"\x01\0{selected()}")
		onKeySend(prompt, "alt-i", qout, e, lambda: f"\x07\0{selected()}")
		onKeySend(prompt, "alt-w", qout, e, "\x10")
	return prompt

@task('alProp')
def getAlbumDetailsById(state, qout, e):
	prompt = inquirer.select(message='Album details', choices=state.alProp, keybindings={"toggle": []},
		long_instruction="+foo: c-space / open: a-o / cover: a-i",
		default=None, show_cursor=False, style=style, height="100%"
	)
	onKey(prompt, "c-space", "\x06")
	onKey(prompt, "alt-left", "\x08")
	onKeySend(prompt, "alt-o", qout, e, "\x01")
	onKeySend(prompt, "alt-i", qout, e, "\x07")
	return prompt

@task()
def action(state, qout, e):
	prompt = inquirer.select(message='Select action', long_instruction="select mode: a-m", choices=['add to foobar', 'add to foobar (remote)', 'print details'],
		default=state.action, show_cursor=False, style=style, height="100%")
	onKey(prompt, "alt-left", "\x08")
	onKey(prompt, "alt-m", "\x05")
	return prompt

@task()
def mode(state, qout, e):
	prompt = inquirer.select(message='Select mode', choices=['file system', 'stream'],
		default="file system" if state.mode == "fs" else state.mode, show_cursor=False, style=style, height="100%")
	onKey(prompt, "alt-left", "\x08")
	return prompt
