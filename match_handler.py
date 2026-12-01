import time
import cv2
import mss
import numpy as np
import pyautogui


def has_continue_button(sct):
    monitor = sct.monitors[1]
    screen = np.array(sct.grab(monitor))[:, :, :3]
    h, w, _ = screen.shape

    roi = screen[int(h * 0.82):int(h * 0.91), int(w * 0.68):int(w * 0.82)]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    _, s, v = cv2.split(hsv)

    return np.mean((s > 110) & (v > 130)) > 0.35


def check_banner_win(sct):
    monitor = sct.monitors[1]
    screen = np.array(sct.grab(monitor))[:, :, :3]
    h, w, _ = screen.shape

    # Bottom-left checkmark icon is green on victory
    roi = screen[int(h * 0.80):int(h * 0.92), int(w * 0.18):int(w * 0.26)]
    b, g, r = cv2.split(roi)
    green_ratio = np.mean((g > r.astype(np.int16) + 25) & (g > 130))
    return green_ratio > 0.03


def find_play_button(sct):
    monitor = sct.monitors[1]
    screen = np.array(sct.grab(monitor))[:, :, :3]
    screen_h, screen_w, _ = screen.shape

    cursor_w, cursor_h = pyautogui.size()
    scale_x = cursor_w / screen_w
    scale_y = cursor_h / screen_h

    x_start, x_end = int(screen_w * 0.20), int(screen_w * 0.70)
    y_start, y_end = int(screen_h * 0.30), int(screen_h * 0.55)
    roi = screen[y_start:y_end, x_start:x_end]

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    _, s, v = cv2.split(hsv)

    mask = np.where((s > 90) & (v > 140), 255, 0).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if w > screen_w * 0.28 and 35 < h < 95 and (w / float(h)) > 5.5:
            cx = int((x_start + x + w / 2) * scale_x)
            cy = int((y_start + y + h / 2) * scale_y)
            return (cx, cy)

    return None


def start_next_match(stop_event=None, on_log=print):
    on_log("Skipping post-game screen...")
    with mss.MSS() as sct:
        for _ in range(45):
            if stop_event and stop_event.is_set():
                return False

            btn_pos = find_play_button(sct)
            if btn_pos:
                on_log("Starting next match...")
                time.sleep(0.3)
                pyautogui.click(btn_pos[0], btn_pos[1])
                if stop_event:
                    stop_event.wait(2.5)
                else:
                    time.sleep(2.5)
                return not (stop_event and stop_event.is_set())

            pyautogui.press("enter")
            if stop_event:
                if stop_event.wait(0.6):
                    return False
            else:
                time.sleep(0.6)

    on_log("Timeout: Play button not found.")
    return False