# Terminal user interfaces: tool under the tui

## A wrapped tool may open its own UI and use $PWD

**Applies:** general · **Caught by:** a test that runs each wrapper with a scratch `cwd` and checks nothing appears elsewhere · **Recorded cases:** 3

Read each wrapped command's options for anything interactive (a pager, a file manager,
an editor, a confirmation) and switch it off explicitly. Give every subprocess call an
explicit working directory; a tool that defaults to the current directory will use
wherever the TUI was launched. Read them too for what the tool does to its input on its
own (a pager that unpacks archives): where the TUI promises the input as it is, pass
the flag that turns it off. A tool the user picks (`$PAGER`) is known by its program
name; every one the TUI promises to support is driven once on each path that hands it
data.

## A second frontend needs one controller in the core

**Applies:** general · **Caught by:** a count of same-named handler functions across frontends · **Recorded cases:** 1

If a program has, or will have, more than one frontend, the code that turns "the user
asked for X" into state changes exists once, as a type in the core that every frontend
wraps. Frontends translate input to its calls and draw its state. Put it there before
the second frontend is started; a rule in a document does not stop a copy from
compiling.
