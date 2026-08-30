#!/bin/sh
set -eu

python3 verify_release.py
(
  cd method
  python3 -m unittest discover -v
)
