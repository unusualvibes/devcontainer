# devcontainer

A development container configuration targeting [Coder](https://coder.com). It can be built at workspace-start time with [envbuilder](https://github.com/coder/envbuilder), or pulled as a prebuilt inner image by [envbox](https://github.com/coder/envbox).

## Published image

Every push to `main` publishes a multi-platform image for `linux/amd64` and `linux/arm64` to:

```text
ghcr.io/unusualvibes/devcontainer:latest
```

Each platform is built on a native runner and the two are merged into one manifest. Pull requests build both platforms without publishing them. Version tags such as `v1.2.3` additionally publish `1.2.3` and `1.2`, and every published build gets a `sha-...` tag. Use a version or SHA tag instead of `latest` when reproducibility matters.

The first published package may be private. In the repository's package settings, make it public for unauthenticated Kubernetes pulls, or configure an `imagePullSecret` on the workspace Pod.

For the Coder envbox template, replace the inner-image environment variable with:

```hcl
env {
  name  = "CODER_INNER_IMAGE"
  value = "ghcr.io/unusualvibes/devcontainer:latest"
}
```

## What's inside

**Base:** Ubuntu Noble (24.04)

| Layer | Tools |
|---|---|
| Languages | Go 1.24.3, Rust (stable), Python 3, Node.js 22 |
| Go tools | `gopls`, `dlv`, `goimports`, `golangci-lint` |
| Rust tools | `clippy`, `rustfmt`, `rust-src`, `cargo-watch` |
| Python tools | `uv`, `ruff`, `black`, `mypy`, `pytest`, `ipython` |
| Node globals | `claude-code`, `codex` |
| Shell | zsh + [Starship](https://starship.rs) prompt, tmux + [tpm](https://github.com/tmux-plugins/tpm) |
| Extras | `vim`, `rsync`, `jq`, `gh`, `openssh-client/server`, `iproute2` |

**VS Code / code-server extensions:** Claude Code, Go, Rust Analyzer, Python + Black + Pylint, Git Graph, GitLens, Code Spell Checker.

## envbuilder notes

Coder's envbuilder builds the image from this repo's `Dockerfile` at workspace-start time. A few things differ from a standard devcontainer setup:

- **VS Code customizations are applied manually.** envbuilder does not inject `customizations.vscode` into code-server's user-data directory, so `postStartCommand` runs `apply-vscode-customizations` to merge settings and install any missing extensions on every start.
- **SSH host keys** are not baked into the image. They're generated per container: by the same script (`ssh-keygen -A`), and by `sudo service ssh start` for envbox, which doesn't run `postStartCommand`.
- **No Docker socket is required.** envbuilder handles image building inside the Coder workspace.

## Environment variables

Set these in your host shell (or Coder template) before starting the workspace:

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Passed into the container for Claude Code |
| `OPENAI_API_KEY` | Passed into the container for Codex |
| `GH_TOKEN` | Passed into the container so `gh` is authenticated without `gh auth login` |

Telemetry and auto-updates for Claude Code are disabled by default (`CLAUDE_CODE_DISABLE_TELEMETRY=1`, `DISABLE_AUTOUPDATER=1`). Remove those lines from `devcontainer.json` if you want them enabled.

## Persistent storage

Claude Code auth and configuration are stored in a named Docker volume (`claude-code-config-<devcontainerId>`) mounted at `/home/coder/.claude`, so credentials survive container rebuilds.

## Build arguments

The `Dockerfile` exposes these `ARGs` if you need to pin different versions:

| ARG | Default |
|---|---|
| `UBUNTU_VERSION` | `noble` |
| `GO_VERSION` | `1.24.3` |
| `RUST_VERSION` | `stable` |
| `NODE_VERSION` | `22` |

## User-level installs

User tools (Rust toolchain, Go binaries, npm globals, Python tools, Starship, tmux plugins) are installed in parallel during the Docker build via [cgr](https://github.com/commandgraph/cgr), a dependency-aware command runner. The install graph lives in `.devcontainer/install.cgr`. Python tools other than `uv` are managed with `uv tool`. Download caches are removed in the same layer, and `rust-docs` is left out, to keep the image small (`rustup component add rust-docs` restores it).

## Coder editor recovery

The envbuilder post-start hook launches a single background monitor as coder.
It waits for Coder to install and start code-server on 127.0.0.1 port 13337.
Once it observes a healthy editor, it records the launch arguments in memory.
After the editor exits and three consecutive ten-second checks get connection
refusals, it relaunches the editor with those arguments from /workspaces.
Retries back off from one to fifteen minutes. Slow or live editors are left alone.

Check ~/.local/state/code-server-watch/monitor.log for health and memory samples
every minute. Look for armed=True. The monitor warns at 3584 MiB of resident
memory for the largest editor Node process. This measures RSS, which includes
memory outside the JavaScript heap. Monitor logs rotate at 1 MiB with three
backups. Restarted editor output goes to editor.log in the same directory.

For a running Coder workspace, start the monitor from this checkout with
`nohup python3 .devcontainer/code-server-watch.py </dev/null >/dev/null 2>&1 &`.
Rebuild the devcontainer to install the hook for future workspace starts.
Environments that skip postStartCommand need a separate launch hook.
