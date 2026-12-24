"""tools/pgn.py -- chess notation (SAN) and PGN for Trap Door Chess.

    python3 tools/pgn.py games.pgn     # one "position ..." line per game, for the engine

Programs for normal chess cannot replay these games after the drop. A promotion in place is
two moves in the text and one move of the engine: "b2=Q, Qxe2" is b2b2qb2e2. The oracle
(oracle/trapdoor.py) decides which moves are legal.

read_moves and write_game know the moves only. read_tree and write_tree keep the variations,
comments, marks, clock times and evals too, in this form (every key but uci can be missing):

    tree = {"fen", "comment", "line": [node, ...], "result"}       comment: before the first move
    node = {"uci", "san", "nags": [1, ...], "comment", "clk", "eval", "cmds": ["csl Ga1", ...],
            "before": a comment before the first move of a variation,
            "vars": [[node, ...], ...]}         lines that could be played instead of this move
"""

import bisect
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
import trapdoor as td  # noqa: E402

RESULTS = ("1-0", "0-1", "1/2-1/2", "*")


# ---- one move ---------------------------------------------------------------------------

def made(pos, m):
    """The position after m, or None if m leaves the king in check. m comes from pseudo_moves.
    The same steps as legal_children of the oracle, for one move and not for all of them."""
    child = pos._make(m)
    if child.in_check(pos.turn):
        return None
    child._finish(pos.turn)
    return child


def moves_of(pos, fits):
    """[(move, position after it)] for the legal moves (m, piece) that fits lets through. No promotions in place."""
    if pos.result is not None:
        return []
    kind = {s: p for p in range(6) for s in td._bits(pos.bb[pos.turn][p])}
    return [(m, c) for m in pos.pseudo_moves() if fits(m, kind[m & 63]) and (c := made(pos, m))]


def in_place(pos, square, piece):
    """pos after the pawn on square became piece there, or None if it cannot."""
    ok = pos.result is None and pos.dropped and pos.bb[pos.turn][td.PAWN] & td.PROMO_MASK[pos.turn][1] & 1 << square
    return pos._promoted(square, piece) if ok else None


def mated(pos):
    """True if pos, a check, has no legal move. Most checks have an answer, so stop at the first."""
    return not any(made(pos, m) for m in pos.pseudo_moves()) and not pos.legal_children()


def san(pos, m, children=None, child=None):
    """Standard algebraic notation for the legal move m in pos. child, the position after m, saves
    time if it is known; children is not needed any more."""
    child = child or made(pos, m)
    if m >> 16:   # a promotion in place first: b2=Q, then the move, among the moves after it
        s, new = td.in_place(m)
        # a twin of the new piece does not count: only the new piece may move
        return f"{td.sq_name(s)}={td.PIECE_CHARS[new].upper()}, " + _san(pos._promoted(s, new), m & 0xFFFF, child, s)
    return _san(pos, m, child)


def _san(pos, m, child, only=None):
    frm, to, promo = m & 63, (m >> 6) & 63, m >> 12
    piece = pos.piece_at(frm)[1]
    if piece == td.KING and abs((frm & 7) - (to & 7)) == 2:
        s = "O-O" if (to & 7) == 6 else "O-O-O"
    else:
        capture = pos.piece_at(to) is not None or (piece == td.PAWN and (frm & 7) != (to & 7))
        if piece == td.PAWN:
            s = (td.sq_name(frm)[0] + "x" if capture else "") + td.sq_name(to)
            if promo:
                s += "=" + td.PIECE_CHARS[promo].upper()
        else:
            twins = [] if only is not None or not pos.bb[pos.turn][piece] & ~(1 << frm) else \
                [mv & 63 for mv, _ in moves_of(pos, lambda mv, p: p == piece and (mv >> 6) & 63 == to and mv != m)]
            dis = ""
            if twins:
                if all(t & 7 != frm & 7 for t in twins):
                    dis = td.sq_name(frm)[0]
                elif all(t >> 3 != frm >> 3 for t in twins):
                    dis = td.sq_name(frm)[1]
                else:
                    dis = td.sq_name(frm)
            s = td.PIECE_CHARS[piece].upper() + dis + ("x" if capture else "") + td.sq_name(to)
    if child.result is None and child.in_check():
        s += "#" if mated(child) else "+"
    return s


