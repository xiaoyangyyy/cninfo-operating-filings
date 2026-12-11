# Split the tables GitHub will not accept as one file. Each part keeps the header.

from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIMIT = 90 * 1024 * 1024


def split(name):
    src = ROOT / name
    stem = name.replace(".csv", "")
    with src.open("rb") as handle:
        header = handle.readline()
        part = 1
        out = None
        size = 0

        def open_part(number):
            path = ROOT / f"{stem}-{number:03d}.csv"
            handle_out = path.open("wb")
            handle_out.write(header)
            return handle_out, len(header)

        out, size = open_part(part)
        written = 1
        for line in handle:
            if size + len(line) > LIMIT and size > len(header):
                out.close()
                part += 1
                out, size = open_part(part)
                written += 1
            out.write(line)
            size += len(line)
        out.close()
    print(name, "parts", written, flush=True)


def main():
    split("cells.csv")
    split("statements.csv")


if __name__ == "__main__":
    main()
