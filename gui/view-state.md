# Desktop user interfaces: view state

## Derive view state in one place; a refresh that must be called by hand has one writer

**Applies:** general · **Caught by:** a test per writer that reads the derived value (the alpha added four) · **Recorded cases:** 2

A value derived from model state goes stale the moment one writer of that state skips its
refresh, and start-up is a writer too. Compute the derived value from its inputs where it is
read, or make the inputs private behind the one setter that refreshes it. Where the alpha
kept explicit refresh calls, every writer needed one, a helper for new writers, a grep gate
and a test per writer.

```rust
/// The chosen filament colour and the mesh tint derived from it. The fields are
/// private: `new` and `set_filament` are the only writers, and both refresh the
/// tint, so a new writer cannot forget it.
pub struct Slicing {
    filament: [u8; 3],
    mesh_tint: [f32; 3],
}

impl Slicing {
    pub fn new(filament: [u8; 3]) -> Self {
        let mut slicing = Self { filament, mesh_tint: [0.0; 3] };
        slicing.refresh();
        slicing
    }

    pub fn set_filament(&mut self, filament: [u8; 3]) {
        self.filament = filament;
        self.refresh();
    }

    pub fn mesh_tint(&self) -> [f32; 3] {
        self.mesh_tint
    }

    fn refresh(&mut self) {
        self.mesh_tint = self.filament.map(|channel| f32::from(channel) / 255.0);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn start_up_is_a_writer_too() {
        assert_eq!(Slicing::new([255, 0, 0]).mesh_tint(), [1.0, 0.0, 0.0]);
    }

    #[test]
    fn every_writer_refreshes_the_tint() {
        let mut slicing = Slicing::new([0, 0, 0]);
        slicing.set_filament([0, 255, 0]);
        assert_eq!(slicing.mesh_tint(), [0.0, 1.0, 0.0]);
    }
}
```

## An automatic rule never overwrites the user's own setting: keep it when taking over, give it back after

**Applies:** general · **Caught by:** a check that sets the user's value, triggers the rule away and back, and reads the value · **Recorded cases:** 1

A rule that sets a value the user can also set (the sound follows the focus, a panel follows
the selection, a zoom follows the window size) must remember the user's value when it takes
over and set that value back when it lets go, never the rule's default. Setting the default
reads as "the app undid what I did". When the value comes back asynchronously (a player's
property event, a server's echo), the rule's own set is not the user's until the echo of that
set has arrived; read earlier, the stale value is mistaken for the user's choice.

## A layout's shown tab is session state: remember it apart from the layout the user edits

**Applies:** general (egui_tiles, any docking or tab widget that keeps the shown tab in its tree) · **Recorded cases:** 1

A docking tree holds two kinds of state in one value: the arrangement the user built (splits,
shares, which tiles sit in which group) and which tab each group shows right now. Saved
together as the user's layout, they force one of two faults:
- the layout file is written only on a deliberate save, so every tab click is lost at exit;
- it is written at every click, so a file the user edits by hand, or a built-in layout, is
  rewritten by an ordinary click.

Keep the shown tab as session state:
- a file in the state dir, keyed by the layout's name;
- each group named by something that survives a re-dock: its tabs, in order;
- written at each switch, applied after the layout loads;
- a group whose tabs changed finds no entry and falls back to the layout's own.

When the widget gives no event for a switch, compare each group's shown tab after the frame
with the last frame's.

## A filter that follows typing holds still while a word is half typed, and knows "not known yet"

**Applies:** general · **Caught by:** a test that types a filter letter by letter and lists every state the view went through · **Recorded cases:** 1

A line that is both free text and a small language passes through wrong readings: `rat` is a text no file has in its
name, so a view that follows each letter goes empty, full, then right. Hold the list while the last word is a beginning of
one of the language's own words or has no value yet; a blank or Enter makes it whole.

A filter over facts that are still being read (tags on a slow disk) has three answers. "Not known yet" must survive a
"not" and an "or": taken as "no", `-label:red` first shows everything and then takes it away. Show what is not
known, and apply the answers in batches.

The item under the cursor gets a stand-in when it is hidden. Note that where items are hidden, not where the
filter starts: with facts still being read, nothing is hidden yet at the start, and the way back is lost.

## A guess drawn over the user's files is looked at on a plain copy of them first

**Applies:** general · **Caught by:** a screenshot of the feature on files made with `cp`, not on a fixture whose times the test set · **Recorded cases:** 1

A file's modification time says when somebody last wrote the file. For most files on most disks that was a copy, a download
or an unpacked archive, not the event the program looks for. A fixture with times set by `os.utime` shows the guess at
its best. Copy a folder, open it, look. A copy can be told apart where the file system keeps fractions of a second: files written
less than 0.1 s apart on average were written by a program. Whole seconds only (a camera card) tell nothing.
