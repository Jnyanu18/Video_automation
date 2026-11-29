# AI Video Studio: the full project brief

Written 2026-11-29 for a reader who is new to the project. It covers what the product is, how it was planned, how it was built from the first commit to today, what works, what does not, and the plan from here to a live deployment. Facts are taken from the git history, the project's own handoff notes, and the code. Where something was only written and not run, it says so.

Nothing in this document is a secret. No keys, tokens or passwords are included, and none should ever be pasted into it.

---

## 1. What the product is

A creative-video studio. The user gives it raw footage or a reference reel, and it returns an edited, publish-ready reel. A person approves each important step.

The product has two halves that share one workspace:

1. **AI Video Editor (Product 1).** Upload raw footage. The engine transcribes it, cuts out silences, adds karaoke captions, and has an AI "director" plan the edit: a hook in the first seconds, a rehook part-way through, diagrams that show what is said, zooms, sound effects and a call to action. It produces a storyboard and a scorecard. A human approves it, the engine renders an MP4, and the post text is written for each platform. Publishing to Instagram is wired through a connector. YouTube Shorts is not yet connected.
2. **Motion-graphics films (Product 2).** Ads and launch films built in code from a brief, rendered and scored. This half was built as a separate service and is not yet connected to the main app.

Alongside those, the project has:
- A **reels pipeline** (the first version): take an Instagram reel URL, scrape it, have an LLM write an original script, get it approved, render it, and publish. It runs on n8n workflows and Airtable.
- A **Claude director queue**: briefs wait on disk until a Claude process picks them up and turns each into a film. This is built, but not yet run on the live API.

**Content rule:** every output must be original. The pipeline rejects scripts that are too close to the source, and it never reuses a source reel's footage. This rule is written into the design and must not be weakened.

---

## 2. The plan, in the order it happened

The project did not start with a plan document. It grew, one capability at a time, and then a long consolidation happened. The order below comes from the commit history.

**Stage 1: an Instagram reels pipeline (7-8 November 2026).**
The first goal was to prove a reel could go from URL to published post on free or cheap services. The design: an n8n workflow engine drives seven generated workflows (intake, content, approval, video, publish, upload intake, status). Airtable holds the state of each reel. Apify scrapes the source. Groq (later changed) writes the script. MoneyPrinterTurbo renders the video. A Postiz adapter handles publishing. A zero-dependency Node dashboard sits in front, with session login and CSRF protection. The reference design was a commercial product called Blotato.

**Stage 2: the first AI video editor (8 November).**
The reference was a viral reel describing an "AI video editor" workflow: reference style, then raw footage, then a storyboard the user reviews, then a render. The first editor was built as a FastAPI service on port 8793, proxied through the dashboard under `/api/editor/*`. A style-sheet selector, a storyboard view, a revision chat and a preview player were added to the Expo app.

**Stage 3: the "director 2.0" system (12 November).**
The editor grew an autonomous layer: footage intelligence, edit-plan versioning, render QA, a style DNA extracted from reference reels, and an editing memory that records what performed. This is the layer that later became the AI director.

**Stage 4: a growth-oriented edit plan and integrations (15 November).**
The edit plan was separated into three layers, an adapter layer and a capability-based AI router were added, and an integration bridge to a second editor project (the "agentic video editor") was added.

**Stage 5: the Claude-as-editor work and the motion lanes (11 to 19 November).**
The director gained custom animations (a JSON scene language rather than LLM-written JavaScript), motion reels built from JSON specs, voice-over and original music generation, and client reels for three brands. A custom motion pipeline with a single HTML file per piece was built for a 15-second brand film.

**Stage 6: the restructure (19 November).**
By this point the workspace had grown by accretion. Each new capability was a new folder beside the last, and none were wired together. The user asked for everything to be merged into one tool with two products. The decisions were:
- Keep the root folder path as it is. Rename only inside it, because absolute paths and an editable install point at it.
- Move 72 cloned third-party repositories out to a vendor folder, rather than deleting them.
- Every file move goes through a tool with a dry run, an undo log written as it goes, and no overwrite of existing files. A baseline of 77,569 files was recorded first.

Product 2 was rebuilt as one shared kit (`packages/motion-kit`) and a new service (`apps/motion-api`, with 38 passing tests). Its live Claude loop has never been run against the real API.

**Stage 7: multi-user accounts and the consolidated studio (24 to 27 November).**
A second session worked in the automation folder during this time. It added multi-user accounts with a separate engine instance per account, a studio state store, a publish queue with a publish gate, the director's Claude path, and the best-of-N planning. The commit history shows the last few days:
- 24 November: studio films aligned with the editor.
- 25 November: a "hello" commit that carries backup folders (see the warning in section 6).
- 27 November: the publish gate, best-of-N planning, the playbook's rehook beat, and a sound-effect library of 40 CC0 files was added on 29 November.

