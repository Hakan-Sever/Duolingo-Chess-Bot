import os
import subprocess
import sys
import threading
import time
import chess
import chess.engine
import cv2
import mss
import numpy as np
import pyautogui
from match_handler import check_banner_win, has_continue_button, start_next_match

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

STOCKFISH_PATH = os.path.join(BASE_DIR, "stockfish.exe")
PIECES_DIR = os.path.join(BASE_DIR, "pieces")
pyautogui.FAILSAFE = True


def crop_piece(gray_img):
    mask = np.where(gray_img > 90, 255, 0).astype(np.uint8)
    if cv2.countNonZero(mask) > 20:
        x, y, w, h = cv2.boundingRect(mask)
        img_h, img_w = gray_img.shape
        x1 = max(0, x - 2)
        y1 = max(0, y - 2)
        x2 = min(img_w, x + w + 2)
        y2 = min(img_h, y + h + 2)
        return gray_img[y1:y2, x1:x2]
    return gray_img


def load_templates():
    templates = {}
    file_map = {
        "P": "P",
        "R": "R",
        "N": "N",
        "B": "B",
        "Q": "Q",
        "K": "K",
        "S-P": "p",
        "S-R": "r",
        "S-N": "n",
        "S-B": "b",
        "S-Q": "q",
        "S-K": "k",
    }

    if not os.path.exists(PIECES_DIR):
        return templates

    for filename in os.listdir(PIECES_DIR):
        if filename.lower().endswith((".png", ".jpg", ".jpeg")):
            name = os.path.splitext(filename)[0].upper()
            base_name = name.rstrip("0123456789")
            if base_name in file_map:
                fen_char = file_map[base_name]
                full_path = os.path.join(PIECES_DIR, filename)
                img = cv2.imread(full_path, cv2.IMREAD_GRAYSCALE)
                if img is not None:
                    templates.setdefault(fen_char, []).append(crop_piece(img))
    return templates


def find_board(sct):
    monitor = sct.monitors[1]
    screen = np.array(sct.grab(monitor))[:, :, :3]
    screen_h, screen_w, _ = screen.shape

    cursor_w, cursor_h = pyautogui.size()
    scale_x = cursor_w / screen_w
    scale_y = cursor_h / screen_h

    b, g, r = cv2.split(screen)
    gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)

    mask = np.zeros_like(gray)
    x_min_bound, x_max_bound = int(screen_w * 0.25), int(screen_w * 0.75)
    y_min_bound, y_max_bound = int(screen_h * 0.34), int(screen_h * 0.92)

    roi_gray = gray[y_min_bound:y_max_bound, x_min_bound:x_max_bound]
    roi_b = b[y_min_bound:y_max_bound, x_min_bound:x_max_bound].astype(np.int16)
    roi_r = r[y_min_bound:y_max_bound, x_min_bound:x_max_bound].astype(np.int16)

    mask[y_min_bound:y_max_bound, x_min_bound:x_max_bound] = np.where(
        (roi_gray > 70) & (roi_b >= roi_r - 5), 255, 0
    )

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    piece_boxes = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if 18 < w < 80 and 20 < h < 85:
            piece_boxes.append((x, y, x + w, y + h))

    if len(piece_boxes) < 6:
        return None, None

    p_min_x = min(box[0] for box in piece_boxes)
    p_min_y = min(box[1] for box in piece_boxes)
    p_max_x = max(box[2] for box in piece_boxes)
    p_max_y = max(box[3] for box in piece_boxes)

    pad = 45
    wx1 = max(0, p_min_x - pad)
    wy1 = max(0, p_min_y - pad)
    wx2 = min(screen_w, p_max_x + pad)
    wy2 = min(screen_h, p_max_y + pad)

    win_gray = gray[wy1:wy2, wx1:wx2].astype(np.float32)
    win_b = b[wy1:wy2, wx1:wx2].astype(np.int16)
    win_r = r[wy1:wy2, wx1:wx2].astype(np.int16)

    valid_bg = (win_gray < 62) & (win_b >= win_r - 5)

    grad_x = np.abs(np.diff(win_gray, axis=1))
    grad_y = np.abs(np.diff(win_gray, axis=0))

    grad_x *= valid_bg[:, :-1] & valid_bg[:, 1:]
    grad_y *= valid_bg[:-1, :] & valid_bg[1:, :]

    profile_x = np.sum(grad_x, axis=0)
    profile_y = np.sum(grad_y, axis=1)

    est_step = (p_max_x - p_min_x) / 7.2
    min_step = max(40.0, est_step - 8.0)
    max_step = min(110.0, est_step + 8.0)

    best_x_score = -1
    best_x0 = p_min_x - wx1
    best_step = est_step

    rel_min_x = p_min_x - wx1
    rel_min_y = p_min_y - wy1

    for step in np.arange(min_step, max_step, 0.25):
        for x0 in range(max(0, rel_min_x - 32), min(len(profile_x) - 1, rel_min_x + 8)):
            if int(round(x0 + 8 * step)) >= len(profile_x):
                continue
            score = sum(profile_x[int(round(x0 + i * step))] for i in range(1, 8))
            score += 0.5 * (profile_x[int(round(x0))] + profile_x[int(round(x0 + 8 * step))])
            if score > best_x_score:
                best_x_score = score
                best_x0 = x0
                best_step = step

    best_y_score = -1
    best_y0 = rel_min_y
    best_step_y = best_step
    for step_y in (best_step - 0.25, best_step, best_step + 0.25):
        for y0 in range(max(0, rel_min_y - 32), min(len(profile_y) - 1, rel_min_y + 10)):
            if int(round(y0 + 8 * step_y)) >= len(profile_y):
                continue
            score = sum(profile_y[int(round(y0 + i * step_y))] for i in range(1, 8))
            score += 0.5 * (profile_y[int(round(y0))] + profile_y[int(round(y0 + 8 * step_y))])
            if score > best_y_score:
                best_y_score = score
                best_y0 = y0
                best_step_y = step_y

    tx = int(round(wx1 + best_x0))
    ty = int(round(wy1 + best_y0))
    tw = int(round(8 * best_step))
    th = int(round(8 * best_step_y))

    return (tx, ty, tw, th), (tx * scale_x, ty * scale_y, tw * scale_x, th * scale_y)