def plain(text):
    """A move without the signs that programs write in different ways."""
    text = re.sub(r"[+#!?,\s]|e\.?p\.?$", "", text).replace("0-0-0", "O-O-O").replace("0-0", "O-O")
    return re.sub(r"([a-h][1-8])[=/(]?([QRBN])\)?$", r"\1=\2", text)


UCI = re.compile(r"(?:([a-h][1-8])\1([qrbn]))?([a-h][1-8])([a-h][1-8])([qrbn]?)$")
PLACE = re.compile(r"([a-h][1-8])=([QRBN])(.*)$")
# with more or fewer file and rank letters than needed, as some programs write them
LOOSE = re.compile(r"([KQRBN]?)([a-h]?)([1-8]?)[x:-]?([a-h][1-8])(?:=([QRBN]))?$")


def find(pos, text):
    """(move, position after it) that text means (SAN or UCI), or None."""
    text = plain(text)
    if k := UCI.match(text.lower().replace("=", "")):
        frm, to = td.parse_sq(k[3]), td.parse_sq(k[4])
        m = td.make_move(frm, to, td.PIECE_CHARS.index(k[5]) if k[5] else 0)
        if not k[1]:
            hits = moves_of(pos, lambda mv, _: mv == m)
        else:
            hits = _placed(pos, k[1], k[2], lambda mv, _: mv == m)
        if hits:
            return hits[0]
    if text in ("O-O", "O-O-O"):
        way = 2 if text == "O-O" else -2
        hits = moves_of(pos, lambda mv, p: p == td.KING and ((mv >> 6) & 63) - (mv & 63) == way)
        return hits[0] if hits else None
    if (k := PLACE.match(text)) and k[3]:
        fits = _fits(k[3])
        hits = _placed(pos, k[1], k[2].lower(), fits) if fits else []
    else:
        fits = _fits(text)
        hits = moves_of(pos, fits) if fits else []
    return hits[0] if len(hits) == 1 else None


def _fits(text):
    k = LOOSE.match(text)
    if not k:
        return None
    piece, to = td.PIECE_CHARS.index((k[1] or "P").lower()), td.parse_sq(k[4])
    promo = td.PIECE_CHARS.index(k[5].lower()) if k[5] else 0
    return lambda m, p: (p == piece and (m >> 6) & 63 == to and m >> 12 == promo
                         and k[2] in td.sq_name(m & 63) and k[3] in td.sq_name(m & 63))


def _placed(pos, square, piece, fits):
    s, new = td.parse_sq(square), td.PIECE_CHARS.index(piece)
    after = in_place(pos, s, new)
    if not after:
        return []
    return [(m | s << 16 | new << 22, c) for m, c in moves_of(after, lambda mv, p: mv & 63 == s and fits(mv, p))]


def find_move(pos, text, children=None):
    """The legal move that text means (SAN or UCI), or None. children is not needed any more."""
    hit = find(pos, text)
    return hit[0] if hit else None


# ---- reading ----------------------------------------------------------------------------

PARTS = re.compile(r"""(?P<brace>\{) | (?P<skip>;[^\n]* | ^%[^\n]*) | (?P<paren>[()])
    | (?P<tag>^[ \t]*\[[ \t]*\w+[ \t][^\n]*) | (?P<result>(?<![\w/-])(?:1-0|0-1|1/2-1/2|\*)(?![\w/-]))
    | (?P<first>(?<=\n)[ \t]*\n[ \t]*(?=1[ \t]*\.(?!\s*\.)))""", re.M | re.X)
# A pattern must not go over the same text again from every place in it, or a bad file stops the
# whole server for minutes: re holds the interpreter while it searches.
GAP = re.compile(r"(?:\s+|;[^\n]*|^%[^\n]*)*", re.M)
MOVE_TEXT = re.compile(r"(?<!\d)\d+\s*\.|(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8]|O-O|0-0)(?![\w/])")
TAG = re.compile(r'\s*\[\s*(\w+)\s+"((?:[^"\\]|\\.)*)"\s*\]')
ODD_TAG = re.compile(r"\s*\[\s*([A-Z]\w*)\s+")        # a quote is missing, or one too many
EVENT = re.compile(r'\n[ \t]*\n[ \t]*\[Event\s+"')


