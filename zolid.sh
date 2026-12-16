#!/usr/bin/env bash
cd "$(dirname "$0")"
for d in zolid-env ../zolid-env; do
  if [ -f "$d/bin/activate" ]; then
    source "$d/bin/activate"
    break
  fi
done
if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama is not installed."
  exit 1
fi
if ! docker ps >/dev/null 2>&1; then
  echo "Docker is not running, or your user is not in the docker group."
  exit 1
fi
exec python agent.py