def read_board_fen(img, templates, white_castle, black_castle, save_debug=False):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    sq_w = w / 8.0
    sq_h = h / 8.0

    debug_img = img.copy() if save_debug else None
    grid = [["" for _ in range(8)] for _ in range(8)]

    for r in range(8):
        for c in range(8):
            y1, y2 = int(round(r * sq_h)), int(round((r + 1) * sq_h))
            x1, x2 = int(round(c * sq_w)), int(round((c + 1) * sq_w))
            square = gray[y1:y2, x1:x2]
            kh, kw = square.shape

            if save_debug:
                cv2.rectangle(debug_img, (x1, y1), (x2, y2), (0, 0, 255), 1)

            center = square[int(kh * 0.25):int(kh * 0.75), int(kw * 0.25):int(kw * 0.75)]
            if np.std(center) < 11:
                continue

            is_white_piece = np.percentile(center, 80) > 175
            best_score = 0.45 if is_white_piece else 0.35
            detected = ""

            for fen_char, tmpl_list in templates.items():
                if is_white_piece and not fen_char.isupper():
                    continue
                if not is_white_piece and not fen_char.islower():
                    continue

                for tmpl in tmpl_list:
                    sh, sw = tmpl.shape
                    for ratio in (0.95, 1.0, 1.05):
                        new_w = int(sw * ratio)
                        new_h = int(sh * ratio)
                        if new_w >= kw - 2 or new_h >= kh - 2:
                            fit = min((kw - 4) / sw, (kh - 4) / sh)
                            new_w = int(sw * fit)
                            new_h = int(sh * fit)
                        if new_w < 12 or new_h < 12:
                            continue

                        resized = cv2.resize(tmpl, (new_w, new_h))
                        res = cv2.matchTemplate(square, resized, cv2.TM_CCOEFF_NORMED)
                        _, score, _, _ = cv2.minMaxLoc(res)

                        if score > best_score:
                            best_score = score
                            detected = fen_char

            grid[r][c] = detected

            if save_debug and detected:
                cv2.putText(
                    debug_img,
                    detected,
                    (x1 + 6, y1 + 22),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    (0, 255, 0),
                    2,
                )

    if save_debug:
        cv2.imwrite(os.path.join(BASE_DIR, "debug_board.png"), debug_img)

    bottom_pieces = "".join(grid[7]) + "".join(grid[6])
    white_count = sum(1 for ch in bottom_pieces if ch.isupper())
    black_count = sum(1 for ch in bottom_pieces if ch.islower())

    our_color = "w" if white_count >= black_count else "b"

    if our_color == "b":
        grid = [row[::-1] for row in grid[::-1]]

    castling = ""
    if white_castle and grid[7][4] == "K":
        if grid[7][7] == "R":
            castling += "K"
        if grid[7][0] == "R":
            castling += "Q"
    if black_castle and grid[0][4] == "k":
        if grid[0][7] == "r":
            castling += "k"
        if grid[0][0] == "r":
            castling += "q"
    if not castling:
        castling = "-"

    fen_rows = []
    for r in range(8):
        empty_count = 0
        row_str = ""
        for c in range(8):
            if grid[r][c] == "":
                empty_count += 1
            else:
                if empty_count > 0:
                    row_str += str(empty_count)
                    empty_count = 0
                row_str += grid[r][c]
        if empty_count > 0:
            row_str += str(empty_count)
        fen_rows.append(row_str)

    position_fen = "/".join(fen_rows)
    return f"{position_fen} {our_color} {castling} - 0 1", our_color


