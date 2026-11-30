# Hermes hub + tmux: one Hermes, many machines

Guide for a human or a Hermes agent. Goal: run Hermes on ONE machine (the
"hub") inside tmux, and attach to that same session from any other machine
("clients"). You get one conversation history, one memory and skill set, and
no sync conflicts. The hub's agent can still run commands on each client
through a reverse SSH tunnel.

Placeholders: `<HUB>` = ssh alias of the hub (e.g. `hub`), `<CLIENT>` = short
client name (e.g. `laptop`), `<PORT>` = a free localhost port on the hub, one
per client (e.g. 2209, 2214), `<USER>` = username.

Files in `files/`:
- `tmux.conf` — hub tmux config (mouse scrolling, copy/paste bridge)
- `tmux-primary` — hub helper: tmux <-> desktop selection (drag / middle-click)
- `hx-clip` — tiny selection server/client used to carry copy/paste across ssh
- `hx_client_function.sh` — the `hx` command for each client's `~/.bashrc`
- `hermes-hub-reverse-tunnel.service` — systemd user unit for a client

Proceed one client at a time, and keep each step reversible: make timestamped
backups (`cp -p f f.bak-$(date +%Y%m%d-%H%M%S)`) of every file you edit.

## 0. Preflight (read-only)

On both machines: `hostname`, IP/VPN situation, `tmux -V`, whether
`ssh <HUB> hostname` works from the client, and whether `wl-paste`/`xclip`
exist (`echo $XDG_SESSION_TYPE`). Note which Hermes services (gateway etc.)
run where; don't stop any as part of this setup.

## 1. Basic: attach to Hermes on the hub from anywhere

On the hub, in `~/.bashrc`:
```bash
alias hx='tmux new -A -s hermes'
```
On each client, simplest version (step 4 replaces it with a function):
```bash
alias hx='ssh -t <HUB> "tmux new -A -s hermes"'
```
`new -A` creates the session the first time and re-attaches afterwards, so
`hx` is the only command you need on every machine.

tmux in "screen" terms:
- `Ctrl-b d` detach (Hermes keeps running); typing `exit` closes the window.
- One window per Hermes profile: `Ctrl-b c` new window, then run the profile
  command; `Ctrl-b w` pick a window.
- `hermes --continue` (or `-r`) reopens the last conversation.
- `Ctrl-b [` scroll by keyboard, `q` leaves.

Make the hub's ssh agent available inside tmux: if the hub uses a desktop
keyring agent (e.g. GNOME `gcr`), ssh/tmux sessions may not inherit it. Add to
the hub's `~/.bashrc`:
```bash
[ -z "$SSH_AUTH_SOCK" ] && [ -S /run/user/$(id -u)/gcr/ssh ] && export SSH_AUTH_SOCK=/run/user/$(id -u)/gcr/ssh
```
After a reboot that agent is empty until someone logs in to the hub's desktop.

## 2. tmux config on the hub: mouse scrolling + copy/paste

Install `files/tmux.conf` as `~/.tmux.conf` and `files/tmux-primary` as
`~/.local/bin/tmux-primary` (`chmod +x`). Desktop integration needs
`wl-clipboard` (Wayland) or `xclip` (X11): `sudo apt install wl-clipboard`
(the human runs sudo).

Behaviour: mouse wheel scrolls tmux history (50k lines); plain drag selects
and copies to the desktop PRIMARY selection; middle-click pastes PRIMARY;
Shift+drag / Shift+middle-click still give the terminal's native behaviour.

Why it is set up this way (tell the user if they ask):
- `mouse on` is the only way the wheel scrolls a full-screen app's history in
  tmux. With `mouse off` the wheel only reaches the outer terminal buffer,
  which tmux doesn't fill — that's expected, not a bug.
- With `mouse on`, tmux owns drag/middle-click, so selections would stay in
  tmux's buffer. `tmux-primary` bridges them to the desktop selection.
- OSC 52 (`set-clipboard on`) is enabled but is not enough: it targets
  CLIPBOARD (Ctrl+V), not PRIMARY (middle-click), and gnome-terminal ignores it.

Validate before touching the live server:
```bash
tmux -L cfgtest -f ~/.tmux.conf new -d -s t && tmux -L cfgtest list-keys -T root MouseDown2Pane; tmux -L cfgtest kill-server
tmux source-file ~/.tmux.conf        # apply to the live server, no restart needed
tmux list-keys -T root | grep MouseDown2Pane   # must contain #{client_pid}
```
Check every `~/.tmux.conf*` for a stale `mouse off`. Only a real mouse test
proves the bindings. If paste to other apps fails, check
`tmux show-environment -g | grep -E 'WAYLAND|DISPLAY'`.