def tags(line):
    """[(name, value)] of a line with [Name "value"], or [] if it is something else."""
    out, i = [], 0
    while k := TAG.match(line, i):
        out.append((k[1], re.sub(r'\\(["\\])', r"\1", k[2])))
        i = k.end()
    if out and not line[i:].strip():
        return out
    k = ODD_TAG.match(line)
    if not k:
        return []
    text = line[k.end():].strip().removesuffix("]").rstrip()
    return [(k[1], re.sub(r'\\(["\\])', r"\1", re.sub("^[\"'\u201c\u201d\u201e]|[\"'\u201c\u201d]$", "", text)))]


def split_games(text):
    """[(headers, move text)] of a PGN file. Games without headers end at their result, or where
    the numbers begin again after an empty line."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    games, headers, body = [], {}, []
    i = begin = depth = 0
    events, last = [k.start() + 1 for k in EVENT.finditer(text)], text.rfind("}")

    def past(i):
        """The place after the comment that is open at i. One without its end stops before the
        next game; without any end it is the rest of the line, as in read_tree."""
        e = bisect.bisect(events, i)
        event = events[e] if e < len(events) else len(text)
        end = text.find("}", i, event) if i <= last else -1
        if end >= 0:
            return end + 1
        return event if event < len(text) else text.find("\n", i) + 1 or len(text)

    def close():
        if headers or "".join(body).strip():
            games.append((dict(headers), "".join(body)))
        headers.clear()
        body.clear()

    while k := PARTS.search(text, i):
        i = k.end()
        what = k.lastgroup
        if what == "brace":
            i = past(i)
        elif what == "paren":
            depth = max(0, depth + (1 if k[0] == "(" else -1))
        elif what == "tag":
            found = tags(k[0])
            if found:
                body.append(text[begin:k.start()])
                if "".join(body).strip() or (found[0][0] == "Event" and "Event" in headers):
                    close()
                body.clear()
                headers.update(found)
                begin, depth = i, 0
        elif what == "result" and not depth:
            after = GAP.match(text, i).end()
            while text.startswith("{", after):
                after = GAP.match(text, past(after + 1)).end()
            if MOVE_TEXT.match(text, after):
                body.append(text[begin:after])
                close()
                begin = i = after
        elif what == "first" and not depth:
            if MOVE_TEXT.search(text, begin, k.start()):
                body.append(text[begin:k.start()])
                close()
                begin = i
    body.append(text[begin:])
    close()
    return games


MARKS = {"!": 1, "?": 2, "!!": 3, "??": 4, "!?": 5, "?!": 6}
SIGNS = {"\u25a1": 7, "=": 10, "\u221e": 13, "+=": 14, "\u2a72": 14, "=+": 15, "\u2a71": 15, "+/-": 16, "\u00b1": 16,
         "-/+": 17, "\u2213": 17, "+-": 18, "-+": 19, "N": 146}
NULL = ("--", "Z0", "0000", "@@@@", "<>", "null")
TOKENS = re.compile(r"""(?P<skip>;[^\n]*|^%[^\n]*) | (?P<open>\() | (?P<close>\)) | (?P<nag>\$\d+)
    | (?P<result>(?:1-0|0-1|1/2-1/2|\*)(?![\w/-])) | (?P<null>0000(?!\d))
    | (?P<number>\d+(?:(?:\s*[.\u2026])+|(?=[\sa-hKQRBNO]|$)))
    | (?P<word>(?:e\.p\.|[^\s(){};$,.\u2026])+(?:\([QRBNqrbn]\))?) | (?P<stray>\}) | (?P<gap>[\s,.\u2026]+)""", re.M | re.X)
COMMAND = re.compile(r"\[%(\w+)\b([^\[\]]*)\]")
DEEPEST = 60        # variations in variations; JSON and write_tree go down once for each


def tokens(text):
    """[(kind, text, where it begins)] of a move text. An open comment without an end goes to the
    end of its line."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    out, i, last = [], 0, text.rfind("}")
    while i < len(text):
        if text[i] == "{":
            end = text.find("}", i) if i < last else -1
            if end < 0:
                out.append(("open comment", "{", i))
                end = text.find("\n", i)
                end = len(text) if end < 0 else end
            out.append(("comment", text[i + 1:end], i))
            i = end + 1
            continue
        k = TOKENS.match(text, i)
        if not k:           # a $ without a number
            i += 1
            continue
        i = k.end()
        if k.lastgroup == "skip":
            if k[0][0] == ";":
                out.append(("comment", k[0][1:], k.start()))
        elif k.lastgroup != "gap":
            out.append((k.lastgroup, k[0], k.start()))
    return out


