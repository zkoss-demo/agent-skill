# Unattended Defaults

Read this when Step 1's questions cannot be answered — a scripted run, a batch job, a user who has
gone quiet. `scripts/clarify.py --unattended` applies these defaults and lists each one it used
(see [steps/1-clarify.md](../steps/1-clarify.md)); this file says why each default is what it is.

Every question in Step 1 has an answer to fall back on, so an unanswered question costs a stated choice
rather than the whole run:

| Question | Unanswered → use | Why this one |
|---|---|---|
| 1. ZK version | **10.x** | Only when no build file says otherwise: `validate-zul.py` reads the version from the nearest `pom.xml`/`build.gradle` and falls back to `10`, `preview-zul.py` to 10.2.1. A different default here would set the skill writing against its own validators. |
| 2. Page purpose | **No default — read it out of the request** | The user always described the page they wanted. There is nothing to guess, and a fixed default would overwrite something already said. |
| 3. MVC or MVVM | **MVC**, unless the project is unanimous — see below | Composer-and-`@Wire` is the smaller thing to get right when nobody is available to correct it. |
| 4. Static or model-driven | **Static (literal rows)** | This is where a page starts anyway: Pass 1 of a model-driven page is literal rows. Choose model-driven only when the request names a real data source. |
| 5. Layout | **No default — derive it from the purpose, and say how you derived it** | Layout is the most concrete part of any request or mockup. A fixed default here means ignoring what you were given. |
| 6. ZK Charts | Not applicable — asked only when the page needs a chart | — |
| 7. Theme and density | **Keep the project's theme and density**, and note in the report that compact density exists (Marble's `compact` for ZK 11+, `iceblue_c` for ZK 10 and earlier) | Switching themes repaints every page in the app. That is not something to do while nobody is looking. |

**Name every default you used, in the final report.** A default is worth having because it is
predictable and can be checked afterwards; a default nobody is told about is neither.

## What the project already does (question 3 only)

A project where every existing page is MVVM is evidence, not a guess — adding one MVC page to it
makes the codebase worse in a way the default cannot see. So for question 3, and only question 3,
look before falling back. `clarify.py` does this check itself, attended or not — a unanimous project
settles question 3 without asking. The facts come from:

```bash
uv run <skill-base-dir>/scripts/inspect-project.py <project-root>
```

Its `PATTERN:` and `USE:` lines come from `detect-pattern.py`, which can also be run on its own.

It reads the ZUL side only, because that is the side where both patterns declare themselves in an
attribute. The Java side cannot be counted honestly: a ViewModel is a plain class, `@Init` is
optional so counting it misses ViewModels that do without one, and counting `Composer` subclasses
sweeps in every base class and helper that was never applied to a page.

```
PATTERN: mixed (MVC 6, MVVM 2)
USE: mvc -- the project uses both, so it has no single answer to give
```

Follow the project **only when it is unanimous** — `PATTERN: mvc` or `PATTERN: mvvm`. Anything else,
including a lopsided 6-to-2, leaves the MVC default standing, because a project that already mixes
patterns is not telling you which one it wants. Either way, say in the report what the scan found
and which answer you used.

The other six questions do not work this way. A pattern is one architectural decision that holds
across a codebase; a page's purpose and layout are different on every page, and the ZK version comes
from the build file rather than from a survey.