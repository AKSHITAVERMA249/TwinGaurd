"""Download ETTh1.csv from the public ETDataset repository into data/ETTh1.csv."""

from __future__ import annotations

from pathlib import Path
import urllib.request

ETT_URL = "https://raw.githubusercontent.com/zhouhaoyi/ETDataset/main/ETT-small/ETTh1.csv"


def main() -> None:
    out_path = Path(__file__).resolve().parent.parent / "data" / "ETTh1.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {ETT_URL} -> {out_path} ...")
    urllib.request.urlretrieve(ETT_URL, out_path)
    print("Done.")


if __name__ == "__main__":
    main()
