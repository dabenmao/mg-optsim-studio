"""Automated Hugging Face Spaces (Docker) creator & uploader for MG-OptSim Studio."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from huggingface_hub import HfApi


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy MG-OptSim Studio to Hugging Face Spaces.")
    parser.add_argument("--space-name", default="mg-optsim-studio", help="Space repository name (default: mg-optsim-studio)")
    args = parser.parse_args()

    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        print("ERROR: HF_TOKEN environment variable is missing.", file=sys.stderr)
        print("Please create a Write token at https://huggingface.co/settings/tokens and set HF_TOKEN.", file=sys.stderr)
        return 1

    api = HfApi(token=token)
    username = api.whoami()["name"]
    space_name = args.space_name.strip()
    repo_id = f"{username}/{space_name}"

    api.create_repo(
        repo_id=repo_id,
        repo_type="space",
        space_sdk="docker",
        private=False,
        exist_ok=True,
    )

    project_root = Path(__file__).resolve().parent
    api.upload_folder(
        folder_path=str(project_root),
        repo_id=repo_id,
        repo_type="space",
        commit_message="Deploy MG-OptSim Studio v2.0",
        ignore_patterns=[
            ".git",
            ".git/**",
            "**/__pycache__",
            "**/__pycache__/**",
            "*.pyc",
            "web_ui/node_modules",
            "web_ui/node_modules/**",
            "web_ui/dist",
            "web_ui/dist/**",
            "outputs/web_runs",
            "outputs/web_runs/**",
            "outputs/web_uploads",
            "outputs/web_uploads/**",
            "outputs/weather_cache",
            "outputs/weather_cache/**",
            "outputs/*.docx",
            "tests",
            "tests/**",
            ".venv",
            ".venv/**",
            "deploy_hf_space.py",
        ],
    )

    runtime = api.get_space_runtime(repo_id=repo_id)
    print(f"SPACE_PAGE: https://huggingface.co/spaces/{repo_id}")
    print(f"DIRECT_APP_URL: https://{username.lower()}-{space_name.lower()}.hf.space")
    print(f"RUNTIME_STAGE: {getattr(runtime, 'stage', 'unknown')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
