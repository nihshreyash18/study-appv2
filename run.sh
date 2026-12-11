#!/bin/bash
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt
echo "StudyHub running at http://localhost:5000  (Ctrl+C to stop)"
(sleep 2; (xdg-open http://localhost:5000 || open http://localhost:5000) >/dev/null 2>&1) &
python3 app.py
