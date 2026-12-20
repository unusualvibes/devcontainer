ARG UBUNTU_VERSION=noble

FROM ubuntu:${UBUNTU_VERSION}

SHELL ["/bin/bash", "-c"]

ENV DEBIAN_FRONTEND=noninteractive

# Version ARGs are declared next to the step that uses them, so changing one
# doesn't invalidate the cache for every layer above it.

# ── System utilities ──────────────────────────────────────────────────────────
# Host keys made by the openssh-server install would be shared by everyone who
# pulls the image, so they're deleted. /etc/init.d/ssh sources /etc/default/ssh,
# so `sudo service ssh start` generates fresh ones per container.
RUN apt-get update && apt-get upgrade --yes --no-install-recommends --no-install-suggests && \
    apt-get install --yes --no-install-recommends --no-install-suggests \
    less vim tmux zsh build-essential pkg-config libssl-dev \
    curl wget git ca-certificates unzip jq locales sudo \
    openssh-client openssh-server iproute2 iputils-ping traceroute \
    python3 python3-venv python3-pip pipx rsync shellcheck bubblewrap \
    ripgrep \
    && locale-gen en_US.UTF-8 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/ssh/ssh_host_*_key /etc/ssh/ssh_host_*_key.pub \
    && printf '\n# Generate missing host keys (none ship in the image).\nif [ "$(id -u)" -eq 0 ]; then ssh-keygen -A; fi\n' >> /etc/default/ssh

ENV LANG=en_US.UTF-8
ENV LANGUAGE=en_US.UTF-8
ENV LC_ALL=en_US.UTF-8

# ── Node ──────────────────────────────────────────────────────────────────────
ARG NODE_VERSION=22
RUN curl -fsSL https://deb.nodesource.com/setup_$NODE_VERSION.x | bash - \
    && apt-get install --yes --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# ── GitHub CLI ────────────────────────────────────────────────────────────────
RUN mkdir -p -m 755 /etc/apt/keyrings \
    && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
    -o /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
    > /etc/apt/sources.list.d/github-cli.list \
    && apt-get update \
    && apt-get install --yes --no-install-recommends gh \
    && rm -rf /var/lib/apt/lists/*

# ── Go ────────────────────────────────────────────────────────────────────────
ARG GO_VERSION=1.24.3
RUN curl -fsSL "https://go.dev/dl/go$GO_VERSION.linux-$(dpkg --print-architecture).tar.gz" \
    | tar -C /usr/local -xz

# ── cgr ───────────────────────────────────────────────────────────────────────
RUN curl -fsSL https://raw.githubusercontent.com/commandgraph/cgr/main/cgr.py \
    -o /usr/local/bin/cgr && chmod +x /usr/local/bin/cgr

# ── coder user (UID 1000) with passwordless sudo ──────────────────────────────
# ubuntu:noble ships an 'ubuntu' user at UID 1000 — remove it first
RUN userdel -r ubuntu && \
    useradd coder --create-home --shell=/bin/bash --uid=1000 --user-group && \
    echo "coder ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers.d/nopasswd && \
    mkdir -p /workspaces && chown coder:coder /workspaces

# ── User-level installs (Rust, Go tools, npm globals, Python tools) ───────────
USER coder

ENV GOPATH="/home/coder/go"
ENV PATH="/usr/local/go/bin:${GOPATH}/bin:/home/coder/.cargo/bin:/home/coder/.npm-global/bin:/home/coder/.local/bin:${PATH}"

# Caches must be removed in this same layer or they still ship in the image.
# No RUN --mount=type=cache here: envbuilder builds with kaniko.
ARG RUST_VERSION=stable
COPY --chown=coder:coder install.cgr /tmp/install.cgr
RUN npm config set prefix ~/.npm-global \
    && mkdir -p ~/.config \
    && cgr apply -v --no-state --parallel 8 /tmp/install.cgr \
    && go clean -modcache \
    && rm -rf ~/.npm ~/.cache ~/.cargo/registry

RUN echo 'export PATH="/usr/local/go/bin:$GOPATH/bin:$HOME/.cargo/bin:$HOME/.npm-global/bin:$HOME/.local/bin:$PATH"' >> ~/.zshrc \
    && echo 'eval "$(starship init zsh)"' >> ~/.zshrc \
    && echo 'export PATH="/usr/local/go/bin:$GOPATH/bin:$HOME/.cargo/bin:$HOME/.npm-global/bin:$HOME/.local/bin:$PATH"' >> ~/.bashrc \
    && echo 'eval "$(starship init bash)"' >> ~/.bashrc

# ── Config files ──────────────────────────────────────────────────────────────
# Last, so editing them doesn't rebuild the toolchain layer.
COPY tmux.conf /etc/tmux.conf
COPY apply-vscode-customizations.sh /usr/local/bin/apply-vscode-customizations
COPY code-server-watch.py /usr/local/bin/code-server-watch.py
COPY --chown=coder:coder starship.toml /home/coder/.config/starship.toml
