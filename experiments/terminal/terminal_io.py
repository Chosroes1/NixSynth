"""POSIX terminal I/O. All editor actions are independent of the window manager."""
import os
import re
import select
import shlex
import subprocess
import sys
import termios
import tty

MOUSE = re.compile(rb"\x1b\[<(\d+);(\d+);(\d+)([Mm])")


def commands(data):
    """Decode complete keys. The caller retains incomplete sequences."""
    while data:
        if data[0] != 27:
            n = 1 if data[0] < 192 else 2 if data[0] < 224 else 3 if data[0] < 240 else 4
            if len(data) < n:
                return
            try:
                yield data[:n].decode("utf-8"), n
            except UnicodeDecodeError:
                n = 1
                yield None, n
            data = data[n:]
            continue
        match = re.match(rb"\x1b(?:\[|O)[0-?]*[ -/]*[@-~]", data)
        if not match:
            if len(data) < 48 and data[1:2] in (b"", b"[", b"O"):
                return
            yield "esc", 1
            data = data[1:]
            continue
        seq = match[0]
        key = None
        mouse = MOUSE.fullmatch(seq)
        if mouse:
            code, x, y = map(int, mouse.groups()[:3])
            kind = {0:"down", 32:"drag", 64:"in", 65:"out"}.get(code)
            if code == 0 and mouse[4] == b"m":
                kind = "up"
            if kind:
                key = (kind, x-1, y-1)
        elif seq in (b"\x1b[200~", b"\x1b[201~"):
            key = "paste" if seq[2:5] == b"200" else "endpaste"
        elif seq in (b"\x1b[5~", b"\x1b[6~"):
            key = "pgup" if seq[2] == 53 else "pgdn"
        elif seq[-1:] in b"ABCD":
            key = ("up", "down", "right", "left")[seq[-1]-65]
        yield key, len(seq)
        data = data[len(seq):]


def mouse_event(s, c, key):
    kind, x, y = key
    if s.panel.mode and kind in ("in", "out"):
        s.action("pgup" if kind == "in" else "pgdn")
    if s.panel.mode or s.help or s.command is not None:
        s.drag = None
        return
    hit = c.hits.get((x,y))
    inside = False
    if c.grid:
        left, top, cols, bottom = c.grid
        inside = left <= x < left+cols and top <= y <= bottom
    if kind in ("in", "out"):
        if inside:
            s.zoom(.5 if kind == "in" else 2, (x-left)/cols)
            s.follow = False
        return
    if kind == "down":
        s.drag = None
        if c.divider is not None and abs(x-c.divider) <= 1 and 2 <= y <= c.h-3:
            s.drag = ("divider",x,y,s.start,s.center)
        elif hit and hit[0] == "marker" and not s.draft and not s.result["issues"]:
            s.drag = ("marker", x, y, s.start, hit[1])
        elif inside and s.draft and hit == ("event",s.index):
            s.drag = ("note",x,y,s.start,s.center)
        elif inside and not hit:
            s.drag = ("pan",x,y,s.start,s.center)
        elif hit:
            s.action(hit)
        return
    if not s.drag:
        return
    mode, x0, y0, start, center = s.drag
    if kind == "up":
        s.drag = None
    if mode == "divider":
        s.split = min(.65,max(.2,(c.w-x-1)/c.w))
    elif c.grid and mode == "marker" and not s.draft:
        from fractions import Fraction
        from tempo_map import rational
        from timeline import bar_start, locate
        row = center
        delta = Fraction(str((x-x0)*s.span/cols))
        if "bpm" in row or "q" in row:
            steps = round(delta*12)
            label = f"q={rational(row['at']) + Fraction(steps, 12)}"
        else:
            rows = s.project.timeline["signatures"]
            q = max(0, rational(row["at"]) + delta)
            _, bar, _ = locate(rows, q)
            if 2*q >= bar_start(rows, bar) + bar_start(rows, bar+1):
                bar += 1
            steps = bar - row["bar"]
            label = f"bar {bar}"
        if kind == "up":
            s.action(("marker", (row, steps)))
        else:
            s.message = f"{row['id']} → {label} · release to preview"
    elif c.grid and mode == "pan":
        s.follow = False
        s.pan(start - (x-x0)*s.span/cols)
        s.center = min(127,max(0,center+(y-y0)*s.scale))
    elif c.grid and mode == "note" and s.draft:
        ticks = round((x-x0)*s.span*12/cols)
        shift = (y0-y)*s.scale
        if kind == "up" and (ticks or shift):
            s.action(("move",(ticks,shift)))
        else:
            s.message = f"Move {ticks:+}/12 beats · {shift:+} st · release to preview"


def enter(fd):
    tty.setraw(fd)
    print("\033[?1049h\033[?25l\033[?1002h\033[?1006h\033[?2004h", end="", flush=True)


