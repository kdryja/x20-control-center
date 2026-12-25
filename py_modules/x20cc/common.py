"""Small helpers shared by main.py and the feature modules."""
import asyncio
import glob
import os


def read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def write(path, value):
    with open(path, "w") as f:
        f.write(f"{value}\n")


def read_int(path, default=0):
    try:
        return int(read(path, str(default)))
    except (TypeError, ValueError):
        return default


def clamp(value, lo, hi):
    return max(lo, min(hi, int(value)))


def hwmon(name):
    """Directory of the hwmon device called `name`, or None. The numbers change between boots."""
    for d in glob.glob("/sys/class/hwmon/hwmon*"):
        if read(f"{d}/name") == name:
            return d
    return None


def clean_env():
    # Decky's bundled Python sets LD_LIBRARY_PATH to its own libraries; system tools must not see them.
    env = dict(os.environ)
    orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    env.pop("LD_LIBRARY_PATH", None)
    if orig:
        env["LD_LIBRARY_PATH"] = orig
    return env


async def cmd(*args, timeout=20):
    """Run a system tool; returns (exit code, output with stderr mixed in)."""
    try:
        proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT, env=clean_env())
    except OSError as e:
        return 127, str(e)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return 124, f"{args[0]} timed out"
    return proc.returncode, out.decode(errors="replace").strip()
