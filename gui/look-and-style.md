# Desktop user interfaces: look and style

## A status line's information fades in seconds; a failure stays until the next action

**Applies:** general · **Recorded cases:** 2

Split status lines by kind: a confirmation ("written", "moved", a new speed) fades after about
5 s; a failure, refusal or "wait for it" stays until the user's next command; a progress line
stays until its job replaces it; a question that waits for its answer ("press again to ...")
stays until it is answered: its text lives as long as its pending state, or the next press acts
on a question nobody can see. A test of a confirm waits past the fade before it answers. In a reactive loop that sleeps between events (egui), check
the age at the end of each frame and ask for one wake at the fade
(`request_repaint_after(remaining)`), never a repaint loop to run the timer.

## A question whose answer writes a file shows each choice live and writes only on OK

**Applies:** general · **Recorded cases:** 1

When an answer writes something the user keeps (a first config, a setting file), the choice
keys preview the result in the real window behind the question, and only OK or Enter writes
the one shown. Cancel writes the default, so the question still never returns.

## One save, the same on every view that edits, and the view shows what it writes

**Applies:** general · **Recorded cases:** 2

Wherever the user edits, one action saves: the same key and the same button on every view
that edits, visible there, whatever the item holds. A save that depends on what is
selected, on which case the item is in, or on a step done first (choosing the match) is
not one save: the view saves the whole item it shows, takes the step or offers it, and
says before writing what the save will write. A view that edits and saves nothing names
where the save is. The user never learns the save's rules by losing edits.

## Zoom keeps the point under the pointer still

**Applies:** general · **Caught by:** zooming on a detail away from the centre: it stays under the pointer · **Recorded cases:** 1

A zoom by wheel or key scales around the pointer's position, not the view's centre: the pixel
under the pointer before the step is under it after. Scale the pan offset by the actual zoom
change, so a clamped step does not drift.

## A hint never covers the state it labels

**Applies:** general · **Caught by:** a screenshot of each mode with its hint up, checked for overlap with the line it explains · **Recorded cases:** 1

An overlay hint, status line or key help drawn at a screen edge must move when a mode puts its own
content there; a hint that covers the label it explains hides the one thing the user is reading.
Give each mode's bottom (or top) strip a reserved place and lift the hint lines above it.

## A key pair's hint puts each key beside its own word; a made file is named by what was pressed

**Applies:** general · **Recorded cases:** 1

A hint that pairs keys and words in two slashed lists ("r / R rotate right / left") makes the
reader match them by position, and the eye pairs the capital with the louder word: write each key
next to its own action ("r rotate right   R rotate left"). The same holds for what a command
leaves behind: a copy is named by the action the user chose, relative to what they saw ("-right",
"-left"), never by an internal absolute value the code computed (the new flag's 270 degrees for a
left turn), which reads as a different action.

## An icon says what its button does to the user's data: a close is an X, the trash can only deletes

**Applies:** general · **Recorded cases:** 1

An icon borrowed from elsewhere in the app keeps the meaning it has there. A glyph that means
"this file goes away" (a trash can, a bin, a red cross on a document) on a button that only
closes a view, a tile or a panel makes the user afraid to press it, or worse, believe a close
deleted their file. Pick each icon by what the click does to the data: closing a view is an X
(or the platform's own close), removing from a list without touching the file is a minus or an
X, and only a real delete gets the trash can. Keep the icon table one place in the code, with
the meaning beside each glyph, so a new button does not reach for the nearest look-alike.

## Chrome whose hide reshapes the content holds while the pointer works the content

**Applies:** general · **Caught by:** an intermittent replay FAIL, pinned only once the app said per press what the press landed on · **Recorded cases:** 1

Auto-hiding chrome (a bar, a toolbar, a player's controls) that gives its space back to the
content reshapes the content when it hides. Timed only on "N seconds after the pointer left
the chrome", the hide fires whenever that clock runs out, also while the user is aiming at a
control on the content: the target jumps a few pixels and the press lands on whatever slid
under it. Hold the chrome while the pointer works the content (while any of the content's own
hover controls show) and let it hide only once the pointer has been still. When a click is
lost and nobody can say why, make the app say first, one line a press, what each press landed
on: the target, the hover control's state, the last move's age. Change no timing before that.
