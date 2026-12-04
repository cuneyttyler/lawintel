# RunPod GPU Embedding Pipeline (`BAAI/bge-m3`)

## 1. Launch a RunPod Pod
- Template: **RunPod PyTorch 2.x** (1× RTX 4090 or A100, ~100 GB container/volume disk)
- Upload `scripts/runpod_embed.py` to `/workspace/runpod_embed.py`

## 2. Run GPU Embedding on RunPod
```bash
pip install -q sentence-transformers pyarrow huggingface_hub
python /workspace/runpod_embed.py --splits aym_norm aym_bb danistay --out-dir /workspace/vectors
# Or include emsal / yargitay:
# python /workspace/runpod_embed.py --splits aym_norm aym_bb danistay emsal yargitay --out-dir /workspace/vectors
```

## 3. Transfer & Load into Hetzner Postgres
```bash
# On RunPod (or via rsync/scp from Hetzner):
scp -r /workspace/vectors root@2.31.139.43:/tmp/vectors

# On Hetzner (2.31.139.43):
cd /opt/lawintel/deploy
docker compose cp /tmp/vectors deploy-web-1:/tmp/vectors
docker compose exec -T web python manage.py load_hf_vectors /tmp/vectors/*.parquet
```
