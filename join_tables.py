# Join the GitHub row-splits back into cells.csv and statements.csv.

from pathlib import Path

ROOT = Path(__file__).resolve().parent


def join(stem):
    parts = sorted(ROOT.glob(f"{stem}-*.csv"))
    if not parts:
        raise SystemExit(f"no {stem} parts")
    dest = ROOT / f"{stem}.csv"
    with dest.open("wb") as out:
        for index, path in enumerate(parts):
            data = path.read_bytes()
            if index == 0:
                out.write(data)
                continue
            newline = data.find(b"\n")
            out.write(data[newline + 1 :])
    print(dest.name, dest.stat().st_size, "from", len(parts), flush=True)


def main():
    join("cells")
    join("statements")


if __name__ == "__main__":
    main()
