"""PGN with variations (tools/pgn.py): the fast move finder against the oracle, trees to text and
back, what real files contain, broken files, and the two handlers of the server.

    python3 tests/test_pgn.py build/trapdoor
"""

import os
import random
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import pgn  # noqa: E402
import play  # noqa: E402
from pgn import td  # noqa: E402
from test_play import FAILS, Client, check  # noqa: E402

START = td.START_FEN
FENS = [START, "8/1P1k4/2p5/8/8/4K3/8/8 w - - 0 20", "8/1P1P1k2/2p1n3/8/3p4/2K3p1/1p1p4/8 w - - 0 20",
        "r3k2r/pPppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 5",
        "8/2N1N3/1k6/2N1N3/8/8/8/3K4 w - - 0 9"]
WORDS = ["good", "a (small) idea", "50% [sic]", "%", "; no", "1-0 is near", "{open", 'say "x"', "$5", "Zürich", "1. e4"]


def san_oracle(pos, m, children):
    """The notation from the whole list of legal moves, without the short cuts of pgn.san."""
    prefix = ""
    if m >> 16:
        s, new = td.in_place(m)
        prefix = f"{td.sq_name(s)}={td.PIECE_CHARS[new].upper()}, "
        children = [(mv & 0xFFFF, c) for mv, c in children if mv >> 16 == m >> 16]
        pos, m = pos._promoted(s, new), m & 0xFFFF
    else:
        children = [(mv, c) for mv, c in children if not mv >> 16]
    child = dict(children)[m]
    frm, to, promo = m & 63, (m >> 6) & 63, m >> 12
    piece = pos.piece_at(frm)[1]
    name = td.sq_name(frm)
    takes = "x" if pos.piece_at(to) or (piece == td.PAWN and frm & 7 != to & 7) else ""
    if piece == td.KING and abs(frm - to) == 2:
        s = "O-O" if to > frm else "O-O-O"
    elif piece == td.PAWN:
        s = (name[0] if takes else "") + takes + td.sq_name(to) + ("=" + td.PIECE_CHARS[promo].upper() if promo else "")
    else:
        others = [td.sq_name(mv & 63) for mv, _ in children
                  if (mv >> 6) & 63 == to and mv != m and pos.piece_at(mv & 63)[1] == piece]
        part = "" if not others else name[0] if all(o[0] != name[0] for o in others) else \
            name[1] if all(o[1] != name[1] for o in others) else name
        s = td.PIECE_CHARS[piece].upper() + part + takes + td.sq_name(to)
    if child.result is None and child.in_check():
        s += "+" if child.legal_children() else "#"
    return prefix + s


def finder():
    rng, n, places, bad = random.Random(2), 0, 0, []
    for g in range(30):
        pos = td.Position(FENS[g % len(FENS)])
        for _ in range(60):
            children = pos.legal_children()
            if not children:
                break
            for m, child in rng.sample(children, min(5, len(children))):
                said, uci = san_oracle(pos, m, children), td.move_uci(m)
                hits = pgn.find(pos, said), pgn.find(pos, uci)
                n += 1
                places += m >> 16 > 0
                if pgn.san(pos, m) != said or any(not h or h[0] != m or h[1].fen() != child.fen()
                                                  or h[1].status() != child.status() for h in hits):
                    bad.append((pos.fen(), uci, said, pgn.san(pos, m)))
            legal = {m for m, _ in children}
            for _ in range(20):         # any two squares: found only if the oracle has the move
                m = td.make_move(rng.randrange(64), rng.randrange(64))
                if bool(pgn.find(pos, td.move_uci(m))) != (m in legal):
                    bad.append((pos.fen(), td.move_uci(m)))
            pos = rng.choice(children)[1]
    check(f"{n} moves as the oracle has them, {places} promotions in place", not bad and places > 50, bad[:2])


