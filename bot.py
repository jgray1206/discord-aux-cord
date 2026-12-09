"""
discord-aux-cord: stream any app's audio into a Discord voice channel.

Windows: captures whatever is playing into the "CABLE Output" virtual audio
device (VB-CABLE). Route any app to "CABLE Input" and it goes to the bot.

Linux (PipeWire/PulseAudio): creates a virtual speaker called "Aux-Cord" while
the bot runs and captures its monitor. Route any app to "Aux-Cord".

Commands (slash commands in Discord):
  /join            bot joins the voice channel you're in
  /leave           bot leaves

Volume is fixed at 100%; everyone sets their own via right-click on the bot -> User Volume.
"""

import array
import asyncio
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time

import discord
from discord import app_commands

IS_WINDOWS = sys.platform == "win32"
if IS_WINDOWS:
    import sounddevice as sd

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(HERE, "token.txt")
START_CMD = "start.bat" if IS_WINDOWS else "./start.sh"

# Windows: name (or part of the name) of the input device to capture from.
# Linux: exact name of a PulseAudio/PipeWire source to capture instead of the
#        bot's own "Aux-Cord" sink (e.g. "alsa_output.....monitor").
DEVICE_HINT = os.environ.get("AUDIO_DEVICE", "CABLE Output" if IS_WINDOWS else "")

# Linux virtual sink the bot creates while it runs.
LINUX_SINK = "aux_cord"
LINUX_SINK_LABEL = "Aux-Cord"

SAMPLE_RATE = 48000                     # Discord wants 48 kHz...
CHANNELS = 2                            # ...stereo...
FRAME_SAMPLES = 960                     # ...in 20 ms frames...
FRAME_BYTES = FRAME_SAMPLES * CHANNELS * 2  # ...of 16-bit PCM = 3840 bytes
SILENCE = b"\x00" * FRAME_BYTES
MAX_BUFFERED_FRAMES = 15                # ~300 ms; older audio is dropped to keep latency low
PRIME_FRAMES = 3                        # wait for ~60 ms of audio before playing



def fail(msg: str) -> None:
    print("\n" + "=" * 60)
    print(msg)
    print("=" * 60 + "\n")
    sys.exit(1)


# --------------------------------------------------------------------------
# Token
# --------------------------------------------------------------------------
def load_token() -> str:
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, encoding="utf-8") as f:
            token = f.read().strip()
        if token:
            return token
    print("First run! Paste your Discord bot token and press Enter.")
    print("(Discord Developer Portal -> your app -> Bot -> Reset Token -> Copy)")
    token = input("Token: ").strip().strip('"')
    if not token:
        fail("No token entered.")
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(token)
    print("Saved to token.txt\n")
    return token


# --------------------------------------------------------------------------
# Audio capture
# --------------------------------------------------------------------------
class FrameQueue:
    """Chops raw PCM into 20 ms frames and keeps a small, low-latency queue of them."""

    def __init__(self):
        self.frames: "queue.Queue[bytes]" = queue.Queue(maxsize=MAX_BUFFERED_FRAMES)
        self._buf = bytearray()
        self._lock = threading.Lock()
        self.peak = 0  # loudest sample since last check (0-32767), for the level meter
        self.device_name = None

    def _ingest(self, data: bytes):
        with self._lock:
            samples = array.array("h", data[: len(data) - len(data) % 2])
            if samples:
                self.peak = max(self.peak, max(samples), -min(samples))
            self._buf += data
            while len(self._buf) >= FRAME_BYTES:
                chunk = bytes(self._buf[:FRAME_BYTES])
                del self._buf[:FRAME_BYTES]
                self._push(chunk)

    def _push(self, chunk: bytes):
        try:
            self.frames.put_nowait(chunk)
        except queue.Full:
            # We're falling behind: drop the oldest frame to keep latency low.
            try:
                self.frames.get_nowait()
            except queue.Empty:
                pass
            self.frames.put_nowait(chunk)

    def clear(self):
        while True:
            try:
                self.frames.get_nowait()
            except queue.Empty:
                return

    def stop(self):
        pass


def find_device():
    """Return (device_index, device_name, is_wasapi) for the capture device."""
    devices = sd.query_devices()
    hostapis = sd.query_hostapis()
    matches = []
    for i, d in enumerate(devices):
        if d["max_input_channels"] > 0 and DEVICE_HINT.lower() in d["name"].lower():
            api = hostapis[d["hostapi"]]["name"]
            matches.append((i, d["name"], "WASAPI" in api))
    if not matches:
        inputs = "\n".join(f"   - {d['name']}" for d in devices if d["max_input_channels"] > 0)
        fail(
            f'Could not find an audio input named "{DEVICE_HINT}".\n'
            "Is VB-CABLE installed? (https://vb-audio.com/Cable/ - reboot after installing)\n\n"
            f"Input devices I can see:\n{inputs}"
        )
    # Prefer WASAPI (best quality on Windows, can resample for us).
    matches.sort(key=lambda m: not m[2])
    return matches[0]


