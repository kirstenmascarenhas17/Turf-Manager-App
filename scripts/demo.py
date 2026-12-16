"""Run an isolated walkthrough. Closing the server discards only this temporary database."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]


def main():
    if not (root / "frontend/dist/index.html").exists():
        sys.exit("Build the frontend with npm --prefix frontend run build first.")
    with TemporaryDirectory() as directory:
        database = (Path(directory) / "walkthrough.sqlite3").as_posix()
        env = dict(os.environ, DATABASE_URL=f"sqlite:///{database}", TURF_HOSTED="0",
                   TURF_CHECKOUT="demo", TURF_OWNER_PIN="246810")
        try:
            subprocess.run([
                sys.executable, "-m", "uvicorn", "main:app", "--app-dir", "backend",
                "--port", "8790", "--host", "127.0.0.1", "--no-access-log",
            ], cwd=root, env=env, check=True)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
