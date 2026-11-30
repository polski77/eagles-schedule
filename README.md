# Sacred Heart Eagles scoreboard

Scores and next games for East Grand Forks Sacred Heart, drawn as three
192x32 images for a Glance Scroll's **Private Apps**.

![What the sign shows](preview.png)

| Image | Shows |
| --- | --- |
| `images/title.png` | Eagle + school name, plus each in-season sport's record. On a game day: **GAME DAY** and start times. |
| `images/scores.png` | Latest result for each sport in season, newest first. |
| `images/upcoming.png` | Next game for each sport in season, soonest first (**TODAY** in green). |

**How it works:** you edit `schedule.json` here on GitHub. A GitHub Action
runs `render.py`, which draws the three images and saves them in `images/`.
The sign downloads them on its own refresh timer. The Action also runs just
after midnight every night so TODAY, GAME DAY and "in season" roll over.
Nothing has to run at your house, and it's free on a public repository.

A sport is **in season** while it has a result in the last 14 days or a game
in the next 14 days. Each image fits three sports; with four in season, the
one that played longest ago (or plays furthest off) is left off.

---

## Set it up (once, about 15 minutes)

### 1. Make the repository

On github.com, click **+ → New repository**. Name it `eagles-schedule`, make it
**Public** (the sign can only read public files), and click **Create
repository**.

Already made `eagles-schedule` with your `schedule.json` in it? Use that
one.

### 2. Upload the files

On the repository page click **Add file → Upload files** (on an empty
repository, the "uploading an existing file" link). Drag in everything from
the zip:

- `README.md`, `render.py`, `schedule.json`, `preview.png`
- the `fonts`, `images` and `relay` folders

**If your repository already has your real `schedule.json`, leave the zip's
copy out**, or it will replace yours with the sample games.

Click **Commit changes**.

### 3. Add the workflow file

Folders starting with a dot are often hidden on Macs, so add this one by hand:

1. **Add file → Create new file**.
2. For the name, type `.github/workflows/update-sign.yml`. The slashes turn
   into folders as you type.
3. Paste in the contents of `update-sign.yml` from the zip
   (`.github/workflows/update-sign.yml`), then **Commit changes**.

### 4. Run it once

Open the **Actions** tab, click **Update sign images** on the left, then
**Run workflow → Run workflow**. In about a minute you'll get a green check,
and the picture at the top of this README will match what the sign will show.

---

## Put it on the sign

Glance's docs say the sign downloads images over plain `http`, and GitHub only
serves `https`. So try GitHub directly first (Plan A). If the sign won't
show it, use Plan B.

### Plan A: link straight to GitHub (try this first)

1. In this repository, open `images/title.png`, click **Raw**, and copy the
   address. It looks like
   `https://raw.githubusercontent.com/YOUR-GITHUB-NAME/eagles-schedule/main/images/title.png`
2. In the **GLANCE Setup App**, open **Apps → Private Apps → +**.
3. Paste the address. Set the refresh to **15 minutes** and the width to
   **192**. Save.
4. Wait for the sign to rotate to it. If the eagle shows up, add `scores.png`
   and `upcoming.png` the same way. You're done.

If the app won't accept the `https://` address, try the same address starting
with `http://`. GitHub redirects that to https, which the sign may or may not
follow.

### Plan B: a free Cloudflare relay over plain http

The images stay on GitHub. A Cloudflare Worker passes them to the sign over
plain http.

