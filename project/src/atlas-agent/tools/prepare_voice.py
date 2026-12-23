"""Rebuild the local-only Mandarin recognizer for direct file:// use."""

import argparse
import base64
import gzip
import hashlib
from io import BytesIO
from pathlib import Path
import re
import tarfile
from urllib.request import urlopen
import zipfile


ENGINE = "https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz"
ENGINE_SHA512 = "df9MuChirUGKxP/+4k8tBV6hJOic8IRdJXv64+ET0Ue5CddOzLZINiHOWCka765gBzHJWNtQKgaYakS0FXZIJA=="
MODEL = "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip"
MODEL_SHA256 = "3af8b0e7e0f835ae9d414ce5df580237a3cfb08d586c9fbbb0f7ff29ad5b14ba"


def cached(url, path, verify):
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen(url, timeout=150) as response:
            data = response.read()
    if not verify(data):
        raise ValueError(f"Checksum mismatch for {url}")
    if not path.exists():
        path.write_bytes(data)
    return data


def browser_engine(archive):
    with tarfile.open(fileobj=BytesIO(archive), mode="r:gz") as npm:
        source = npm.extractfile("package/dist/vosk.js").read().decode()
    embedded = re.search(r"[a-zA-Z0-9/+=]{180000,}", source)
    worker = base64.b64decode(embedded[0]).decode()
    # A file:// document has an opaque origin. Pass an in-memory model Blob
    # to its worker rather than trying to resolve or fetch a blob:null URL.
    changes = {
        'new URL(modelUrl, location.href.replace(/^blob:/, ""))': "modelUrl",
        r'modelUrl.replace(/[\W]/g, "_")': '"mandarin"',
        "this.Vosk.downloadAndExtract(fullModelUrl.toString(), modelPath)":
            "this.Vosk.downloadAndExtract(fullModelUrl, modelPath)",
        "let response=yield fetch(url);": "let response=new Response(url);",
        "this.Vosk.FS.mount(this.Vosk.IDBFS, {}, storagePath);": "",
        "return this.Vosk.syncFilesystem(true);": "return true;",
        "return this.Vosk.syncFilesystem(false);": "return true;",
    }
    for before, after in changes.items():
        if worker.count(before) != 1:
            raise ValueError(f"Unexpected upstream worker source near {before}")
        worker = worker.replace(before, after)
    notice = (
        "// vosk-browser 0.0.8 by Ciaran O'Reilly. Apache-2.0, see LICENSE.txt.\n"
        "// Modified for Atlas MRI: model Blob input and in-memory filesystem only.\n"
    )
    return notice + source[:embedded.start()] + base64.b64encode(worker.encode()).decode() + source[embedded.end():]


def model_archive(data):
    # Vosk's browser extractor expects directory entries and strips the first
    # path component. The acoustic parameters and recognition graph are intact.
    buffer = BytesIO()
    with (zipfile.ZipFile(BytesIO(data)) as model,
          gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0, compresslevel=6) as zipped,
          tarfile.open(fileobj=zipped, mode="w", format=tarfile.USTAR_FORMAT) as output):
        for filename in model.namelist():
            contents = model.read(filename)
            member = tarfile.TarInfo("model/" + filename.split("/", 1)[1])
            if filename.endswith("/"):
                member.type = tarfile.DIRTYPE
                member.mode = 0o755
            else:
                member.size = len(contents)
                member.mode = 0o644
            output.addfile(member, BytesIO(contents))
    return buffer.getvalue()


def build(cache, dest):
    cache.mkdir(parents=True, exist_ok=True)
    dest.mkdir(exist_ok=True)
    library = cached(ENGINE, cache / "vosk-browser.tgz",
                     lambda b: base64.b64encode(hashlib.sha512(b).digest()).decode() == ENGINE_SHA512)
    model = cached(MODEL, cache / "vosk-cn.zip", lambda b: hashlib.sha256(b).hexdigest() == MODEL_SHA256)
    bundle = model_archive(model)
    (dest / "vosk.js").write_bytes(browser_engine(library).encode())
    # Two lazy-loaded classic scripts keep individual files under 32 MiB and
    # avoid any CORS requirement when the user double-clicks index.html.
    size = 384 * 1024
    split = len(bundle) // 2
    for part, content in enumerate((bundle[:split], bundle[split:])):
        with (dest / f"mandarin-{part}.js").open("wb") as script:
            script.write(b"// Vosk small-cn-0.22, repackaged, Apache-2.0, see LICENSE.txt.\n")
            for i in range(0, len(content), size):
                encoded = base64.b64encode(content[i:i + size])
                script.write(b"AtlasSpeech.append(" + str(part).encode() + b',"' + encoded + b'");\n')
    print(f"Packed Mandarin model ({len(bundle):,} bytes) and browser engine.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, required=True)
    build(parser.parse_args().cache, Path(__file__).resolve().parents[1] / "voice")
