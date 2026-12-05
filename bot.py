"""
discord-aux-cord: stream any app's audio into a Discord voice channel.

Captures whatever is playing into the "CABLE Output" virtual audio device
(VB-CABLE) and streams it into a Discord voice channel. Route any app
(music player, game, browser, ...) to "CABLE Input" and it goes to the bot.

Commands (slash commands in Discord):
  /join            bot joins the voice channel you're in
  /leave           bot leaves

Volume is fixed at 100%; everyone sets their own via right-click on the bot -> User Volume.
"""

import array
import asyncio
import os
import queue
import sys
import threading

import discord
from discord import app_commands
import sounddevice as sd

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(HERE, "token.txt")

# Name (or part of the name) of the input device to capture from.
DEVICE_HINT = os.environ.get("AUDIO_DEVICE", "CABLE Output")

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


class Capture:
    """Reads PCM from the capture device into a small queue of 20 ms frames."""

    def __init__(self):
        self.frames: "queue.Queue[bytes]" = queue.Queue(maxsize=MAX_BUFFERED_FRAMES)
        self._buf = bytearray()
        self._lock = threading.Lock()
        self.peak = 0  # loudest sample since last check (0-32767), for the level meter
        self.stream = None
        self.device_name = None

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
                callback=self._callback,
                extra_settings=extra,
            )
            self.stream.start()
        except Exception as e:
            fail(f'Could not open "{name}": {e}')

    def _callback(self, indata, frames, time_info, status):
        with self._lock:
            data = bytes(indata)
            samples = array.array("h", data)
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
                print(f"[level] SILENT (capture is all zeros){status}  <- see README 'nobody hears anything'")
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
    bot = build_bot(capture)
    try:
        bot.run(token, log_handler=None)
    except discord.LoginFailure:
        os.remove(TOKEN_FILE)
        fail("Discord rejected that token. I deleted token.txt - run start.bat again and paste a fresh one.")
    except discord.PrivilegedIntentsRequired:
        fail("Unexpected: privileged intents required. Check the bot settings in the Developer Portal.")


if __name__ == "__main__":
    main()