**Stage 8: deployment (27 to 29 November).**
The decision was one Oracle Cloud box, one public service, and Caddy for HTTPS. The Node sign-in server and the Python engine were merged into one container. The engine listens on loopback only, so only the sign-in server can reach it. Postgres was added as a service for the studio store. Upload limits were raised to about 1.2 GB. The image has not been built yet, because Docker is not installed on the development machine.

---

## 3. Architecture today

```
Browser
  |  HTTPS
Caddy (80/443, Let's Encrypt)  -- the only public port
  |
app container (one service)
  |-- Node sign-in server, public port 8787
  |     login (scrypt), signed SameSite=Strict cookie, CSRF, login throttling
  |     serves the built web app (Expo export)
  |     proxies /api/editor/* to the engine, setting the account header itself
  |
  |-- Python engine, 127.0.0.1:8793 only (FastAPI)
        transcription (faster-whisper), silence cuts, director, storyboard,
        scorecard, render (ffmpeg, givemotion/HyperFrames, captions), publish queue
  |
Postgres (private network)  -- studio records
```

Key parts and their folders (paths are under `automation/` unless noted):

| Part | Where | Status |
|---|---|---|
| Sign-in server | `server/` | Running; tests pass (Node suite) |
| Web app | `app/` (Expo, React Native for web) | Builds; screens for studio, storyboard, timeline, motion, calendar, campaigns, publishing, analytics |
| AI editor engine | `editor/` (Python, FastAPI) | Running; the main test suite is about 440+ tests |
| Director | `editor/studio/director.py`, `claude_director.py`, `director_worker.py` | Heuristic and Gemini paths run; Claude path built, not yet run live |
| Publish gate | `editor/studio/gate.py` | Built and tested with fake clients |
| Render QA | `editor/services/render/render_qa.py` | Loudness, black frames, duration checks |
| Sound effects | `editor/assets/sfx/` (40 CC0 wav files) | Present; now tracked in git |
| Deploy | `deploy/` (Dockerfile.app, start-app.sh, docker-compose.yml, Caddyfile) | Written; image never built |
| Old deploy files | `deploy/Dockerfile.engine`, `Dockerfile.dashboard` | Kept, no longer used by compose |
| n8n workflows | `n8n/` (generated, never hand-edited) | Used by the first pipeline |
| Product 2 | `apps/motion-api/`, `packages/motion-kit/` | Built and tested; not connected |

**Accounts** are in a JSON file for now. **Studio records** are moving to Postgres. The engine's store supports Postgres. The sign-in server's accounts do not yet live in Postgres.

---

## 4. What works (observed, not just written)

- The sign-in flow: email and password, scrypt, signed cookie, CSRF, throttling.
- The engine answers on loopback. Its health check reports the Gemini key accepted, FFmpeg present, faster-whisper present, and 40 sound effects found.
- A merged layout test: the engine on loopback, the sign-in server in front, and an unauthenticated editor call returning 401.
- The Node server test suite passes with zero failures after the upload limit change.
- The Python studio tests pass (244 at the last full run on the merged code).
- A real AI-edit run on the earlier editor: 11 Gemini calls in 89 seconds, the scorecard went from FAIL to PASS, and a preview MP4 was produced.
- The first reels pipeline ran end to end on real services earlier, from URL to a rendered video, with test footage. The footage was colour bars, not real footage.

## 5. What does not work yet, or was never run

These are listed plainly so nobody mistakes them for done.

1. **The Docker image has never been built.** Docker is not installed on the development machine. The first build on the Oracle server is the real test.
2. **The live Claude path has never run on the real API.** The director, the motion API's Claude loop, and the best-of-N planning all rely on a Claude call that has only been tested with fake clients.
3. **Accounts are not in Postgres.** The sign-in server still reads a JSON file.
4. **Uploads are not resumable.** A 1 GB upload that drops at 90 percent starts over.
5. **There is no durable job queue.** Engine jobs run as threads. A deploy or restart loses work in progress, and jobs are left marked as running.
6. **Demo data is not fully traced.** I found no seeding in the store or the API server. The demo references in analytics and the motion reel are not yet checked.
7. **The motion API (Product 2) is not connected** to the main app, and it has never driven the real kit with a live model.
8. **Publishing to Instagram** was verified only through the earlier connector, and not against a live account in the current design. **YouTube Shorts has no connector.**
9. **Image generation** was researched but not built. The options were Google's Nano Banana models, OpenAI's image models, Flux and Ideogram.
10. **Single engine process.** One engine instance runs per account, and a restart stops all of them.
11. **The system is not yet tested by real users.** Five testers are planned for the week after the first deploy.

---

## 6. Known problems and warnings

