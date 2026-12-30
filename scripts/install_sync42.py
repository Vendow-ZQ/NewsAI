"""Install the local CTC model. Run once with the NewsAI virtual environment."""

from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

DIRECTORY = Path(__file__).resolve().parents[1] / "data/models/sensevoice"
BASE = (
    "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/"
    "2365baeacb507f821a0c8120fcee3d484dba7a07/"
)
FILES = {
    "LICENSE": "221c6df10b0931a5629adad671ea48fb7747e034c414b6d2bfa275bc3dd4ea17",
    "tokens.txt": "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc",
    "model.int8.onnx": "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51",
}


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()


def install():
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    for name, checksum in FILES.items():
        target = DIRECTORY / name
        if target.is_file() and digest(target) == checksum:
            print("已校验", name)
            continue
        with NamedTemporaryFile(dir=DIRECTORY, delete=False) as out:
            temp = Path(out.name)
        try:
            with urlopen(BASE + name, timeout=120) as response, temp.open("wb") as out:
                while block := response.read(1024 * 1024):
                    out.write(block)
                    if out.tell() > 250 * 1024 * 1024:
                        raise RuntimeError("模型文件过大")
            if digest(temp) != checksum:
                raise RuntimeError(f"文件校验失败 {name}")
            temp.replace(target)
            print("已安装", name)
        finally:
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    install()
