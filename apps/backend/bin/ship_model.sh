#!/bin/sh
# Ship the fine-tuned checkpoint to a server and register it with that
# server's Ollama as qwen3.5:35b-a3b-ft. The checkpoint is ~23GB — this will
# take a while depending on link speed.
#
# `ollama create`'s FROM directive needs an absolute path to the local file
# (relative paths fail with "invalid model name"), and that path is only
# known once the checkpoint lands on the remote host — so this script copies
# apps/backend/ollama/qwen3.5-35b-a3b-ft.Modelfile and rewrites its FROM line
# with the real remote absolute path before registering it.
#
# Usage: bin/ship_model.sh user@server [remote_dir]

set -e

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
BACKEND_DIR=$(dirname "$SCRIPT_DIR")
REPO_ROOT=$(dirname "$(dirname "$BACKEND_DIR")")
CHECKPOINT="$REPO_ROOT/checkpoints/qwen3.5-35b-a3b-fine-tuned.gguf"
CHECKPOINT_NAME=$(basename "$CHECKPOINT")
MODELFILE_TEMPLATE="$BACKEND_DIR/ollama/qwen3.5-35b-a3b-ft.Modelfile"

if [ -z "$1" ]; then
    echo "Usage: $0 user@server [remote_dir]" >&2
    exit 1
fi
HOST="$1"
REMOTE_DIR="${2:-~/qwenchat-checkpoints}"

if [ ! -f "$CHECKPOINT" ]; then
    echo "Checkpoint not found: $CHECKPOINT" >&2
    exit 1
fi

echo "Shipping checkpoint to $HOST:$REMOTE_DIR ..."
ssh "$HOST" "mkdir -p $REMOTE_DIR"
rsync -avz --progress "$CHECKPOINT" "$HOST:$REMOTE_DIR/"

echo "Resolving remote absolute path ..."
ABS_REMOTE_DIR=$(ssh "$HOST" "cd $REMOTE_DIR && pwd")

echo "Generating Modelfile (FROM $ABS_REMOTE_DIR/$CHECKPOINT_NAME) ..."
TMP_MODELFILE=$(mktemp)
sed "s|^FROM .*|FROM $ABS_REMOTE_DIR/$CHECKPOINT_NAME|" "$MODELFILE_TEMPLATE" > "$TMP_MODELFILE"
scp "$TMP_MODELFILE" "$HOST:$REMOTE_DIR/qwen3.5-35b-a3b-ft.Modelfile"
rm -f "$TMP_MODELFILE"

echo "Registering qwen3.5:35b-a3b-ft with the remote Ollama ..."
ssh "$HOST" "cd $REMOTE_DIR && ollama create qwen3.5:35b-a3b-ft -f qwen3.5-35b-a3b-ft.Modelfile"

echo "Done. Verify with: ssh $HOST ollama list"
