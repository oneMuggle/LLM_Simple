---
name: hf-datasets
description: Search and download datasets from Hugging Face (via hf-mirror.com).
when_to_use: Use when user asks to "搜索数据集", "下载数据集", "找一个...数据集", "search dataset", "download HF dataset", "从HuggingFace下载"
allowed-tools:
  - web_fetch
  - run_shell
  - write_file
  - read_file
argument-hint: "[search keywords] [--download-dir PATH]"
arguments:
  - query
  - download_dir
---

# HF Dataset Search & Download

Search Hugging Face datasets via hf-mirror.com and download to local disk.

## Steps

### 1. Understand requirements
Clarify:
- **Keywords**: What kind of dataset? (image, text, audio, multimodal)
- **Filters**: Task type, language, size preference
- **Download path**: Where to save (default: `./hf_datasets/`)

If `$download_dir` is not set, default to `./hf_datasets/`.

### 2. Search datasets
Search via HF Mirror API:

```bash
# Use web_fetch to access:
https://hf-mirror.com/api/datasets?search=<keywords>&sort=downloads&limit=10
```

Present top results to user with: name, description, downloads, tags.
Let the user pick which dataset to download.

### 3. Download dataset
Once user selects a dataset, install and use huggingface_hub:

```bash
pip install huggingface_hub -q
```

```python
import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="<dataset_id>",
    repo_type="dataset",
    local_dir="<download_dir>/<dataset_name>",
)
```

If the dataset is large, use `allow_patterns` to download only specific splits.

### 4. Verify and report
- List downloaded files with `list_directory`
- Report: dataset name, size, file count, save location
- Show a sample if it's small enough to read
