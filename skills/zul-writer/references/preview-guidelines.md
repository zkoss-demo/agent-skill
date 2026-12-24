# Preview Guidelines

Reference for `scripts/preview-zul.py` (Step 5). Read this when a preview fails, is skipped, or
renders something you did not expect, or when an output block needs more than Step 5's summary.
The judging rules — what to fix, what you cannot judge, how many rounds — stay in Step 5, [steps/5-preview-review.md](../steps/5-preview-review.md).

## How the ZK classpath is resolved

The renderer needs the project's real ZK jars. They are resolved in this order, and the `CLASSPATH:`
line in the output always says which source won:

| Order | Source | How |
|---|---|---|
| 1 | `--classpath` | Taken verbatim (os path separator: `:` on Unix, `;` on Windows). No build tool is run. |
| 2 | **The nearest build file** | Walking up from the `.zul` — or from `--project`, if given — the first directory holding a `pom.xml`, `build.gradle` or `build.gradle.kts` wins. **Maven**: `mvn dependency:build-classpath`, preferring `./mvnw`, plus `target/classes` and `src/main/resources`. **Gradle**: a generated Groovy init script (so Kotlin DSL works too), preferring `./gradlew`, which reports the resolved configurations, the `main` source set's output and resource dirs, and the war plugin's real docroot. |
| 3 | **Stock ZK** | No build file anywhere above the `.zul`, **or** the build tool failed: ZK CE resolved from `mavensync.zkoss.org` through a throwaway POM (`zkbind` pulls the whole CE stack). Needs `mvn` on `PATH`. |

**Only one build tool is ever consulted.** In a directory holding both a `pom.xml` and a
`build.gradle`, Maven wins; but a `build.gradle` in a *nearer* directory beats a `pom.xml` further up
— proximity to the `.zul` decides first, and the file name only breaks a tie. If the chosen tool
fails, the fallback is stock ZK, **not** the other tool. Use `--project` to point at the module that
should own the page, or `--classpath` to bypass the choice entirely.

