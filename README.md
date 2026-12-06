# ProPresenter Service Scheduler

A small Python script that runs your church service timing for you in
[ProPresenter](https://renewedvision.com/propresenter/). It follows the PC
clock and, for every item in your order of service:

- **Starts the countdown timer** at the right time, set to that item's length
- **Flashes a warning on the stage monitor** 4 minutes before the item ends
- **Stops the timer and flashes "TIME IS UP"** when the item ends
- Moves on to the next item automatically, across as many services as you like

You keep your order of service in a simple spreadsheet-style file
(`schedule.csv`). Change that file each week and you never touch the code.

No extra packages are needed, only Python.

> **Status:** early version. Always run the checks in "First-time setup"
> before relying on it in a live service. Not affiliated with Renewed Vision
> or ProPresenter.

---

## What you need

- A PC or Mac running **ProPresenter 7 or newer** with the Network API available
- **Python 3.8 or newer** (https://www.python.org/downloads/). On Windows, tick
  "Add Python to PATH" during install.
- A **countdown timer** in ProPresenter (the script reuses one timer)
- A **stage screen layout** that shows both the timer and a **Stage Message**

## First-time setup

### 1. Turn on the ProPresenter network API
1. Open ProPresenter, then **Settings → Network**.
2. Tick **Enable Network**.
3. Note the **Port** number shown there (for example `50000`).

### 2. Create or name your timer
1. Open ProPresenter's timer settings and make sure you have a countdown timer.
   The script looks for one named **Timer** by default. If yours has another
   name, change `TIMER_NAME` at the top of `propresenter_scheduler.py`.
2. The script changes this timer's length for every item, so use a timer you
   do not need for anything else.

### 3. Make the stage screen show the timer and messages
1. Open the Stage editor (**Stage → Edit Stage Layouts**).
2. On the layout used by your stage monitor, add a **Timer** element and a
   **Stage Message** element, placed where speakers can see them.
3. In **Settings → Screens** (stage section), make sure the monitor uses that layout.

If the warning never appears on the monitor, this step is almost always why.

### 4. Get the files
Download this repository (green **Code** button → **Download ZIP**), unzip it,
and put the folder somewhere easy, such as your Documents folder.

### 5. Check the connection
Open Command Prompt (Windows) or Terminal (Mac) in the folder and run:

```
python propresenter_scheduler.py --check --port 50000
```

Use your real port number. You should see the ProPresenter version and your
timer listed.

### 6. Preview your schedule
```
python propresenter_scheduler.py --dry-run
```
This prints every action the script will take today (start, warning, end)
without touching ProPresenter. Compare it with your paper order of service.

### 7. Test the stage messages
```
python propresenter_scheduler.py --test-message --port 50000
```
Watch the stage monitor. The warning flashes for 15 seconds, then "TIME IS UP"
flashes for 30 seconds, then the screen clears.

### 8. Do a short live test
Edit one row in `schedule.csv` to start 2 minutes from now with a length of
10 minutes, then run the script (see below with `--any-day` if it is not
Sunday). Confirm the timer starts at 10:00 and the warning appears 4 minutes
before the end. Put the real schedule back afterwards.

---

## Every Sunday

1. Update `schedule.csv` with this week's order of service (see format below).
2. Run:
   ```
   python propresenter_scheduler.py --port 50000
   ```
   or double-click `start.bat` on Windows (edit the port inside it first).
3. **Leave the window open** for the whole service. Press `Ctrl+C` to stop it.

If the schedule file is missing, the scheduler exits rather than silently using an example schedule. The configured timer is checked before a live run. On shutdown, the scheduler attempts to stop the timer and clear stage messages.

At adjacent items, the next countdown starts on schedule while the preceding time-up message may continue flashing for its configured duration.

Start it before the first item. If you start it in the middle of an item, the
script joins that item and runs the timer for the time that is left.

The script only runs on Sundays unless you add `--any-day`. It reads
`schedule.csv` once when it starts, so restart it after any change.

## The schedule file

`schedule.csv` has four columns:

| Column  | Meaning                                  | Example              |
|---------|------------------------------------------|----------------------|
| service | Name of the service (any text)           | `First Service`      |
| start   | Start time, **24-hour** `HH:MM`          | `07:35`              |
| end     | End time, 24-hour `HH:MM`                | `07:50`              |
| label   | What is happening (shown in the console) | `Praise and Worship` |

Example:

```
service,start,end,label
First Service,07:15,07:30,Sunday School
First Service,07:30,07:35,Opening Prayer
First Service,07:35,07:50,Praise and Worship
```

Tips:
- Use 24-hour time: 1:30 PM is `13:30`.
- Open it in Excel, Google Sheets or Notepad. Save as plain **CSV**.
- Each row's timer length is `end − start`. Items must not overlap, even across services. Adjacent items are allowed.
- If a row is wrong (for example, the end is before the start), the script stops
  and tells you which line to fix.
- You can send a photo of your printed order of service to an AI assistant and
  ask it to turn it into this CSV format. Always check the result with `--dry-run`.

## Settings

Near the top of `propresenter_scheduler.py`:

| Setting                  | Default       | What it does                                           |
|--------------------------|---------------|--------------------------------------------------------|
| `HOST`                   | `127.0.0.1`   | Address of the ProPresenter PC                         |
| `PORT`                   | `1025`        | ProPresenter network port (use `--port` instead)       |
| `TIMER_NAME`             | `Timer`       | Name of the countdown timer to drive                   |
| `WARN_MINUTES`           | `4`           | Warning appears this many minutes before the end       |
| `MIN_LENGTH_FOR_WARNING` | `10`          | Items shorter than this (minutes) get no warning       |
| `WARNING_FLASH_SECONDS`  | `15`          | How long the warning flashes before clearing           |
| `FLASH_SECONDS`          | `30`          | How long "TIME IS UP" flashes                          |
| `FLASH_ALL_SEGMENTS`     | `False`       | `True` flashes "TIME IS UP" after every item           |
| `WARNING_TEXT`, `TIME_UP_TEXT` | see file | The messages shown on stage                          |

## Command-line options

| Option           | What it does                                      |
|------------------|---------------------------------------------------|
| `--port N`       | ProPresenter network port                         |
| `--host IP`      | Address of the ProPresenter PC (default: this PC) |
| `--check`        | Test the connection and list timers               |
| `--dry-run`      | Print today's schedule only                       |
| `--test-message` | Flash the warning and TIME IS UP once, then exit  |
| `--schedule FILE`| Use a different schedule file                     |
| `--use-built-in` | Explicitly use the built-in example schedule instead of a CSV |
| `--any-day`      | Allow running on a day that is not Sunday         |

## Troubleshooting

| Problem | Likely cause and fix |
|---------|----------------------|
| `can't open file ... No such file` | Command Prompt is in the wrong folder. Use `cd` to go to the folder with the script. |
| `ConnectionRefusedError` | Wrong port, or Network is not enabled in ProPresenter. Check Settings → Network, then restart ProPresenter. |
| `HTTP Error 404` on `--check` | Make sure you are using the latest script. |
| `No timer named "Timer" found` | Rename your timer in ProPresenter or change `TIMER_NAME`. |
| Timer runs but nothing shows on the monitor | The stage layout needs a Timer element and a Stage Message element (setup step 3). |
| Times are wrong | Check the PC's clock and time zone, and that `schedule.csv` uses 24-hour time. |
| Script is on another computer | Use `--host` with the ProPresenter PC's IP address. |

## How it works

The script talks to ProPresenter's built-in network API over HTTP. It checks
the clock once a second and fires each action when its time arrives:
set the timer length, reset and start it, show or clear the stage message,
and stop the timer. Messages flash by turning the stage message on and off
every second. Nothing is installed inside ProPresenter, and it does not edit
your presentations.

## Limitations

- The script must stay running on a computer that can reach ProPresenter.
- It follows the computer's clock, not the slides you are on.
- It reuses a single timer, so that timer is busy for the whole service.
- Changes to `schedule.csv` need a restart of the script.

## Contributing

Issues and pull requests are welcome, for example support for slide-based
triggering, a small settings file, or a simple window instead of the console.

## License

MIT. See `LICENSE`.

## Automated tests

Run `python -m unittest discover -v` from the repository folder. The tests mock ProPresenter calls; a rehearsal against the actual installation is still required.
