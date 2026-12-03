# PocketForge setup and operation

Install and run PocketForge, a phone-first web UI for the user's local
Forge / AUTOMATIC1111 WebUI, on the user's PC. The app itself is in
`app/` (a Python standard-library server plus a PWA). It needs no pip
installs and no build step.

## Preconditions to verify

1. You can run commands on the user's PC (SSH, a paired device, or local
   execution).
2. The user's WebUI is a Forge or AUTOMATIC1111-family install whose API
   answers at a known base URL (default `http://127.0.0.1:7860`). The
   WebUI must be started with `--api` in its command-line args. Test with
   `GET /sdapi/v1/sd-models`: a JSON list means the API is live. If the
   WebUI is not running, start it the way the user normally does, or ask.
3. Python 3.10+ is available on the PC (the WebUI's bundled venv Python
   also works).

## Install

1. Choose an install folder on the PC (for example
   `C:\Users\<user>\pocketforge\`) and copy `app/` into it.
2. Create `config.json` in that folder from `config.example.json`:
   - `forge_url`: the verified API base.
   - `save_dir`: a dedicated subfolder of the user's Pictures library is
     a good default. It must be its own folder — the app lists and serves
     files from it, and mixing app files into the WebUI output folder
     breaks newest-first ordering there.
   - `output_dir`: the WebUI's output folder if the user wants recent
     WebUI generations browsable in the app; otherwise "".
   - `port`: 7862 unless taken.
3. Start the server (`python server.py` in the install folder) and
   verify from the PC: `GET /` returns the page and
   `GET /api/sd-models` returns the model list.
4. Run one real generation through the app (`POST /api/txt2img` with a
   trivial prompt) and confirm the PNG lands in `save_dir` with the
   configured prefix. Do not report success before this check.

## Phone access

- Same network: give the user `http://<pc-lan-ip>:<port>`.
- Remote access: prefer a private tunnel. With Tailscale, `tailscale
  serve` the app port so it is reachable only inside the user's tailnet;
  never suggest public port-forwarding — the server has no
  authentication.
- Suggest adding the page to the phone's home screen (it is a PWA).

## Optional: logon autostart

On Windows, register two Task Scheduler logon tasks for the user: one
starting the WebUI, one starting `server.py` a few minutes after logon,
both with unlimited execution time. Verify the tasks exist and are
enabled; a reboot test is the user's call.

## Optional: the user's own defaults

The shipped prompt/negative defaults are intentionally minimal. If the
user has standard templates (their usual quality tags and negative),
offer to bake them into `index.html` as the defaults, and to preselect
their usual checkpoint in the model list logic. Their form entries are
remembered by the app itself (localStorage), so this is a convenience,
not a requirement.

## Localization

The app UI ships in Japanese. If the user works in another language,
translate the labels and messages in `index.html` in place (ids and JS
logic unchanged) and bump the service-worker cache name in `sw.js`.

## Troubleshooting

- Model list empty or generation 502: the WebUI is down or `--api` is
  missing. Check the API base directly.
- LoRA search slow on first use: the server caches the LoRA list for 10
  minutes; the first fetch against a very large library can take a
  while. It is cached afterwards.
- Images not appearing under "recent": check `save_dir` / `output_dir`
  in `config.json` and that saved files carry the configured prefix.