def get_square_center(square_name, click_box, our_color):
    tx, ty, tw, th = click_box
    sq_w, sq_h = tw / 8.0, th / 8.0

    if our_color == "w":
        files = ["a", "b", "c", "d", "e", "f", "g", "h"]
        ranks = ["8", "7", "6", "5", "4", "3", "2", "1"]
    else:
        files = ["h", "g", "f", "e", "d", "c", "b", "a"]
        ranks = ["1", "2", "3", "4", "5", "6", "7", "8"]

    x = int(tx + (files.index(square_name[0]) + 0.5) * sq_w)
    y = int(ty + (ranks.index(square_name[1]) + 0.5) * sq_h)
    return x, y


def make_move(uci_move, click_box, our_color, on_log=print):
    x1, y1 = get_square_center(uci_move[:2], click_box, our_color)
    x2, y2 = get_square_center(uci_move[2:4], click_box, our_color)
    pyautogui.click(x1, y1)
    time.sleep(0.15)
    pyautogui.click(x2, y2)

    # Handle pawn promotion popup (left-to-right: Q, R, B, N)
    if len(uci_move) == 5:
        time.sleep(0.45)
        tx, ty, tw, th = click_box
        sq_w, sq_h = tw / 8.0, th / 8.0

        files = (
            ["a", "b", "c", "d", "e", "f", "g", "h"]
            if our_color == "w"
            else ["h", "g", "f", "e", "d", "c", "b", "a"]
        )
        file_idx = files.index(uci_move[2])

        popup_cx = max(2.63 * sq_w, min(5.37 * sq_w, (file_idx + 0.5) * sq_w))
        piece_offsets = {"q": -1.38, "r": -0.46, "b": 0.46, "n": 1.38}
        promo_piece = uci_move[4].lower()

        promo_x = int(tx + popup_cx + piece_offsets.get(promo_piece, -1.38) * sq_w)
        promo_y = int(ty + 2.45 * sq_h)

        on_log(f"Promoting to {promo_piece.upper()}...")
        pyautogui.click(promo_x, promo_y)
        time.sleep(0.4)


