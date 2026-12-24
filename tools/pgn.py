"""tools/pgn.py -- chess notation (SAN) and PGN for Trap Door Chess.

    python3 tools/pgn.py games.pgn     # one "position ..." line per game, for the engine

Programs for normal chess cannot replay these games after the drop. A promotion in place is
two moves in the text and one move of the engine: "b2=Q, Qxe2" is b2b2qb2e2. The oracle
(oracle/trapdoor.py) decides which moves are legal. Comments, variations and move numbers
are skipped.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
import trapdoor as td  # noqa: E402

RESULTS = ("1-0", "0-1", "1/2-1/2", "*")


def san(pos, m, children):
    """Standard algebraic notation for move m in pos (children = legal_children)."""
    if m >> 16:   # a promotion in place first: b2=Q, then the move, among the moves after it
        s, new = td.in_place(m)
        after = pos._promoted(s, new)
        rest = [(mv & 0xFFFF, c) for mv, c in children if mv >> 16 == m >> 16]
        return f"{td.sq_name(s)}={td.PIECE_CHARS[new].upper()}, " + san(after, m & 0xFFFF, rest)
    children = [(mv, c) for mv, c in children if not mv >> 16]
    frm, to, promo = m & 63, (m >> 6) & 63, m >> 12
    piece = pos.piece_at(frm)[1]
    child = next(c for mv, c in children if mv == m)
    if piece == td.KING and abs((frm & 7) - (to & 7)) == 2:
        s = "O-O" if (to & 7) == 6 else "O-O-O"
    else:
        capture = pos.piece_at(to) is not None or (piece == td.PAWN and (frm & 7) != (to & 7))
        if piece == td.PAWN:
            s = (td.sq_name(frm)[0] + "x" if capture else "") + td.sq_name(to)
            if promo:
                s += "=" + td.PIECE_CHARS[promo].upper()
        else:
            twins = [mv for mv, _ in children if (mv >> 6) & 63 == to and mv != m
                     and pos.piece_at(mv & 63)[1] == piece]
            dis = ""
            if twins:
                if all((mv & 63) & 7 != frm & 7 for mv in twins):
                    dis = td.sq_name(frm)[0]
                elif all((mv & 63) >> 3 != frm >> 3 for mv in twins):
                    dis = td.sq_name(frm)[1]
                else:
                    dis = td.sq_name(frm)
            s = td.PIECE_CHARS[piece].upper() + dis + ("x" if capture else "") + td.sq_name(to)
    if child.result is None and child.in_check():
        s += "+" if child.legal_children() else "#"
    return s


def plain(text):
    """A move without the signs that programs write in different ways."""
    text = re.sub(r"[+#!?,\s]|e\.p\.", "", text).replace("0-0-0", "O-O-O").replace("0-0", "O-O")
    return re.sub(r"([a-h][1-8])([QRBN])$", r"\1=\2", text)


LOOSE = re.compile(r"([KQRBN]?)([a-h]?)([1-8]?)x?([a-h][1-8])(?:=([QRBN]))?$")


def find_move(pos, text, children=None):
    """The legal move that text means (SAN or UCI), or None."""
    children = pos.legal_children() if children is None else children
    text = plain(text)
    for m, _ in children:
        if td.move_uci(m) == text.lower() or plain(san(pos, m, children)) == text:
            return m
    # more or fewer file and rank letters than needed, as some programs write them
    k = LOOSE.match(text)
    if not k:
        return None
    piece = td.PIECE_CHARS.index((k[1] or "P").lower())
    promo = td.PIECE_CHARS.index(k[5].lower()) if k[5] else 0
    hits = [m for m, _ in children if not m >> 16 and td.sq_name((m >> 6) & 63) == k[4]
            and m >> 12 == promo and pos.piece_at(m & 63)[1] == piece
            and k[2] in td.sq_name(m & 63) and k[3] in td.sq_name(m & 63)]
    return hits[0] if len(hits) == 1 else None


def split_games(text):
    """[(headers, move text)] of a PGN file."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    games, headers, body = [], {}, []

    def close():
        if headers or "".join(body).strip():
            games.append((dict(headers), "\n".join(body)))
        headers.clear()
        body.clear()

    depth = 0       # inside a { } comment a line may start with [
    for line in text.split("\n"):
        k = re.match(r'\s*\[(\w+)\s+"(.*)"\]\s*$', line) if not depth else None
        if k:
            if "".join(body).strip():
                close()
            headers[k[1]] = k[2].replace('\\"', '"')
        else:
            body.append(line)
            for ch in line:
                depth = 1 if ch == "{" else 0 if ch == "}" else depth
    close()
    return games


