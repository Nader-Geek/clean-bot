#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REV=1b6b6e246e51d33ee38249cebaa6e9ed08297280
SOURCE="$ROOT/.external/koharu"
command -v cargo >/dev/null || { echo 'Install Rust/Cargo and upstream native build prerequisites first.' >&2; exit 1; }
mkdir -p "$ROOT/.external" "$ROOT/bin"
if [ ! -d "$SOURCE/.git" ]; then
  git clone https://github.com/koharu-rs/koharu.git "$SOURCE"
fi
# Never change the user's working branch; this is a separate dependency checkout.
git -C "$SOURCE" fetch origin "$REV"
git -C "$SOURCE" checkout --detach "$REV"
git -C "$SOURCE" submodule update --init --recursive
cp "$ROOT/integrations/koharu/clean_bot.rs" "$SOURCE/crates/koharu-agent/examples/clean_bot.rs"
cargo build --manifest-path "$SOURCE/Cargo.toml" --locked --release -p koharu-agent --example clean_bot
cp "$SOURCE/target/release/examples/clean_bot" "$ROOT/bin/koharu-clean-bot"
echo "Installed $ROOT/bin/koharu-clean-bot"
