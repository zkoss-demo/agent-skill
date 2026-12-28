# Styling a ZUL Page

Read this before writing the page's CSS, or when a class "does not work". Step 2 ([steps/2-generate-zul.md](../steps/2-generate-zul.md)) keeps the
order of preference; this file explains it.

## Order of preference, top first

1. The component's own attributes for size and layout — `hflex`, `vflex`, `width`, `height`,
   `spacing`, `valign`.
2. On ZK 11+, a Marble utility class for spacing, layout, text and colour — names only from the
   manifest Step 1 printed; see [marble-utility-classes.md](marble-utility-classes.md). A
   misremembered name styles nothing, and the page renders without complaint.
3. A prefixed page class in the page's one `<style>` block.
4. An inline `style` only for a value that exists at runtime.

## One `<style>` block, classes attached with `sclass`

Put the page's CSS in one `<style>` element near the top of the file — **not** the `<?style ?>`
processing instruction — and attach it with `sclass` on ZK components (`class` on native `n:`
elements). Name each class for what the thing *is* (`sclass="stat-card"`), and give the page's
classes a short prefix of their own so they cannot collide with ZK's `z-` classes or with another
page's CSS. Fallback native HTML elements (`<n:div>`) get their CSS in the same block.

## Why not `style` attributes

A `style` attribute is rendered onto the widget's own element, where it outranks every rule any
stylesheet can write: the page stops being themeable, CSS written later silently loses to it, and no
`:hover`, `:focus` or `@media` rule can ever reach it. Declarations pasted onto a dozen components
also drift into a dozen near-identical values, where one class is edited once and every instance
follows.

## When a class looks like it "doesn't work"

The theme is out-specifying it — `.z-button` is more specific than `.my-btn`, so the theme wins.
Qualify the selector (`.my-page button.my-btn { … }`) rather than reaching for `style`; that reach is
exactly how a page ends up inline-styled all the way down.

## Size and spacing belong to the component

`hflex`/`vflex`, `width`, `height`, `spacing` and `valign` are the component's own API and cooperate
with ZK's layout engine; recreating them in CSS is how flex layouts break. Let the component own the
box and the class own the appearance.

## The one exception: a value that only exists at runtime

A colour or width that comes from data (`style="@load('background-color:'.concat(tag.color))"`)
cannot be a static class. Keep that one declaration inline and leave the rest in the class.
Validation Layer 5 skips such data-driven styles on purpose and lists every static one.

## Button variants (ZK 11)

ZK 11's theme ships button variants as classes on the button itself — not utility classes, so the
Step 1 manifest does not list them. Measured on 11.0.0-Beta: `sclass="z-button-secondary"` (filled,
neutral), `z-button-outlined`, `z-button-text`, and colour variants `z-button-error`,
`z-button-outlined-error`, `z-button-outlined-secondary` (also `-success`, `-warning`, `-info`).
The plain button is the primary style. Give each view one plain button for its main action, make the
others `z-button-outlined` or `z-button-text`, and a destructive one `z-button-outlined-error`.
`z-button-secondary` is a dark slate fill as heavy as the primary: in the improvement loop, Back,
Cancel, Add line and week navigation written with it were read as competing with the main action.
ZK 10 and earlier have none of these classes; write your own `sclass` there.

## Theme and density (Step 1, the `density` question)

Read the project's `THEME:` and `DENSITY:` lines from `inspect-project.py`. For a data-dense page
not already `compact`, suggest:

- **ZK 11+**: the library property `org.zkoss.theme.marble.density=compact` in `zk.xml` — tighter
  controls, rows and padding without switching themes.
- **ZK 10 and earlier**: the free compact theme `iceblue_c`.

The preview applies `zk.xml`'s look-and-feel settings, so the change shows in the next render; its
`ZKXML:` line names the file it read.