class WindowsCapture(FrameQueue):
    """Reads PCM from the VB-CABLE device via PortAudio."""

    def start(self):
        idx, name, wasapi = find_device()
        self.device_name = name
        extra = sd.WasapiSettings(auto_convert=True) if wasapi else None
        try:
            self.stream = sd.RawInputStream(
                device=idx,
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                blocksize=FRAME_SAMPLES,
                callback=lambda indata, frames, t, status: self._ingest(bytes(indata)),
                extra_settings=extra,
            )
            self.stream.start()
        except Exception as e:
            fail(f'Could not open "{name}": {e}')


class LinuxCapture(FrameQueue):
    """Creates a virtual "Aux-Cord" speaker and records its monitor with parec/pw-record."""

    def __init__(self):
        super().__init__()
        self.proc = None
        self._stopping = False

    @staticmethod
    def _pactl(*args) -> str:
        return subprocess.run(["pactl", *args], capture_output=True, text=True, check=True).stdout

    def _sink_modules(self):
        """IDs of null-sink modules we loaded (also catches leftovers from a crashed run)."""
        out = self._pactl("list", "short", "modules")
        return [line.split()[0] for line in out.splitlines()
                if "module-null-sink" in line and f"sink_name={LINUX_SINK} " in line + " "]

    def _ensure_sink(self):
        if not shutil.which("pactl"):
            fail(
                "Could not find `pactl`, which the bot uses to create its virtual speaker.\n"
                "Fedora:  sudo dnf install pulseaudio-utils\n"
                "Ubuntu/Debian:  sudo apt install pulseaudio-utils"
            )
        try:
            if self._sink_modules():
                return  # left over from a previous run; reuse it
            self._pactl(
                "load-module", "module-null-sink",
                f"sink_name={LINUX_SINK}",
                f"sink_properties=device.description={LINUX_SINK_LABEL}",
                f"rate={SAMPLE_RATE}", f"channels={CHANNELS}",
            )
        except subprocess.CalledProcessError as e:
            fail(f"Couldn't create the {LINUX_SINK_LABEL} virtual speaker: {e.stderr.strip() or e}\n"
                 "Is PipeWire (or PulseAudio) running?")

    def _record_cmd(self):
        if DEVICE_HINT:
            source, sink = DEVICE_HINT, None
        else:
            source, sink = f"{LINUX_SINK}.monitor", LINUX_SINK
        fmt = [f"--rate={SAMPLE_RATE}", f"--channels={CHANNELS}"]
        if shutil.which("parec"):
            return ["parec", "-d", source, "--raw", "--format=s16le", *fmt, "--latency-msec=20"]
        if shutil.which("pw-record"):
            target = ["--target", sink, "-P", "stream.capture.sink=true"] if sink else ["--target", source]
            return ["pw-record", "--raw", *target, *fmt, "--format=s16", "--latency=20ms", "-"]
        fail(
            "Could not find `parec` or `pw-record` to record audio.\n"
            "Fedora:  sudo dnf install pulseaudio-utils\n"
            "Ubuntu/Debian:  sudo apt install pulseaudio-utils"
        )

    def start(self):
        if not DEVICE_HINT:
            self._ensure_sink()
        self.device_name = DEVICE_HINT or f"{LINUX_SINK_LABEL} (virtual speaker)"
        cmd = self._record_cmd()
        self._spawn(cmd)
        time.sleep(0.3)
        if self.proc.poll() is not None:
            err = self.proc.stderr.read().decode(errors="replace").strip()
            fail(f"Recorder exited right away: {err or cmd}")
        threading.Thread(target=self._reader, args=(cmd,), daemon=True).start()

    def _spawn(self, cmd):
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)

    def _reader(self, cmd):
        while not self._stopping:
            data = self.proc.stdout.read(FRAME_BYTES)
            if data:
                self._ingest(data)
                continue
            if self._stopping:
                return
            # Recorder died (e.g. the audio server restarted). Bring everything back.
            print("[audio] recorder stopped, restarting...")
            time.sleep(1)
            try:
                if not DEVICE_HINT:
                    self._ensure_sink()
                self._spawn(cmd)
            except BaseException as e:  # fail() raises SystemExit; don't kill the thread silently
                print(f"[audio] couldn't restart recorder: {e}")

    def stop(self):
        self._stopping = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        if not DEVICE_HINT:
            try:
                for mod in self._sink_modules():
                    self._pactl("unload-module", mod)
            except Exception:
                pass


Capture = WindowsCapture if IS_WINDOWS else LinuxCapture


class CaptureSource(discord.AudioSource):
    """Feeds captured frames to discord.py's voice player (called every 20 ms)."""

    def __init__(self, capture: Capture):
        self.capture = capture
        self.priming = True

    def read(self) -> bytes:
        q = self.capture.frames
        if self.priming:
            if q.qsize() < PRIME_FRAMES:
                return SILENCE
            self.priming = False
        try:
            return q.get_nowait()
        except queue.Empty:
            self.priming = True  # ran dry; build a small cushion again
            return SILENCE

    def is_opus(self) -> bool:
        return False


