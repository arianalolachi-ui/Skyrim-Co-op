# Skyrim co-op (second player)

This installs the host's modded Skyrim co-op setup on your PC: the same mods,
versions, installer choices, load order and generated files. A check at the end
proves the two PCs match, which Skyrim Together needs. Updates from the host
arrive the same way, with one click.

## What you need
- Windows 10 or 11.
- Steam with **Skyrim Special Edition** owned and installed.
- A free **Nexus Mods** account (nexusmods.com), signed in in your browser.
- About **80 GB free** on the drive you install to (a private copy of the game,
  the mod downloads and the installed mods).

## Install (or update an older kit)
1. Get **`SkyrimCoop-Setup.cmd`**: the host sends it to you, or open it in the
   file list above and click the download button (*Download raw file*).
2. Double-click it. If Windows or your browser warns about it, choose
   **Keep** or **More info > Run anyway**. It comes from the host, and every file it
   installs is checked against the host's signature.
3. It asks where to install. Press Enter for `C:\Games\SkyrimCoop`. Keep it out
   of OneDrive, the Desktop, Documents and Program Files.
   **Already have the co-op kit** from an earlier zip? If it is in
   `C:\Games\SkyrimCoop` it is found by itself. Otherwise type that folder, or
   put `SkyrimCoop-Setup.cmd` into it before you double-click.
4. Follow the window. It does everything it can by itself, and says
   **YOUR TURN** when it needs you:
   - approve the Windows prompts for Python, 7-Zip and Visual C++;
   - paste two lines into Steam's console. It opens the console and copies
     each line for you.
   - download the mod files from Nexus. It opens 4 download pages at a time:
     on each one click **Slow download** (or *Fast download* with Premium).
     If Nexus offers its app or Vortex, pick the plain browser download.
     Leave the files in your Downloads folder: the window picks each one up
     and opens the next page. About 19 GB in total; on a free account this
     takes a few hours, so let it run.
5. It ends with **All done: this PC matches the host**. A **Skyrim Co-op**
   shortcut is now on your desktop.

You can close the window at any time. Nothing is lost: run it again (or click
**Update**) and it continues where it stopped.

## Play
Open **Skyrim Co-op** on your desktop:

| Button | What it does |
|---|---|
| **Play** | Starts Skyrim Together through Mod Organizer. Never start Skyrim from Steam. |
| **Update** | Gets the host's latest changes, installs them and checks your PC again. |
| **AI voice relay** | Lets you hear the host's AI-voiced NPCs (Mantella). Start it before you connect and leave its window open. The first time, it asks for the host's address and the server password. |
| **Open folder** / **Co-op guide** | The install folder, and how to play together (connecting, house rules). |

The window shows whether your PC matches the host and whether the host has
published something new. Ask the host for the server address and password.

You may lower graphics: the screen resolution, the quality settings, and the
Community Shaders menu in game (End key). Updates keep your graphics settings.
Don't add, remove, sort or update mods yourself: co-op needs both PCs identical.

## If something goes wrong
- The window says **FAILED**: do what it says and click **Update** again. If it
  fails again, send the host the newest file in `.work\update-logs`.
- **This PC does not match the host**: send the host the newest file in
  `.work\update-logs` and `my-fingerprint.json` from the install folder.
- **SIGNATURE CHECK FAILED**: the download was not made by the host. Nothing was
  changed. Tell the host.
- No desktop shortcut? Double-click `Launcher.cmd` in the install folder.
  `Update.cmd` there does the same as the Update button.

## With Claude
You can also open the install folder in Claude Code (the desktop app's Code
tab) and say **"Update the Skyrim co-op kit."** `CLAUDE.md` tells Claude
what to do. It still needs you for the Steam console and the Nexus downloads.

## What it changes on your PC
Only the install folder, a **Skyrim Co-op** desktop shortcut, the
`HKCU\Software\SkyrimCoop` registry entry that remembers the folder, and the
Python, 7-Zip and Visual C++ installs it asks you about. Your Steam copy of
Skyrim is never modified: the game runs from a private copy inside the folder.
To uninstall, delete the folder and the shortcut.
