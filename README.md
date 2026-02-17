# Adam's AutoClicker

Simple Windows autoclicker with CPS randomization and global toggle hotkey.

## Features

- Clicks per second input (`1..30`)
- Randomized CPS each second (`base +/- 1..2`, weighted toward base)
- Per-click jitter option to avoid perfectly uniform timing
- Click type selector (`left`, `right`, `middle`)
- Global Start/Stop toggle hotkey (default `F6`)
- Visual app status (`RUNNING` / `STOPPED`)
- Settings saved automatically between launches
- Close button (`X`) always stops and exits

## Run

1. Install Python 3.10+ on Windows
2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Start app:

   ```powershell
   python main.py
   ```

## Build EXE

```powershell
./build_exe.ps1
```

Output: `dist/AdamsAutoClicker.exe`

## Randomization Details

- Let base CPS = value you set (`1..30`)
- Each second, app picks delta from `[-2, -1, 0, 0, 0, +1, +2]`
- Effective CPS = `clamp(base + delta, 1, 30)`
- If jitter is enabled, each click interval gets small random variation

## Notes

- Global hotkeys can be blocked by security software on some machines.
- Use carefully on sensitive screens to avoid accidental repeated clicks.
