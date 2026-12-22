# Desktop user interfaces: iced

## Every widget style is paint-stable from the first frame, whatever the status

**Applies:** iced · **Seen on:** iced_widget 0.14.2, iced_winit 0.14.0; the fallback read in iced_widget 0.14.2 · **Caught by:** a unit test that compares the style function's Disabled and Active results · **Recorded cases:** 1

In iced 0.14 a freshly built button has no status until its first `RedrawRequested`, and its
first paint asks the style function for `Status::Disabled`. A style that draws Disabled
differently from Active shows that look on the first frame of every new button. Make the
first-frame status look like the resting status; do not try to force a redraw.

```rust
// BAD: every fresh button shows this until its first redraw
Status::Disabled => Background::Color(mix(p.accent, p.bg, 0.55)),
```

```rust
use iced::widget::button::{Status, Style};
use iced::{Background, Border, Color, Theme};

/// The accent button (Slice, Send). Disabled draws exactly as Active: iced 0.14
/// paints a freshly built button with `Status::Disabled` until its first
/// `RedrawRequested`, so a faded Disabled look shows on every first frame.
pub fn act(_theme: &Theme, status: Status) -> Style {
    let accent = Color::from_rgb8(0xd9, 0x77, 0x06);
    let background = match status {
        Status::Hovered | Status::Pressed => Color { a: 0.85, ..accent },
        // Disabled == Active on purpose: it is the first-frame look.
        Status::Active | Status::Disabled => accent,
    };
    Style {
        background: Some(Background::Color(background)),
        text_color: Color::BLACK,
        border: Border::default().rounded(4),
        ..Style::default()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_first_frame_looks_like_the_second() {
        let theme = Theme::Dark;
        assert_eq!(act(&theme, Status::Disabled), act(&theme, Status::Active));
    }
}
```

## A list that follows a cursor owns its scroll offset: `on_scroll` arrives a frame late

