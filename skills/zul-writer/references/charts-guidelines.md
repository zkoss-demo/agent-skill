# ZK Charts Guidelines

When the ZUL page requires a `<charts>` component, go through these steps **before** generating any chart-related ZUL code.

## Dependency Check

1. **Read the `ZKCHARTS:` line** of `inspect-project.py` (Step 1). It names the version the build file
   declares, or says `none`. The dependency it looks for:

   ```xml
   <dependency>
       <groupId>org.zkoss.chart</groupId>
       <artifactId>zkcharts</artifactId>
       <version>${zkcharts.version}</version>
   </dependency>
   ```
ZK Charts is versioned separately from ZK. `inspect-project.py --latest-zkcharts` prints the newest
release as `ZKCHARTS_LATEST:`.

2. **If the dependency is missing** — ask the user whether they want to add it before continuing.

3. **If the user declines** — drop the chart requirement entirely. Do not use `<charts>` anywhere in the generated ZUL; find an alternative or omit the chart section.

4. **If the user agrees** — proceed with `<charts>` in the ZUL output.

## Providing Sample Data

**Which route depends on the pattern, and the two are not interchangeable.**

* **MVC (Composer)** — use [`Series`](https://www.zkoss.org/javadoc/latest/zkcharts/org/zkoss/chart/Series.html)
  on the wired `Charts` object. It works without checking the chart type, which is why it is the
  default advice for a Composer.
* **MVVM (ViewModel)** — `Series` is not reachable. The binder's only entry point into a chart is
  `model="@load(vm.revenueModel)"`, so the ViewModel returns a `ChartsModel`:
  * `DefaultCategoryModel` — line, area, column, bar. `setValue(series, category, number)`.
  * `DefaultPieModel` — pie and donut. `setValue(category, number)`, inherited from
    `DefaultSingleValueCategoryModel`.
  * A donut is a pie plus `PiePlotOptions.setInnerSize("70%")`.

  Writing a Composer's `Series` code into a ViewModel produces a chart that compiles, renders
  empty, and reports no error. Layer 7 (`--controller`) flags `Series` on an MVVM page's chart.

**A chart is the one exception to "Step 4 holds behaviour, not data".** `<charts>` has no literal
form, so its data belongs in the controller from the first render while the rest of the page still
goes through the literal pass. See *A chart has no Pass 1* in [model-driven-pages.md](model-driven-pages.md).

* Don't specify `width`: a chart is `100%` wide by default and fills its parent. Layer 9 flags it.