- **The git history on the remote `render-deploy` branch includes backup folders.** A local branch carried an old commit (`hello`) with backup `node_modules` and a `work/` folder. That branch was pushed to origin by mistake, so the remote `render-deploy` branch holds about 85,000 files, including 60 under `work/` and 36 `node_modules` paths. The `main` branch is clean (about 7,500 files, nothing under `work/`). The fix is to rewrite `render-deploy` from the clean history. That is destructive to the remote branch, so it needs the owner's explicit go-ahead.
- **Two overlapping backends existed for a while.** An older FastAPI app in `services/api` has its own database and routes. The live engine does not use it. It should be removed or clearly marked.
- **The sound-effect library was not in git** until 29 November, because `*.wav` is gitignored. A fresh clone without it breaks auto-edit and posts. It is now tracked.
- **The Anthropic model choice was unresolved** (Opus 5.5 or Sonnet 5.5). One test expected one and the code used the other. Check the test before assuming either.
- **Remotion has licence limits** for larger teams. The motion kit uses it, so check before any commercial release.
- **Some stored records and keys were pasted into chats in earlier sessions.** The owner should rotate any key that was ever shown in a chat, and keep secrets only in ignored `.env` files.
- **The first live Claude run will cost money.** The cap per film is set to $8, and the expected cost is about $1.4 per video. Measure the real cost on the first jobs.
- **Running the stack used to be fragile.** Tunnels and n8n often needed a restart. The old tunnel address is dead and must not be used.

---

## 7. How to run it locally (today)

From the `automation/` folder:

```
npm run start:all      # starts n8n, adapters, the sign-in server and the AI editor
```

- The sign-in server runs on port 8787, the AI editor on 8793 and n8n on 5678.
- Create an account with `node server/create-user.cjs <email> <password>` (ten characters or more).
- Tests: `npm test` for the Node side and `python -m pytest` in `editor/` for the Python side.
- Never expose port 8793. It has no authentication of its own.

To run the single-service container, see section 8.

---

## 7a. Music tracks

The background music library is 40 Mixkit tracks (about 156 MB), under the Mixkit free licence: commercial use in projects, no attribution. The licence does not allow publishing the raw files, so the audio is never committed (`soundtrack/.gitignore` excludes it). The track catalog (`soundtrack/library/catalog.json`) is committed; it describes the tracks and contains no audio.

On the server the engine reads the tracks from `EDITOR_SOUNDTRACK_DIR=/data/soundtrack` on the data volume. After the containers are up, copy the library once:

```
docker compose -f deploy/docker-compose.yml cp ./editor/soundtrack/library app:/data/soundtrack
```

Check it: `docker compose -f deploy/docker-compose.yml exec app ls /data/soundtrack/tracks | head`.

## 8. The plan from here

### Step 1: finish the consolidation (now)
- Merge is done in code: one container, the sign-in server and the engine beside each other.
- Postgres is in the compose file. Next: move accounts from the JSON file into Postgres.
- Upload limit is 1.2 GB. Next: make uploads resumable.
- Demo data: trace the remaining references and remove any that reach clients.

### Step 2: make jobs durable
- Put engine jobs in a Postgres-backed queue, so a deploy or restart does not lose work.
- The director worker keeps its one-film-at-a-time rule, with a separate queue per account.
- Cost cap: $8 per film, enforced by the worker. Log every model call and its cost.

### Step 3: prove the Claude path
- Get an Anthropic API key from the owner and set `EDITOR_LLM=claude`.
- Run one reel end to end: upload, transcribe, Claude plans, render, scorecard, approval, MP4.
- Run the real motion API loop once against the real model, as the restructure notes asked.
- Measure cost per film and compare it with the $1.4 estimate.

### Step 4: deploy
1. A Linux box: Oracle Cloud Always Free, Ampere A1, 4 OCPU, 24 GB RAM, 200 GB disk, Ubuntu 24.04 arm64.
2. Open ports 80 and 443 in both the Oracle security list and the instance firewall.
3. A hostname: a DuckDNS name is enough for the test week. A real domain is worth buying before clients.
4. Install Docker and clone the repository.
5. Create `deploy/.env` from `deploy/env.production.example`, with `SITE_HOST`, `PUBLIC_BASE_URL`, `SESSION_SECRET`, `POSTGRES_PASSWORD`, `ANTHROPIC_API_KEY`, and the upload limit.
6. Run `docker compose -f deploy/docker-compose.yml up -d --build`. The first build is slow, because it downloads ffmpeg, Chrome, and the Whisper weights.
7. Create the first accounts with `docker compose ... exec app node server/create-user.cjs <email> <password>`.
8. Check: all containers healthy, the session endpoint answers over HTTPS, and port 8793 does not answer from outside.
9. Back up the `app_data` and `db_data` volumes nightly, and test one restore.