def tokens(text):
    """The moves and the result in a move text, without comments and variations."""
    text = re.sub(r"\{[^}]*\}", " ", text)
    text = re.sub(r";[^\n]*", " ", text)
    while True:             # variations can hold variations
        shorter = re.sub(r"\([^()]*\)", " ", text)
        if shorter == text:
            break
        text = shorter
    text = re.sub(r"\$\d+|\be\.p\.", " ", text)
    text = re.sub(r"(?<![\w/-])\d+\.+", " ", text)
    return [t for t in text.split() if re.search(r"[A-Za-z0-9*]", t)]


def read_moves(fen, text):
    """(uci moves, result or None, error or None). The moves before an error count."""
    game = td.Game(fen)
    out, toks, i, result = [], tokens(text), 0, None
    while i < len(toks):
        t = toks[i]
        if t in RESULTS:
            result = t
            if i + 1 < len(toks):       # a second game without the [ ] lines that divide games
                return out, result, "the text goes on after the result, and the rest was not read"
            break
        children = game.pos.legal_children()
        m = find_move(game.pos, t, children)
        if m is None and i + 1 < len(toks):     # b2=Q and the move of the new piece
            m = find_move(game.pos, t + toks[i + 1], children) if "=" in plain(t) else None
            i += m is not None
        if m is None:
            side = "." if game.pos.turn == td.WHITE else "..."
            return out, None, f"{game.pos.fullmove}{side} {t} is not a legal move"
        u = td.move_uci(m)
        game.push_uci(u)
        out.append(u)
        i += 1
    return out, result, None


def write_game(headers, fen, moves, sans=None):
    """PGN text of one game. sans: the moves in chess notation, if the caller has them; the
    oracle needs about 50 times as long to find them."""
    game, words = td.Game(fen), []
    first = 2 * game.pos.fullmove + (game.pos.turn != td.WHITE)
    for i, s in enumerate(sans or []):
        no, black = divmod(first + i, 2)
        words += ([] if black and i else [f"{no}..." if black else f"{no}."]) + s.split()
    for i, u in enumerate(moves if sans is None else []):
        pos = game.pos
        children = pos.legal_children()
        m = next(mv for mv, _ in children if td.move_uci(mv) == u)
        if pos.turn == td.WHITE:
            words.append(f"{pos.fullmove}.")
        elif i == 0:
            words.append(f"{pos.fullmove}...")
        words += san(pos, m, children).split()
        game.push_uci(u)
    st = game.status()
    result = headers.get("Result") or (st[0] if st else "*")
    heads = {"Event": "Trap Door Chess", "Site": "?", "Date": "????.??.??", "Round": "-", "White": "?",
             "Black": "?", **headers, "Result": result, "Variant": "Trap Door"}
    if fen != td.START_FEN:
        heads.update(SetUp="1", FEN=fen)
    lines, line = [], ""
    for w in words + [result]:
        if len(line) + len(w) > 78:
            lines.append(line)
            line = ""
        line += (" " if line else "") + w
    clean = {k: re.sub(r'[\\"\r\n]', " ", str(v)) for k, v in heads.items()}
    return "\n".join([f'[{k} "{v}"]' for k, v in clean.items()] + ["", *lines, line, ""])


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    bad = 0
    with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
        games = split_games(f.read())
    for i, (heads, text) in enumerate(games, 1):
        fen = heads.get("FEN", td.START_FEN)
        moves, _, err = read_moves(fen, text)
        where = "startpos" if fen == td.START_FEN else f"fen {fen}"
        print(f"position {where}" + (" moves " + " ".join(moves) if moves else ""))
        if err:
            bad += 1
            print(f"game {i}: {err}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
