"""Download only pinned public research archives used by offline training."""

import argparse
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

DATASETS = {
    "sms.zip": (
        "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip",
        "1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3",
    ),
    "urls.zip": (
        "https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip",
        "0a639fd03aea6308c5b1c10c92aa23c2ce1505447a9137271865cd0badc9a59a",
    ),
    "phishing_email.csv": (
        "https://huggingface.co/datasets/zefang-liu/phishing-email-dataset/"
        "resolve/34085a032c123ca237f314a01a67909cdea35e34/Phishing_Email.csv",
        "18ef4fff1acb8986f0ab01e83ede6025420c829656af5a377560fce17e153b97",
    ),
    "fake_job_postings.csv": (
        "https://huggingface.co/datasets/victor/real-or-fake-fake-jobposting-prediction/"
        "resolve/a751f55136a26da3c36e26aa207a9e187ca24b45/fake_job_postings.csv",
        "59253295129d8b6a27607f9904f7d4ddf4dbb0ee35e079c7eb51b58b5e62bf60",
    ),
}


def fetch(directory, name, url, expected):
    target = directory / name
    if target.is_file():
        with target.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == expected:
                print(f"Verified {name}")
                return
        raise ValueError(
            f"Checksum mismatch for existing {name}. Move it aside before downloading again."
        )
    temp = None
    try:
        with NamedTemporaryFile(dir=directory, delete=False) as output:
            temp = Path(output.name)
            checksum = hashlib.sha256()
            size = 0
            with urlopen(url, timeout=45) as response:
                while chunk := response.read(256 * 1024):
                    size += len(chunk)
                    if size > 80_000_000:
                        raise ValueError(f"Unexpected size for {name}")
                    output.write(chunk)
                    checksum.update(chunk)
        if checksum.hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for downloaded {name}.")
        temp.replace(target)
        print(f"Downloaded and verified {name}")
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(__file__).parent / "datasets")
    parser.add_argument("--with-jobs", action="store_true", help="Include the EMSCAD research corpus")
    parser.add_argument(
        "--with-email", action="store_true", help="Include the English phishing email corpus"
    )
    opts = parser.parse_args()
    opts.directory.mkdir(parents=True, exist_ok=True)
    for name, (url, checksum) in DATASETS.items():
        if name == "fake_job_postings.csv" and not opts.with_jobs:
            continue
        if name == "phishing_email.csv" and not opts.with_email:
            continue
        fetch(opts.directory, name, url, checksum)


if __name__ == "__main__":
    main()