**Applies:** iced · **Seen on:** iced_widget 0.14.2, iced 0.14.0 · **Caught by:** keys driven against a 300k-row list and a screenshot (the spike's own check); a unit test that the cursor's row is in the built window right after the key · **Recorded cases:** 1

In iced 0.14 a scrollable publishes its viewport through `on_scroll` when it handles the next
`RedrawRequested`, after that frame was drawn, and never while its content fits. A list that
builds only its visible rows from that viewport draws the old window after every keyboard
jump, and keeps its first guess at its own height when the content fits. Keep the offset and
the height in the app's state: compute the cursor's scroll in `update`, store it before `view`
runs and send it with `operation::scroll_to`; take the height from the window's `Resized`
event; let `on_scroll` refine both for the user's wheel and drags only.

```rust
use iced::widget::{operation, scrollable};
use iced::{Size, Task};

/// Fixed row height of the hand-virtualized list.
pub const ROW_H: f32 = 20.0;
/// `view` gives the scrollable `.id(LIST_ID)` and `.on_scroll(Message::Scrolled)`.
pub const LIST_ID: &str = "list";

#[derive(Debug, Clone)]
pub enum Message {
    CursorDown,
    Resized(Size),
    Scrolled(scrollable::Viewport),
}

/// A list that builds only its visible rows. The offset and the viewport height live
/// here and are set in `update`: iced 0.14 publishes a scroll the app made only at the
/// next redraw, after the frame was drawn, and never while the content fits.
pub struct List {
    pub len: usize,
    pub cursor: usize,
    pub scroll_y: f32,
    pub viewport_h: f32,
    /// Everything in the window above and below the list.
    pub chrome_h: f32,
}

impl List {
    pub fn update(&mut self, message: Message) -> Task<Message> {
        match message {
            Message::CursorDown => {
                self.cursor = (self.cursor + 1).min(self.len.saturating_sub(1));
                let y = self.follow_cursor();
                operation::scroll_to(LIST_ID, scrollable::AbsoluteOffset { x: 0.0, y })
            }
            // From the window's events: the list's height without waiting for `on_scroll`.
            Message::Resized(size) => {
                self.viewport_h = (size.height - self.chrome_h).max(ROW_H);
                Task::none()
            }
            // The user's wheel or drag: take what iced measured.
            Message::Scrolled(viewport) => {
                self.scroll_y = viewport.absolute_offset().y;
                self.viewport_h = viewport.bounds().height;
                Task::none()
            }
        }
    }

    /// The least scroll that keeps the cursor row in view, stored before `view` runs.
    fn follow_cursor(&mut self) -> f32 {
        let top = self.cursor as f32 * ROW_H;
        let bottom = top + ROW_H;
        if top < self.scroll_y {
            self.scroll_y = top;
        } else if bottom > self.scroll_y + self.viewport_h {
            self.scroll_y = bottom - self.viewport_h;
        }
        let max = (self.len as f32 * ROW_H - self.viewport_h).max(0.0);
        self.scroll_y = self.scroll_y.clamp(0.0, max);
        self.scroll_y
    }

    /// The rows `view` builds, `[first, last)`; spacers stand in for the rest.
    pub fn visible_rows(&self, overscan: usize) -> (usize, usize) {
        let first = ((self.scroll_y / ROW_H).floor().max(0.0) as usize).min(self.len);
        let count = (self.viewport_h / ROW_H).ceil() as usize + overscan;
        (first, (first + count).min(self.len))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_cursor_row_is_built_on_the_frame_it_moves() {
        let mut list =
            List { len: 300_000, cursor: 0, scroll_y: 0.0, viewport_h: 600.0, chrome_h: 60.0 };
        let _task = list.update(Message::Resized(Size::new(1000.0, 1445.0)));
        for _ in 0..100 {
            let _task = list.update(Message::CursorDown);
        }
        let (first, last) = list.visible_rows(6);
        assert!((first..last).contains(&list.cursor));
        assert_eq!(list.viewport_h, 1385.0);
    }
}
```

## Give iced a fixed theme as a value; a theme closure needs its argument typed

**Applies:** iced · **Seen on:** iced 0.14.0; reproduced here with rustc 1.99.0 · **Caught by:** the compiler · **Recorded cases:** 1

`iced::application(..).theme(|_s| Theme::Dark)` does not compile in iced 0.14: the closure's
argument is inferred for one lifetime where iced wants it for every lifetime, and rustc reports
"implementation of `Fn` is not general enough". A fixed theme is a value, `.theme(Theme::Dark)`,
because iced implements `ThemeFn` for `Theme` itself. A theme that follows state is a method
passed by path, `.theme(App::theme)`, or a closure with its argument typed, `|_s: &App|`.

```rust
// BAD: does not compile in iced 0.14 ("implementation of `Fn` is not general enough")
iced::application(App::default, App::update, App::view).theme(|_s| Theme::Dark).run()
```

```rust
use iced::widget::text;
use iced::{Element, Theme};

#[derive(Default)]
pub struct App {
    dark: bool,
}

#[derive(Debug, Clone)]
pub enum Message {}

impl App {
    fn update(&mut self, _message: Message) {}

    fn view(&self) -> Element<'_, Message> {
        text("hello").into()
    }

    /// A theme that follows state: a method, so the argument's type is spelled out.
    fn theme(&self) -> Theme {
        if self.dark { Theme::Dark } else { Theme::Light }
    }
}

/// A fixed theme is a value: iced 0.14 implements `ThemeFn` for `Theme` itself.
pub fn fixed() -> iced::Result {
    iced::application(App::default, App::update, App::view).theme(Theme::Dark).run()
}

/// A theme from state: pass the method, or a closure with a typed argument.
pub fn from_state() -> iced::Result {
    iced::application(App::default, App::update, App::view).theme(App::theme).run()
}
```
