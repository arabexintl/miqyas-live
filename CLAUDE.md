# Miqyas Live — project handover

Live, Kahoot-style **Arabic ⇄ English translation quiz** by Arabex International (owner: Althaf).
- Players: https://arabexintl.github.io/miqyas-live/ (enter 6-digit PIN + name, no account)
- Host:    https://arabexintl.github.io/miqyas-live/#host (laptop/projector)
- Hosting: GitHub Pages from `main` / root (repo `arabexintl/miqyas-live`). Push to main = deploy (~1–2 min).

## Hard rules
- **Never modify `arabexintl/miqyas`** (the original Miqyas assessment site). This is a separate project. We only READ its question bank.
- Keep it a single static `index.html` (no build step). Free stack only: GitHub Pages + Firebase Spark + jsDelivr.
- Vercel connector has no permission to create projects — don't use Vercel.

## Architecture
- `index.html` = everything (CSS + ES module JS). Views: `vHome` (join), `vSetup` (host config), `vEdit` (quiz editor), `vLobby`, `vHQ` (question/reveal), `vHB` (leaderboard/final), `vPlayer`. Hash routing: `#host`, `#host/<pin>`, `#edit`, `#edit/<quizId>`; players use `?pin=`.
- Firebase JS SDK 13.4.0 from gstatic (app, database, auth). Config is inline (public web config, safe).
  Project `miqyas-37cca`, RTDB `https://miqyas-37cca-default-rtdb.asia-southeast1.firebasedatabase.app` (Singapore).
- **Anonymous Auth** gives each browser a stable uid. Host = `meta.host` uid. Player id = their uid. No fallback id: if sign-in fails the status pill says "sign-in failed — refresh" (the rules reject writes without auth, so a fake id only caused confusing errors).
- **Host is the referee**: starts questions, runs timer (server time via `.info/serverTimeOffset`), scores, writes ranks. Correct answers live only in host's localStorage (`miqyas_host`) until reveal.
- Question bank: `https://cdn.jsdelivr.net/gh/arabexintl/miqyas@f9b412fb6ca9c989d0c9b1ff618c518bb286b5f8/questions.json` (pinned commit; 3,811 Qs; fields: level easy/intermediate/hard, domain_label, type, question, options[4], answer_index, explanation). Host shuffles option order per question. For term_* / matching_pair types the explanation is hidden (formulaic).
- QR code: qrcodejs 1.0.0 from cdnjs.
- **Custom quizzes** (host setup → Source → "My quizzes"): saved in the host browser's localStorage (`miqyas_quizzes` = `[{id,title,updated,qs:[{q,o[2–4],a,e}]}]`), NOT in Firebase. Editor supports typing, pasting spreadsheet rows (Question · Correct · Wrong · Wrong · Wrong · Explanation; header row auto-skipped; TSV/CSV/semicolon), template CSV download, reorder/remove. Import accepts `.miqyas.json` (export format `{format:"miqyas-live-quiz",version:1,title,qs}`) or CSV/TSV. Option order is shuffled per game; question order is "Shuffle" or "As written". Games are capped at 50 questions (rules: meta.total ≤ 50). Questions may have 2–4 options — game/player code iterates `q.o.length`.

## Data model (RTDB)
```
games/{pin}/meta     {title,total,time,created,host}
games/{pin}/state    {phase: lobby|question|reveal|board|final, i, startedAt, q:{text,o[4],d}, reveal:{a,e,answer,counts[4],n}}
games/{pin}/players/{uid}  {name,score,streak,joined,online,last:{i,ok,ans,p,rank,of}}
games/{pin}/answers/{i}/{uid}  {c:0-3, at:serverTimestamp}
```
Scoring: correct = round(1000*(1-0.5*elapsed/limit)) + streak bonus 100*(streak-1) capped 500. Auto-reveal when timer ends or all online players answered.
localStorage keys: `miqyas_host`, `miqyas_player`, `miqyas_hosted` (list for clean-up), `miqyas_quizzes` (custom quizzes). (`miqyas_uid` was the old fallback id — no longer used.)
Clean-up: opening the host page deletes games THIS browser hosted that are >7 days old (checks meta.host === uid first).

