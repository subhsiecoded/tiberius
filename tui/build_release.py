import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

TUI = Path(__file__).resolve().parent
OUT = TUI.parent / "web" / "public" / "terminal"


def main() -> None:
    version = tomllib.loads((TUI / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp) / "src"
        shutil.copytree(TUI, build, ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc", "build", "dist", "*.egg-info", ".env"))
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "-w", str(Path(tmp) / "dist"), str(build)],
                       check=True, stdout=subprocess.DEVNULL)
        wheel = next((Path(tmp) / "dist").glob("tiberius_terminal-*.whl"))
        OUT.mkdir(parents=True, exist_ok=True)
        for old in OUT.glob("tiberius_terminal-*.whl"):
            old.unlink()
        target = OUT / wheel.name
        shutil.copy2(wheel, target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (OUT / "latest.json").write_text(json.dumps({"version": version, "wheel": target.name, "sha256": digest, "python": "3.12"}, indent=2) + "\n",
                                     encoding="utf-8")
    print(f"{target.name}  sha256 {digest}")


if __name__ == "__main__":
    main()