# --------------------------------------------------------------------------
# Discord bot
# --------------------------------------------------------------------------
class MusicBot(discord.Client):
    def __init__(self, capture: Capture):
        intents = discord.Intents.default()  # includes guilds + voice states; no special perms needed
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.capture = capture

    async def sync_commands(self, guild: discord.abc.Snowflake):
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)

    async def setup_hook(self):
        self.loop.create_task(self.level_meter())

    async def level_meter(self):
        """Every few seconds, print how loud the captured audio is (helps debug silence)."""
        while True:
            await asyncio.sleep(3)
            peak, self.capture.peak = self.capture.peak, 0
            pct = min(100, peak * 100 // 32767)
            bar = "#" * (pct // 5)
            vcs = [vc for vc in self.voice_clients if vc.is_connected()]
            status = ""
            for vc in vcs:
                try:
                    enc = "E2EE on" if vc._connection.can_encrypt else "E2EE NOT ready"
                except Exception:
                    enc = "E2EE ?"
                status += f" | {vc.channel.name}: {'playing' if vc.is_playing() else 'NOT playing'}, {enc}"
            if peak == 0:
                hint = "see README 'nobody hears anything'" if IS_WINDOWS else f"is your app's output set to {LINUX_SINK_LABEL}?"
                print(f"[level] SILENT (capture is all zeros){status}  <- {hint}")
            else:
                print(f"[level] {pct:3d}% {bar:<20}{status}")

    async def on_ready(self):
        for guild in self.guilds:
            try:
                await self.sync_commands(guild)
            except discord.HTTPException as e:
                print(f"Couldn't register commands in {guild.name}: {e}")
        invite = discord.utils.oauth_url(
            self.user.id,
            permissions=discord.Permissions(connect=True, speak=True, view_channel=True),
            scopes=("bot", "applications.commands"),
        )
        print(f"Logged in as {self.user}  (in {len(self.guilds)} server(s))")
        print(f"Capturing audio from: {self.capture.device_name}")
        if not IS_WINDOWS and not DEVICE_HINT:
            print(f"Send an app's sound to the bot by setting its output to \"{LINUX_SINK_LABEL}\" (see README).")
        print(f"\nInvite link (open once to add the bot to your server):\n  {invite}\n")
        print("Ready! In Discord, hop in a voice channel and type /join")

    async def on_guild_join(self, guild: discord.Guild):
        await self.sync_commands(guild)
        print(f"Added to {guild.name} - commands registered.")

    async def on_voice_state_update(self, member, before, after):
        # Leave automatically when everyone else has left the channel.
        vc = member.guild.voice_client
        if vc and vc.channel and not any(not m.bot for m in vc.channel.members):
            await vc.disconnect()
            print(f"Channel empty, left {member.guild.name}.")

    def start_playing(self, vc: discord.VoiceClient):
        if vc.is_playing():
            return
        self.capture.clear()
        # Sent at 100%, untouched. Everyone sets their own level via User Volume.
        vc.play(CaptureSource(self.capture), after=lambda e: e and print(f"Playback error: {e}"))


def build_bot(capture: Capture) -> MusicBot:
    bot = MusicBot(capture)

    @bot.tree.command(name="join", description="Join your voice channel and start streaming")
    async def join(interaction: discord.Interaction):
        voice = getattr(interaction.user, "voice", None)
        if not voice or not voice.channel:
            await interaction.response.send_message("Join a voice channel first, then /join.", ephemeral=True)
            return
        await interaction.response.defer(thinking=True)
        vc = interaction.guild.voice_client
        try:
            if vc and vc.channel != voice.channel:
                await vc.move_to(voice.channel)
            elif not vc:
                vc = await voice.channel.connect(self_deaf=True)
        except Exception as e:
            await interaction.followup.send(f"Couldn't join: {e}")
            return
        bot.start_playing(vc)
        await interaction.followup.send(f"🎶 Streaming in **{voice.channel.name}**. Hit play!")

    @bot.tree.command(name="leave", description="Leave the voice channel")
    async def leave(interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        if not vc:
            await interaction.response.send_message("I'm not in a voice channel.", ephemeral=True)
            return
        await vc.disconnect()
        await interaction.response.send_message("👋 Later.")

    return bot


def main():
    token = load_token()
    capture = Capture()
    capture.start()

    if not IS_WINDOWS:
        # Closing the terminal window sends SIGHUP; make sure the virtual speaker goes away.
        def bail(*_):
            capture.stop()
            os._exit(0)
        signal.signal(signal.SIGHUP, bail)
        signal.signal(signal.SIGTERM, bail)

    bot = build_bot(capture)
    try:
        bot.run(token, log_handler=None)
    except discord.LoginFailure:
        os.remove(TOKEN_FILE)
        fail(f"Discord rejected that token. I deleted token.txt - run {START_CMD} again and paste a fresh one.")
    except discord.PrivilegedIntentsRequired:
        fail("Unexpected: privileged intents required. Check the bot settings in the Developer Portal.")
    finally:
        capture.stop()


if __name__ == "__main__":
    main()
