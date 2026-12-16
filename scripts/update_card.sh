#!/usr/bin/env bash
# Copy the latest Eduskunta card release into the integration.
set -euo pipefail
repo="PilcQ/eduskunta-card"
tag=$(curl -fsSL "https://api.github.com/repos/$repo/releases/latest" | jq -r .tag_name)
dest="custom_components/eduskunta/frontend/eduskunta-card.js"
curl -fsSL "https://raw.githubusercontent.com/$repo/$tag/eduskunta-card.js" -o "$dest"
echo "Bundled card updated to $tag"