**With no `pom.xml` and no `build.gradle` anywhere above the `.zul`**, resolution goes straight to
stock ZK: no build tool runs at all, and the page renders against plain ZK CE at `--zk-version`
(default in the script's `DEFAULT_ZK_VERSION`). If Maven is also missing, there is nothing left to
try and the script exits 2 with `no ZK classpath could be resolved`.

Whatever the source, the renderer is handed three kinds of entry in this order — worth knowing if you
ever pass `--classpath` by hand:

1. **Every jar, not just the ZK-named ones.** ZK's `WebManager` needs `org.slf4j.LoggerFactory` at
   bootstrap; a ZK-only classpath dies with `NoClassDefFoundError`.
2. **The compiled-output roots** (`target/classes`, `build/classes/java/main`), so a page's own
   `<zscript>`, `use="..."` or custom EL function can resolve the project's classes. Test output
   (`target/test-classes`, `build/classes/java/test`) is excluded. In the default mode ViewModels and
   Composers still do not run — that is enforced by the renderer, not by withholding the classes — and
   `--run-controllers` is what turns them on (see *Running controllers* below).
3. **Resource roots** such as `src/main/resources`, so ZK's `~./` pages resolve.

Consequence worth remembering: **a `<zscript>` naming a project class needs the project to have been
compiled.** In a freshly cloned project with no `target/classes` yet, that page fails with
`Class ... not found` until you build. That is a missing build, not bad markup.

If resolution falls through to stock ZK, the output says so (`CLASSPATH: probe (stock ZK ...)`) and a
`WARNINGS:` entry gives the reason. Treat that render with care: **project add-ons are absent**, so an
add-on component will show as unknown even though the markup is correct.

Resolved classpaths are cached under `~/.cache/zul-writer/classpath/`, keyed on the content of the
build files (including every ancestor `pom.xml`, since a parent POM governs versions). The cache
self-invalidates when a build file changes, when a cached jar disappears, when the project's
compiled-output directory appears or disappears (so the first build after a clone is picked up), and
after 7 days. Force a re-resolve with `--refresh`.

## How the render helper is resolved

`zk-preview-launcher.jar` is looked up in this order, first hit wins, and the `LAUNCHER:` line in the
output always names the winner (`1.0.3 (cache)`, `1.0.3 (env ZUL_WRITER_LAUNCHER_JAR)`, …):

| Order | Source | How |
|---|---|---|
| 1 | `--launcher-jar` | Taken as given. Nothing is downloaded. |
| 2 | `ZUL_WRITER_LAUNCHER_JAR` | Same, for when the invocation cannot be edited — offline sites, a corporate mirror, a jar you just built. |
| 3 | **The cache** | `~/.cache/zul-writer/launcher/<version>/zk-preview-launcher.jar`, re-verified against its digest on every hit. |
| 4 | **The pinned release** | Downloaded from the URL in the script's `LAUNCHER_URL` and cached at 3. |

A missing file at 1 or 2 is a skip (the path is wrong; nothing silently falls back to a download). A
**digest mismatch** is treated differently by level: at 1 and 2 the jar is used anyway and one
`LAUNCHER:` line says so — you named that file deliberately, and a jar you built yourself cannot match
the pin; it is not a defect of the page. At 4 it is fatal: nobody chose those bytes, so the partial download is deleted and never
executed.

**A version on that line is a claim the digest backs.** A jar carries no version of its own — the
manifest has none and the cache stores it under a plain name — so when the bytes are not the pinned
ones the line reads `<path> (named by --launcher-jar, not the pinned <version> build; unidentified build
sha256:<first 12 hex>)` instead of naming a release. Worth reading rather than skimming: what the `WARNINGS` asset lines mean depends on which
launcher ran, since serving files from the docroot arrived in **1.0.3**. On an older jar a missing
image is the server's limitation; from 1.0.3 it is a missing file.

`--launcher-version <ver>` rolls forward or back without editing the script. With a named jar it states that jar's version instead — the way to keep `--listeners`, the classpath file and the zk.xml status on a self-built jar, which as an unidentified build has them switched off; `ZUL_WRITER_LAUNCHER_VERSION` is its environment twin. A non-default version
has no digest pinned in the script, so it is verified against the `.sha256` published beside the
release instead, with a `WARNINGS:` entry saying so; that checksum is cached beside the jar, so later
runs re-verify offline. If the release publishes no usable checksum, the run skips rather than
executing unverified bytes.

## How the docroot and request path are derived

ZK serves a page at its production URL, not at its filesystem path, so the script picks a docroot and
requests the `.zul` *relative to it*. Rules, in order (the output's `DOCROOT:` line names the one used):

1. **WAR webapp** — nearest ancestor containing `WEB-INF/` or named `webapp`. For a Gradle war
   project, the war plugin's own `webAppDirName` is used directly.
2. **Spring Boot classpath web** — a directory named `web` directly under a resource root
   (`src/main/resources/web`), served as `/index.zul`, not `/src/main/resources/web/index.zul`.
3. **Content-root fallback** — the project root.
4. **File-parent fallback** — the `.zul`'s own directory. This is what a standalone file gets.

**This is what to check when the page renders but its `~./` resources or `<include>`s 404.**
A fallback rule in the `DOCROOT:` line is itself a hint that the project layout wasn't recognised;
`--webapp <dir>` overrides it.

**It is also what to check when an image, stylesheet or script 404s.** The render server serves the
docroot, so a missing asset means there is no file at that path *relative to the docroot the run
actually used* — usually a wrong path, sometimes a docroot the layout rules guessed. Each one gets
its own `WARNINGS` line naming the URL. A `~./` miss is a different cause with a different remedy:
it means a jar is absent from the classpath, so it is a dependency question, not an edit.

This changed with launcher **1.0.3**. Up to 1.0.2 the server served `.zul` pages and ZK classpath
resources and nothing else — a `.png`, a `.css` and a `.js` sitting inside a correctly resolved
docroot all returned 404 — so asset misses were reported as one grouped line telling the reader to
discount them. On a run pinned to an older jar (`--launcher-jar`, or a stale cache) that is still the
behaviour, and the per-URL lines would overstate the case; the digest-mismatch `WARNINGS` entry is
what tells you a non-pinned jar is in play.

The `.zul` **must** live inside the docroot. The render server rejects anything resolving outside it,
so a `../` path cannot work — hence the `outside-docroot` skip below.

### The project's `zk.xml` (the `ZKXML:` line)

From launcher 2.0.0 the preview applies the docroot's `WEB-INF/zk.xml`, but **only the settings that
change how a page looks**: theme, Marble brand and density, label locations and charsets, paging and
responsive switches, `*.mold` defaults, and `theme-uri`. Anything that names a class — a `<listener>`,
an init or a richlet — is dropped, because it would run project code. So a density or theme set in
`zk.xml` shows in the image (measured: `org.zkoss.theme.marble.density=compact` took a button from
36px to 30px), and the `ZKXML:` line says which file that was:

| `ZKXML:` says | Meaning |
|---|---|
| `<path>  (applied: …)` | its look-and-feel settings are in this render |
| `none  (no WEB-INF/zk.xml under the docroot …)` | ZK's defaults; a theme the real app sets is missing here, so do not "fix" it in the `.zul` |
| `<path>  (ignored: the launcher could not read it …)` | not well-formed; `WARNINGS` quotes the parser |
| `<path>  (not read: launcher … predates 2.0.0)` | an older pinned jar; the render uses ZK's defaults |

A single setting ZK would reject (say a `<library-property>` without a `<value>`) is dropped on its
own, with its own `WARNINGS` line, and the rest of the file still applies.

## `PREVIEW_SKIPPED:` reasons and their remedies

Exit code 2. None of these is a defect in the ZUL.

**What to do with a skip.** Report it in one line — *"Skipped the rendered preview: &lt;reason&gt;"* —
and finish normally. Never describe a screenshot you did not see, and never let a skipped preview
stand in for a passed one. If the `NEXT:` line looks fixable, spend **one** retry with `--debug`
(classpath, commands and renderer output to stderr), then report either way. A page that never
finished mounting is slow, not skipped: raise `--timeout`. The other flags (`--browser-channel`,
`--classpath`, `--webapp`, …) are paired with their reasons in the table below.

| Reason | Remedy |
|---|---|
| `no JDK 17+ found` | Install a JDK 17+, or pass `--java /path/to/jdk-17/bin/java`. The message lists the JVMs it did find. `JAVA_HOME` pointing at an older JDK is the usual cause. |
| `no ZK core jar (zk-<version>.jar) on the resolved classpath` | The project has no ZK dependency, or the resolved set is incomplete. Add ZK, or pass `--classpath`. |
| `no ZK classpath could be resolved` | Not in a Maven/Gradle project and Maven isn't available to fetch stock ZK. Install Maven, or pass `--classpath`. |
| `the .zul is not inside the resolved webapp root` | Pass `--webapp <the .zul's directory>`, or move the file under the docroot. Common when the file was just written to a scratch directory. |
| `no headless browser available` | Install Google Chrome or Microsoft Edge. ZK builds its DOM in client-side JavaScript, so a real browser is mandatory. As a last resort: `uv run --with playwright python -m playwright install chromium`. |
| `could not download the launcher jar` | Offline or proxied. Download the URL in the message to the path it names, or set `ZUL_WRITER_LAUNCHER_JAR`. |
| `does not match its pinned SHA-256` | Re-run (transient corruption). The partial file is deleted, never used. |
| `the pinned launcher release asset does not exist (HTTP 404)` | The skill's pinned launcher version is stale. Three ways out: update the skill, pass `--launcher-version <ver>` for a release that does exist, or point at a local jar with `--launcher-jar` / `ZUL_WRITER_LAUNCHER_JAR`. |
| `the render server did not start / exited before serving` | Almost always an incomplete or mismatched ZK jar set. The message includes the renderer's own output. |

## Debugging a failure

Add **`--debug`** (or set `ZUL_WRITER_DEBUG=1`). It writes to **stderr** only, so stdout stays
byte-for-byte the same contract — it is always safe to add, and it is the first thing to reach for
whenever the result was not what you expected:

- the resolved classpath, **entry by entry**, in the order the renderer receives it (jars → compiled
  output → resource roots), with the source that produced it and whether the cache was hit;
- which build file was found and where the search started;
- every helper command line (`mvn`, `gradlew`, `java -version`, `git`) with its exit code, and the
  full output of any that failed — not the three-line summary the normal report shows;
- the JVM chosen and the version banner of every candidate rejected;
- the launcher jar's path and whether it was cached, downloaded or overridden;
- the renderer's command line. A classpath over 8000 characters reaches launcher 1.0.8+ as
  `--classpath-file <temp file>` (one entry per line, deleted once the renderer is up) instead of
  inline, because Windows rejects a command line over 32767 characters;
- the renderer's **complete** stdout/stderr, rather than the 6-line tail a failure report carries;
- the docroot rule, the exact URL requested, the HTTP status, whether ZK's client engine reported
  itself mounted, and the PNG's size on disk.

Whether a page carries a ZK client engine at all is decided from the HTML the server sent — every
ZK page fetches its engine from under `/zkau/`, and the launcher's own error page does not. That
question is deliberately not put to the live page: the answer would be evaluated on the page's main
thread, and on a page busy enough to be worth previewing that thread is saturated at exactly the
moment it is asked. When the engine is present, the render waits out the whole `--timeout` budget
for it to finish mounting, and says so in `WARNINGS:` if it never does.

`PREVIEW_SKIPPED: internal error in preview-zul.py` means the script itself crashed, not that the
page is bad — a traceback is printed on stderr. Re-run with `--debug` and report both at
[zkoss/zkidea issues](https://github.com/zkoss/zkidea/issues).

## Reading a render error page

Exit code 1 means ZK itself refused the page — a genuine defect. The output carries:

- **`PHASE`** — `PARSE` (malformed markup, unknown component) or `COMPOSE` (the page parsed but failed
  while building, e.g. a `<zscript>` referencing a class the project has not compiled yet).
- **`MESSAGE`** — ZK's own exception message. Usually names the offending component or class.
- **`LOCATION`** — `in /path.zul:line:column`.
- **`SCREENSHOT`** — the error page is captured too, labelled `[ERROR PAGE — this is not your UI]`.

**An `<include>` with a bound `src` renders nothing, and that is not an error.** A constant literal
in the binding is included for real; anything else leaves `src` unset, so the section is silently
absent from the image rather than dimmed like other bindings. Nothing is logged and no error page is
produced — see *What you cannot judge* in [steps/5-preview-review.md](../steps/5-preview-review.md) before treating a missing section as a defect.

**A missing line number is not a clue worth chasing.** Component-hierarchy errors (a child not
allowed inside a given parent) are raised without position information, so `LOCATION` may carry only
the file name. Use the `MESSAGE` — it names the components involved.

## Running controllers (`--run-controllers`)

By default the renderer substitutes a no-op composer for every `apply="..."` and every
`viewModel="..."`, so no project controller ever runs. `--run-controllers` turns that off for the
run: the project's real Composers and ViewModels are constructed, the real ZK `Binder` resolves real
values, and the placeholder injector stands down completely.

**It executes arbitrary project code.** Constructors, `doAfterCompose`, `@Init` methods, whatever
they call. It is opt-in per render, never a default, and it is not what the ZK IntelliJ plugin does —
that pane stays isolated. Pass it for a page whose controller you wrote in this session; do not pass
it for code you have not read.

The mode is always reported, on success and on an error page alike:

| Line | Meaning |
|---|---|
| `CONTROLLERS: skipped (isolated)` | default. No Composer, no ViewModel. |
| `CONTROLLERS: executed` | controllers ran; every value in the image is real. |
| `CONTROLLERS: failed → isolated` | controllers were attempted and could not deliver; the isolated render was served instead, and `WARNINGS` names the cause. |

**Fail soft.** A controller that throws, cannot be loaded, or overruns its budget never destroys the
preview: the page is rendered once more with isolation on, the exit code stays **0**, the screenshot
is still written, and a `WARNINGS` entry carries the exception class, the first line of its message
and — when the stack names one — the failing project class. Treat that entry as a defect report
against the controller, not against the ZUL.

**`failed → isolated` really does mean the controller.** The renderer never guesses from the
exception type: it compares the two attempts. Only a failure that disappears when the controllers
stand down is reported as theirs. A page that is broken on its own fails both attempts, so it is
reported exactly as it is without the flag — `CONTROLLERS: skipped (isolated)`, no controller
warning, exit **1** with `PHASE`/`MESSAGE`/`LOCATION` — and the defect is in the ZUL at that
location.

**`--controller-timeout <seconds>`** (default 10) bounds a `--run-controllers` render. The budget
covers the **whole render**, not controller time alone: the renderer cannot separate a composer's
work from ZK's own first-paint work (language and component definitions, page compile), and a cold
JVM's first render is the expensive one. So a legitimately heavy page on a slow machine can time out
and degrade with nothing wrong in it — the warning always says the budget covers the whole render and
names this flag. It is ignored in the default mode, which therefore can never time out.

**Two warnings worth knowing.** If `--run-controllers` is passed and the resolved classpath carries
no compiled output roots, the run says so immediately (`no compiled classes are on the classpath`)
instead of surfacing a `ClassNotFoundException` from inside the render — build first. And if the
render helper is older than this feature, it accepts the flag, ignores it, and renders isolated; the
script detects the silence and warns, naming the launcher version, because a placeholder page judged
under the rules for real data is the worst possible outcome here.

**The placeholder matrix**, which is what the judging rules in Step 5 turn on:

| | Bound value | `model`-bound grid/listbox | `apply=` label |
|---|---|---|---|
| isolated (default) | dimmed placeholder text (`vm.customer`) | 3 dimmed placeholder rows | empty |
| `--run-controllers` | the real value | the real rows | the real value |
| `--run-controllers`, controller failed | falls back to the isolated row | " | " |

## Choosing the viewport

The default viewport is 1280x900; the `SIZE:` line in the output always says which viewport
the render actually used.

- **Match the mockup's width: `--width-from <mockup.png|jpg>`.** It reads the image's pixel width
  and divides it by the scale a high-DPI export records (PNG `pHYs`, JPEG JFIF or EXIF: 144 dpi is
  2×), so a 2880 px Retina screenshot of a 1440 px layout renders at 1440. The `SIZE:` line says
  how the width was derived. Rendering the 1280 default against a wider mockup adds differences
  that are yours, not the page's, and you will spend fix rounds on them. An image that records no
  scale is taken at its pixel width; a thumbnail far below 1024 is better replaced by `--width`,
  since a very narrow render manufactures `clipped-text` findings that the same markup does not
  produce at desktop width.
- **`--full-page` when the page flows past the fold** — long forms, stacked reports, anything meant
  to scroll. It stitches the whole scrollable page into the PNG.
- **`--height` when the page is a vertical flex shell.** A page whose root region is `vflex` is
  exactly viewport-tall by construction, so `--full-page` cannot show more of it: raise `--height`
  instead. `hflex` is a width and does not do this — an `hflex` page flows past the fold like any
  other, and there `--full-page` is the right flag. When a `--full-page` capture comes back exactly
  as tall as the viewport, the `SIZE:` line says so (`nothing below the fold`): the page is
  flex-sized or short, not truncated.

```bash
uv run ~/.claude/skills/zul-writer/scripts/preview-zul.py --width 1600 --full-page --run-controllers src/main/webapp/index.zul
```

Two things a `--full-page` capture cannot show you, so do not judge them from it:

- **How tall the image is.** `--full-page` never resizes the browsing context — Playwright stitches a
  taller PNG afterwards — so the `LAYOUT:` findings and every `hflex`/`vflex` measurement refer to the
  `SIZE:` viewport, not to the image height. See *Viewport* under *Layout findings* below.
- **Where a `position: fixed` element sits.** It is fixed to the *viewport*, and the stitched image is
  taller than the viewport, so a floating action button written `bottom: 40px` lands 40px above the
  `SIZE:` height and appears stranded in the middle of the image. The page is correct and the capture
  is not. Measured: a FAB at `bottom: 40px` in a 900-tall viewport rendered at y=798 of a 1277-tall
  PNG. Do not chase it, and do not let it be "fixed" by moving something else — check it against a
  viewport-sized render instead.

## A page with an empty state has two first paints

Anything gated on `empty vm.something` — a master-detail pane, a "no results" message, a dialog's
body — has a second layout that no first-paint render reaches, and **defects hide there
preferentially**, because that is the half nobody looks at.

This skill's own `assets/master-detail-mvvm.zul` shipped two of them. It validated clean and
rendered clean; both lived in the *selected* state. The detail pane bound
`vm.selectedItem.description`, a property its companion `MyViewModel.Item` does not have — which
does not render blank, it throws `PropertyNotFoundException` and takes the whole controller down, so
the page falls back to `CONTROLLERS: failed → isolated` and shows placeholders. And `visible` sat on
the `hflex="2"` pane itself, so the pane's width went to the master list until the first click and
was taken back on it: **measured at 1265px with nothing selected and 422px with a row selected**, a
3× snap invisible to every static layer and to the first render.

The `HIDDEN:` block names these regions for you: every component hidden at first paint, outermost
only, with its `visible` expression from the `.zul` when it has an id and `at '<selector>'` — a
locator `--click` and `--probe` accept (`$id`, or a path from the nearest ancestor with an id). An
unselected tabpanel also gets `reveal: --click '<tab selector>'`. Components that never draw
(`<style>`, `<script>`, `<timer>`) are left out. An entry the request expects to be seen is a state
this render did not reach. When that state opens client-side, `--click` reaches it (see *Clicking
and typing before the capture*); a selected row, as here, is server state: on a live render
(`CLICKS:` says `ok (server)`) click the row, otherwise it needs the second render below.

Arranging the second render costs one line in a copy of the controller: start with a row selected,
and render with `--replace` (see *Rendering with an edited copy* below), so the project's own file is
never edited and never needs putting back. Select the row with the most data behind it (`items.stream().max(...)`), not
`items.get(0)`: sample data usually starts with its smallest record, and a fixed-height list only
shows that it cuts rows off when there are enough of them. In one measured run, a page preselected
its first customer (2 payments), rendered clean, and shipped a payment list that hid the third row
of another customer's 3. Do the same for a page whose list can come back empty, a wizard past step
1, or a panel that starts collapsed. Judge the pane's
*geometry* across the two, not just its contents — `--probe` on the container reports the width, and
a width that moves between the states is the defect.

## Rendering the other states

Read this when the preview prints a `NEXT:` line, when `HIDDEN:` lists a region the request expects
to be seen, or when the page has content driven by a selection or by input validation. `NEXT:` is
printed after a render whose controllers ran (`CONTROLLERS: executed`) when a hidden or empty region
can be reached, between `EMPTY:` and `WARNINGS:`; an isolated render never prints it. It names at most
three targets, one per kind, and says how many it left out; components inside repeated rows and ones
only a server event can show are not named (on a live render, `--click` and `--type` reach those too). A detail pane gated on a selection or a "no results"
message has a second layout the first paint never reached, and defects hide there preferentially.
For each `HIDDEN:` entry the request expects to be seen, render the state that shows it:

- **Opened client-side** (a tab, popup, dropdown, collapsed groupbox or tree item): `--click` what a
  user would click — `--click '$t2'` for `<tab id="t2">`, `--click '$cb .z-combobox-button'`. Never
  `#id`. `CLICKS:` reports `ok`, `no match`, `failed`, `ok (server)` (a live render ran the handler and
  the image shows it) or `server event` (it did not run; its effect is not in the image). See
  *Clicking and typing before the capture*.
- **Produced by the server, live render** (`LAUNCHER:` 2.1.0 or later and `CONTROLLERS: executed`):
  `--click` the row or button and `--type '$filter=text'` the input a user would use; the handlers
  run and the image shows the result (`CLICKS:` says `ok (server)`). Compare the pane's *geometry*
  with the first paint, as *A page with an empty state has two first paints* above describes.
- **Produced by the server, anything else** (isolated, controllers failed, older launcher): a second
  render with a controller copy that preselects in `@Init` (`--replace`), and compare the geometry
  across the two.

After the first paint, render two more states the same way (on a live render, by clicking and
typing instead of preselecting). They are diagnosis renders, not fix rounds:

1. **The largest record** — preselect the item with the longest lists, not `items.get(0)` (usually
   the smallest); `rows-out-of-view` then reports a list that cuts rows off.
2. **One rejected input** — preset a value the page must refuse (live: `--type` it), so `clipped-text` measures whether
   its error message fits.

## Rendering with an edited copy (`--replace`)

`--replace <project file>=<edited copy>` renders the page as if the project file were the copy, and
writes nothing into the project. Repeatable. Reach for it whenever the question is "what would the
page look like if…": a fix you are about to make, or a state the sample data cannot reach (an empty
list, a long name, many rows, a row preselected).

```
uv run preview-zul.py page.zul --replace src/main/webapp/page.zul=/tmp/page-fix.zul
uv run preview-zul.py page.zul --run-controllers \
    --replace src/main/java/com/acme/OrderViewModel.java=/tmp/OrderViewModel.java
```

- **A file inside the docroot** (the page itself, an included page, a stylesheet, an image): the
  whole docroot is copied to a temporary directory with the copy in its original's place, so includes,
  relative paths and `WEB-INF/zk.xml` behave as they do for the real page. A page copied anywhere
  else cannot be served on its own: its includes fail with `Page not found`.
- **A `.java` source**: compiled with the `javac` beside the rendering JDK, against the project's
  classpath, and put first on the classpath, so it replaces the project's class even when that class
  sits in a jar. Name the copy anything; it is compiled under the original's file name. A copy that
  does not compile is a usage error (exit 3) that prints javac's message against the copy's path.
  The copy needs `--run-controllers` to run, like any controller.
- Anything else (a `.properties` file, a Kotlin source) is refused with exit 3.

The run says it is a variant: `SUMMARY:` starts with `variant render (see REPLACED)`, and a
`REPLACED:` line before `CONTROLLERS:` names each swap. `DOCROOT:` and `ZKXML:` still name the
project's own docroot. Line numbers in `LAYOUT:`, `BINDINGS:` and an error page are the copy's. The
temporary files are deleted when the run ends. In the JSON report, `replaced` lists
`{"file", "copy", "compiled"}` per swap and is `null` otherwise.

The docroot is copied whole, which takes milliseconds for an ordinary one (400 KB, 62 files: 0.03 s);
past 200 MB the `REPLACED:` line says what the copy cost.

## Disabled and empty (the `DISABLED:` and `EMPTY:` blocks)

`DISABLED:` lists disabled actions; `EMPTY:` lists grids, listboxes and trees with no rows, with
their `emptyMessage`. Neither is a defect by itself — a page waiting for a selection starts with
both. Read each line as the user's question and fix the page when the answer is no:

- **A disabled action**: can the user see, near it, what will enable it? Say it beside the button or
  in the empty message of the list that feeds it.
- **An empty list**: does its message say what to do next ("Select a customer to see payments")
  rather than claim nothing exists? A list with no `emptyMessage` shows a blank box.

## Binding check (the `BINDINGS:` block)

After the capture, the script asks the launcher (`?bindings=json`) to read the whole page with ZK's
own parser and compile every binding annotation the way the binder would. No render happens and no
Composer or ViewModel runs, so it covers what no first paint reaches: rows of a `<template>` whose
list is empty, a branch an `if` skips. It runs on every preview that rendered, in either mode.

```
BINDINGS: 3 problems (checked the whole page, templates included; ...)
  ! line 114 <decimalbox> onChange=@command: Failed to parse the expression [${\'amountChanged\'}]  [in template]
  ! line 124 <label> value=@load: @load has no value; an '=' inside the expression is read as a named argument  [in template]
  ! line 32 <combobox> selectedItem=@command: the binder ignores @command on a non-event attribute
```

| Problem | What ZK does with it | Fix |
|---|---|---|
| expression syntax | throws when the expression is first evaluated, often only when the event fires | correct the expression; a `\'` left by a scripted edit is the usual cause |
| missing value | an `=` inside the parentheses, as in `!=`, `>=` or `+=` (measured): ZK reads it as a named argument, the annotation gets no value, the page still renders, and the binder fails later with `loadExpr is null` (`==` is different: the page fails to build with `Illegal annotation`) | wrap a `+=` concatenation in its own parentheses (`@load((n += ' items'))`), write comparisons with `ne`, `ge`, `le`, `eq`, or compute the value in the ViewModel; the rules are in [steps/2-generate-zul.md](../steps/2-generate-zul.md), *MVVM binding expressions* |
| misplaced annotation | `@command`/`@global-command` on a value attribute (`selectedItem`, `value`): ignored without a word | move it to an event attribute (`onSelect`, `onChange`) |

What it does not check: that `vm.*` properties and commands exist (`--listeners` reports a command
with no handler), `<include>`d pages (preview them on their own), and errors that only show with real
data. Other headers:
- `0 problems` — every annotation compiled.
- `no MVVM annotations — nothing to check` — an MVC page; the binder is not involved.
- `skipped — launcher … cannot check bindings` — the launcher predates the endpoint; nothing was checked.
- `could not check — ZK could not parse the page: …` — ZK's parser stopped, typically on a class
  named by a processing instruction (`<?variable-resolver?>`, `<?xel-method?>`) or an unknown
  component; nothing was checked.

A binding problem never changes the exit code, and the block is absent from a render error page,
which already names what is wrong. When there are problems, `WARNINGS:` repeats their count in one
entry (`3 binding problems — fix them first; see BINDINGS:`), so output filtered to `WARN` still shows them.

## Layout findings (the `LAYOUT:` block)

After the screenshot is written, the renderer runs a DOM audit in the same browser and reports what
it measured. The block is appended between `CONTROLLERS:` and `WARNINGS:`, and it is **omitted
entirely when there is nothing to report** — so a clean page prints exactly what it printed before
the audit existed.

| Rule | Fires when | Remedy |
|---|---|---|
| `clipped-text` | an element's own text run does not fit inside **every** ancestor that clips it (`overflow: hidden` or `clip`), intersected and measured against each one's **padding box** — or its **content box** when that box has `text-overflow: ellipsis`; also an empty input whose `placeholder` is wider than its content box (`placeholder needs 311px, box is 86px`) | widen the box, allow wrapping, or shorten the text. In a grid or listbox cell, column widths alone often cannot win (each cell content box is `nowrap` with an ellipsis); let the cells wrap instead — `<grid sclass="wrap-cells">` with `.wrap-cells .z-row-content, .wrap-cells .z-listcell-content { white-space: normal; text-overflow: clip; }` (rendered on ZK 11: a 4-column label/value grid went from 2 `clipped-text` lines to 0, values on two or three lines) |
| `zero-size` | a ZK widget root measures 0 in width or height while it has text or children, and nothing inside it has a box either | a missing `height`/`vflex`, or a `width: 0` rule |
| `escapes-parent` | an element's border box exceeds its `offsetParent`'s padding box by more than 2px while that parent clips, **and something is actually rendered in the strip that gets cut** | give the parent room, or stop the child overflowing |
| `viewport-overflow` | `documentElement.scrollWidth` exceeds the viewport width; one finding for the page, naming the widest element whose right edge passes the viewport | drop the fixed width on the named element |
| `rows-out-of-view` | a grid, listbox or tree body has a fixed or limited height whose content is taller than the body (`scrollHeight` > `clientHeight`), **no scrollbar is drawn** (`offsetWidth` = `clientWidth` — Marble's scrollbars are hover-only overlays), and **one or two rows** fall outside it. The line reads `2 of 3 rows in view; no scrollbar drawn`. A longer cut is not reported: a list that loses many rows reads as scrollable, while one that loses a row or two looks complete | give the component room for its rows (`rows`, `vflex`, or a taller `height`), or make the list long enough that it plainly scrolls |
| `icon-not-rendered` | an element's `::before`/`::after` content is a single Private Use Area codepoint — an icon glyph — and the font stack resolved for that pseudo-element reaches no `@font-face` family, so the browser will draw a fallback box | move the icon class to a carrier that keeps the icon font (`iconSclass`, or a plain container), or raise the icon rule's specificity over whatever set the element's own `font-family` |
| `low-contrast` | visible text whose WCAG 2.x contrast ratio against its effective background is under 4.5:1 (3:1 for text of 24px or more, or 18.66px and bold). The colour is the computed `color` with alpha and opacity composited; the background is the ancestors' `background-color` layers composited down to an opaque one. Text over a `background-image` or gradient is skipped, not guessed; disabled controls and their labels are exempt, **readonly fields are not**; the text of a notification or error box is ZK's theme and is not measured; a native placeholder is not measured. One line per distinct colour pair, worst ratio first, up to 8 lines and then `N more colour pairs`: `#ffffff on #f4c542 \| 1.6:1 — 6 elements, e.g. span.badge-warning "Warning", …` | darken the text or lighten the background until the pair reaches the ratio (white on amber, light grey hints and faint read-only values are the usual cases) |
| `covered-content` | text or a control that a `position: sticky`, `fixed` or `absolute` box with an opaque background paints over: at sample points on the element's **visible** part (its box intersected with every clipping or scrolling ancestor, and the viewport), `elementFromPoint` answers with something inside such a box that is not the element, its ancestor or descendant, or part of the same component. The line reads `label#historyTitle \| under div#actionBar (119x17 px)` (the overlap), at most 3 covered elements per cover and then one `N more elements covered by it` line. Not reported here: popups, menus, tooltips, notifications and error boxes (`popup-covers` measures those), floating windows and the mask and window of a modal; a transparent layer; content a scroller has clipped away (a borderlayout centre scrolling above its south bar); anything scrolled out of the viewport, which cannot be hit-tested | give the content room (padding or margin equal to the bar's height, or put the bar in a region of its own so the content scrolls above it), or move the bar |
| `popup-covers` | a visible notification (`.z-notification`, from `Clients.showNotification`) or field error popup (`.z-errorbox`, from a `constraint` or `Clients.wrongValue`) whose card lies on a control (button, input, select, link, checkbox, radio) or on any text (a grid, listbox or tree cell, a total or figure in a label), at sample points of the covered part that `elementFromPoint` answers with the popup. Needs the step that raises the popup (`--run-controllers` and `--click` for a notification, `--type` for a constraint). One line per popup: `notification "Your changes have been saved." \| covers button#resetBtn "Reset" (72x36 px)`, `errorbox "Quantity must be greater than 0…" \| covers decimalbox in column "Unit Cost" of row "Front Fork" (191x24 px), …` (4 named, then `and N more`); a control in a data row is named by its column and the row's first cell. The popup's own reference is listed only when the popup lies on it (`overlap`, `at_pointer`). The audit runs about 0.8 s after the last step, so a notification with a duration of 700 ms or less is gone and is not measured (800 ms and up was, measured on ZK 10.2.1), and so is it gone from the PNG. A defect, not informational | open the popup where nothing is: `Clients.showNotification(msg, "info", ref, "start_center", 3000)` puts it to the LEFT of `ref`, which was clear on both measured pages (a Save/Reset footer; a bill-of-materials tree where the left of a numeric column is the empty end of the name column). Measured on ZK 11 for a button with its neighbour on the right and a table below: `end_*` covers the right neighbour, `after_*` the row below (and, near the viewport's bottom, the button itself, because ZK moves the popup up), `before_*` the row above, `overlap` the reference. Check by rendering, since what is clear depends on the page. `Clients.wrongValue` and `constraint` always open the error popup to the right of the input, so when a value sits there use `Clients.showNotification(msg, "error", input, "start_center", 4000)` instead, or write the message into a label of the form (inline) and keep the previous value |
| `click-blocked` | an enabled control on screen (small-target's targets: a native button, link, input, select, ARIA control, or the root of a `cursor: pointer` region) whose **centre**, the point a user clicks, `elementFromPoint` answers with an unrelated element: not the control, its descendants, its ZK widget or its label. That element need not paint: a transparent container stacked above a button takes the click as surely as a toolbar does, and the picture shows the button untouched. The line names the outermost element around the hit that does not hold the control: `div.oc-toggle \| its centre is under div.oc-children, which takes the click`; at most 3 controls per blocker, then `N more controls whose centre it lies on`. Not reported: an intentional overlay (popups, notifications, menus, a modal's mask and window: `popup-covers` and the modal own those) and a control `covered-content` already reported. Found on an org chart whose expand/collapse buttons hung half below each card (`position: absolute; bottom: -12px`) and the next level's positioned container lay on their centres. A defect | move the control clear of its neighbour, or lift it above it (`position: relative` or `absolute` with `z-index: 1`); a decorative layer that must stay on top gets `pointer-events: none` |
| `feedback-far` | text that the **last** step made appear, when the user cannot see it or it lies far from where they acted. Needs a step (`--click`, `--type`, `--select`, `--drag`), and `--run-controllers` for a handler's answer. The visible text is snapshotted just before the last step and compared once the page has settled. **A message** is a text that is new: a node that was not there, or whose text changed, of which the page now shows more than before **with every number masked**. The mask is what tells a message from a recalculated figure: `Total 344.05` becoming `Total 350.00` is the same text, `Quantity must be greater than 0.` is not on the page until it appears. A label that was hidden or empty and now says something counts. Not messages: a text equal to one the steps typed or chose; text in a table, list or tree row, in a button, tab, menu item or other control, in a window title or caption, in a floating popup (notifications and error boxes are `popup-covers`'), or in a window the step opened; and **more than 3** new texts at once (a tab, a dialog or a drill-down is a new screen). The *target* is the control clicked or typed into, the dropdown chosen from, or the node a drag was dropped on. Two lines are possible. **Out of view:** `label "Submitted" \| not visible: 234 px above the viewport, after acting on button[label="Submit for approval"] (step 1: --click)` (no part of the text is visible: past a viewport edge, or `scrolled out of its container`; measured at the scroll position the step left, which is where the user is). **Far:** `label "Qty must be greater than 0." \| appeared 304 px left of and 8 px below button#addBtn "Add component" (step 4: --click)` (in view, but the gap between the text and the target is over **200 px** on the larger axis; both gaps are named, the larger first). When the step removed or hid its target (a dialog's Save that closed), only the out-of-view line is possible. **200 px is a measured choice:** text that belongs to the action sat 14 px (an error beside Submit), 27 px (a tab panel's first line) and 109 px (a left-aligned line under a tab further right) from the target; the texts judges called far sat 304 px and 307 px away (a bill-of-materials error at the page top, an Add-form error under the Name field); all 17 showcase renders with a step stayed under 200. **Out of view is a defect** (`--fail-on-layout` exits 4): geometry alone decides it and the user cannot read the answer. **Far is informational** (exit 0): a page-level status line is sometimes the right place, so it is a prompt to look. It measures distance from what the step touched, not from the field the message is about, so a message beside the Submit button about a field far above it is not caught: read the picture for that | put the answer where the user acted: an inline label beside or under the control or field, in the same form row or card, or `Clients.showNotification(msg, "info", ref, "start_center", ms)` anchored to it. When the page can be taller than the viewport, never put the only confirmation at the top; a page-level message belongs in a region that stays in view (a `north` or `south` of a `borderlayout`) |
| `below-fold` | **informational.** A titled section that the first screen does not show: a ZK `panel`, `groupbox` or `window` with a caption or title, or a heading (an `h1`–`h6`, or an element whose own, non-`z-` style class has a `title`, `heading` or `section` word in it, e.g. `ap-section`, `sh-card-title`; a heading's body is the siblings after it up to the next heading). Its title is less than half visible, **or** less than half of its body and under 160px of it is. Visible means inside the viewport **and** inside every ancestor that clips or scrolls (a borderlayout `<center autoscroll="true">` counts), at scroll position 0. The line reads `heading "Workflow history" \| 36 of 378 px visible (scroll container center.z-center-body)`; `groupbox "Audit trail" \| 0 of 257 px visible, title not visible (below the viewport)`; at most 8 lines and then `N more sections below the first screen`. Not reported under `--full-page` (the picture then shows the whole page), for headings inside table rows, for a long section whose first screen is plenty, or for anything hidden or popup-like. **A prompt, not a defect:** a long form legitimately runs below the fold. Decide whether the section is key content; `--fail-on-layout` ignores it. **The same rule reports a main action below the first screen:** an enabled, visible `button` with a coloured fill (flat-buttons' test) that is less than half visible (inside the viewport and every clipping or scrolling ancestor), when **no** such button is on the first screen. The line reads `button "Send reply" \| main action not visible on the first screen (starts 120 px below the viewport)`, or `... below scroll container <locator>`; at most 3, then `N more main actions below the first screen`. Not reported: buttons in a repeated row (`tr`, `li`, `.z-row`, `.z-listitem`), in a popup or floating window, or a page that already shows a filled button (a help or chat button further down is a long page, not a hidden action; measured on the showcase, that was the only hit). Not reported under `--full-page`. **A main action the fold cuts through is a defect** (same rule; `--fail-on-layout` fails on it): a filled button that is partly inside the viewport (or its scroll container) and whose bottom is cut off, however much of it shows. The line reads `button "Send reply" \| main action cut by the fold: 18 of 36 px visible`, with `(scroll container <locator>)` appended when a scroll container, not the viewport, cuts it. Like the rest it is reported only when no other such button is wholly on screen. Measured on the showcase pages at 1366x768, 1280x720 and 1440x900 it did not fire | if it is key, move it up, shrink what sits above it, or give its scroll container more height (`vflex`, a taller region); if it is secondary, leave it. A main action belongs on the first screen: put the button where the form ends in view, or pin it in a footer (`south` of a `borderlayout`) |
| `cut-rows` | a scroll container (a grid, listbox or tree body, or any element with `overflow` auto, scroll or hidden) whose repeated rows run past its bottom edge while **no scrollbar is drawn** (`offsetWidth` = `clientWidth`; the first paint of a Marble page never draws one): the last visible row is cut part-way, or whole rows are hidden. Rows of a plain element are its 3 or more visible children that share a tag and class and stack top to bottom (one wrapper level is looked through). The line reads `4 of 8 rows visible, row 5 cut at 25%` (the share of the next row that shows; no `row N` part when the cut falls between rows). Only a cut that leaves at least half the rows visible is reported: a list that mostly lies below the edge plainly scrolls. A cut of 1–2 rows in a grid, listbox or tree body is `rows-out-of-view`'s and is not repeated here. A sliver of the next row is the symptom, not a cue | give the container room for its rows (`rows`, `vflex`, a taller `height`), end the visible area on a row boundary, or add a cue the picture shows: a count (`Showing 4 of 8`) or a paging component |
| `small-target` | an interactive control whose click area is under 24x24 CSS px (WCAG 2.5.8). A control is a native `button`, link, input, select, ARIA button/checkbox/radio/switch/tab/menuitem, or the root of a `cursor: pointer` region (how ZK and a stylesheet mark a clickable span or icon). A checkbox or radio is measured **with its label**. Not reported: a link, label or tab made of text (a line of text, sized by its line height; a text `button` or input is still measured), disabled controls, hidden ones, anything inside a larger `cursor: pointer` region (an icon in a clickable row answers the same click), and a control nested in another (measured as the outer one). The spacing exception of the standard is not applied. The line reads `button#closeIcon \| 18x24 px click area (minimum 24x24)`. Stock ZK icons are measured like any other: a closable tab's close icon (18px) and the `detail` arrow (16px) are reported. A notification's or error box's own close button is not (that popup is `popup-covers`' question) | enlarge the hit area to 24px (`padding`, `min-width`/`min-height`, or `width`/`height` on the control), keep the icon as is; for a label-less checkbox add a `label` |
| `flat-buttons` | **informational.** Two or more buttons of one group that render with the same coloured fill: same opaque `background-color` and same text `color`, the fill neither near-white, near-grey nor near-black. A group is the buttons that share a parent component (an `hlayout`, `div`, toolbar or footer), so ZK's per-child wrappers do not split it. Icon-only buttons (equal in weight on purpose), disabled and hidden ones, and transparent, white or grey buttons (the secondary look) are skipped. The line reads `hlayout#nav \| 3 buttons look alike (background #0093f9, text #ffffff): "Back", "Next", "Activate line"`. A plain ZK button *is* the primary style, so a group with no main action (week navigation, Expand/Collapse) still needs the variant. **A prompt, not a defect:** equal-weight actions are sometimes right; `--fail-on-layout` ignores it | keep one primary action filled and give the rest a ZK 11 variant: `sclass="z-button-outlined"` or `z-button-text` (not `z-button-secondary`, a dark fill as heavy as the primary); a destructive one `z-button-outlined-error` (see `styling.md`) |
| `cell-ellipsis` | an element with computed `overflow: hidden` and `text-overflow: ellipsis` (ZK 11's `.z-row-content`, `.z-listcell-content`, `.z-column-content`) has an inline-level child (a textbox, decimalbox, button) whose right edge is past the cell's **content** box while still inside its padding. Chrome then paints "…" in the padding beside the child, though no pixel of the child is cut; `escapes-parent` (padding box, 2px tolerance) and `clipped-text` (own text) never see it. Typically hflex rounding: measured on a journal-entry grid, 0.3-0.4px on every input and 10.6px on every Remove button. A child that reaches the padding edge hides the glyph under the clip and is not reported, nor is a block child or a child `clipped-text` already reported. The line names the child and the overshoot: `decimalbox.z-decimalbox \| crosses its cell's content box by 0.4px, so Chrome draws "…" beside it; ...` | `style="max-width:100%"` on the child, or make it narrower than the cell. Measured: both removed every glyph; `style="text-overflow:clip"` on the `row` or `grid` did nothing (the property is not inherited), only a stylesheet rule on the cell class (`.z-row-content { text-overflow: clip }`) worked |
| `empty-fill` | **informational.** A framed box (a visible border, or a fill that differs from its parent's and is narrower than the window) whose content ends far above its bottom edge: at least 120px **and** 25% of the box height empty, e.g. a tab panel sized for 15 rows holding 4. Content is text, a form control, image or canvas, a table row, or a painted box with nothing in it. Only the outermost such box is reported (the `tabbox`, its panel and the grid in it share one empty strip). Not reported: a box that shows an empty-model message (`EMPTY:` covers it), the borderlayout regions and the page background (a page shorter than the screen is normal), table cells (a row's tallest cell sets their height), a box with no content at all, and a box whose rows scroll past its bottom. Measured: both I04 customer-page deliveries report 129 to 373 px in every tab at 1366x768 and 1280x900; of the 9 showcase pages 8 are silent and the kanban board reports its lanes' `min-height: 720px` (a lane meant to be a tall drop target, so a prompt and not a defect); the 38 showcase fixtures are silent. The line reads `tabbox#invoices \| content ends 210 px above the bottom of a 420 px box; ...`. A prompt: `--fail-on-layout` ignores it | drop the `height` (or `vflex="1"` that fills a tall parent) so the box sizes to its content, or `vflex="min"`; for a list meant to show N rows use `rows="N"`. Keep it only when the empty area is intended (a drop target, a fixed canvas) |
| `literal-rows-discarded` | a mesh component spells rows out in the markup while a model supplies its rows — either a `model` attribute in the same file, or a `setModel()` the render proves ran | delete the literal `<listitem>`/`<row>`/`<treeitem>` elements |

**`literal-rows-discarded` is the one rule that reads the `.zul` as well as the DOM**, because the
defect is something the page does *not* contain. Setting a model discards the rows written in the
markup — measured on ZK 10.3 across a listbox and a grid, under a bound model and under a Composer's
`setModel()`, with a full model and with an empty one: four configurations, four times the literal
rows were gone, `STATUS: ok` and not one warning. The page therefore renders correctly while its
source keeps rows that display nothing, and no reading of the PNG can find that.

Two detectors, because the two halves leave different evidence. The **`model` attribute** beside
literal rows is self-contained and exact, so it fires under isolation too — the defect is in the
source either way. A Composer's **`setModel()`** lives in a `.java` file this script never opens, so
that half is inferred from the render: the component is in the DOM and not one of its literal
strings reached the page. It additionally requires the component to have an `id`, which is not a
hedge — `setModel()` reaches the component through `@Wire`, and `@Wire` matches the ZUL id.

Three things legitimately keep a literal row off the page, and each was measured before the guards
were written: `mold="paging"` renders only the first `pageSize` rows, a collapsed tree node hides
its children, and an unselected `<tabpanel>` contributes nothing to the DOM at all. The first two
always leave at least one literal on the page (page 1; the collapsed node's own row), so **any
literal present** suppresses the finding; the third is caught by requiring the component to be in
the DOM. A long scrolling list is not a fourth case — ZK has no render-on-demand without a model, so
60 literal rows in a 120px box all reach the DOM.

**`icon-not-rendered` is a one-word markup fix**, and it was misdiagnosed three separate ways in an
evaluation before it was measured — trust the finding over a theory about webfonts. *Icons* in
`ui-to-component-mapping.md` says which carrier to move the class to.

**Every clipper, not just the nearest one.** A text run is visible inside the *intersection* of
the ancestors that clip it, so a roomy `overflow: hidden` box nested inside a narrow one does not
make its text safe — measuring only the innermost one reported plainly cut text as fitting. Each
clipper applies per axis, because `overflow-x: hidden; overflow-y: auto` is a real combination —
ZK's own mesh bodies are built that way — and clipping vertically where the browser actually
scrolls would put a finding on every data table.

The padding box is the measurement that matters: `overflow: hidden` clips there, not at the content
box, so text may spill out of the content box into the padding and still be perfectly visible. ZK's
own `div.z-listheader-content` is 60px wide with 16px of padding either side — comparing a 38px
header label against its 28px content box reports a truncation that a reader can plainly see is not
there.

The one exception is a box with `text-overflow: ellipsis`: it elides its own lines at the content
edge, so that is where its text is cut. ZK 11 headers are built that way — `"Line No."` in a 70px
grid column draws as `Lin...` — while the ZK 10 header above has no ellipsis and draws in full.

**Locators.** Every finding is resolved back to the ZK widget that *owns* the node, through
`zk.Widget.$()`, because the node carrying the text is often ZK's own chrome. The locator is the ZUL
id when the author wrote one (`label#breadcrumbCurrent`), otherwise the widget plus the first
distinguishing attribute (`a[label="Settings"]`, `label[value="GovPortal"]`,
`textbox[placeholder="Search applications..."]`), otherwise the widget plus a style class,
preferring an author class (`grid.gp-wide`) but falling back to ZK's own theme class when the node
carries nothing else (`div.z-div`). That last form is the weakest one the audit prints — it still
names the widget type, and for `escapes-parent` the line also names the clipping parent. A generated ZK uuid is never printed: a locator reading `label#pQr51` names
nothing anyone can search for, so the id is used only when it differs from the uuid.

**What the audit deliberately does not flag.**

- **`overflow: auto` and `overflow: scroll` regions.** A scrollable region reaches its content, so it
  is not a layout defect — and ZK's Grid, Listbox and Tree bodies are `overflow: auto`, so treating
  them as clippers would report every row of every data table. The cost is that a page which clips
  through `auto` on an axis that cannot actually scroll goes unreported: the audit under-reports
  rather than over-reports, deliberately.
- **A box edge with nothing rendered behind it.** `escapes-parent` needs the clipped strip to
  contain something: the element's own background or border, its own text, or a descendant that
  paints. A box sized `height: 100%` with vertical padding under `content-box` overflows its
  parent by exactly that padding forever — the figure is identical at every parent height, growing
  the parent never changes it, and nothing is lost on screen. Reporting it costs a fix round and
  buys nothing.
- **Overlapping widgets.** Dropped for v1 — the rule was too noisy to be worth an agent's attention.
- **ZK chrome that legitimately measures nothing.** Only widget *roots* can raise `zero-size`, and
  only when nothing inside them has a box: a ZK borderlayout region root is a class-less wrapper at
  1270x0 whose visible child is 1270x60, and `div.z-hlayout-inner` measures 0x0 around an empty
  label. Both render correctly, so neither is reported.

**Viewport.** Findings are measured against the viewport on the `SIZE:` line — 1280x900 by default —
including under `--full-page`, because a full-page capture stitches the image without ever resizing
the browsing context. What `--full-page` does *not* change is which findings appear: the audit
queries the whole document either way, so it reports things below the captured fold in both modes.
That is the point of it, and it means a finding can name something the PNG does not show. A page
whose root region is `vflex` is therefore exactly viewport-tall in both modes, and `--height` — not
`--full-page` — is what reveals more of it. `hflex` sizes a width and has no such effect: an
`hflex`-only root page flows to its content height and stitches normally.

**Caps.** At most 25 findings are printed, deduped by `(rule, locator)` so one defect is one line;
when there are more, a final `  ... and N more` line accounts for the rest. The count on the
`LAYOUT:` header is always the true total.

**`--fail-on-layout`** makes a run with any finding exit **4** (except `below-fold` (but a main action cut by the fold is a defect), `flat-buttons`, `empty-fill` and a far `feedback-far`, which are only prompts; `cell-ellipsis` and an out-of-view `feedback-far` are defects) instead of 0, for CI. It changes
nothing else: the same findings are reported without it, and `STATUS: ok` still prints with it — exit
1 stays reserved for a real defect in the .zul.

## Collapsible state (the `STATE:` block)

An enumeration, not an audit. `LAYOUT:` reports what the browser measured as wrong; this block
reports something no measurement can rule on — whether a component that rendered collapsed was
*meant* to. That answer lives in the mockup, so the block's job is to make the comparison cheap:

```
STATE: 3 collapsible (1 open, 2 closed)
  - open   | groupbox#gbFilters
  - closed | groupbox[title="Advanced"]
  - closed | treeitem#tiSettings
```

**Scope: `groupbox`, `nav`, `detail`, `treeitem`.** These four hide content while the page is
still doing exactly what it was told, and a wrong `open` on any of them survives a screenshot
review because the reviewer would have to notice something absent. An unselected tab, a paged
grid and a scrolled region hide content too, but as part of their function, so they are out —
the block's value is being short enough to read line by line.

**A `treeitem` is listed only when it has children.** A leaf cannot collapse.

**State is read from the ZK widget, not the DOM.** The four mark themselves four different ways
— measured on `preview-fixtures/collapsible-state.zul` against ZK 10.3:

| Component | DOM marker |
|---|---|
| `groupbox` | `z-groupbox-collapsed` on the root when **closed**; nothing when open |
| `nav` | `z-nav-open` when **open**; nothing when closed |
| `detail` | `z-detail-open` on `.z-detail-outer`, which is not the widget root |
| `treeitem` | `z-tree-open` / `z-tree-close` on the toggle **icon**, not on the item |

One widget property replaces four conventions, and a theme can restyle a class but not rename a
property. The block walks the widget tree, not the DOM, so it reaches every `treeitem` itself
(in the DOM an item shares its `<tr>` with its `Treerow`).

**Components the image does not show are listed too.** A groupbox inside a closed groupbox, a
`visible="false"` div or an unselected tab, and a treeitem inside a closed branch, each appear with
the state they will open in. With Enterprise Edition those have no DOM at first paint (client
render on demand), so reading the DOM listed fewer components on EE than on CE; reading widgets
lists the same ones on both.

**Read it against the design, one line at a time.** This is the whole reason the block exists.
Judging collapse by eye means noticing something that is *not on the screen*, which is the check
that gets skipped — an evaluation run shipped a sidebar tree fully expanded against a mockup that
showed it collapsed, and said nothing. Two short lists are comparable in a way a screenshot and a
memory are not. A difference is a real defect and the fix is the `open` attribute; if neither the
design nor the request says which state a component should be in, leave it alone and say so — an
`open` nobody asked about is not yours to change.

**Omitted entirely when the page has nothing collapsible**, on the same rule as `LAYOUT:`.
Caps match too: 20 items printed, 200 collected, and a `  ... and N more` line whenever the
header's total exceeds what was shown.

## Console and client-error warnings

Two browser-side channels feed the existing `WARNINGS:` block. Neither adds a block and neither
changes the exit code — console findings are advisory, exactly like the 404 entries beside them.

| Entry | Source | Captured how |
|---|---|---|
| `console error: <text>` | the page's own JavaScript at `console.error` | `page.on("console")`, level `error` |
| `console warning: <text>` | the same at `console.warn` | `page.on("console")`, level `warning` |
| `ZK client error: <text>` | ZK's client engine — `zk.error()` | a DOM read of the on-page error box, after the screenshot |

**A `ZK client error:` entry is the one to take seriously.** It is the only signal that the page the
server rendered did not actually come up in the browser, and it is invisible in the exit code. One
naming an unknown widget or a failed mount usually means an add-on jar's CLIENT-side JS package is
absent even though the server-side class resolved — which is why the page parsed and then came up
wrong. Check the 404 entries and the classpath, and ask the user about the dependency.

ZK's error box is a real element appended to the page — a pale red panel headed `N Errors`,
top-centre, with a reload and a close icon — so it usually appears **in the PNG**. An unexplained
red panel in the image is this same finding, not markup to fix. Its own `N` counts every raised
message, while the `WARNINGS` entries are deduped, so the two numbers legitimately differ when one
complaint repeats.

**Only `error` and `warning` are collected.** `log`, `info`, `debug` and `trace` never reach stdout.
`--debug` dumps *every* level to stderr, with the originating URL and line, including the levels
this block filters out — stdout's contract is identical with and without it.

**What is dropped, and why.** A console entry whose text starts with `Failed to load resource:` is
discarded. Those come from Chromium's network stack rather than from page JavaScript, and every page
emits at least one: a 404 for `/favicon.ico`, which the launcher does not serve. Their text carries
no URL at all — the URL is only in the message's `location` — so they would read as an unattributable
finding on every clean page. The asset failures that matter, ZK's own `/zkau/web/` resources, are
reported separately by the `page.on("response")` handler with the real URL and the classpath advice.
The cost is deliberate under-reporting in one place: a page whose own JS logs a message beginning
with that exact string is dropped too. Every real 404 still gets its own entry naming the URL, from
the response handler: `ZK resource not served` for a `/zkau/web/` (`~./`) classpath miss — a jar is
missing, so ask the user about the dependency — and `page asset not found` for a file the docroot
does not have, which is a real miss: check the path first and the `DOCROOT:` line second, since a
guessed docroot makes correct paths look wrong.

`console warning:` entries are not all noise: ZK's client engine does emit a few real ones (an
unloaded locale, an unexpectedly large AU batch).

**Why ZK's complaints need a DOM read.** ZK 10.3's client engine does not use the console.
`zk.error()` passes the message to `zk.debugLog` — which only reaches the console when `zk.debugJS`
is on — and then to `zk.errorPush` → `zk._Erbx`, which appends a box to `document.body`
(`zk-10.3.0.1-Eval.jar`, `web/js/zk/index.src.js:35803-35816` and `:36487-36500`). A `page.on(
"console")` subscription therefore sees *nothing* of "Unknown widget: …", "Failed to mount: …" or a
missing mold. So the script reads `div.z-error > .messagecontent > .messages` after the screenshot:
its direct text nodes are the first message and each element child is one more, which is how
`_Erbx.push` builds it. This is a read of ZK-internal markup with no API contract behind it — a
future ZK that renames the box breaks the capture **silently**, because the read is
exception-suppressed so that a bug in it can never fail a good render. Treat it as best-effort.

**Caps and dedupe.** Each channel prints at most 10 entries, deduped — console by `(level, text)`,
client errors by text — and when there are more, a final `  ... and N more …` line accounts for the
rest rather than truncating silently. Every entry is one line: the first line only, snipped at 200
characters with a trailing `…`, because a console message is frequently one enormous serialized
object.

**Limits.** The window closes just after the screenshot: a `zk.error` raised by a later AU response,
or a console message emitted after the last Playwright wait, is never delivered, so an empty block is
not proof of a clean session. A box the page dismissed itself is invisible. `zk.debugJS` stack traces
are not captured. And the error box is a real visible overlay, so on a page that raises a client
error it may show up in the PNG — possibly mid-animation, since `animations="disabled"` applies to
the screenshot and not to a jQuery `slideDown` already in flight.

## Probing the rendered DOM (`--probe`, `--dump-dom`)

`LAYOUT:` answers *is this element the wrong size*. `--probe` answers *why* — and it is the only
channel that can, because a screenshot cannot be interrogated and the served response is not the
page. ZK sends a `zkmx([...])` bootstrap that restates the `.zul`; the class names, fonts and boxes
are all built afterwards by the client engine. Reading the served HTML tells you what you already
wrote.

`--probe '<css-selector>'` reports each match as the browser built it. A component with a ZUL id is
written `$id`, optionally followed by CSS inside it (`$cb .z-combobox-button`) — the same spelling as
`--click`, because ZK's DOM ids are generated uuids and `#id` never matches; a `LAYOUT:` locator
such as `label#total` is therefore probed as `$total`, and a `#id` selector that matches nothing
prints that spelling under its `0 matches` line. Repeatable; capped at 10
elements per selector and 200 characters of the opening tag, with an `... and N more` tail — the
same truncation idiom `LAYOUT:` and `WARNINGS:` use.

```
PROBE: 2 selectors, 4 matches
  [class*="z-icon-bell"]  —  4 matches
    - <span id="mSAA1" class="z-icon-bell z-label">
      box 8x18 @ (25,20) | display inline-block | position static | overflow visible
      font-family "Helvetica Neue", Helvetica, Arial, sans-serif | color rgb(0, 0, 0) | background-color rgba(0, 0, 0, 0)
      width 8px | height 18px | flex 0 1 auto
      ::before content "\uf0f3" | ::before font-family "Helvetica Neue", Helvetica, Arial, sans-serif
    - <span id="mSAA2" class="z-icon-bell z-span">
      box 14x16 @ (25,39) | display inline-block | position static | overflow visible
      font-family ZK85Icons, FontAwesome | color rgb(0, 0, 0) | background-color rgba(0, 0, 0, 0)
      width 14px | height 16px | flex 0 1 auto
      ::before content "\uf0f3" | ::before font-family ZK85Icons, FontAwesome
  .nothing-here  —  0 matches
```

Read that pair: **both elements request the same glyph and only one has a font that can draw it.**
That is the whole diagnosis, and it is not visible in markup alone — which is why the block carries
computed styles and not just the tag.

**The style set is fixed** (`display`, `position`, `overflow`, `font-family`, `color`,
`background-color`, `width`, `height`, `flex`, and `::before` `content` / `font-family`), chosen
from the defects that actually occur: icon tofu, flat-grey leftover flex space, `hflex="min"`
under-measuring, clipped text. `::before` is reported only when there is one — `content: none` is
every ordinary element, and printing it everywhere would bury the line it exists for. The glyph is
escaped (`\uf0f3`) because a private-use codepoint printed raw is invisible in a terminal, which
would make "the glyph *was* requested" read as proof that it was not.

Three properties worth knowing:

- **Both blocks are omitted unless their flag is passed.** A run without them prints exactly what it
  printed before they existed, byte for byte, on every exit code.
- **A selector matching nothing still gets its line.** `0 matches` is an answer — the component is
  not in the DOM at all — and silence is not. A malformed selector prints its reason and costs the
  run nothing: exit code, PNG and every other block are unaffected.
- **On an error page the probe is skipped and says so**, and `--dump-dom` writes the file but labels
  the `DOM:` line `[ERROR PAGE — this is not your UI]`, exactly as `SCREENSHOT:` does. That markup
  is the launcher's, not yours.

`--dump-dom` writes the whole post-mount DOM beside the PNG — its path with a `.dom.html` suffix —
and names it on a `DOM:` line beside `SCREENSHOT:`. It takes **no** value; use `--out` to place the
pair. (An optional value was tried and reverted: `--dump-dom page.zul` is how anyone would type it,
and argparse hands the `.zul` to the flag, killing the run at exit 3.) Reach for it when you do
not yet know what to probe, then grep the file. It is a file rather than a block on purpose:
measured, a typical generated page is ~24 KB of DOM but a 200-row grid is **231 KB**, and data
tables are exactly what this skill generates.

## Clicking and typing before the capture (`--click`, `--type`, `--select`, `--drag`)

`--click '<selector>'` clicks the first element matching the selector after ZK has mounted and
before the image is taken. `--type '<selector>=<text>'` fills an input with the text and leaves it
(Tab), so `onChange` fires: use it for the states that come from input, such as a filter text or a
value the page must reject. `--select '<selector>=<item label>'` chooses an item from a dropdown and
`--drag '<source>=><target>'` drags one node onto another (both below). All four are repeatable and
share one order, the one on the command line; the image and every block after `CLICKS:` (`LAYOUT:`, `STATE:`, `HIDDEN:`, `PROBE:`) describe the
page after them.

**Locators.** ZK gives every widget a generated uuid as its DOM id, so the id written in the `.zul`
is not in the DOM and `#t2` matches nothing, and a component name such as `radio` or an attribute
such as `label` is not in the DOM either. Write a locator the way you think about the `.zul`; the
first row that fits is used:

| Write | Meaning | Example |
|---|---|---|
| `$id` | the widget whose ZUL id is `id` | `$go` |
| `$id <selector>` | a selector inside that widget; `>`, `+` and `~` may follow the id | `$cb .z-combobox-button`, `$queueRows > row:nth-child(2) button` |
| `text=Words` | the visible control whose own text or label reads that: an exact reading before a partial one (ignoring case), a button or link before a label. For `--type` and `--select`, the form control that label names (below) | `text=Escalated`, `text=Save`, `--select 'text=Status=Resolved'` |
| `@name[prop="x"]` | ZK's own selector over the widget tree: ZUL component names and their properties, with the usual `:nth-child()` and combinators | `@radio[label="Escalated"]` |
| any selector | plain CSS against the rendered DOM; if it matches nothing, the same selector is read with its type names as ZUL components, so `radio[label="Escalated"]` works without the `@` | `checkbox[label="Set up accounts and email"]` |

**Reaching a state.** One step each, with the locators writers use (steps run in order; on a live
render each reaches the controller):

| To reach | Write |
|---|---|
| a tab, a popup's opener, a collapsed caption | `--click 'text=History'` |
| an item of a dropdown (`combobox`, `bandbox`, `selectbox`, `listbox mold="select"`) | `--select '$assignee=Alice Wong'`, or by its label: `--select 'text=Assignee=Alice Wong'` |
| text typed into a filter, a value the page must reject | `--type '$filter=urgent'`, or by its label: `--type 'text=Filter=urgent'` (a `readonly` input cannot be typed into: use `--select`) |
| the value committed, as a user leaves the field | `--type '$amount=100'` (it presses Tab, so `onChange` fires) |
| a submitted form | `--type '$name=Ann' --click 'text=Save'` |
| a card moved to another column | `--drag 'text=SD-1001=>text=In Progress'` (a droppable header or body, `$id` or text) |

Combine them in the order a user would: `--select '$assignee=Alice Wong' --drag
'text=SD-1001=>text=In Progress'` renders the board filtered, after one card moved. Check the
*filtered* page, not only the first paint: a header count that ignores the filter shows only there.

**`--select` chooses like a user.** A native `<select>` (`selectbox`, `listbox mold="select"`)
takes the option by its label; any other dropdown (`combobox`, `bandbox`) is opened with a click and
the popup item reading that label (exact text) is clicked. Measured on launcher 2.1.0, ZK 10.3.0.1,
live render: a `readonly` combobox, a selectbox, a `listbox mold="select"` and a bandbox whose
`onSelect` ran an `@command` each changed the echo label (`ok (server)`); an item the dropdown
lacks is `failed ... the dropdown has no item reading 'X' -- it offers: ...`. What `--click` and
`--type` alone do: `--click '$assignee'` then `--click 'text=Alice Wong'` also works for a combobox
and a bandbox (two steps); an editable combobox takes `--type '$cb input=Alice Wong'` when the text
is exactly an item's label (anything else only autocompletes and sends nothing); a native
`<select>` takes neither, since its options are not elements a click can reach, and a readonly
input cannot be filled. The chosen item is read back like a typed value (`value changed` when the
field no longer shows it); a bandbox's input does not show the choice, so it is not compared.

**`--drag` presses, moves and releases.** It scrolls both nodes into view, presses the mouse on
the centre of the source, moves to the centre of the target in 12 steps and releases, which is what
ZK's `draggable="x"` / `droppable="x"` (the same value on both) and `onDrop` react to. Separator
`=>`: split at the first one outside `[...]` and quotes, so selectors keep their `=` (`text=SD-1`)
and `>` combinators; write `=>` only between the two locators. Measured live: a card dropped on a
`droppable` div ran `onDrop` in the composer, and a MVVM board's `@command('drop')` moved a card to
another column (`ok (server)`, the image showed it). Source and target must both be on screen after
scrolling; a miss names which of the two matched nothing. Rows read `drag <source> => <target>`;
the JSON row carries `target`.

A click on a checkbox or radio lands on its label, as a user's does. `--type` takes the same locators
and must reach the `<input>` itself: `$name` for a textbox, `$cb input` for a combobox, or the label
(next paragraph). It splits at the first `=` outside `[...]` and quotes, so the text may contain `=`
(`--type '$q=a=b'` types `a=b`) and a selector keeps its own (`input[name=q]=x`). The one exception is
the prefix of a `text=` locator, whose `=` is part of the locator: `--select 'text=Status=Resolved'`
is the locator `text=Status` and the item `Resolved`, and `--type 'text=Notes=a=b'` types `a=b` into
the field of "Notes". A label that itself contains `=` cannot be written as `text=`: use `$id` or CSS.

**`--type` and `--select` can name a field by its label.** Users name a field by what they read
beside it, and a form's controls often have no id. When the locator of a `--type` or `--select`
lands on something that is not a form control (a label, a heading, a cell: `text=Status` finds the
words "Status", `$statusLabel` finds a label), the step acts on the control that text names:

1. the element the label's HTML `for` attribute points at, if it has one;
2. otherwise the first form control **after the label in its parent**, widening to the
   grandparent and so on until one is found: the next control in the same row, else the first one
   below it in the same container. (A label with no control after it in its row can therefore
   name the first control of the row below; a label of a read-only value is better not used.)

A form control is a `textbox`, `intbox`, `decimalbox`, `doublebox`, `longbox`, `datebox`, `timebox`,
`spinner`, `doublespinner`, `combobox`, `bandbox`, `chosenbox`, `selectbox`, a `listbox
mold="select"`, or a plain HTML input, select or textarea (not a checkbox, radio or button). A
`--type` acts on the text input inside the control, a `--select` on the dropdown itself. If the
control the label names is the wrong kind for the step (`--type` on a `readonly` combobox) the step
fails like any step on that control; it does not move on to the next field. When several elements
read the same words, the first that names a control is used. A locator that already lands on a
control (`$statusBox`, `$cb input`) is used as it is.

Measured on ZK 10.2.1, launcher 2.1.0: these used to fail and now click the control meant.
`$queueRows > row:nth-child(2) button` failed with `'> row:nth-child(2) button' is not a valid
selector`; `radio[label="Escalated"]` and `checkbox[label="Set up accounts and email"]` found no
match because `radio`, `checkbox` and `label` are ZUL names, not DOM ones.

**A miss names what to write instead.** `no match` and `failed` end with up to 5 locators for the
widgets whose id, label or value is close to the word the locator used, or that are of the component
type it named (on screen only), and the JSON report carries them as `clicks[].candidates`:

```
  - no match | $escalatedRadio | nothing on the page matches it -- try: $radioEscalated, @radio[label="Escalated"]
```

A `--type` or `--select` that matches nothing lists the **form controls** it could have meant
instead: the controls the step can act on (dropdowns for `--select`, editable text inputs for
`--type`), spelled by the label that names each, else by its `$id`, those closest to the word the
locator used first, up to 5; a control with neither a label nor an id is not listed. On a form of
three dropdowns without ids: `no match | select $statusBox = Resolved | ... -- try: text=Status,
text=Assignee, text=Priority`. Retry with the label form. A page with no such control falls back to
the widgets above.

Retry with one of them. A `$id` that no widget has yet is often a widget a handler shows later
(`visible=false` at first, or created in a controller); the row says so, and the fix is to put the
step that shows it first, because steps run in command-line order. Measured on a call-centre
console: `--click '$queueRows > row:nth-child(2) button' --click '$endCallBtn' --click
'radio[label="Escalated"]'` ran all three (`ok (server)`) and the image showed the Escalated
outcome selected; the last two on a fresh page found no match.

```
CLICKS: 4 before the capture -- the image and every block below show the page after them; measured after them: LAYOUT 1 (popup-covers 1)
  - ok (server) | $go
  - ok (server) | type $name = Ann
  - ok          | $t2
  - no match    | #t1 | nothing on the page matches it -- ZK's DOM ids are generated, so a ZUL id is written $t1, not #t1
```

**A live render runs the handlers.** With `--run-controllers` and controllers that really ran
(`CONTROLLERS: executed`), launcher 2.1.0 keeps the page's desktop and hands `/zkau` to ZK itself,
so `@Listen`, `@Command` and `onChange` run and their updates come back. The launcher says so per
render with the response header `X-ZK-Preview-AU: live`, and the preview reads it. A step that sent
an event to the server then waits for the answer and for ZK to apply it, and is reported
**`ok (server)`**: the image shows what the handler did. Measured on launcher 2.1.0 with ZK
10.3.0.1: a button's `@Listen` and a textbox's `onChange` each changed a label and the image showed
the new text. Waiting only for ZK's own queue right after the click showed the old text in 20 of 20
runs; waiting for the `/zkau` response first and then for the queue showed it in 20 of 20 (the
launcher's measurement). A step that sends nothing (a tab, a dropdown) stays plain `ok`. If no
response arrives within the timeout the row reads `server event | ... no response within Ns` and
the image may not show the effect. The launcher keeps the 8 most recent live pages, handles one
page's events serially and puts no time limit on a handler.

**Without the header the old behaviour holds.** An isolated render (no `--run-controllers`), a
render whose controllers failed (`CONTROLLERS: failed`) and a launcher older than 2.1.0 do not run
handlers. Measured on launcher 2.0.0 with stock ZK 10.2.1: a combobox dropdown, a menu, a tab
switch, a groupbox collapse, a literal `<treeitem open="false">` expanding and a datebox calendar
all happened in the browser and sent nothing to the server, but a button with an `onClick` handler
sent its event to `/zkau`, got a 200, and the label it sets kept its first-paint text, with nothing
on the page to say so. That silence is why the result is **`server event`** rather than `ok`, with
the detail `not shown`: the image shows the page as if the handler did nothing. An isolated render has
no controller listeners at all, so a click that only a controller handles sends nothing and reads
plain `ok` (measured on launcher 2.1.0): add `--run-controllers` before trusting it. Where handlers cannot run, reach those
states by preselecting them in the controller's init (see *Rendering the other states*). Data a
component loads from the server when opened (a model-backed tree's children, the next page of a
paged listbox) follows the same rule; it was not separately measured.

**A typed value is read back.** After a `--type` step settles, the field's text is read again and
the row says what became of the value. The T11 journal-entry page typed `100` into a decimalbox,
`onChange` ran (`ok (server)`), the ViewModel set the property to null, and the field came back
empty with the totals at 0: nothing on the page said so. Now:

```
  - value changed | type $dropped = 100 | typed '100', the field reads '' after the round trip
  - rejected      | type $limited = -5 | amounts cannot be negative
  - ok (server)   | type $formatted = 1000
```

`value changed` means the field does not read what was typed: empty, or different text. A number
that only gained formatting (`100` as `100.00`, `1000` as `1,000.00`) or lost surrounding spaces is
the same value and stays `ok`. `rejected` carries the message of the ZK error box shown beside that field (a
constraint) as its detail. Either replaces `ok` and `ok (server)`, so scan the first column for anything but `ok`.
The JSON `clicks[].readBack` carries the field's text after the step (null for a click or a field with
no input). Measured on the T11 delivery with `--run-controllers`: `value changed ... reads ''`; on
a field whose handler keeps the value, `ok`.

The other results: `no match` (nothing matches), `failed` (matched, but not clickable or editable
within 5s -- hidden, covered or disabled; a menuitem inside a closed menupopup is the usual case, so
click its menu first). Steps behave as a user's do, so a click anywhere else closes an open popup or
dropdown: put the step that opens one last. On the launcher's error page no step runs and the line
reads `CLICKS: skipped`. `--report json` carries the same list under `clicks` (null without either
flag), each row with `action` (`click`, `type`, `select` or `drag`), `selector`, `text` (null for a click or a drag), `target` (the drop locator of a drag, else null), `result`,
`detail` and `readBack` (the typed or chosen field's text after the step); `controllers.liveAu` says whether the render was live.

## Event listeners (`--listeners`)

Layer 7 reads the controller and the ZUL as text. `--listeners` asks the rendered page instead:
after the screenshot, the launcher renders the page again in the same mode and lists every
listener on the component tree it built, so templates, includes and `if`/`forEach` are already
expanded, and `@Listen` selectors are matched by ZK's own selector engine. Composer and ViewModel
classes are read as class files, never run, unless `--run-controllers` is also passed (then they
run a second time, for the listing). Needs launcher 2.0.0 or later.

Reach for it after writing a controller, to prove each button, input and menu item reaches a
handler. A clean `LISTENERS:` header with `0 problems` is that proof; Layer 7 staying quiet is not.

```
LISTENERS: 5 listeners on 5 components, 1 problem, 0 undetermined
  ! @command('sav') on button /div[0]/button[1] line 11 has no @Command method in the ViewModel, so onClick does nothing
  - button /div[0]/button[0] line 10 | onClick: @command('save') → zwriter.previewfixtures.ListenersViewModel#save (line 21)
  - button /div[0]/listbox[2]/listitem[0]/listcell[0]/button[0] line 16 | onClick: @command('pick') → …#pick (line 25)  (×3, same listener on 3 components)
```

| Line | Meaning | What to do |
|---|---|---|
| `! @Listen("…") matches no component` | the handler is never registered | fix the selector or the id |
| `! forward target "…" does not exist` | the forwarded event goes nowhere | fix the target id |
| `! @command('…') … has no @Command method` | clicking does nothing | add the method or fix the name |
| `? <reason>: …` | the launcher could not look (a class not on the classpath, a computed `@command(vm.x)` name, a composer calling `addEventListener`) | not a defect by itself; compile first, or check that handler by hand |
| `- <component> \| <event>: <listener> → <handler>` | one wired listener | nothing |

- **Component names.** `tag#id` when the component has an id, otherwise its tree path (0-based
  index among all component children, from the page root).
- **Line numbers.** ZK records a start tag's line only next to a binding annotation, so the line
  comes from the launcher on an MVVM component, and from the `.zul` text when the component's id
  occurs exactly once. An id-less MVC component gets no line: a tree path cannot be mapped back to
  the source once `forEach`, templates or includes have reshaped the tree. The handler's line is
  the first line of the method's code.
- **`×N` rows.** Rows that differ only in tree-path indices collapse into one. Under isolation a
  model-bound grid or listbox renders three placeholder rows, so a template's button appears once
  with `×3`; two real sibling components with the same listener collapse the same way.
- **Skipped.** `LISTENERS: skipped — <why>` when the page did not render (exit 1) or the launcher
  cannot be shown to be 2.0.0 or later (an unpinned `--launcher-jar`). The exit code never depends
  on this block.

## The `SUMMARY:` line and the saved report

A render prints `SUMMARY:` as the second line, right after `STATUS: ok`. It counts every later block
that has content, in this order: `BINDINGS` (problems), `LAYOUT` (with a count per rule), `HIDDEN`,
`DISABLED`, `EMPTY`, `WARNINGS`, then `NEXT yes` when a `NEXT:` block follows:

```
SUMMARY: LAYOUT 3 (low-contrast 2, clipped-text 1) · HIDDEN 11 · EMPTY 1 · WARNINGS 2 · NEXT yes — full report: /abs/page.report.txt
SUMMARY: nothing to fix measured — full report: /abs/page.report.txt
```

A block that is empty is left out of the line, so every name on it is a block you must read. The line
exists because a filtered report (`| head`, `| tail`, `| sed -n`, `| grep`) loses blocks silently, and
an empty `grep` looks like "no problems" even when the render failed.

The whole report is also written to `<png stem>.report.txt` beside the PNG (`--out /tmp/page.png` gives
`/tmp/page.report.txt`) on every run that got as far as knowing the PNG path, including a skip or a
render error; it equals stdout line for line, so `cat` it instead of re-running the render. A run
that failed argument parsing writes none. A render error prints no `SUMMARY:` — its first lines already
say so.

## The JSON report (`--report json`)

`--report json` writes the whole run as one JSON object beside the PNG — the screenshot's path with
a `.json` suffix, so `--out /tmp/page.png` gives `/tmp/page.json` and a run with no `--out` gives
`./<name>-preview.json` in the current directory. `--report json:<path>` puts it exactly where you say, creating
missing parent directories. Any other value (`--report yaml`, `--report json:`) is a usage error:
exit 3 with the usage block, like any other bad flag.

**Doing Step 5 by hand, do not pass it.** You already have stdout in the same tool call that ran the
script, so the file is an extra round trip for identical information.

**The text lines stay the contract.** The report adds no information the text block lacks; it exists
so a script does not have to parse prefixed lines. stdout gains exactly one line — `REPORT: <path>` —
and it is always the last line printed.

```jsonc
{
  "status": "ok",              // ok | render-error | skipped | usage-error
  "exitCode": 0,               // 0 rendered, 1 render error, 2 skipped, 3 usage, 4 --fail-on-layout
  "zul": "/abs/page.zul",      // always absolute, on every exit code
  "screenshot": "/abs/page.png",
  "size":     {"width": 1280, "height": 900, "fullPage": false},
  "docroot":  {"path": "/abs/webapp", "rule": "WAR webapp"},          // the DOCROOT: line, split
  "zkXml":    {"path": "/abs/webapp/WEB-INF/zk.xml", "applied": true}, // the ZKXML: line; path null for none,
                                                                      // applied null for an unidentified launcher
  "classpath": {"source": "maven", "cached": true,                    // the CLASSPATH: line, split
                "jars": 31, "outputRoots": 1, "resourceRoots": 1},
  "zk": "zk-10.3.0.1-Eval.jar",                                       // null when none — the line says "unknown"
  "launcher": {"version": "1.0.2", "source": "--launcher-jar"},
  "controllers": {"mode": "executed", "failures": []},                // mode: executed|skipped|failed
  "layout": {"total": 4, "findings": [                                // every finding, not the printed 25
    {"rule": "clipped-text", "locator": "a[label=\"Documents\"]",
     "detail": "text needs 77px, box is 48px",
     "measured": {"axis": "x", "textWidth": 76.98, "boxWidth": 48}}   // shape varies by rule
  ]},
  "probe": [{"selector": ".z-label", "total": 1,                       // null unless --probe was passed;
             "elements": [{"html": "<span class=\"z-icon-bell z-label\">",   // [] means asked and found nothing
                           "rect": {"x": 25, "y": 20, "w": 8, "h": 18},
                           "styles": {"fontFamily": "…", "display": "…"},
                           "before": {"content": "\uf0f3", "fontFamily": "…"}}]}],
  "listeners": {"components": 5, "listeners": 5,                      // null unless --listeners was passed;
                "problems": [{"kind": "commandHasNoHandler", "count": 1, "message": "…"}],   // {"skipped": "…"} when it could not list
                "undetermined": [], "rows": [{"component": "button#save", "line": 9, "event": "onClick",
                                              "listener": {…}, "count": 1, "treePaths": ["/window[0]/button[0]"], "text": "…"}],
                "controllers": "skipped", "listing": {…}},                // listing: the launcher's JSON, verbatim
  "bindings": {"mvvm": true, "problems": [                            // null on an error page; {"skipped": "…"} or
    {"kind": "expressionSyntax", "file": "/page.zul", "line": 114,    // {"error": "…"} when it could not be checked
     "tag": "decimalbox", "attribute": "onChange", "annotation": "command",
     "argument": "value", "expression": "\\'go\\'", "inTemplate": true,  // kinds: expressionSyntax | missingValue |
     "message": "Failed to parse the expression […]"}]},              //        misplacedAnnotation; verbatim from the launcher
  "domDump": "/abs/page.dom.html",                                    // null unless --dump-dom was passed
  "summary": {"layout": 4, "layoutRules": {"clipped-text": 4},        // the SUMMARY: line; only blocks with content
              "hidden": 2, "empty": 1, "warnings": 1,                 // (bindings, layout, hidden, disabled, empty,
              "next": false,                                          // warnings) appear; null on an error page
              "fullReport": "/abs/page.report.txt"},
  "warnings": ["console error: boom"],                                // the WARNINGS: entries, verbatim
  "error": null                                                       // see the table below
}
```

**Which keys are populated, per exit code.**

| Exit | `status` | Populated | `error` |
|---|---|---|---|
| 0 | `ok` | everything | `null` |
| 4 | `ok` | everything, and `layout.total` > 0 | `null` |
| 1 | `render-error` | everything, but `layout` is `{"total": 0, "findings": []}` — the audit is skipped on the launcher's error page, which is not your UI; `summary` is `null` | `{"phase", "message", "location", "trace"}` — the `PHASE:` / `MESSAGE:` / `LOCATION:` / `TRACE:` lines, each `null` when the error page carried nothing for it |
| 2 | `skipped` | only `status`, `exitCode`, `zul` and `error`; every pipeline key is `null` | `{"reason", "next"}` — the `PREVIEW_SKIPPED:` and `NEXT:` text, verbatim |
| 3 | `usage-error` | the same four | `{"reason", "next"}` — `next` is `null`: the only exit-3 report is a missing file, and its one-line reason says everything |

A skip resolved nothing it could promise, so its report is the all-`null` skeleton rather than a
sometimes-present set of keys — a consumer forced to test whether a key exists is back to scraping.
The argparse half of exit 3 (a malformed flag) writes **no** report at all: argparse fails before
`--report` is a value, so there is nothing to write it to.

**Three limits worth knowing before you parse it.**

- `warnings` is a flat array of the same prefixed strings the text block prints, in the order the
  block prints them — there is no structure to filter on, by design. The caps and the
  `... and N more` tail lines were already applied when the entries were appended, so what the
  report carries is exactly what the block prints; nothing richer is available here.
- `screenshot` is the bare path even on exit 1. The text line's
  `[ERROR PAGE — this is not your UI]` suffix is a warning to a human reader, not part of the name.
- A run that could not write the report prints **no** `REPORT:` line and warns on stderr
  (`warning: could not write the JSON report to …`). The exit code, and every other line of stdout,
  is unchanged — a report is a sidecar, never a reason to fail a render that worked.

**Why it differs from the sketch in the requirements.** Four keys are shaped by what the script
actually holds rather than by the hand-written example:

- **`layout` is an object with `total`, not a flat array.** Findings are collected up to 200 and
  printed up to 25. A flat array would have to be one or the other, and either choice drops findings
  with no way for the reader to tell — a silent truncation, which nothing else in this tool does. The
  array carries the collected set; `total` is the true count from the audit, exactly as on the
  `LAYOUT:` header.
- **`state` is null when the render never enumerated, and `{"total": 0, "items": []}` when it
  looked and the page has none.** The same distinction `probe` draws: "asked and found nothing" is
  a fact about the page, "never asked" is a fact about the run, and a consumer that cannot tell
  them apart will read a failed render as a page with no collapsible components.
- **`classpath.cached` is derived, not reported.** The resolver appends `" (cached)"` to its own kind
  string, which is what `CLASSPATH: maven (cached), …` prints; `source` is that string with the
  suffix removed and `cached` is whether it was there.
- **`controllers.failures` holds at most one entry.** The launcher reports one
  `x-zk-preview-controller-failure` header per response, so the plural key is a 0-or-1 array. Making
  it truly plural is launcher-side work, not a change here.
- **`controllers.mode` is the raw launcher token** — `executed`, `skipped` or `failed` — not the
  `CONTROLLERS:` line's presentation string (`skipped (isolated)`, `failed → isolated`). Branch on
  the token; read the line.

## Previewing a `.zul` outside any project

Works with no setup: the script falls back to stock ZK CE and uses the file's own directory as the
docroot. Pick a specific version with `--zk-version` (a `-jakarta` suffix selects the jakarta servlet
variant, e.g. `--zk-version 10.1.0-jakarta`). Add-ons are not available on this path.

## Environment overrides

| Variable | Purpose |
|---|---|
| `ZUL_WRITER_LAUNCHER_JAR` | Use a local render helper instead of downloading — offline sites, or a corporate mirror. |
| `ZUL_WRITER_CACHE_DIR` | Relocate the cache (default `~/.cache/zul-writer/`). |
| `ZUL_WRITER_JAVA` | Pin the JVM used for rendering, without passing `--java` every time. |
| `ZUL_WRITER_DEBUG=1` | Same as `--debug`, for when the invocation cannot be edited. |

Useful flags: `--debug` (see above), `--width`/`--height` (default 1280x900), `--full-page` for the
whole scrollable page, `--timeout` for slow pages, `--browser-channel chrome|msedge|chromium`,
`--launcher-version` to move off the pinned render helper, `--run-controllers` /
`--no-run-controllers` to run (or force off) the project's real controllers,
`--controller-timeout` for their budget, `--click` to open a tab, popup or collapsed section before the capture (see *Clicking and typing before the capture*; `--type` fills an input), `--fail-on-layout` to exit 4 when the `LAYOUT:`
block has any finding, and `--report json[:<path>]` to write the run as one JSON object as well
(see *The JSON report* above).

## Where the renderer comes from

`zk-preview-launcher.jar` is built from the ZK IntelliJ plugin's repository
([zkoss/zkidea](https://github.com/zkoss/zkidea)) and is the same engine that powers that plugin's
Layout Preview pane — so what you see here matches what the IDE shows. Its CLI contract is documented
in that repo's `zk-preview-launcher/README.md`, and the complete list of rendering limitations is
`doc/zul_preview_spec.md` §4 (L-1…L-14), summarised for end users in `doc/zul-preview-feature.md`.
