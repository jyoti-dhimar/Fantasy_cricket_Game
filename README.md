# Fantasy Cricket Desktop Application (Python + PyQt5 + SQLite)

A complete desktop Fantasy Cricket game built for the Internshala **Programming with Python** Final Project using **PyQt5**, **Qt Designer (`.ui`)**, and **SQLite (`sqlite3`)**.

## Features

- **Manage Teams Menu**: Create a new team (`NEW Team`), load a saved team (`OPEN Team`), save/update teams (`SAVE Team`), and evaluate match scores (`EVALUATE Team`).
- **Category-wise Player Selection**: Filter available players by `BAT`, `BWL`, `AR`, and `WK`.
- **Dynamic Point Budget**: Starts at `1000` points and updates `Points Available` and `Points Used` automatically as players are added or removed.
- **Team Composition Validation**: Enforces `4 BAT`, `3 BWL`, `3 AR`, `1 WK` (`11` total players), prevents duplicates, and blocks overspending.
- **Match Score Evaluation**: Calculates batting, bowling, and fielding points for each selected player and the overall team total.

## Project Structure

```text
Fantasy_Cricket/
│
├── main.py              # PyQt5 GUI controller and Evaluate Team dialog
├── database.py          # SQLite schema, sample PDF data seeding, and CRUD operations
├── players.py           # Player dataclass and repository queries
├── scoring.py           # Fantasy Cricket scoring rules engine
├── team_manager.py      # Active team state, validation rules, and save/open logic
├── fantasy_cricket.ui   # Qt Designer UI file for the main window
├── evaluate_team.ui     # Qt Designer UI file for the score evaluation dialog
├── cricket.db           # SQLite database (auto-created/populated on first run)
├── requirements.txt     # Python dependencies
└── README.md            # Project documentation
```

## Database Tables (`cricket.db`)

1. **`stats`**: `player`, `matches`, `runs`, `100s`, `50s`, `value`, `ctg`
2. **`match`**: `Player`, `Scored`, `Faced`, `Fours`, `Sixes`, `Bowled`, `Maiden`, `Given`, `Wkts`, `Catches`, `Stumping`, `RO` (`RO` = Run Out)
3. **`teams`**: `name`, `players`, `value`

Both `stats` and `match` are populated with the exact 15-player sample dataset from the project PDF. `Match1` in the Evaluate Team dialog evaluates against the `match` table.

## Installation & Running

1. Open the `Fantasy_Cricket` folder in Visual Studio Code.
2. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Run the application:
   ```powershell
   python main.py
   ```
4. Run automated tests:
   ```powershell
   python -m unittest test_app.py -v
   ```
