# Leo

Leo is a Windows-first, voice-controlled personal laptop agent built with Python.
The project is being implemented in phases to keep voice, safety, memory, and
tool execution separate and testable.

## Phase 3 status

Leo uses the Gemini Live API for real-time voice input/output and registered
tool calling. The default mode is push-to-talk: hold `F8` while speaking and
release it when finished. Set `VOICE_MODE=always_listening` to stream continuously,
or set `PUSH_TO_TALK_KEY` to a single key or function key (`F1` through `F12`).
Gmail can read/search messages, create drafts, and send only after the user
confirms via input transcription. Leo connects to Gemini Live before waiting
for push-to-talk, so wait for `Ready` before speaking; microphone audio is sent
only while the key is held. An open Live session may still use billable
resources while idle, so review Google's current pricing.
YouTube commands are distinct: “open YouTube” opens the homepage, “search
YouTube for …” opens results, and “play … on YouTube” launches visible Chrome
with Leo's local persistent profile and starts the first result. The YouTube
homepage, search results, and playback all use that visible Chrome window.
Leo also understands spoken Urdu, Roman Urdu, and mixed Urdu-English, and
replies in the language you use. For example, say “YouTube kholo” or
“یوٹیوب کھولو” to open YouTube.
During playback, say “skip ad”, “skip 10 seconds”, or “go back 10 seconds” to
control the current video. If the skip button is not visible yet, Leo says it is
waiting and checks for up to 60 seconds; when the button appears, it clicks it
and resumes the video. Ads without a skip button cannot be skipped.
Other voice controls include “pause”, “resume”, “reload this video”, “next
YouTube tab”, “previous YouTube tab”, “volume up”, “set volume to 50%”,
“fullscreen”, “turn captions on”, “play at 1.5 speed”, and “next video”.
Next/previous video works when YouTube provides that control, such as in a
playlist. Tab switching stays within YouTube pages opened in Leo's Chrome profile.
Screen access is on-demand only. If you ask Leo to look at the current YouTube
video, it sends one frame cropped to the video element to Gemini Live; it does
not capture browser tabs, the rest of the desktop, or save the frame. That frame
is processed by Gemini, so only request it when you are comfortable sharing the
visible video. VS Code access is limited to local keyboard controls for focusing
or switching integrated terminals; say “focus terminal”, “next terminal”, or
“previous terminal”. Leo never reads or sends VS Code editor or terminal
contents. Reloading VS Code requires you to say `confirm` and may interrupt
running terminal tasks. Leo does not continuously view the screen or perform
arbitrary clicks.

## Setup

Run these commands in PowerShell from the repository root:

```powershell
winget install -e --id Python.Python.3.11
py -3.11 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python setup_check.py
```

In VS Code, open the Command Palette, choose **Python: Select Interpreter**,
and select `.venv\Scripts\python.exe`.

## Try the Phase 1 tools

```powershell
python -m tools.try_cli "open notepad"
python -m pytest -q
```

Tool activity is appended to date-based JSONL files under `data\logs\`.

## Phase 1B: Chrome profiles and routines

Leo can read Chrome's local `Local State` profile index to match profile names
or signed-in mail addresses. This reads profile metadata only; it does not read
Chrome passwords or cookies. Say “list Chrome profiles” if Leo needs you to
choose between matches. A missing mail profile falls back to Gmail with that
account selected in Chrome's default profile.

Chrome profile opening uses the normal `chrome.exe --profile-directory`
launcher. Keyboard tab controls focus an existing Chrome window; closing a tab
requires spoken confirmation because it might contain unsaved work. The
Playwright YouTube player continues to use its separate `data\youtube-profile`;
it does not attach to your everyday Chrome profile or use remote debugging.

For example:

```powershell
python -m tools.try_cli "chrome open work@example.com then new tab youtube"
```

Leo can also save routines made of registered tools. They are stored locally in
`data\routines.json`, which is ignored by Git. Routines run in order and stop
on the first detected failure. If a step needs confirmation, Leo pauses there
and does not run later steps; confirm the pending action separately.

## Run Leo

Configure `GEMINI_API_KEY` and `GEMINI_LIVE_MODEL` in `.env`, then run:

```powershell
python main.py
```

Gemini Live streams microphone audio to Google and returns audio responses.
Keep the API key private. Push-to-talk is the default; always-listening sends
continuous microphone audio and may use more of your API quota. Gemini API
usage may be billable depending on your account and current limits; review
Google's current pricing before extended use. The future `ClaudeBrain` provider
is only a placeholder and is not implemented.

## Phase 3: Gmail setup

The Gmail tools use Google's official
[Python quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python)
and request only `gmail.readonly` and `gmail.compose`. Google currently classifies
these scopes as restricted. Keep Leo in testing and review the
[Gmail scope requirements](https://developers.google.com/workspace/gmail/api/auth/scopes)
before publishing or sharing it.

1. Open the [Google Cloud Console](https://console.cloud.google.com/) and create
   or select a project.
2. Open **APIs & Services → Library**, find **Gmail API**, and enable it.
3. Open **Google Auth Platform → Branding** and configure Leo's app name and
   support email.
4. Open **Google Auth Platform → Audience**. For a personal Gmail account,
   choose **External**, keep the app in **Testing**, and add your Gmail address
   under **Test users**. Choose **Internal** only for accounts in your
   organization.
5. Open **Google Auth Platform → Data Access** and add only these scopes:
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/gmail.compose`
6. Open **Google Auth Platform → Clients → Create client**, choose **Desktop
   app**, create it, and download the JSON file.
7. Save that file as
   `credentials\credentials.json` in this project. Do not commit or share it.
8. Run `python main.py` and ask Leo to read/search mail or create a draft. On
   first use, Google opens its sign-in and consent flow; sign in as the test
   user. Leo stores the OAuth token locally in `data\gmail_token.json`.

To re-authorize after changing scopes or accounts, stop Leo and remove only
`data\gmail_token.json`, then repeat the sign-in flow. The action log in
`data\logs\` can contain email snippets, draft contents, and recipient details;
keep the project folder private.

Sending is gated in code: Leo reads the draft recipient and subject and asks for
an explicit spoken `confirm` or `cancel`. The confirmation expires after 60
seconds; a model tool call alone cannot approve sending. Until the memory phase,
use a full recipient email address rather than a saved contact name.

