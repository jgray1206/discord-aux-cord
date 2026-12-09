# discord-aux-cord

**Stream any app's audio into a Discord voice channel.** A tiny self-hosted bot for **Windows and Linux**: route one app's audio into a virtual cable, and the bot plays it in voice for everyone. Everything else on your PC stays on your headphones; only the app you route goes to the bot.

- Share your own music or DJ sets, a podcast, a soundboard, a game's soundtrack, or the audio for a watch party.
- Works with any app that plays sound, since it captures the audio output rather than integrating with the app.
- `/join` and `/leave`, nothing else to learn.
- Audio goes out at 100%, unchanged. Everyone sets their own level with Discord's **User Volume**.

```
Your app ──► CABLE Input ══(VB-CABLE)══► CABLE Output ──► bot ──► Discord voice channel ──► everyone (you too)
```

You hear it the same way your friends do: through the bot in Discord.

Setup takes about 15 minutes, once. Step 1 is the same everywhere; then follow **Windows** (steps 2–4) or jump to **[Linux](#linux-bazzite-fedora-ubuntu-steamos-)**.

---

## 1. Create the Discord bot (5 min)

1. Go to <https://discord.com/developers/applications> → **New Application** → name it (e.g. "Aux Cord") → Create.
2. Left sidebar → **Bot** → **Reset Token** → **Copy**. Keep it handy for step 4. ⚠️ Treat it like a password.
3. That's it. Leave everything else on its defaults (no special intents needed).

## 2. Run setup (3 min) — Windows

1. Download this repo (**Code → Download ZIP**, or `git clone`) and put it somewhere permanent, e.g. `C:\discord-aux-cord`.
2. Double-click **`setup.bat`**. It:
   - installs Python 3.12 if you don't have it. If it does, close the window and run `setup.bat` again.
   - installs the bot's packages.
   - checks for **VB-CABLE**, the free virtual audio cable. If it's missing, it opens the download page:
     1. Download the **VBCABLE_Driver_Pack** zip and unzip it.
     2. Right-click **`VBCABLE_Setup_x64.exe`** → **Run as administrator** → **Install Driver**.
     3. **Reboot**, then run `setup.bat` again.

## 3. Route your app into the cable (2 min) — Windows

1. Start playing something in the app you want to share. Windows only lists apps while they're making sound.
2. Open **Settings → System → Sound → Volume mixer** (Win 11) or **App volume and device preferences** (Win 10). Shortcut: Win+R → `ms-settings:apps-volume`.
3. Find the app → set its **Output device** to **CABLE Input (VB-Audio Virtual Cable)**.

The app goes silent on your PC now. That's expected: once the bot joins, you'll hear it in Discord like everyone else. Everything else (games, Discord) stays exactly as it was.

**Check the cable works:** Win+R → `mmsys.cpl` → **Recording** tab. While the app plays, the green level bars next to **CABLE Output** should bounce. If they don't, the app isn't routed into the cable yet, or VB-CABLE needs a reboot. Fix that before starting the bot.

Don't turn on "Listen to this device" for CABLE Output. You'd hear everything twice, once direct and once slightly delayed through Discord.

## 4. Start the bot — Windows

1. Double-click **`start.bat`**.
2. The first time, it asks for your **bot token**. Paste it (right-click pastes in the console) → Enter. It's saved to `token.txt`, which never gets committed (see `.gitignore`).
3. It prints an **Invite link**. Open it in your browser → pick your server → **Authorize**. Only needed once.
4. In Discord: join a voice channel, type **`/join`**. 🎶

The slash commands can take a few seconds to show up the first time. If they don't, restart Discord (Ctrl+R).

### Commands

| Command | What it does |
|---|---|
| `/join` | Bot joins your voice channel and starts streaming |
| `/leave` | Bot leaves |

**Volume:** the bot always sends audio at 100%, exactly as the app plays it. Everyone sets their own by right-clicking the bot → **User Volume**.
The bot leaves on its own when everyone else leaves the channel.

---

## Every time after that

Open your app → double-click `start.bat` → `/join`. The audio routing from step 3 is remembered.

## Tips

- **Better sound:** voice channel settings → **Bitrate** → slide it to the max (96 kbps without server boosts).
- **Leave the app's own volume slider at max** (and at 100 in the Windows Volume mixer). The bot hears whatever level the app outputs, so changing it changes the volume for everyone.
- **Different capture device (Windows):** set the `AUDIO_DEVICE` environment variable to part of another input device's name (default: `CABLE Output`). Linux: see the Linux section.
- To stop the bot: close the window, or press Ctrl+C.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Could not find an audio input named "CABLE Output"` | VB-CABLE isn't installed, or you didn't reboot after installing it. |
| **Nobody hears anything**, and the bot window prints `[level] SILENT` while audio plays | Windows is blocking the bot from recording. Win+R → `ms-settings:privacy-microphone` → turn on **Microphone access** and **Let desktop apps access your microphone**. Then close and reopen `start.bat`. |
| **Nobody hears anything**, but `[level]` shows bars and says `E2EE NOT ready` | Discord's voice encryption didn't finish connecting. Make sure you have the latest `requirements.txt` (it pins `davey` below 0.2), run `setup.bat` again, then restart the bot. Still stuck? `/leave` then `/join`. |
| Bot is in the channel but silent | The app's output isn't set to **CABLE Input** (step 3). Pause and play once after changing it. |
| I hear everything twice / echoey | Turn **off** "Listen to this device" on CABLE Output (`mmsys.cpl` → Recording). |
| I can't hear the bot but friends can | Right-click the bot in the voice channel → make sure it's not muted and User Volume is up. |
| My friends hear my game too | Something else got routed to CABLE Input. Check the Volume mixer. |
| `Discord rejected that token` | Reset the token in the Developer Portal and run `start.bat` again. |
| No `/join` command | Make sure you used the invite link printed by the bot (it includes the commands permission). Restart Discord. |
| Choppy audio | Usually the channel bitrate or your upload speed. Close heavy uploads/streams. |

---

## Linux (Bazzite, Fedora, Ubuntu, SteamOS, ...)

No VB-CABLE needed. While the bot runs, it creates its own virtual speaker called **Aux-Cord** in PipeWire (or PulseAudio), and streams whatever plays into it. Close the bot and the virtual speaker disappears, so routed apps fall back to your normal speakers.

```
Your app ──► Aux-Cord (virtual speaker) ──► bot ──► Discord voice channel ──► everyone (you too)
```

Do step 1 (create the Discord bot) first, then:

### L2. Run setup

Open a terminal in the repo folder and run:

```bash
./setup.sh
```

It makes a Python virtual environment, installs the bot's packages, and checks that `pactl`/`parec` and the Opus voice codec are there. Bazzite and Fedora already have everything. If something's missing, it prints the exact `dnf`/`apt` command to fix it.

### L3. Start the bot

```bash
./start.sh
```

Same as Windows from here: paste your token the first time, open the printed invite link once, then `/join` in a voice channel.

### L4. Route your app to Aux-Cord

Start the bot first (the Aux-Cord speaker only exists while it's running), then start playing something in the app you want to share:

- **KDE Plasma** (Bazzite default, Fedora KDE): click the speaker icon in the taskbar → **Applications** tab → click the menu (⋮) next to the app → pick **Aux-Cord**.
- **GNOME, or anywhere else:** install **pavucontrol** (`flatpak install flathub org.pulseaudio.pavucontrol`), open it → **Playback** tab → set the app's dropdown to **Aux-Cord**.

PipeWire remembers the choice for that app. If the app was already playing before you started the bot, you may need to pick Aux-Cord again.

**Check it works:** the bot prints a `[level]` line every few seconds. While the app plays, it should show bars, not `SILENT`.

**Every time after that:** `./start.sh` → open your app → `/join`. Stop the bot with Ctrl+C or by closing the terminal.

**Different source:** set `AUDIO_DEVICE` to the exact name of any PulseAudio/PipeWire source to capture that instead of making the Aux-Cord speaker. List them with `pactl list short sources`. For example, to stream *everything* you hear, use your headphones' `.monitor` source.

### Linux troubleshooting

| Problem | Fix |
|---|---|
| `[level] SILENT` while music plays | The app isn't routed to **Aux-Cord** (step L4). Pause and play once after changing it. |
| No **Aux-Cord** in the app's device list | The bot isn't running. Start it first, then pick the device. |
| `Could not find pactl` / `parec` | `sudo dnf install pulseaudio-utils` (Fedora) or `sudo apt install pulseaudio-utils` (Ubuntu). Bazzite has it already. |
| `Opus voice codec (libopus) is missing` | `sudo dnf install opus` or `sudo apt install libopus0`. |
| A leftover **Aux-Cord** speaker after a crash | Harmless: start and quit the bot once and it cleans it up. |

The other troubleshooting rows above (token, `/join` missing, E2EE, bitrate, choppy audio) apply on Linux too.

---

## Please stream responsibly

This bot just relays audio from your PC. **You're responsible for what you stream.** Most music services' terms only allow personal listening, so check the terms of whatever you play and the rights to the content. Keep it to small, private hangouts.

This project isn't affiliated with or endorsed by Discord, VB-Audio, or any music service.

## License

[MIT](LICENSE)