def random_line(rng, pos, length, deep):
    line = []
    for _ in range(length):
        children = pos.legal_children()
        if not children:
            break
        here = rng.sample(children, min(len(children), 1 + (rng.random() < 0.25) * rng.randrange(1, 4)))
        nodes = []
        for i, (m, child) in enumerate(here):
            node = {"uci": td.move_uci(m), "san": pgn.san(pos, m)}
            if rng.random() < 0.2:
                node["nags"] = rng.sample([1, 2, 3, 4, 5, 6, 10, 16, 146], rng.randrange(1, 3))
            if rng.random() < 0.2:
                node["comment"] = " ".join(rng.choices(WORDS, k=rng.randrange(1, 25)))
            if rng.random() < 0.1:
                node.update(clk="0:02:59.9", eval=rng.choice(["0.35", "#-3", "-1.2,18"]))
            if rng.random() < 0.05:
                node["cmds"] = ["csl Ga1,Rb2", "cal Gc2c4"]
            if i and rng.random() < 0.2:
                node["before"] = "or " + rng.choice(WORDS)
            nodes.append((node, child))
        line.append(nodes[0][0])
        if deep and nodes[1:]:
            line[-1]["vars"] = [[n] + random_line(rng, c, rng.randrange(6), deep - 1) for n, c in nodes[1:]]
        pos = nodes[0][1]
    return line


def count(line):
    return sum(1 + sum(map(count, n.get("vars", []))) for n in line)


def round_trip():
    rng, nodes, bad = random.Random(3), 0, []
    for g in range(60):
        fen = FENS[g % len(FENS)]
        tree = {"fen": fen, "line": random_line(rng, td.Position(fen), 40, 3), "result": rng.choice(pgn.RESULTS)}
        if g % 2:
            tree["comment"] = "before the game"
        if not tree["line"]:
            continue
        nodes += count(tree["line"])
        text = pgn.write_tree({"White": 'A "B" \\ C'}, tree)
        games = pgn.split_games(text)
        got, error, problems = pgn.read_tree(fen, games[0][1])
        wrong = [what for what, no in (
            ("games", len(games) > 1), ("tree", got != tree), ("problems", error or problems),
            ("headers", games[0][0]["White"] != 'A "B" \\ C'), ("again", pgn.write_tree(games[0][0], got) != text),
            ("line start", any(x[:1] in ("%", "[") for x in text.split("\n\n", 1)[1].split("\n")))) if no]
        if wrong:
            bad.append((g, wrong, problems))
        if pgn.read_moves(fen, games[0][1]) != ([n["uci"] for n in tree["line"]], tree["result"], None):
            bad.append((text, "read_moves"))
    check(f"trees with {nodes} moves to PGN and back", not bad and nodes > 1500, bad[:1])


def show(line):
    return " ".join(n["san"] + "".join(f"${x}" for x in n.get("nags", [])) + "".join(f" ({show(v)})" for v in n.get("vars", []))
                    for n in line)


def reads(name, text, want, error=None, problems=0, fen=START):
    """error and problems[0] by a part of their text; want as show() gives it."""
    tree, err, found = pgn.read_tree(fen, text)
    ok = show(tree["line"]) == want and (error in err if error else err is None)
    ok = ok and (len(found) == problems if isinstance(problems, int) else found and problems in found[0]["text"])
    check(name, ok, (show(tree["line"]), err, found))
    return tree


