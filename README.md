# discord-aux-cord

**Stream any app's audio into a Discord voice channel.** A tiny self-hosted bot for Windows: route one app's audio into a virtual cable, and the bot plays it in voice for everyone. Everything else on your PC stays on your headphones; only the app you route goes to the bot.

- Share your own music or DJ sets, a podcast, a soundboard, a game's soundtrack, or the audio for a watch party.
- Works with any app that plays sound, since it captures the audio output rather than integrating with the app.
- `/join` and `/leave`, nothing else to learn.
- Audio goes out at 100%, unchanged. Everyone sets their own level with Discord's **User Volume**.

```
Your app ──► CABLE Input ══(VB-CABLE)══► CABLE Output ──► bot ──► Discord voice channel ──► everyone (you too)
```

You hear it the same way your friends do: through the bot in Discord.

Setup takes about 15 minutes, once.

---

## 1. Create the Discord bot (5 min)

1. Go to <https://discord.com/developers/applications> → **New Application** → name it (e.g. "Aux Cord") → Create.
2. Left sidebar → **Bot** → **Reset Token** → **Copy**. Keep it handy for step 4. ⚠️ Treat it like a password.
3. That's it. Leave everything else on its defaults (no special intents needed).

## 2. Run setup (3 min)

1. Download this repo (**Code → Download ZIP**, or `git clone`) and put it somewhere permanent, e.g. `C:\discord-aux-cord`.
2. Double-click **`setup.bat`**. It:
   - installs Python 3.12 if you don't have it. If it does, close the window and run `setup.bat` again.
   - installs the bot's packages.
   - checks for **VB-CABLE**, the free virtual audio cable. If it's missing, it opens the download page:
     1. Download the **VBCABLE_Driver_Pack** zip and unzip it.
     2. Right-click **`VBCABLE_Setup_x64.exe`** → **Run as administrator** → **Install Driver**.
     3. **Reboot**, then run `setup.bat` again.

## 3. Route your app into the cable (2 min)

1. Start playing something in the app you want to share. Windows only lists apps while they're making sound.
2. Open **Settings → System → Sound → Volume mixer** (Win 11) or **App volume and device preferences** (Win 10). Shortcut: Win+R → `ms-settings:apps-volume`.
3. Find the app → set its **Output device** to **CABLE Input (VB-Audio Virtual Cable)**.

The app goes silent on your PC now. That's expected: once the bot joins, you'll hear it in Discord like everyone else. Everything else (games, Discord) stays exactly as it was.

**Check the cable works:** Win+R → `mmsys.cpl` → **Recording** tab. While the app plays, the green level bars next to **CABLE Output** should bounce. If they don't, the app isn't routed into the cable yet, or VB-CABLE needs a reboot. Fix that before starting the bot.

Don't turn on "Listen to this device" for CABLE Output. You'd hear everything twice, once direct and once slightly delayed through Discord.

## 4. Start the bot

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
- **Different capture device:** set the `AUDIO_DEVICE` environment variable to part of another input device's name (default: `CABLE Output`).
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

## Please stream responsibly

This bot just relays audio from your PC. **You're responsible for what you stream.** Most music services' terms only allow personal listening, so check the terms of whatever you play and the rights to the content. Keep it to small, private hangouts.

This project isn't affiliated with or endorsed by Discord, VB-Audio, or any music service.

## License

[MIT](LICENSE)