1. Make a free account at [dash.cloudflare.com](https://dash.cloudflare.com).
2. Go to **Workers & Pages → Create → Create Worker**. Name it `eagles-sign`
   and click **Deploy** (it starts as a "Hello World" example).
3. Click **Edit code**. Delete everything and paste in `relay/worker.js` from
   this repository.
4. Change the `REPO` line to your GitHub name and repository, e.g.
   `const REPO = "aaron-example/eagles-schedule";`. Click **Deploy**.
5. Your Worker's address is shown on its page, something like
   `eagles-sign.YOUR-ACCOUNT.workers.dev`. In the Glance Setup App, add three
   Private Apps (refresh 15 minutes, width 192):
   - `http://eagles-sign.YOUR-ACCOUNT.workers.dev/title.png`
   - `http://eagles-sign.YOUR-ACCOUNT.workers.dev/scores.png`
   - `http://eagles-sign.YOUR-ACCOUNT.workers.dev/upcoming.png`

Use `http://`, not `https://`. Opening those links in a web browser will quietly
switch to https; the sign won't, and that's expected.

The free plan allows 100,000 requests a day. The sign uses about 300.

If neither plan works, the sign needs a host that serves plain http with no
redirect. Two options: GitHub Pages on your own domain with **Enforce HTTPS**
turned off, or a small web server on a computer at home (a Raspberry Pi works).

---

## Adding scores (the weekly routine)

Works from a phone browser:

1. Open `schedule.json` in this repository and tap the **pencil** (Edit).
2. Find the game and add the score, ours first:
   `{"sport": "VB", "date": "2026-10-22", "where": "home", "opp": "Red Lake County", "us": 3, "them": 1},`
3. Tap **Commit changes**.

The Action redraws the images within a minute or two. GitHub may keep serving
the old image for up to 5 more minutes, then the sign picks it up at its next
refresh. Expect roughly 20 minutes from commit to sign.

### The file format

```json
{
  "school": "Sacred Heart",
  "mascot": "Eagles",
  "games": [
    {"sport": "VB", "date": "2026-10-15", "where": "away", "opp": "Bagley", "us": 1, "them": 3},
    {"sport": "VB", "date": "2026-10-22", "where": "home", "opp": "Red Lake County", "time": "7:00 PM"},
    {"sport": "XC", "date": "2026-10-14", "where": "away", "opp": "Pine to Prairie Meet", "result": "3rd of 9"}
  ]
}
```

| Field | Required | Notes |
| --- | --- | --- |
| `sport` | yes | Short code, 3 letters or fewer: `FB`, `VB`, `BBB`, `GBB`, `BHK`, `GHK`, `WR`, `BSB`, `SB`, `XC`, `TR`, `GLF`. Shown as typed. |
| `date` | yes | `YYYY-MM-DD`. |
| `opp` | yes | Opponent or meet name. About 14 characters fits at full size; longer names shrink or get cut. |
| `where` | no | `home`, `away` or `neutral`. Away games show as `@ BAGLEY`. |
| `time` | upcoming games | `7:00 PM` shows as `7PM`. |
| `us`, `them` | results | Our score first. Volleyball is sets. Once both are filled in, the game moves from upcoming to scores. |
| `note` | no | Short tag after a score, like `OT` or `2OT`. |
| `result` | meets | For meets with no head-to-head score: `3rd of 9`. Not counted in the record. |

Optional at the top: `"timezone": "America/Chicago"` (the default) decides what
"today" is.

A past game with no score yet is skipped until you add one. Records count
results since August 1 of the current school year. A full season of games can
stay in the file. Clear out old seasons whenever you like.

Minnesota schools post their official scores on their team pages at
[mshsl.org](https://www.mshsl.org/schools/sacred-heart-school).

---

## When something goes wrong

GitHub normally emails you when a run fails (you can change this under your GitHub Settings → Notifications).

- **The sign says FILE ERROR / SEE GITHUB.** `schedule.json` has a typo.
  Open the **Actions** tab, click the run with the red X, then **Draw the
  images**. It names the line and column, e.g.
  `Expecting ',' delimiter at line 14, column 3`. The usual causes:
  - a missing comma between two games
  - a comma after the *last* game (not allowed)
  - a missing `"` quote

  Fix the line and commit; the sign recovers on its own.
- **A game doesn't show.** The run log lists every game it skipped and why
  (bad date, no sport, only one score filled in).
- **The run fails at "Save the images" with a 403 / permission error.** Go to
  **Settings → Actions → General → Workflow permissions**, choose **Read and
  write permissions**, save, and run it again.
- **The images stopped updating after summer.** GitHub turns off a public
  repository's scheduled workflows after 60 days with no activity. Open
  **Actions → Update sign images → Enable workflow**.

## Trying it on a computer (optional)

```sh
pip install pillow          # on Windows: pip install pillow tzdata
python render.py                    # as of today
python render.py --date 2026-10-22  # pretend it's another day
```

Then open `preview.png`.

## Credits

The fonts are X11 "misc-fixed" bitmap fonts, which are in the public domain
(see `fonts/README.md`). The eagle is original pixel art.