def clean(text):
    """A comment on one line, without the sign that would end it."""
    return " ".join(str(text).split()).replace("}", ")")


def note(node, text):
    """Add a comment to node; [%clk ...] and [%eval ...] in it are values of their own."""
    def command(k):
        name, val = k[1].lower(), k[2].strip()
        if name in ("clk", "eval"):
            node[name] = val
        else:
            node.setdefault("cmds", []).append(f"{k[1]} {val}".strip())
        return " "
    text = clean(COMMAND.sub(command, clean(text)))
    if text:
        node["comment"] = f"{node['comment']} {text}" if node.get("comment") else text


class Line:
    """A line that is being read."""

    def __init__(self, pos, keys, up=None, closed=True, begin=0):
        self.pos, self.keys, self.up, self.closed = pos, keys, up, closed
        self.depth = up.depth + 1 if up else 0
        self.nodes, self.nags, self.first = [], [], []
        self.before = None          # the position before the last move, for its variations
        self.half = ""              # b2=Q, which waits for the move of the queen
        self.doubt = ""             # a word that was no move; the next number tells if one is missing
        self.skip = 0               # after an error: how many ( have to close
        self.begin = begin          # where the ( stands
        self.waits = 0              # where half or doubt stands

    def place(self):
        return f"{self.pos.fullmove}{'.' if self.pos.turn == td.WHITE else '...'}"

    def fits(self, number):
        dots = number.count(".") + 2 * number.count("\u2026")
        return int(re.match(r"\d+", number)[0][:9]) == self.pos.fullmove and (dots > 1) == (self.pos.turn == td.BLACK)