## 3. Let the hub's agent reach each client (reverse tunnel)

Clients often have changing (VPN/Wi-Fi) IPs, so the client opens a tunnel to
the hub and the hub connects back through it.

On the client:
1. Dedicated passphrase-less key (systemd has no ssh agent):
   `ssh-keygen -t ed25519 -N '' -f ~/.ssh/<CLIENT>_to_hub_tunnel_ed25519 -C '<CLIENT>-reverse-tunnel-only'`
2. Install `files/hermes-hub-reverse-tunnel.service` to
   `~/.config/systemd/user/` (fill `<PORT>`, `<CLIENT>`, `<HUB>`), then
   `systemctl --user daemon-reload && systemctl --user enable --now hermes-hub-reverse-tunnel`
   and `loginctl enable-linger $USER` so it runs without a login.
3. Authorize the hub's normal public key in the client's `~/.ssh/authorized_keys`
   (append, with a backup).

On the hub:
1. Authorize the tunnel key, restricted so it can ONLY open that one port
   (append to `~/.ssh/authorized_keys`):
   `restrict,port-forwarding,permitlisten="127.0.0.1:<PORT>",command="/usr/bin/false" ssh-ed25519 AAAA... <CLIENT>-reverse-tunnel-only`
2. `~/.ssh/config`:
   ```
   Host <CLIENT>
       User <USER>
       HostName localhost
       Port <PORT>
       HostKeyAlias <CLIENT>
       ControlMaster auto
       ControlPath ~/.ssh/sockets/%r@%h-%p
       ControlPersist 10m
       ServerAliveInterval 30
   ```
3. Verify from the hub: `ss -ltn | grep :<PORT>` then `ssh <CLIENT> hostname`.

Pitfalls:
- On the client, set `IdentitiesOnly yes` (and the normal key) on `Host <HUB>`.
  Desktop agents auto-load every `~/.ssh` key; without it an interactive login
  may pick the tunnel key and exit immediately with no output (forced
  `/usr/bin/false`).
- If the hub's DNS name can resolve to an address you can't reach (e.g. its
  Wi-Fi lease vs. wired), pin `Host <HUB>` to the reachable IP with
  `HostKeyAlias <hub-dns-name>`.
- In multi-line `ExecStart`, each continuation line must end in ` \`.
- If the hub is unreachable while setting up a client, finish the client side;
  the tunnel retries every 20 s. Hand the hub-side steps to the human as a
  small script (append-only, with backups).

## 4. Copy/paste between the client's desktop and the hub's tmux

A tmux on the hub copies/pastes the HUB's selection, not the laptop you're
looking at. gnome-terminal ignores OSC 52 and X11 forwarding through a
ControlMaster uses the master's display, so neither helps. The working fix is
a small socket bridge:

- `hx-clip` (install as `~/.local/bin/hx-clip`, `chmod +x`, on BOTH hub and
  client) serves the client's desktop selection on a unix socket (needs
  `wl-clipboard` on the client).
- The `hx` function (`files/hx_client_function.sh`, append to the client's
  `~/.bashrc` and remove/comment any old `alias hx=` — an alias shadows a
  function) starts the server, forwards the socket to the hub as
  `/run/user/<hub-uid>/hx-clip-<CLIENT>.sock` over the existing ssh master,
  and attaches tmux with `HX_CLIP_SOCK` set.
- On the hub, `tmux-primary copy` writes to the hub's own selection and every
  live forwarded socket; `tmux-primary paste <client_pid>` reads the clicking
  client's `HX_CLIP_SOCK`, so middle-click pastes from the desktop you're using.
- Clients attached before this was set up keep using the hub's selection until
  they detach and re-run `hx`.

Test without a mouse: a scratch tmux server on the hub
(`tmux -L t2 -f ~/.tmux.conf new -d -s t 'cat > out.txt'`), fake
`wl-copy`/`wl-paste` in PATH on the client, and end test text with a newline.

## Undo

Client: `systemctl --user disable --now hermes-hub-reverse-tunnel`; then
restore `~/.bashrc`, `~/.ssh/config` and `authorized_keys` from the `.bak-*`
copies on both machines; restore `~/.tmux.conf` on the hub.

## Not part of this guide

- Moving a client's messaging gateway (Teams/Chat/WeChat bot) to the hub needs
  re-pairing; decide separately.
- Importing a client's old Hermes history into the hub must be done offline
  with integrity checks, never over a live database.
- A full remote terminal backend (Hermes running commands on a client by
  default) is a separate profile with `terminal.backend: ssh`.
