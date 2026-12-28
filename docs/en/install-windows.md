# Install Retis Terminal on Windows

About 3 minutes, no administrator rights and no command line. Windows 10 and 11 (64-bit).

1. On the [latest release](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest) page, under **Assets**, download `Retis-Terminal-Setup-<version>.exe`.

   <img src="../images/win-1-download.png" width="720" alt="The Assets list on the Release page, with the Windows installer (Setup .exe) outlined in red">

2. Open it. This beta isn't signed yet, so Windows may say **Windows protected your PC**: choose **More info** → **Run anyway**.

   <img src="../images/win-2-smartscreen.en.png" width="380" alt="Windows protected your PC, with a More info link"> <img src="../images/win-2-smartscreen-more.en.png" width="380" alt="After More info, the Run anyway button">

   Then choose **Next** to install, and **Finish** when it's done. With **Open Retis Terminal** ticked, Finish opens it.

   <img src="../images/win-2-setup-tasks.en.png" width="598" alt="Setup's Select Additional Tasks page; choose Next">

   <img src="../images/win-2-setup-finish.en.png" width="598" alt="Setup's last page with Open Retis Terminal ticked; choose Finish">

3. To open it again later, find **Retis Terminal** in the **Start** menu, or type Retis Terminal in the search box.

   <img src="../images/win-3-start-menu.en.png" width="762" alt="Retis Terminal found in the Start menu search">

4. A Retis Terminal icon appears in the system tray (the notification area at the bottom right; Windows may first keep it under **^**, Show hidden icons) and Retis Terminal opens in its own window (a PC without Microsoft's WebView2 Runtime says so and opens it in your browser instead). Right-click the icon to see the version, **Open**, **Open in Browser**, **Check for Updates** and **Quit**. Continue with [First run](first-run.md).

## Windows firewall

Retis Terminal, Retis MAS Manager and the programs it installs answer only programs on this computer, and find each other without using your network. So Windows doesn't ask about its firewall when you install or open Retis Terminal, or install a program in Retis MAS Manager.

Windows may show a **Windows Security Alert** the first time this computer uses your network: when you switch on **Share with paired devices** in Retis MAS Manager, or choose **Discover** in Retis Terminal to look for other computers. It names **Retis Terminal**, published by Retis AI Pte Ltd, with a path ending in `\Programs\Retis Terminal\python\RetisRuntime.exe` or `RetisRuntimeW.exe`. Windows asks because Retis Terminal then uses Bonjour (mDNS, UDP port 5353), so that this computer and the phones and computers you pair can find each other.

- **To pair phones or other computers on this network:** tick **Private networks**, untick **Public networks**, and choose **Allow access**. If your Windows account isn't an administrator, Windows asks for an administrator's password.
- **Otherwise, or with no administrator password:** choose **Cancel**. Retis Terminal and its programs keep working on this computer; only devices on your network can't find or reach it. To allow it later, an administrator ticks **Private** beside **Retis Terminal** in **Windows Security → Firewall & network protection → Allow an app through firewall → Change settings**.

## Check the download (optional)

Download only from this repository's [Releases](https://github.com/retis-ai-sg/retis-terminal-beta/releases). Each installer has a `.sha256` file beside it with the installer's SHA-256 fingerprint. To check that your download is complete and unchanged, run this in PowerShell:

```powershell
Get-FileHash "$env:USERPROFILE\Downloads\Retis-Terminal-Setup-<version>.exe" -Algorithm SHA256
```

Compare the long string it prints with the one in the `.sha256` file. If they match, you're fine; if not, don't install it, and download it again.

## Good to know

- **Closing the window doesn't quit Retis Terminal.** Reopen it from the system tray icon → **Open**; **Open in Browser** shows it in your browser instead. Quit with **Quit**.
- **Retis MAS Manager starts at sign-in.** Retis Terminal comes with Retis MAS Manager, which installs and runs programs on this computer, such as [Local yfinance](local-yfinance.md) and [Local OpenStreetMap](local-openstreetmap.md). It starts when you sign in to Windows and keeps running in the background, also after you **Quit** Retis Terminal. Windows adds it to your startup apps (**Settings → Apps → Startup**).
- **Updates:** while it runs, Retis Terminal checks for a new version every hour, and shows a new version within about 13 hours of its release; to check now, choose **Check for Updates** in the tray icon's menu, which answers that you're up to date or offers the new version. When there is one, a **New version** window appears and the tray icon's menu shows **New version … → Download**. Download and run the new installer. Your data and sign-in are kept.
- **Uninstall:** first remove Local yfinance and Local OpenStreetMap in Retis MAS Manager, then **Settings → Apps**, Retis Terminal, **Uninstall**. Your workspaces stay in `%LOCALAPPDATA%\Retis Terminal` until you delete them. If it's still listed under **Settings → Apps → Startup**, switch it off. If you allowed Retis Terminal through the Windows firewall, those firewall rules stay after uninstalling; they do nothing once the app is gone. To remove them (this needs administrator rights): **Windows Security → Firewall & network protection → Allow an app through firewall → Change settings**, select each **Retis Terminal**, **Python** or **pythonw.exe** entry whose path (**Details**) is in `…\Programs\Retis Terminal\python`, and choose **Remove**.
- If Windows says **Windows protected your PC**, see the [FAQ](faq.md#windows-protected-your-pc).