def read_tree(fen, text, ended=None, variations=True):
    """(tree, error or None, problems). error is what stopped the main line; the moves before it
    count. problems has everything that was not read, as {"move", "token", "text", "variation", "at"};
    at: where in text the token begins.
    ended(pos, keys) can say that the game is over before the text is; with variations=False there
    are only the moves of the main line."""
    pos = td.Position(fen)
    at = Line(pos, [pos.rep_key()] if ended else [])
    tree = {"fen": fen, "line": at.nodes, "result": None}
    error, problems = None, []
    toks = tokens(text)
    if not variations:
        toks = [t for t in toks if t[0] != "comment"]
    unclosed = []           # the ( without a )
    for i, (kind, _, _) in enumerate(toks):
        if kind == "open":
            unclosed.append(i)
        elif kind == "close" and unclosed:
            unclosed.pop()
    unclosed = set(unclosed)
    here = 0                # where the token that is read now begins

    def problem(token, why, line, where=None):
        token = token[:40]
        said = f"{line.place()} {token} {why}"
        if len(problems) < 50 or line.up is None:
            problems.append({"move": line.place(), "token": token, "text": said, "variation": line.up is not None,
                             "at": here if where is None else where})
        return said

    def stop(token, why, where=None):
        """This line ends here. True if there is nothing more to read."""
        nonlocal error
        said = problem(token, why, at, where)
        if at.up is None:
            error = said
            return True
        at.skip, at.half = 1, ""
        return False

    def leave():
        nonlocal at
        if at.nodes:
            at.up.nodes[-1].setdefault("vars", []).append(at.nodes)
        at = at.up

    def back(number):
        """A variation without ) ends where a number belongs to the line it left."""
        nonlocal at
        line = at
        while line.up and not line.closed:
            if line.up.fits(number):
                problem("(", "begins a variation that has no end", line, line.begin)
                while at is not line.up:
                    leave()
                return
            line = line.up

    for i, (kind, t, here) in enumerate(toks):
        if at.skip:
            if kind == "number" and at.skip == 1 and not at.closed:
                back(t)
            elif kind == "open":
                at.skip += 1
            elif kind == "close":
                at.skip -= 1
                if not at.skip:
                    leave()
            continue
        if at.half and kind in ("open", "close", "result"):
            if stop(at.half, "needs the move of the new piece", at.waits):
                break
            at.skip += kind == "open"
            if kind == "close":
                leave()
            continue
        if kind == "comment":
            if at.nodes and not at.half:
                note(at.nodes[-1], t)
            elif at.nodes or at.half:
                at.first.append(t)
            elif at.up is None:
                note(tree, t)
            elif clean(t):
                at.first.append(t)
        elif kind == "nag":
            n = int(t[1:5])
            (at.nodes[-1].setdefault("nags", []) if at.nodes and not at.half else at.nags).append(n)
        elif kind == "number":
            if at.doubt and not at.fits(t):
                if stop(at.doubt, "is not a move", at.waits):
                    break
                if not at.closed:
                    back(t)
                continue
            at.doubt = ""
            if not at.closed and not at.fits(t):
                back(t)
        elif kind == "open":
            if variations and at.before and at.depth < DEEPEST:
                p, keys = at.before
                at = Line(p, keys, at, i not in unclosed, here)
            else:           # nothing to replace, or too deep: over it
                if variations:
                    problem("(", "has too many variations around it" if at.before else "comes before a move", at)
                at = Line(at.pos, at.keys, at, i not in unclosed, here)
                at.skip = 1
        elif kind == "close":
            if at.up:
                leave()
            else:
                problem(")", "has no beginning", at)
        elif kind == "result":
            if at.up is None:
                tree["result"] = t
                rest = next(((x, n) for k, x, n in toks[i + 1:] if k == "word" and re.search(r"\d|O-O", x)), None)
                for k, x, _ in toks[i + 1:]:
                    if k == "comment" and rest is None:
                        note(at.nodes[-1] if at.nodes else tree, x)
                if rest:
                    error = "There is more text after the result. It was not read."
                    problems.append({"move": at.place(), "token": rest[0], "text": error, "variation": False, "at": rest[1]})
                break
        elif kind == "stray" or kind == "open comment":
            problem(t, "is a comment without an end" if t == "{" else "has no beginning", at)
        else:
            word, nags = t, []
            if sign := t[len(t.rstrip("!?")):]:
                word = t[:-len(sign)]
                nags.append(MARKS.get(sign) or MARKS[sign[:2]])
            sign = next((s for s in sorted(SIGNS, key=len, reverse=True) if word.endswith(s)), None)
            if sign and (word == sign or (sign != "N" and re.search(r"\d|O$", word[:-len(sign)]))):
                word = word[:-len(sign)]
                nags.append(SIGNS[sign])
            if not word:
                if at.nodes and not at.half:
                    at.nodes[-1].setdefault("nags", []).extend(nags)
                continue
            if re.fullmatch(r"e\.?p\.?|ch\.?", word):
                continue
            if word in NULL:
                if stop(word, "is a null move (a side passes), which cannot be played here"):
                    break
                continue
            over = ended and ended(at.pos, at.keys)
            hit = None if over else find(at.pos, at.half + word)
            if not hit and not at.closed and not over:      # did the variation end before this move?
                line = at
                while line.up and not line.closed and not find(line.pos, word):
                    line = line.up
                if line is not at and (hit := find(line.pos, word)):
                    problem("(", "begins a variation that has no end", at, at.begin)
                    while at is not line:
                        leave()
                    over = ended and ended(at.pos, at.keys)
                    hit = None if over else hit
            if not hit:
                k = PLACE.match(plain(word))
                if k and not k[3] and not at.half and not over \
                        and in_place(at.pos, td.parse_sq(k[1]), td.PIECE_CHARS.index(k[2].lower())):
                    at.half, at.nags, at.waits = word, at.nags + nags, here
                    continue
                if not over and not at.half and not re.search(r"\d|O-O", plain(word)):
                    problem(word, "is not a move", at)      # a word outside the comments
                    at.doubt, at.waits = word, here
                    continue
                if over or at.pos.result or not at.pos.legal_children():
                    why = "comes after the end of the game"
                else:
                    why = "is not a legal move"
                if stop(at.half or word, why, at.waits if at.half else here):
                    break
                continue
            m, child = hit
            node = {"uci": td.move_uci(m)}
            if variations:
                node["san"] = san(at.pos, m, child=child)
            if at.nags or nags:
                node["nags"] = at.nags + nags
            if not at.nodes and at.first and at.up is not None:
                node["before"] = clean(" ".join(at.first))
            elif at.first:
                for x in at.first:
                    note(node, x)
            at.nags, at.first, at.half, at.doubt = [], [], "", ""
            at.nodes.append(node)
            at.before = at.pos, at.keys
            at.pos = child
            if ended:
                at.keys = at.keys + [child.rep_key()]
    else:
        if at.half and not at.skip:
            stop(at.half, "needs the move of the new piece", at.waits)
        if at.up and not at.skip:
            problem("(", "begins a variation that has no end", at, at.begin)
    while at.up:
        leave()
    todo = [tree["line"]]
    while todo:             # a mark counts once, whichever way it was written
        for node in todo.pop():
            if "nags" in node:
                node["nags"] = list(dict.fromkeys(node["nags"]))
            todo += node.get("vars", [])
    if not error and not tree["line"] and problems:
        error = problems[0]["text"]
    return tree, error, problems