def real_files():
    reads("numbers without spaces, long moves, no result", "1.e4 e5 2.Ng1-f3 Nb8-c6 3 Bb5 a6 4.Bxc6 dxc6", "e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6")
    reads("marks", "1. e4! e5?? 2. Nf3 $14 $1 Nc6!? 3. Bb5 += a6 ?! 4. Ba4+- *", "e4$1 e5$4 Nf3$14$1 Nc6$5 Bb5$14 a6$6 Ba4$18")
    reads("a mark written twice counts once", "1. e4! $1 *", "e4$1")
    reads("0-0, e.p.", "1. e4 a6 2. e5 d5 3. exd6 e.p. Nf6 4. Nf3 g6 5. Be2 Bg7 6. 0-0 O-O *", "e4 a6 e5 d5 exd6 Nf6 Nf3 g6 Be2 Bg7 O-O O-O")
    tree = reads("; comments and % lines", "1. e4 ; best (by test) } {\n% 1. d4 is not read\ne5 2. Nf3 *", "e4 e5 Nf3")
    check("the ; comment is kept", tree["line"][0].get("comment") == "best (by test) ) {", tree)
    tree = reads("commands", "{ before\n it } 1. e4 {[%clk 0:03:00][%eval 0.3] good [%csl Ga1]} e5 {[%clk 0:02:58]} *", "e4 e5")
    check("clock, eval, other commands and the text apart", tree["comment"] == "before it" and tree["line"][0] == {
        "uci": "e2e4", "san": "e4", "clk": "0:03:00", "eval": "0.3", "cmds": ["csl Ga1"], "comment": "good"}
        and tree["line"][1]["clk"] == "0:02:58", tree)
    reads("variations in variations", "1. e4 (1. d4 d5 (1... Nf6 2. c4 (2. Nf3)) 2. c4) (1. c4) 1... e5 (1... c5) 2. Nf3 *",
          "e4 (d4 d5 (Nf6 c4 (Nf3)) c4) (c4) e5 (c5) Nf3")
    reads("a promotion in place in pieces", "20. b7=Q, {the queen} Qxc6+ $1 (20. b7=N Nc5+) Ke7 *", "b7=Q, Qxc6+$1 (b7=N, Nc5+) Ke7", fen=FENS[1])
    reads("promotions as programs write them", "1. e4 f5 2. exf5 g6 3. fxg6 Nf6 4. gxh7 Ng8 5. hxg8(Q) *", "e4 f5 exf5 g6 fxg6 Nf6 gxh7 Ng8 hxg8=Q")

    games = pgn.split_games('\ufeff[Event "a"]\r\n[White "Joe "The" Fox"]\r\n[Black "x]\r\n[Odd_Tag "[1] \\"q\\" \\\\"]\r\n\r\n1. e4 {\r\n[note] 1-0\r\n} e5 1-0\r\n'
                            '\r\n[White "c"] [Black "d"]\r\n1. d4 *\r\n')
    check("BOM, CRLF, odd quotes, unknown tags, tags on one line", [h for h, _ in games] == [
        {"Event": "a", "White": 'Joe "The" Fox', "Black": "x", "Odd_Tag": '[1] "q" \\'}, {"White": "c", "Black": "d"}], games)
    check("and their moves", [pgn.read_moves(START, b) for _, b in games] == [(["e2e4", "e7e5"], "1-0", None), (["d2d4"], "*", None)], games)
    games = pgn.split_games("1. e4 e5 1-0 {resigns}\n1. d4 (1. c4 *) d5 1/2-1/2\n\n1. c4 e5\n\n1. Nf3 d5 0-1")
    check("games without headers", [pgn.read_moves(START, b) for _, b in games] == [
        (["e2e4", "e7e5"], "1-0", None), (["d2d4", "d7d5"], "1/2-1/2", None), (["c2c4", "e7e5"], None, None),
        (["g1f3", "d7d5"], "0-1", None)], games)
    check("the comment after a result", pgn.read_tree(START, games[0][1])[0]["line"][1].get("comment") == "resigns", games[0])


