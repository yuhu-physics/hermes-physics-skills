
# hx: attach the Hermes tmux session on the hub and bridge this desktop's
# PRIMARY selection (drag-select / middle-click) to it via ~/.local/bin/hx-clip.
# Needs wl-clipboard on this machine (sudo apt install wl-clipboard).
# Settings (set before this block in ~/.bashrc, or edit the defaults):
#   HX_HUB      ssh alias of the hub                 (default: hub)
#   HX_HUB_UID  numeric user id on the hub (id -u)   (default: 1000)
#   HX_NAME     unique short name of THIS client     (default: short hostname)
unalias hx 2>/dev/null
function hx {
    local hub="${HX_HUB:-hub}"
    local huid="${HX_HUB_UID:-1000}"
    local name="${HX_NAME:-$(hostname -s | tr 'A-Z' 'a-z')}"
    local lsock="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/hx-clip.sock"
    local rsock="/run/user/${huid}/hx-clip-${name}.sock"
    "$HOME/.local/bin/hx-clip" ensure "$lsock"
    ssh "$hub" "\$HOME/.local/bin/hx-clip alive $rsock || rm -f $rsock" 2>/dev/null
    ssh -O forward -R "$rsock:$lsock" "$hub" 2>/dev/null
    ssh -t "$hub" "HX_CLIP_SOCK=$rsock tmux new -A -s hermes"
}
