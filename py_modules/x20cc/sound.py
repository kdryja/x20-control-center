"""Speaker sound profiles: PipeWire filter chains that sit in front of the built-in speakers only.

A profile is a filter-chain config in <plugin settings>/sound/<id>.conf, as ee_to_pipewire.py from
antoinecellerier/speaker-tuning-to-easyeffects writes it, or a hand-written one. Its first line may
name it: "# name: ASUS Music". The plugin ships none: ASUS's tuning isn't ours to publish.

The chosen profile runs in its own `pipewire -c` process as the desktop user. The chains are
WirePlumber smart filters aimed at the speaker sink, so the volume control stays the speaker's own and
headphones, HDMI and Bluetooth aren't touched. Choosing Plain just ends that process.
"""
import asyncio
import glob
import os
import pwd
import re
import stat
import tempfile

from .common import clean_env

BASE = """context.properties = { log.level = 2 }
context.spa-libs = {
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}
"""
# What any PipeWire client needs, put into the profile's own context.modules list: PipeWire keeps only
# the last of two sections with the same name.
MODULES = """
    { name = libpipewire-module-rt args = { nice.level = -11 } flags = [ ifexists nofail ] }
    { name = libpipewire-module-protocol-native }
    { name = libpipewire-module-client-node }
    { name = libpipewire-module-adapter }
"""


def full_config(body):
    """A complete config for `pipewire -c`, or None if the profile loads no module."""
    text, n = re.subn(r"(?m)^\s*context\.modules\s*=\s*\[", lambda m: m.group(0) + MODULES, body, count=1)
    return BASE + text + "\n" if n else None


MAX_FAILS = 3


class Sound:
    def __init__(self, log, settings_dir, home):
        self.log = log
        self.dir = os.path.join(settings_dir, "sound")
        self.user = None
        try:
            uid = os.stat(home).st_uid
            self.user = pwd.getpwuid(uid) if uid else None
        except (OSError, KeyError):
            pass
        self.lock = asyncio.Lock()
        self.proc = None
        self.running = None     # profile id
        self.server = None      # pid of the PipeWire server the chain is connected to
        self.fails = 0
        self.message = None

    def profiles(self):
        out = []
        for path in sorted(glob.glob(os.path.join(self.dir, "*.conf"))):
            ident = os.path.basename(path)[:-5]
            first = ((self._body(ident) if self.user else "") or "").split("\n", 1)[0]
            m = re.match(r"#\s*name:\s*(.+)", first)
            out.append({"id": ident, "name": m.group(1).strip()[:40] if m else ident})
        return out

    def _body(self, ident):
        """The profile's text. The plugin is root and the folder is the user's, so a link, or a file the
        user couldn't read themselves, is refused."""
        try:
            fd = os.open(os.path.join(self.dir, f"{ident}.conf"), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            return None
        with os.fdopen(fd, errors="replace") as f:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or not (st.st_uid == self.user.pw_uid or st.st_mode & 0o004):
                return None
            return f.read(1 << 20)

    def _server_pid(self):
        """The user's main PipeWire process, or None before the session is up."""
        if not self.user or not os.path.exists(f"/run/user/{self.user.pw_uid}/pipewire-0"):
            return None
        for d in glob.glob("/proc/[0-9]*"):
            try:
                if os.stat(d).st_uid != self.user.pw_uid:
                    continue
                with open(f"{d}/cmdline", "rb") as f:
                    if f.read().rstrip(b"\0") == b"/usr/bin/pipewire":
                        return int(os.path.basename(d))
            except (OSError, ValueError):
                continue
        return None

    async def _stop(self):
        proc, self.proc, self.running = self.proc, None, None
        if proc and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()

    async def _start(self, ident, server):
        config = full_config(self._body(ident) or "")
        if config is None:
            self.message = "Profile missing or invalid"
            self.fails = MAX_FAILS
            return
        fd, path = tempfile.mkstemp(prefix="x20-sound-", suffix=".conf", dir="/run")
        with os.fdopen(fd, "w") as f:
            f.write(config)
        os.chown(path, self.user.pw_uid, self.user.pw_gid)
        env = clean_env()
        env.update(HOME=self.user.pw_dir, USER=self.user.pw_name, LOGNAME=self.user.pw_name,
                   XDG_RUNTIME_DIR=f"/run/user/{self.user.pw_uid}",
                   DBUS_SESSION_BUS_ADDRESS=f"unix:path=/run/user/{self.user.pw_uid}/bus")
        try:
            # --pdeathsig: the chain must not outlive the plugin.
            self.proc = await asyncio.create_subprocess_exec(
                "/usr/bin/setpriv", f"--reuid={self.user.pw_uid}", f"--regid={self.user.pw_gid}", "--init-groups",
                "--pdeathsig", "TERM", "/usr/bin/pipewire", "-c", path,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE, env=env, cwd="/")
            await asyncio.sleep(1.5)
        except OSError as e:
            self.message = "Didn't start (see Decky's log)"
            self.log.error(f"couldn't start the sound filter: {e}")
            return
        finally:
            os.unlink(path)
        if self.proc.returncode is not None:
            err = (await self.proc.stderr.read()).decode(errors="replace").strip()
            self.message = "Didn't start (see Decky's log)"
            self.log.error(f"sound {ident}: exit {self.proc.returncode}: {err[-600:]}")
            self.proc = None
            self.fails += 1
            return
        asyncio.get_running_loop().create_task(self._drain(self.proc, ident))
        self.running, self.server, self.message = ident, server, None
        self.log.info(f"sound: {ident} on (pid {self.proc.pid})")

    async def _drain(self, proc, ident):
        async for line in proc.stderr:
            self.log.warning(f"sound {ident}: {line.decode(errors='replace').strip()[:300]}")

    async def select(self, ident):
        """After a choice in the panel."""
        self.fails, self.message = 0, None
        await self.tick(ident)

    async def tick(self, ident):
        """Every 2 s: keep the chosen chain running, also across a PipeWire restart."""
        if self.lock.locked():
            return
        async with self.lock:
            if self.proc and self.proc.returncode is not None:
                self.log.warning(f"sound: {self.running} ended ({self.proc.returncode})")
                self.proc = self.running = None
                self.fails += 1
            if self.running and (self.running != ident or not os.path.exists(f"/proc/{self.server}")):
                await self._stop()
            if not ident or self.running == ident or self.fails >= MAX_FAILS or not self.user:
                return
            server = self._server_pid()
            if server:
                await self._start(ident, server)

    async def stop(self):
        async with self.lock:
            await self._stop()
