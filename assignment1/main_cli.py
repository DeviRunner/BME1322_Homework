#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""main_cli.py - Command-line entry point for the generalized Gomoku game.

Supports three modes; board size (--board) and win length (--win) are
always configurable:

    Human vs human: python main_cli.py pvp --board 15 --win 5
    Human vs AI:    python main_cli.py pve --ai gomoku_ai.py --human-color black
    AI vs AI:       python main_cli.py eve --ai-a gomoku_ai.py --ai-b random_ai.py --games 2
"""

import argparse
import importlib.util
import itertools
import sys
import threading
import time
from pathlib import Path

from gomoku_game import GomokuGame, BLACK, WHITE, EMPTY

_module_seq = itertools.count(1)


# ---------------------------------------------------------------- AI loading

def load_ai(path_str):
    """Load the GomokuAI class and its display name NAME (optional) from a file path."""
    path = Path(path_str)
    if not path.is_file():
        raise FileNotFoundError(f"AI file not found: {path}")
    module_name = f"_gomoku_ai_{next(_module_seq)}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    if not hasattr(module, "GomokuAI"):
        raise AttributeError(f"No GomokuAI class found in {path}")
    name = getattr(module, "NAME", None)
    if not name:
        name = path.parent.name if path.parent.name not in ("", ".") else path.stem
    return module.GomokuAI, str(name)


def call_get_move(ai, board, last_opponent_move, time_limit):
    """Call the AI's get_move with a timeout watchdog.

    Returns (move, elapsed, error): move is None on timeout/exception,
    error describes the reason.
    """
    holder = {}

    def target():
        try:
            holder["move"] = ai.get_move([row[:] for row in board],
                                          last_opponent_move, time_limit)
        except BaseException as exc:  # noqa: BLE001 -- must catch any AI-side exception
            holder["error"] = exc

    start = time.perf_counter()
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(time_limit)
    elapsed = time.perf_counter() - start

    if thread.is_alive():
        return None, elapsed, "timeout"
    if "error" in holder:
        return None, elapsed, f"exception: {holder['error']!r}"
    return holder.get("move"), elapsed, None


# ---------------------------------------------------------------- human input

def read_human_move(game):
    """Read one legal move from the terminal, format "row col" (comma also accepted)."""
    while True:
        try:
            raw = input(f"Your move (row col), board 0~{game.board_size - 1}: ").strip()
        except EOFError:
            print("\nInput closed, exiting.")
            sys.exit(0)
        if raw.lower() in ("q", "quit", "exit"):
            print("Exited.")
            sys.exit(0)
        parts = raw.replace(",", " ").split()
        if len(parts) != 2:
            print("Invalid format, please enter two integers, e.g.: 7 7")
            continue
        try:
            r, c = int(parts[0]), int(parts[1])
        except ValueError:
            print("Coordinates must be integers.")
            continue
        if not game.is_legal(r, c):
            print("That cell is out of range or occupied, try again.")
            continue
        return r, c


# ---------------------------------------------------------------- move execution

STONE_NAME = {BLACK: "Black(X)", WHITE: "White(O)"}


def apply_ai_move(game, ai, ai_name, time_limit, verbose=True):
    """Let the AI make one move; forfeits immediately on illegal/timeout/exception."""
    move, elapsed, error = call_get_move(
        ai, game.board, game.last_move, time_limit)
    player = game.current_player

    def lose(reason):
        print(f"{ai_name} forfeits: {reason}")
        game.winner = 3 - player
        game.game_over = True

    if error:
        lose(error)
        return False
    if not isinstance(move, (tuple, list)) or len(move) != 2:
        lose(f"illegal move {move!r}")
        return False
    r, c = move
    if not isinstance(r, int) or not isinstance(c, int) or isinstance(r, bool) or isinstance(c, bool):
        lose(f"illegal move {move!r}")
        return False
    if not game.is_legal(r, c):
        lose(f"illegal move {move!r}")
        return False

    game.make_move(r, c)
    if verbose:
        print(f"{ai_name} ({STONE_NAME[player]}) -> ({r}, {c})  {elapsed:.2f}s")
    return True


def announce_result(game, name_by_player):
    print(game.format_board())
    if game.winner == 0:
        print("Result: Draw")
    else:
        print(f"Result: {name_by_player[game.winner]} wins!")


# ---------------------------------------------------------------- three modes

def play_pvp(args):
    game = GomokuGame(args.board, args.win)
    name = {BLACK: "Player 1", WHITE: "Player 2"}
    print(f"Human vs human: {args.board}x{args.board}, win length {args.win}")
    print(game.format_board())
    while not game.game_over:
        player = game.current_player
        print(f"\n{name[player]}'s turn ({STONE_NAME[player]})")
        r, c = read_human_move(game)
        game.make_move(r, c)
        print(game.format_board())
    announce_result(game, name)


def play_pve(args):
    ai_cls, ai_name = load_ai(args.ai)
    human_player = BLACK if args.human_color == "black" else WHITE
    ai_player = 3 - human_player
    ai = ai_cls(ai_player, args.board, args.win)
    name = {human_player: "You", ai_player: ai_name}

    game = GomokuGame(args.board, args.win)
    print(f"Human vs AI: you play {STONE_NAME[human_player]}, AI ({ai_name}) plays "
          f"{STONE_NAME[ai_player]}, {args.board}x{args.board}, win length {args.win}")
    print(game.format_board())

    while not game.game_over:
        player = game.current_player
        if player == human_player:
            print(f"\nYour turn ({STONE_NAME[player]})")
            r, c = read_human_move(game)
            game.make_move(r, c)
            print(game.format_board())
        else:
            print(f"\n{ai_name}'s turn ({STONE_NAME[player]}), thinking...")
            if not apply_ai_move(game, ai, ai_name, args.time):
                break
            print(game.format_board())
    announce_result(game, name)


def play_one_eve_game(cls_black, name_black, cls_white, name_white, args, game_no):
    game = GomokuGame(args.board, args.win)
    black = cls_black(BLACK, args.board, args.win)
    white = cls_white(WHITE, args.board, args.win)
    ai = {BLACK: black, WHITE: white}
    name = {BLACK: name_black, WHITE: name_white}

    if not args.quiet:
        print(f"\n=== Game {game_no}: {name_black} (X, first) vs "
              f"{name_white} (O, second) | {args.board}x{args.board}, win {args.win} ===")
        print(game.format_board())

    while not game.game_over:
        player = game.current_player
        if not apply_ai_move(game, ai[player], name[player], args.time,
                              verbose=not args.quiet):
            break
        if not args.quiet:
            print(game.format_board())

    if not args.quiet:
        announce_result(game, name)
    return game.winner, name


def play_eve(args):
    cls_a, name_a = load_ai(args.ai_a)
    cls_b, name_b = load_ai(args.ai_b)
    score = {name_a: 0.0, name_b: 0.0}
    results = []

    for g in range(args.games):
        a_is_black = (g % 2 == 0)
        if a_is_black:
            winner, name = play_one_eve_game(cls_a, name_a, cls_b, name_b, args, g + 1)
        else:
            winner, name = play_one_eve_game(cls_b, name_b, cls_a, name_a, args, g + 1)

        if winner == 0:
            score[name[BLACK]] += 0.5
            score[name[WHITE]] += 0.5
            results.append((g + 1, name[BLACK], name[WHITE], None))
        else:
            score[name[winner]] += 1.0
            results.append((g + 1, name[BLACK], name[WHITE], name[winner]))

    print("\n" + "=" * 24 + " Match Results " + "=" * 24)
    for g, bn, wn, winner in results:
        if winner:
            print(f"Game {g}: {bn} (X) vs {wn} (O) -> {winner} wins")
        else:
            print(f"Game {g}: {bn} (X) vs {wn} (O) -> Draw")
    print(f"Total score: {name_a} {score[name_a]:.1f} : {score[name_b]:.1f} {name_b}")


# ---------------------------------------------------------------- entry point

def add_common_args(parser, needs_time=True):
    parser.add_argument("--board", type=int, default=15, help="Board size N (default 15)")
    parser.add_argument("--win", type=int, default=5, help="Win length K (default 5)")
    if needs_time:
        parser.add_argument("--time", type=float, default=5.0,
                             help="Per-move time limit in seconds (default 5.0)")


def validate_common(parser, args):
    if args.board < 3:
        parser.error("--board must be >= 3")
    if not (3 <= args.win <= args.board):
        parser.error("must satisfy 3 <= --win <= --board")
    if hasattr(args, "time") and args.time <= 0:
        parser.error("--time must be > 0")


def main():
    parser = argparse.ArgumentParser(
        description="Generalized Gomoku (m,n,k)-Game command-line program")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_pvp = sub.add_parser("pvp", help="Human vs human")
    add_common_args(p_pvp, needs_time=False)

    p_pve = sub.add_parser("pve", help="Human vs AI")
    add_common_args(p_pve)
    p_pve.add_argument("--ai", required=True, help="Path to AI file (gomoku_ai.py)")
    p_pve.add_argument("--human-color", choices=["black", "white"], default="black",
                        help="Human's stone color (default black, moves first)")

    p_eve = sub.add_parser("eve", help="AI vs AI")
    add_common_args(p_eve)
    p_eve.add_argument("--ai-a", required=True, help="Path to AI file A")
    p_eve.add_argument("--ai-b", required=True, help="Path to AI file B")
    p_eve.add_argument("--games", type=int, default=2, help="Number of games, swapping first/second (default 2)")
    p_eve.add_argument("--quiet", action="store_true", help="Only print the final result")

    args = parser.parse_args()
    validate_common(parser, args)

    if args.mode == "pvp":
        play_pvp(args)
    elif args.mode == "pve":
        play_pve(args)
    elif args.mode == "eve":
        if args.games < 1:
            parser.error("--games must be >= 1")
        play_eve(args)


if __name__ == "__main__":
    main()
