# PocketForge

Generate images on your home PC's Forge / AUTOMATIC1111 WebUI from your
phone. PocketForge is a tiny phone-first web app: a Python standard-library
server (no pip installs) that runs on the PC next to your WebUI, proxies
its API, saves generations to a folder of your choice, and serves a
mobile PWA with your form state remembered between visits.

Features:

- Model picker, prompt / negative fields, size, seed, steps, CFG
- LoRA search-and-insert by name, with weight
- Live progress bar while generating, interrupt support in the server
- PNG Info viewer: drop a PNG (or pick from recent generations) to read
  its embedded parameters and reuse them in one tap
- Recent generations browser across the app's save folder and,
  optionally, the WebUI output folder
- Installable as a PWA (add to home screen)

## Quick start

You need: a PC running Forge or AUTOMATIC1111 WebUI **with `--api`**,
Python 3.10+, and a phone on the same network (or a private tunnel such
as Tailscale).

1. Copy `app/` somewhere on the PC, e.g. `C:\Users\you\pocketforge\`.
2. Copy `app/config.example.json` to `app/config.json` and edit:
   - `forge_url`: your WebUI API base (default `http://127.0.0.1:7860`)
   - `save_dir`: where PocketForge saves its generations
   - `output_dir`: optional WebUI output folder ("" to disable)
   - `port`: default 7862
3. Run `python server.py` from the `app/` folder.
4. Open `http://<pc-lan-ip>:7862` on your phone.

Icons (`icon-192.png` / `icon-512.png`) are not included; the app works
without them. Drop any two PNGs with those names into `app/` to enable
the home-screen icon.

## Using it with Muse

`skill/SKILL.md` is a setup-and-operation playbook for a Muse (or
another agent) with access to your PC: it installs PocketForge,
configures it for your WebUI, verifies generation end to end, and can
set up logon autostart and private remote access via Tailscale Serve.
Hand the folder to your agent and say "set up PocketForge".

Security note: the server has no authentication and binds to all
interfaces so your phone can reach it. Keep it on your LAN or behind a
private tunnel (Tailscale); do not port-forward it to the public
internet.

## License

Free for personal use.