def read_moves(fen, text):
    """(uci moves, result or None, error or None) of the main line. The moves before an error count."""
    tree, error, _ = read_tree(fen, text, variations=False)
    return [n["uci"] for n in tree["line"]], tree["result"], error


# ---- writing ----------------------------------------------------------------------------

def braces(node):
    """The comment of a node as words that a line can be broken between."""
    inside = lambda x: re.sub(r"[\[\]{}\s]+", " ", str(x)).strip()
    words = [f"[%{name} {inside(node[name])}]" for name in ("clk", "eval") if node.get(name)]
    words += [f"[%{inside(c)}]" for c in node.get("cmds") or []]
    words += clean(node.get("comment") or "").split()
    if not words:
        return []
    words[0] = "{" + words[0]
    words[-1] += "}"
    return words


def write_tree(headers, tree):
    """PGN text of a game with its variations; ValueError if a move is not legal."""
    fen = tree.get("fen") or td.START_FEN
    game, words = td.Game(fen), braces(tree)

    def put(line, pos, keys, deep):
        number = True           # Black's move needs one at the start and after a comment
        if deep > 2 * DEEPEST:
            raise ValueError("too many variations in variations")
        for node in line:
            if node.get("before"):
                words.extend(braces({"comment": node["before"]}))
                number = True
            uci = str(node["uci"])
            hit = find(pos, uci) if UCI.match(uci) else None
            if not hit:
                raise ValueError(f"illegal move {uci[:12]}")
            if pos.turn == td.WHITE:
                words.append(f"{pos.fullmove}.")
            elif number:
                words.append(f"{pos.fullmove}...")
            words.extend(san(pos, hit[0], child=hit[1]).split())
            more = [f"${int(n)}" for n in node.get("nags") or []] + braces(node)
            words.extend(more)
            number = more[-1:] != [] and more[-1][-1] == "}"
            for var in node.get("vars") or []:
                if var:
                    first = len(words)
                    put(var, pos, None, deep + 1)
                    words[first] = "(" + words[first]
                    words[-1] += ")"
                    number = True
            pos = hit[1]
            if keys is not None:
                keys.append(pos.rep_key())
        return pos

    game.pos = put(tree.get("line") or [], game.pos, game.keys, 0)
    result = headers.get("Result") or tree.get("result")
    if not result:
        st = game.status()
        result = st[0] if st else "*"
    return page(headers, fen, words, result)


def page(headers, fen, words, result):
    """The tags, and the words in lines of at most 80 characters."""
    heads = {"Event": "Trap Door Chess", "Site": "?", "Date": "????.??.??", "Round": "-", "White": "?",
             "Black": "?", **headers, "Result": result, "Variant": "Trap Door"}
    if fen != td.START_FEN:
        heads.update(SetUp="1", FEN=fen)
    lines, line = [], ""
    for w in words + [result if result in RESULTS else "*"]:
        # a line that begins with % or [ would mean something else
        if line and len(line) + len(w) > 78 and w[0] not in "%[":
            lines.append(line)
            line = ""
        line += (" " if line else "") + w
    text = {k: re.sub(r"\s+", " ", str(v)).replace("\\", "\\\\").replace('"', '\\"') for k, v in heads.items()}
    return "\n".join([f'[{k} "{v}"]' for k, v in text.items()] + ["", *lines, line, ""])


def write_game(headers, fen, moves, sans=None):
    """PGN text of one game without variations. sans: the moves in chess notation, if the caller
    has them; the oracle needs much longer to find them."""
    if sans is None:
        return write_tree(headers, {"fen": fen, "line": [{"uci": u} for u in moves]})
    game, words = td.Game(fen), []
    first = 2 * game.pos.fullmove + (game.pos.turn != td.WHITE)
    for i, one in enumerate(sans):
        no, black = divmod(first + i, 2)
        words += ([] if black and i else [f"{no}..." if black else f"{no}."]) + one.split()
    return page(headers, fen, words, headers.get("Result") or "*")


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
