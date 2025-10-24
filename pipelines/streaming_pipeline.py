#!/usr/bin/env python3
# Thin wrapper to run the stream mode with default config
from subprocess import run
from pathlib import Path

HERE = Path(__file__).parent
run(["python", str(HERE / "main_pipeline.py"), "--mode", "stream", "--config", str(HERE / "etl_config.yaml")], check=True)
