#!/bin/bash
# Packs the Sapling code (no data, no checkpoints) into kaggle/sapling-code.zip
# so it can be uploaded as a Kaggle dataset named "sapling-code".
set -e
cd "$(dirname "$0")/.."
rm -f kaggle/sapling-code.zip
zip -rq kaggle/sapling-code.zip . \
  -x '.git/*' 'kaggle/*.zip' 'dataset/*.jsonl' 'dataset/*.parquet' \
     'checkpoints/*' 'out/*' '*.pth' '*__pycache__*' '*.pyc' '*.DS_Store' 'wandb/*' 'swanlog/*' \
     'logs/*' 'webui/*' 'brand/*' '.claude/*'
echo "Created kaggle/sapling-code.zip ($(du -h kaggle/sapling-code.zip | cut -f1))"
