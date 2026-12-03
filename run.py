"""Launcher.

Local:  python run.py            -> http://127.0.0.1:8000
Render: binds 0.0.0.0 on the $PORT Render provides.
"""
import os

import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=False)