def leave(fd, saved):
    termios.tcsetattr(fd, termios.TCSADRAIN, saved)
    print("\033[0m\033[?2004l\033[?1006l\033[?1002l\033[?25h\033[?1049l", end="", flush=True)


def edit(s, fd, saved):
    pos, s.editor = s.editor, None
    leave(fd, saved)
    try:
        args = shlex.split(os.getenv("VISUAL") or os.getenv("EDITOR") or "vi")
        if not args:
            raise ValueError("Empty editor command")
        if os.path.basename(args[0]) in ("vi", "vim", "nvim", "nano", "emacs"):
            args.append("+" + str(pos["line"]))
        result = subprocess.run([*args, pos["file"]])
        s.message = "Editor closed · :reload to update" if not result.returncode else "Editor failed"
    except (OSError, ValueError) as exc:
        s.message = str(exc)
    finally:
        enter(fd)


class PlaybackWakeup:
    """Wake select on render completion or mpv output without touching UI state."""
    def __init__(self):
        self.reader, writer = os.pipe()
        os.set_blocking(writer, False)
        self.writer = os.fdopen(writer, "wb", buffering=0)
        self.watched = None

    def notify(self, job):
        try:
            # A full nonblocking pipe already has a wakeup pending.
            self.writer.write(b".")
        except (ValueError, BrokenPipeError):
            pass  # The terminal closed before this job finished.

    def wait(self, fd, transport):
        if transport.job is not self.watched:
            self.watched = transport.job
            if self.watched is not None:
                self.watched.add_done_callback(self.notify)
        readers = [fd, self.reader]
        if transport.player:
            readers.append(transport.player.stdout)
        # SDL drains its input queue without a file descriptor. Sample that
        # position only while playing. All render jobs still use the pipe.
        timeout = .02 if transport.queued is not None else .12
        ready = select.select(readers, [], [], timeout)[0]
        if self.reader in ready:
            os.read(self.reader, 4096)
        return fd in ready

    def close(self):
        self.watched = None
        self.writer.close()
        os.close(self.reader)


def run(s, draw, *, fd=None, before_wait=None, poll_only=False):
    screen_fd = sys.stdout.fileno() if fd is None else fd
    fd = sys.stdin.fileno() if fd is None else fd
    saved = termios.tcgetattr(fd)
    wakeup = None if poll_only else PlaybackWakeup()
    try:
        # Raw input lets Ctrl-S/Q reach the editor even on terminals with XON/XOFF.
        enter(fd)
        pasted = []
        pending = b""
        pasting = False
        size, previous = None, []
        redraw = True
        while not s.quit:
            if s.editor:
                edit(s, fd, saved)
                previous, redraw = [], True
            current = os.get_terminal_size(screen_fd)
            if size != current:
                size, previous, s.drag, redraw = current, [], None, True
            if s.player.active:
                old = (s.player.state,s.player.at)
                s.tick()
                redraw |= old != (s.player.state,s.player.at)
            if redraw:
                canvas = draw(s,*size)
                rows = list(canvas.lines())
                frame = "".join(f"\033[{y+1};1H{row}" for y,row in enumerate(rows)
                                if y >= len(previous) or previous[y] != row)
                if frame:
                    print(frame,end="",flush=True)
                previous, redraw = rows, False
            if before_wait is not None:
                before_wait()
            # Keep the existing timeout for an incomplete UTF-8 or escape key.
            if wakeup and not pending:
                if not wakeup.wait(fd, s.player):
                    continue
            elif not select.select([fd],[],[],.05 if pending or s.player.active else .12)[0]:
                if pending == b"\x1b" and not pasting:
                    s.drag = None
                    s.action("esc")
                    redraw = True
                pending = b""
                continue
            batch = os.read(fd,4096)
            if not batch:
                break
            pending += batch
            for key,length in commands(pending):
                pending = pending[length:]
                if key == "paste":
                    pasted, pasting = [], True
                elif key == "endpaste":
                    if pasting and (s.panel.mode == "NIX" or s.pitch_input is not None):
                        s.action(("paste", "".join(pasted).replace("\r\n", "\n").replace("\r", "\n")))
                        redraw = True
                    pasting = False
                elif pasting:
                    if (isinstance(key, str) and len(key) == 1 and len(pasted) <= 16384
                            and (key.isprintable() or key in "\r\n\t")):
                        pasted.append("  " if key == "\t" else key)
                elif key is not None:
                    if (canvas.w < 48 or canvas.h < 16) and s.command is None:
                        if key not in ("esc", ":", "\x11", "0"):
                            continue
                    if isinstance(key,tuple):
                        mouse_event(s,canvas,key)
                    else:
                        s.drag = None
                        s.action(key)
                    redraw = True
                    if s.quit or s.editor:
                        pending = b""
                        break
    finally:
        if wakeup:
            wakeup.close()
        leave(fd, saved)