def run_bot(
    white_castle=True,
    black_castle=True,
    auto_next=True,
    think_time=0.4,
    stop_event=None,
    on_log=print,
    on_status=None,
    on_match_end=None,
):
    if stop_event is None:
        stop_event = threading.Event()

    def update_status(text, color="#3f3f46"):
        if on_status:
            on_status(text, color)

    templates = load_templates()
    total_imgs = sum(len(v) for v in templates.values())
    on_log(f"Loaded {len(templates)}/12 piece types ({total_imgs} sprites)")

    if len(templates) < 12:
        on_log("Error: Missing piece sprites in 'pieces'.")
        return
    if not os.path.exists(STOCKFISH_PATH):      
        on_log("Error: stockfish.exe not found.")
        return

    popen_kwargs = {}
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH, **popen_kwargs)
    update_status("WAIT", "#eab308")
    on_log("Switch to browser window in 3s...")

    for i in range(3, 0, -1):
        if stop_event.is_set():
            engine.quit()
            return
        on_log(f"{i}...")
        if stop_event.wait(1.0):
            engine.quit()
            return

    match_count = 1

    try:
        with mss.MSS() as sct:
            while not stop_event.is_set():
                on_log(f"--- Match #{match_count} ---")
                update_status("SCAN", "#3b82f6")

                grab_box, click_box = None, None
                for _ in range(15):
                    if stop_event.is_set():
                        return
                    grab_box, click_box = find_board(sct)
                    if grab_box:
                        break
                    stop_event.wait(0.6)

                if not grab_box:
                    on_log("Error: Board not found.")
                    break

                on_log("Board locked.")
                update_status("RUN", "#22c55e")
                first_scan = True
                last_fen = ""
                match_recorded = False

                def finish_match(won):
                    nonlocal match_recorded
                    if not match_recorded:
                        match_recorded = True
                        if on_match_end:
                            on_match_end(won)

                while not stop_event.is_set():
                    if has_continue_button(sct):
                        finish_match(check_banner_win(sct))
                        if auto_next:
                            update_status("NEXT", "#a855f7")
                            if start_next_match(stop_event=stop_event, on_log=on_log):
                                white_castle = True
                                black_castle = True
                                match_count += 1
                                break
                        else:
                            on_log("Match finished.")
                        return

                    tx, ty, tw, th = grab_box
                    img = np.array(
                        sct.grab({"top": ty, "left": tx, "width": tw, "height": th})
                    )[:, :, :3]
                    fen, our_color = read_board_fen(
                        img, templates, white_castle, black_castle, save_debug=first_scan
                    )
                    first_scan = False
                    board_part = fen.split(" ")[0]

                    if board_part != last_fen:
                        if stop_event.wait(0.8):
                            return

                        if has_continue_button(sct):
                            finish_match(check_banner_win(sct))
                            if auto_next:
                                update_status("NEXT", "#a855f7")
                                if start_next_match(stop_event=stop_event, on_log=on_log):
                                    white_castle = True
                                    black_castle = True
                                    match_count += 1
                                    break
                            else:
                                on_log("Match finished.")
                            return

                        img = np.array(
                            sct.grab({"top": ty, "left": tx, "width": tw, "height": th})
                        )[:, :, :3]
                        fen, our_color = read_board_fen(
                            img, templates, white_castle, black_castle
                        )

                        try:
                            board = chess.Board(fen)
                            if board.is_valid():
                                if board.is_game_over():
                                    res = board.result()
                                    won = (our_color == "w" and res == "1-0") or (
                                        our_color == "b" and res == "0-1"
                                    )
                                    finish_match(won)
                                    on_log(f"Game over ({res})")
                                    stop_event.wait(1.0)
                                    if auto_next:
                                        update_status("NEXT", "#a855f7")
                                        if start_next_match(
                                            stop_event=stop_event, on_log=on_log
                                        ):
                                            white_castle = True
                                            black_castle = True
                                            match_count += 1
                                            break
                                    return

                                result = engine.play(
                                    board, chess.engine.Limit(time=think_time)
                                )
                                move_uci = result.move.uci()
                                on_log(f"[{our_color.upper()}] {move_uci}")
                                make_move(move_uci, click_box, our_color, on_log=on_log)

                                board.push(result.move)
                                last_fen = board.board_fen()

                                if board.is_game_over():
                                    res = board.result()
                                    won = (our_color == "w" and res == "1-0") or (
                                        our_color == "b" and res == "0-1"
                                    )
                                    finish_match(won)
                                    on_log(f"Game over ({res})")
                                    stop_event.wait(1.2)
                                    if auto_next:
                                        update_status("NEXT", "#a855f7")
                                        if start_next_match(
                                            stop_event=stop_event, on_log=on_log
                                        ):
                                            white_castle = True
                                            black_castle = True
                                            match_count += 1
                                            break
                                    return

                                stop_event.wait(0.7)
                            else:
                                on_log("Rescanning...")
                        except Exception as e:
                            on_log(f"Error: {e}")

                    stop_event.wait(0.4)
    except (KeyboardInterrupt, pyautogui.FailSafeException):
        on_log("Stopped.")
    finally:
        engine.quit()