def broken():
    reads("a null move in a variation", "1. e4 (1. d4 -- 2. c4 (2. Nf3)) e5 2. Nf3 *", "e4 (d4) e5 Nf3", None, "1... -- is a null move")
    reads("a null move in the game", "1. e4 Z0 2. d4 *", "e4", "1... Z0 is a null move", 1)
    reads("an illegal move in a variation", "1. e4 (1. d4 d5 2. Kd3 e5 (2... c5) 3. Nf3) e5 2. Nf3 *", "e4 (d4 d5) e5 Nf3", None, "2. Kd3 is not")
    reads("a variation with nothing legal", "1. e4 (1. e6 {x}) e5 *", "e4 e5", None, "1. e6 is not a legal move")
    reads("an illegal move in the game", "1. e4 (1. d4) e5 2. Ke3 Nc6 *", "e4 (d4) e5", "2. Ke3 is not a legal move", 1)
    reads("a variation without )", "1. e4 e5 (1... c5 2. Nf3 2. Nf3 Nc6 3. Bb5 *", "e4 e5 (c5 Nf3) Nf3 Nc6 Bb5", None, "has no end")
    reads("a broken variation without )", "1. e4 e5 (1... c5 2. Ke4 d6 2. Nf3 Nc6 *", "e4 e5 (c5) Nf3 Nc6", None, 2)
    reads("two of them, one in the other", "1. e4 e5 (1... c5 2. Nf3 (2. Nc3 2. Nf3 Nc6 *", "e4 e5 (c5 Nf3 (Nc3)) Nf3 Nc6", None, 1)
    reads("a ) too many", "1. e4 ) e5 *", "e4 e5", None, "has no beginning")
    reads("a comment without }", "1. e4 {good\ne5 2. Nf3 *", "e4 e5 Nf3", None, "comment without an end")
    reads("a comment in a comment", "1. e4 {a {b} c} e5 *", "e4 e5", None, "1... c is not a move")
    reads("a word instead of a move", "1. e4 what 2. Nf3 *", "e4", "1... what is not a move", 2)
    reads("moves after mate", "1. f3 e5 2. g4 Qh4# 3. a3 *", "f3 e5 g4 Qh4#", "3. a3 comes after the end", 1)
    reads("half a promotion in place", "20. b7=Q *", "", "b7=Q needs the move", 1, FENS[1])
    reads("no move at all", "hello", "", "hello is not a move", 1)
    games = pgn.split_games('[Event "a"]\n\n1. e4 {open\n\n[Event "b"]\n\n1. d4 {fine} *')
    check("an open comment does not take the next game", len(games) == 2 and pgn.read_moves(START, games[1][1])[0] == ["d2d4"], games)
    line, up = [{"uci": "e2e4"}], None
    for _ in range(500):
        line = [{"uci": "e2e4", "vars": [line]}]
    try:
        pgn.write_tree({}, {"line": line})
    except ValueError as e:
        up = str(e)
    check("a tree that is too deep", up and "too many" in up, up)
    tree, error, problems = pgn.read_tree(START, "1. e4 " + "(1. d4 " * 3000 + ")" * 3000 + " e5 *")
    check("a text that is too deep", [n["uci"] for n in tree["line"]] == ["e2e4", "e7e5"] and problems and not error, (error, problems))
    rng, text = random.Random(4), "1. e4 {a} e5 (1... c5 $1 2. Nf3 (2. c3)) 2. Nf3! [x \"y\"] Nc6 3. O-O-O 1-0 ; z\n%\n"
    for _ in range(3000):           # any text at all is read without an exception
        s = "".join(rng.choices(text, k=rng.randrange(1, 60)))
        for _, body in pgn.split_games(s):
            tree, _, _ = pgn.read_tree(START, body)
            again = pgn.read_tree(START, pgn.split_games(pgn.write_tree({}, tree))[0][1])
            if again[0]["line"] != tree["line"] or again[1]:
                return check("3,000 random texts", False, (s, tree, again))
    check("3,000 random texts", True)


