"""Write a custom melody file (cs.pp) for the Pet Piano SD card.

Format (from the firmware's loader/writer): plain text, one integer per line,
at most 25 notes. The built-in default melody uses values 1-17, so stay in
that range until the note-to-pitch mapping is confirmed on a real device.

    python3 -I tools/make_cs_pp.py 8,5,1,5,8,13,17,15 > cs.pp
    python3 -I tools/make_cs_pp.py --default > cs.pp
"""
import sys

DEFAULT = [8, 5, 1, 5, 8, 13, 17, 15, 13, 5, 7, 8, 8, 8, 17, 15, 13, 12, 10, 12, 13, 13, 8, 5, 1]
MAX_NOTES, MIN_NOTE, MAX_NOTE = 25, 1, 17


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    notes = DEFAULT if argv[0] == "--default" else [int(x) for x in argv[0].split(",") if x.strip()]
    if not 1 <= len(notes) <= MAX_NOTES:
        print(f"need 1-{MAX_NOTES} notes, got {len(notes)}", file=sys.stderr)
        return 1
    bad = [n for n in notes if not MIN_NOTE <= n <= MAX_NOTE]
    if bad:
        print(f"note values outside {MIN_NOTE}-{MAX_NOTE} are untested: {bad}", file=sys.stderr)
        return 1
    sys.stdout.write("".join(f"{n}\n" for n in notes))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
