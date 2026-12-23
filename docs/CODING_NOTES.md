# Coding notes

Lessons recorded while coding agents worked on games, a browser, a web app and command-line tools with HelixCore keeping the journal. Each one comes from a real bug or a wasted hour.

## Debugging

- **Fix the source, not the symptom.** If a cleanup has to be repeated, look for what keeps making the mess.
- **Say which kind of fix it is.** "Fixed at the source" and "cleaned up once" are different claims. If there was no bug, say that.
- **Suspect a neat ratio.** A result that is exactly twice the expected value is usually a wrong formula, not noise.
- **Rule out the cache.** Browsers can keep old JavaScript modules when the server sends no `Cache-Control`. Confirm the new code is loaded before debugging it.
- **An empty result should mean "nothing found".** Search that fills the gap with recent items looks like it works and misleads whoever reads it. HelixCore's own recall did this until 0.4.0.
- **Read logs line by line.** One damaged JSONL row should cost one row, not the file.

## Testing

- **Aim the test at the change.** Start in the state being checked instead of waiting to reach it. Run the full suite once, at the end of a major update.
- **Know what the quick run skips.** A headless pass can leave out windowed tests, and that is where a broken tutorial hid.
- **Watch it move.** Still images missed ghosting that was obvious in motion, and a visible run found a crash that windowless tests did not.
- **Test the exported build.** Packaged files can be listed and loaded differently from files in the editor.
- **Count events when they happen.** Checking for live projectiles later misses the ones that already hit.
- **Measure flaky tests.** Run many copies, read the failures, then fix the cause. One pass proves little.
- **Compare like with like.** Judge a balance change against a baseline of the same size, run the same way.
- **Don't send real mouse or keyboard input on a computer someone is using.** It lands in whatever window is in front. Drive the app from inside with a self-test mode.

## Game code

- **Circle against wall:** find the closest point on the rectangle to the circle's centre, then push out along that direction by the overlap. Use the radius that is drawn. Square tests and small nudges pull the player into corners.
- **Aim by distance, not angle.** 15 degrees is about 160 pixels at 600 pixels away. Check how far the target is from the aim line.
- **Give each movement rule its own case.** Two rules that both apply will fight, and the character bobs in place.
- **Read "just pressed" once per frame, not in the physics step.** A fast frame may have no physics step.
- **Match animation to distance covered.** Feet stop sliding when steps follow movement, not time.
- **Play a volley as one sound.** Identical sounds started together add up and get too loud.
- **Godot:** a sleeping `RigidBody2D` is not woken by a moving `AnimatableBody2D`. Set `can_sleep = false` on things that must be carried.
- **Godot exports:** `DirAccess` on `res://` lists `foo.wav.import`, not `foo.wav`. Strip `.import` or `.remap`, then call `load()`.

## Structure

- **Keep the core thin.** It imports nothing from optional systems, and systems never import a game. Let a test enforce that.
- **Move code to the shared library when a second project needs it,** not before.
- **Keep numbers and layouts in data files.**
- **Keep authored data separate from live state.** Play never edits the original, so reset always works.
- **Put every editor operation behind an interface that works without a window.** The UI, the tests and an agent can then share it.
- **Try untrusted or odd files in a separate process.** One bad model can crash the whole program.

## Windows and Python

- **Set UTF-8 output explicitly.** A console on cp1252 crashes on the first character it cannot encode.
- **PowerShell 5.1 can report failure when a program only wrote to stderr.** Check the exit code.
- **Escape backslashes in JavaScript held in a Python string.** `"\n"` becomes a real newline and can break the whole script.
- **Keep Tk on one thread.** Freeing a Tk object on another thread can abort the process.
- **Edge `--print-to-pdf` can write nothing, with no error, unless `--user-data-dir` is set.**
- **WebView2:** the older request filter misses requests from iframes. Use the version that takes request source kinds.

## Working with coding agents

- **Write down decisions with their reason.** The next session can then tell a rule from an accident.
- **Keep one home per kind of fact.** Repository rules live in the repository, history in a log, fast-changing state in git.
- **Cap the handoff note.** A short current note gets read. A long one gets skimmed.
- **Verify, then report.** Run it, render it or count it, and say what was not checked.
- **Test guard rules with decoys.** A rule that blocks one tool from reading a file may not stop a shell from reading it.
- **Commit before risky changes.** A HelixCore journal holds notes, not project files.
