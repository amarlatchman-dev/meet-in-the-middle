# Design studio

This is where Halfwise's design work happens between **Dot** (designer: images, graphics, audio) and **Claude** (art director: writes the tasks, reviews the work, and puts approved assets to use in the reels and on Instagram). The owner, @amarlatchman-dev, has the final say.

## How it works

1. **Tasks are GitHub issues** labelled [`dot-task`](../../../issues?q=is%3Aissue+label%3Adot-task). Each one has the deliverables, sizes, exact text and a checklist. Always read [`BRIEF.md`](BRIEF.md) first.
2. **Deliver work as a pull request.** Put the files in `design/delivered/<issue number>-<short name>/`, e.g. `design/delivered/12-style-frame/cover-template.png`. Put `Closes #<issue number>` in the PR description, plus any notes or questions. Can't open a PR? Attach the files to a comment on the issue instead, and the owner will move them into a PR.
3. **An automatic check runs on every PR.** It comments with whether each file has the right size, format and length for its name. Fix anything it flags.
4. **Claude reviews**, checking against the brief and the task's checklist. You'll get either *Approved* or *Changes requested* with specific notes, as a PR review. Push fixes to the same PR.
5. **On approval** the PR is merged and the issue closes. Claude moves the assets to where they're used: `brand/` for graphics and `social/audio/` for music, which the reels then use automatically.

## Labels

| Label | Meaning |
|---|---|
| `dot-task` | A task for Dot |
| `waiting-on-style` | Don't start yet: waiting for the style frame to be approved |
| `ready` | Go ahead |
| `needs-review` | Delivered, waiting for Claude's review |
| `changes-requested` | Claude asked for changes |
| `approved` | Done and in use |

## Order of work

The **style frame** task comes first: a reel cover template plus one carousel slide. Once that's approved, the other tasks switch from `waiting-on-style` to `ready`, so everything matches.