## Security rules
`database.rules.json` — host-only control of game/state/scores; players create only their own node with score 0, toggle own `online`; answers write-once, only during `question` phase, before timer+3s, `at` must equal server `now`; root not readable (no listing games). Rules are covered by 34 emulator tests in `tools/rules/` (all passing as of 2026-12-05) — run them after any rules change.

## Branding (Miqyas identity — must match)
Teal `#0F3D3E` (+ `#2E6667`, `#5E8F8E`, `#C9DCDA`, `#E8F0EF`), gold `#D4A24C`, cream `#F7F5EF`, text `#1A2B2C`, ok `#177a44`, bad `#B42318`.
Fonts: Plus Jakarta Sans (Latin), Noto Naskh Arabic, Reem Kufi (Arabic headings). Logo: rounded-square gauge with gold centre bar (inline SVG in header; icons copied from miqyas repo). Light cream theme for phones/setup; `body.stage` = full teal projector theme for lobby/question/leaderboard. Answer tiles teal / gold / sage / bronze with shapes ◆ ● ▲ ■.

## Status / TODO (as of 2026-12-05)
- [x] Live + working (user confirmed). Rebranded. Clean-up added.
- [x] Fixed: logo linked to domain root (404 on Pages); removed fake-id auth fallback; host can retry if the reveal write fails.
- [x] Security rules tested in the Firebase emulator (`tools/rules`, 34 tests).
- [ ] **User must**: Firebase console → Authentication → Sign-in method → enable **Anonymous**; then Realtime Database → Rules → paste `database.rules.json` → Publish. Then test a real game with 2 phones. If anything breaks, revert Rules to test mode and debug. Test mode expires ~2 Jan 2027.
- [x] Custom quizzes (editor, spreadsheet paste, CSV/JSON import, JSON export, fixed or shuffled order). Stored per browser — if the user wants quizzes synced across devices, that needs real sign-in (e.g. Google) + a `quizzes/{uid}` node in RTDB.
- [ ] Next feature ideas (user's choice): team mode, lead capture (optional phone/email on join), sounds + countdown music on projector.
- Limits: Firebase Spark = 100 simultaneous connections (≈99 players + host), no card attached so no surprise charges. Beyond that → Blaze plan.
- Known: two tabs in the same browser = same player (same uid). Bank file is public, so a determined player could look up answers (acceptable for a fun quiz).

## Testing (no real Firebase needed)
`tools/sim/run.py` runs a full host + 3-player game in headless Chromium against an in-memory mock of Firebase (`mock.js`, `mockauth.js`) and saves screenshots to `tools/sim/out/`.
```
pip install playwright && python -m playwright install chromium
python tools/sim/run.py            # optional env: MIQYAS_BANK=/path/questions.json, CHROME=/path/to/chrome
```
`python tools/sim/custom.py` (same env vars) tests the custom-quiz flow: editor, paste, CSV/JSON import, export, then a 2-player game "as written" (28 checks).
In Claude cloud sessions: jsDelivr is blocked, so fetch the bank read-only from `arabexintl/miqyas` at the pinned commit
(`git fetch --depth 1 origin f9b412f…` then `git show FETCH_HEAD:questions.json`) and pass it as `MIQYAS_BANK`;
use `CHROME=/opt/pw-browsers/chromium`. Google Fonts `ERR_FAILED` console lines are expected (harness blocks them).

Security rules: `cd tools/rules && npm install && npm test` (Firebase emulator via firebase-tools; needs Java).
Tests load `../../database.rules.json` directly, so they always test the file that gets pasted into the console.

## Commits
End commit messages with the user's/session attribution if configured. Push directly to `main` (this repo exists only for this app).