### Step 5: test with real users
- Five testers this week, then up to about 100 accounts.
- Concurrent renders are the real limit. The Oracle box can run a few at once. For 100 accounts, plan a second box or a queue with more capacity.
- Raw footage should move to object storage once the disk grows past about 100 GB.

### Step 6: connect the other pieces
- YouTube Shorts connector.
- The motion API (Product 2), if the owner still wants it in the same app.
- Image generation, with a provider chosen by config.
- Multi-platform publishing with per-platform adapters and duplicate-publish safeguards.

### Step 7: harden and scale
- Move the remaining JSON files into Postgres.
- Object storage for media.
- Remove the old backend in `services/api`.
- A proper monitoring and alerting setup.

---

## 9. Open decisions

These need the owner's answer before the matching step starts:

1. **Database:** Postgres in the same Docker stack (agreed).
2. **Cost cap:** $8 per film (agreed).
3. **Anthropic API key:** to be provided by the owner, in `deploy/.env` only.
4. **Claude model:** Opus 5.5 or Sonnet 5.5. The tests disagree, and the choice affects cost.
5. **Remote branch clean-up:** rewrite `render-deploy` on origin from the clean history. Destructive, so it needs an explicit go-ahead.
6. **Domain:** a DuckDNS name for the test week, or buy a real domain now.
7. **YouTube:** confirm the owner wants YouTube Shorts in the first release.
8. **Sign-up:** invite-only (proposed) or open, for the beta.
9. **Image generation:** which provider to use first.

---

## 10. Working rules for everyone on this project

1. Never print or commit `.env`, `.env.local`, or any token. If a key appears in a log or a chat, rotate it.
2. Never publish to a real Instagram or YouTube account without the owner's explicit go-ahead. Use a throwaway account for tests.
3. Do not weaken the originality checks, and do not reuse a source reel's footage.
4. Do not push backup folders, `work/`, or `.codex-motion-build/`.
5. Ask before pushing, merging, or restarting servers in a way that drops running work.
6. Report honestly: say what was run, and what was only written. The project has claimed readiness for things that had only run against mocks before.
7. Verify claims against the code, and run the tests before reporting a feature as working.

---

## 11. Timeline at a glance

| Date | What happened |
|---|---|
| 7 Nov 2026 | First commit: the Instagram reels pipeline, with n8n, Airtable, Apify, Groq, MoneyPrinterTurbo and Postiz adapters |
| 7 Nov | The HANDOFF notes are written; the first AI editor run is planned |
| 8 Nov | The first AI video editor (FastAPI on 8793), the reference-style workflow, and the audit that made the reels path real |
| 9 Nov | The project folder is recreated on disk (the file system birth time) |
| 11-12 Nov | Director 2.0, the edit-plan system, render QA, style DNA, and editing memory |
| 11-12 Nov | Motion reels, voice and music generation, the first client reels |
| 15 Nov | Growth-oriented edit plans, the AI router, the editor integration bridge |
| 17-19 Nov | The AI editor cinematic reel, the custom motion pipeline, the connectivity audit |
| 19 Nov | The two-product restructure: moves, a baseline, a shared motion kit, a new motion API with 38 tests |
| 20 Nov | Deployment planning: a single box, Caddy, a hostname and the runbook |
| 24-25 Nov | Studio films, the Claude director queue, and multi-user accounts; a backup commit that later caused a remote-history problem |
| 26-27 Nov | The publish gate, best-of-N planning, the playbook rehook, and the sound-effect library; code pushed to main |
| 29 Nov | Single-service merge, Postgres in compose, upload limit raised, Node tests passing, brief written |

Note on dates: the git history starts on 7 November, and the project folder's birth time on disk shows 9 November. The folder was probably recreated on the 9th, and the repository history is the reliable record.

---

## 12. Glossary

- **Engine:** the Python FastAPI service that does the editing, rendering and planning.
- **Sign-in server:** the Node service that handles login, serves the web app, and forwards API calls to the engine.
- **Director:** the component that plans an edit (hook, beats, zooms, sound effects, call to action).
- **Storyboard:** the scene-by-scene plan shown to the user for approval before a render.
- **Scorecard:** automatic checks on a render (cut quality, captions, silences, the first-three-seconds hook, the call to action).
- **Publish gate:** the check that decides PASS, REVIEW or BLOCK before a reel can be published.
- **Best-of-N:** drafting several edit plans with Claude and keeping the one a judge scores highest.
- **Rehook:** a second title, shown 25 to 40 percent of the way through a reel, to hold attention.
- **Motion API:** the Product 2 service that builds motion-graphics films from a brief.
- **givemotion / HyperFrames / Remotion:** the renderers used for the HTML-based video output. Remotion has licence limits for larger teams.
