# Chess Board Automation Bot

A desktop computer-vision bot designed for browser-based chess (compatible with Duolingo Chess). It reads the board in real time using OpenCV template matching, calculates the best move via Stockfish, and executes mouse clicks automatically.

## Features

* **Automatic Board Detection:** Locks onto the 8x8 chess grid without manual screen calibration.
* **Full Automation:** Handles regular moves, castling, pawn promotion popups, and post-match screens.
* **Auto-Queue:** Automatically skips post-match reward screens and starts the next match.
* **Session & All-Time Telemetry:** Tracks active session time, match count, win count, and lifetime stats in a compact always-on-top GUI.

## Quick Start (Standalone Executable)

1. Go to the **Releases** section and download the latest `.zip` package.
2. Extract all files into a single folder. Make sure `ChessBot.exe`, `stockfish.exe`, and the `pieces/` folder remain in the same directory.
3. Open your chess match in your browser (100% browser zoom recommended).
4. Run `ChessBot.exe`, click **Start**, and switch to your browser window within 3 seconds.

## Running from Source

1. Install Python 3.9 or higher and install the required dependencies:

   ```bash
   pip install opencv-python mss pyautogui python-chess numpy
   ```

2. Download the [Stockfish](https://stockfishchess.org/download/) Windows binary, rename it to `stockfish.exe`, and place it in the project root directory.

3. Launch the interface:

   ```bash
   python gui.pyw
   ```

## Interface Controls

* **W-Castle / B-Castle:** Tells the engine whether White or Black still has castling rights when starting the bot mid-game. When **Auto-Next** starts a fresh match from the beginning, both options automatically reset to enabled.
* **Auto-Next:** Automatically presses `Enter` through post-game screens and clicks the play button to queue the next match.
* **Details:** Expands the window to show current session stats and cumulative lifetime stats (saved locally in `stats.json`).
* **Emergency Stop:** Click **Stop** in the app window or move your mouse cursor to the **top-left corner** of the screen (`PyAutoGUI` failsafe).

## Project Structure

```text
├── gui.pyw            # Compact Tkinter interface & telemetry tracker
├── bot.py             # Board scanner, FEN parser, and Stockfish controller
├── match_handler.py   # Post-match detection and auto-queue logic
├── icon.ico           # Application icon
└── pieces/            # Piece sprite templates for board recognition
```

## Disclaimer

This project is an independent computer-vision and automation experiment developed strictly for educational purposes. It is not affiliated with, endorsed by, or connected to Duolingo in any official capacity. Automating gameplay may violate the Terms of Service of third-party platforms—use responsibly and at your own risk.