def no_freeze():
    """Text that made a pattern go over the same characters again and again: seconds, or hours."""
    n = 20000
    for name, text in {
            "open commands": "1. e4 {" + "[%a" * n + "} *", "a long command": "1. e4 {[%" + "a" * n * 5 + "} *",
            "spaces in a command": "1. e4 {[%a" + " " * n * 5 + "} *", "a tag of spaces": "[A x" + (" " * 3000 + "x") * 3 + "\n\n1. e4 *",
            "digits": "9" * n * 4 + "\n\n1. e4 *", "marks": "1. e4 " + "!" * n * 4 + "x *", "a long number": "9" * n + ". e4 *",
            "open comments": "* {\n" * n * 8, "comments that end far away": '* {\n\n[Event "a"]\n' * n + "}", "spaces": "1 " + " " * n * 5 + "x *",
            "empty lines": "\n \n" * n * 2 + "1. e4 *", "open brackets": "[" * n * 5, "open quotes": '[A "' + "\\" * n * 5 + "\n"}.items():
        t = time.monotonic()
        for heads, body in pgn.split_games(text)[:50]:
            pgn.read_tree(START, body)
        t = time.monotonic() - t
        check(f"no freeze: {name}", t < 1, f"{t:.1f} s")


def handlers(c):
    text = '[White "a"]\n[Black "b"]\n[Result "1-0"]\n\n1. e4 {hi} (1. d4 d5 (1... -- 2. c4)) e5 $1 1-0'
    g = c("/api/import", {"text": text})["games"][0]
    check("import gives the tree, and the moves as before", g["moves"] == ["e2e4", "e7e5"] and not g["error"]
          and show(g["tree"]["line"]) == "e4 (d4 d5) e5$1" and g["problems"][0]["token"] == "--", g)
    out = c("/api/pgn", {"tree": g["tree"], "headers": g["headers"]})["pgn"]
    check("export takes the tree", c("/api/import", {"text": out})["games"][0]["tree"] == g["tree"], out)
    c("/api/pgn", {"tree": {"line": [{"uci": "e2e5"}]}}, 400)
    c("/api/pgn", {"tree": {"line": [7]}}, 400)
    c("/api/pgn", {"tree": 7}, 400)
    c("/api/pgn", {"moves": ["e2e5"]}, 400)
    out = c("/api/pgn", {"moves": ["e2e4"]})["pgn"]
    check("export takes moves", "1. e4 *" in out, out)
    shuffle = "1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 Ng8 5. e4 *"
    g = c("/api/import", {"text": shuffle})["games"][0]
    check("a game stops at the third repetition", len(g["moves"]) == 8 and "5. e4 comes after the end" in g["error"], g)
    check("and the server shows its end", c("/api/position", {"moves": g["moves"]})["result"] == "1/2-1/2")
    def places(text, **more):
        r = c("/api/import", {"text": text}, **more)
        text = text.replace("\r\n", "\n")
        return [text[p["at"]:][:len(p["token"])] == p["token"] and text[:p["at"]].count("\n") + 1
                for p in (r["games"][0]["problems"] if "games" in r else [r["problem"]])]
    got = [places(t) for t in ("e4 e5 Nf3 Nc6\nNf3 a6", "\n\n1. e4 e5 (1... Nc6\n2. Nc6) 2. Nc3 *", '\ufeff [White "Nd6 \U0001f600"]\r\n\r\n1. e4 {Nd6}\r\nNd6 *',
                               "1. e4 word\n2. x d4 *", "1. e4 (1. d4\n(1. c4 e5 2. e4 *", "position startpos moves e2e4 e7e5 e7e5")]
    check("the place of a problem", got == [[2], [4], [4], [1, 1], [2], [1]], got)
    check("also when nothing could be read", places("\n1. (1. d4) Ke2 *", code=400) == [2])
    g = c("/api/import", {"text": "position startpos moves e2e4"})["games"][0]
    check("a UCI line has a tree too", show(g["tree"]["line"]) == "e4", g)


def main():
    finder()
    round_trip()
    real_files()
    broken()
    no_freeze()
    server, close = play.make_server(os.path.abspath(sys.argv[1]), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        handlers(Client(server.server_port))
    finally:
        server.shutdown()
        close()
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
