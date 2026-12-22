# UI Element to ZK Component Mapping

Map visual UI elements from screenshots/mockups to ZK components. Use ZK components first; fall back to `<div>` + CSS only when no suitable ZK component exists.

## From a mockup (Visual Analysis)

Read this when the user hands you a UI image (screenshot or mockup). Do it before Step 1; its
findings feed Step 1 and Step 2.

1. **Visual Breakdown**: identify every UI element (layout, inputs, buttons, tables, navigation),
   including the marks that carry structure: a line joining timeline or stepper nodes, a connector
   between a tree's levels, a divider between groups, a progress track. They are easy to drop
   because they hold no data; list them, and check each one in the render against the mockup.
2. **Component & Layout Strategy**: map each to a ZK component with the tables below and pick the
   overall layout (`<borderlayout>`, nested `<vlayout>`, …).
3. **Tab Content Scope**: items that switch with tabs go INSIDE `<tabpanel>`. See
   [../assets/content-tabbox.zul](../assets/content-tabbox.zul).
4. **Custom Styling**: mark areas that need fallback HTML elements or custom CSS.

## Layout Components

| UI Pattern | ZK Component | Notes |
|---|---|---|
| Vertical stack | `<vlayout>` | **Priority.** Use first for most layouts. For alignment, use CSS `text-align` in `style`. |
| Horizontal row | `<hlayout>` | **Priority.** Use first for most layouts. For vertical alignment, use `z-valign-top`, `z-valign-middle`, or `z-valign-bottom`. |
| Card grid / flex row (ZK 11+) | `<div>` with Marble utility classes | e.g. `z-d-grid z-grid-cols-3 z-gap-4`; names only from the extracted manifest (see Step 2, [steps/2-generate-zul.md](../steps/2-generate-zul.md)) |
| Header / sidebar / content regions | `<borderlayout>` with `<north>`, `<west>`, `<center>` | Use for full-page or complex structural layouts |
| Navigation tabs (tabs that switch visible content) | `<tabbox>` with `<tabs>` + `<tabpanels>` | All content below the tab strip belongs INSIDE `<tabpanel>` — never place it as siblings outside `<tabbox>` |
| Accordion | `<tabbox mold="accordion">` | |
| Splitter panels | `<splitlayout>`  | Requires ZK PE/EE (`org.zkoss.zkmax.zul`) |
| Card / panel | `<groupbox>` or `<panel>` | `<groupbox>` for titled sections |
| Column-based alignment | `<hbox>` or `<vbox>` | **Avoid.** Planned for deprecation. Use `<hlayout>`/`<vlayout>` with CSS instead. |
| Grid-aligned form | `<grid>` with `<columns>` + `<rows>` | Label + input pairs requiring strict tabular alignment |

## Data Display

| UI Pattern | ZK Component | Notes |
|---|---|---|
| Data table with selectable items | `<listbox>` with `<listhead>` + `<listitem>` | Use `mold="paging"` for pagination |
| Data table (no selection) | `<grid>` | Use `mold="paging"` for pagination |
| Editable data table | `<grid>` with inline inputs | Or `<listbox>` with custom template |
| Tree view | `<tree>` with `<treecols>` + `<treechildren>` | |
| Paginated list | `<listbox mold="paging" pageSize="N">` | |
| Detail view | `<grid>` or `<vlayout>` with label/value pairs | |

## Form Inputs

| UI Pattern | ZK Component | Notes |
|---|---|---|
| Text field | `<textbox>` | |
| Password field | `<textbox type="password">` | |
| Multi-line text | `<textbox multiline="true" rows="N">` | |
| Dropdown / select | `<combobox>` or `<selectbox>` | `<combobox>` supports autocomplete |
| Checkbox | `<checkbox>` | |
| Radio buttons | `<radiogroup>` with `<radio>` | |
| Date picker | `<datebox>` | |
| Date range picker | `<daterangebox>` (ZK 11+) | `beginValue`/`endValue`, `numberOfMonths`. ZK 10 and earlier: two `<datebox>`es |
| Time picker | `<timebox>` | |
| Number input | `<intbox>`, `<decimalbox>`, `<doublebox>`, `<spinner>` | Choose by data type |
| Slider | `<slider>` | |
| File upload | `<button upload="true">` | |
| Toggle switch | `<checkbox mold="switch">` or `<checkbox mold="toggle">` | `switch` and `toggle` are checkbox molds — there is no standalone switch component |
| Rich text editor | `<ckeditor>` (requires ZK PE/EE) | |
| Code editor | `<codeeditor>` (ZK 11+) | `language`, `lineNumbers`, `readonly` |

## Actions & Navigation

| UI Pattern | ZK Component | Notes |
|---|---|---|
| Button | `<button>` | Use `iconSclass` for icon buttons |
| Icon button | `<button iconSclass="z-icon-xxx">` | Font Awesome icons |
| Toolbar | `<toolbar>` with `<toolbarbutton>` | |
| Menu bar | `<menubar>` with `<menu>` + `<menupopup>` | |
| Context menu | `<menupopup>` attached via `context` attribute | |
| Breadcrumb | `<breadcrumb>` with `<breadcrumbitem>` (ZK 11+) | `separator`, `maxItems`; items take `label`, `href`. ZK 10 and earlier: `<hlayout>` with `<a>` + separators |
| Pagination | `<paging>` standalone or `mold="paging"` on listbox | |

## Feedback & Overlays

| UI Pattern | ZK Component | Notes |
|---|---|---|
| Modal dialog | `<window mode="modal">` | |
| Alert / notification | `Clients.showNotification()` (Java) | Not a ZUL element |
| Tooltip | `tooltip` attribute or `<popup>` | |
| Progress bar | `<progressmeter>` | |
| Loading spinner | `Clients.showBusy()` (Java) or custom CSS | Not a ZUL element |
| Badge (count or dot on another component) | `<badge>` wrapping the component (ZK 11+) | `count`, `max`, `dot`, `severity`. ZK 10 and earlier: `<label sclass="...">` + CSS |
| Tag / chip | `<chip>` (ZK 11+) | `label`, `closable` (fires `onClose`), `severity`. ZK 10 and earlier: `<label sclass="...">` + CSS |
| Confirm before an action | `<confirmpopup>` (ZK 11+) | `title`, `message`, `placement` |
| Popover | `<popup>` | |

## Media & Identity (ZK 11+)

| UI Pattern | ZK Component | Notes |
|---|---|---|
| User avatar | `<avatar>` | `label` (initials), `image`, `iconSclass`, `shape`, `size` |
| Stacked avatars | `<avatargroup>` with `<avatar>`s | `maxItems` |
| Image carousel / slides | `<carousel>` with `<carouselitem>`s | `autoplay`, `interval`, `loop`, `showArrows`, `showIndicators` |

Before using any component marked ZK 11+, confirm it with `validate-zul.py --describe <component> --zk-version 11`.

## Icons (`z-icon-*`)

Put a `z-icon-*` class on `iconSclass`, or on a plain container (`<div>`, `<span>`). **Never on
`<label>`** — validator Layer 9 fails it.

| Written as | Renders |
|---|---|
| `<label sclass="z-icon-bell"/>` | **empty box** — `.z-label` sets a `font-family` of its own that outranks the icon rule, so `::before` asks for the glyph in a text font |
| `<span sclass="z-icon-bell"/>` | correct |
| `<div sclass="z-icon-bell"/>` | correct |
| `<button iconSclass="z-icon-bell"/>` | correct |

All four ask for the same glyph; only the label lacks the font to draw it. The failure looks exactly
like a missing webfont, and it is not — the font loaded fine for every other icon on the page. If
you see empty boxes, `--probe '[class*="z-icon-"]'`: a `::before content` that is set beside a
`font-family` that is not the icon font means the class is on the wrong carrier, not that the
resource 404'd. Pinned by `preview-fixtures/icon-carrier.zul`.

**A right font-family does not clear the page.** There is a second cause, and the probe looks
innocent for it: ZK's base rule is `[class*="z-icon"]{font: normal normal normal 14px/1
FontAwesome}`, a shorthand that also resets `font-weight` to **400**, and ZK declares family
FontAwesome at both 900 (`fa-solid`) and 400 (`fa-regular`). Font Awesome 6 keeps most glyphs in
the solid face only, so a modern name like `z-icon-money-bill-wave` resolves the right family, is
handed the regular face, and draws nothing. The FA4-era glyphs that the regular face happens to
carry keep working, which is why this shows up as *some* icons blank rather than all of them. Fix
with one rule — `.your-page [class*="z-icon-"] { font-weight: 900; }` — rather than by changing
carriers. `icon-not-rendered` reports this case and names the weight; pinned by
`preview-fixtures/icon-weight.zul`.

## Common Mistakes — Do NOT Use Native HTML For These

Validator Layer 9 flags a native `<table>` or `<select>`.

- **Tab-like navigation** → Use `<tabbox>`, not `<n:button class="tab">`
- **Dropdown menus** → Use `<combobox>` or `<menubar>`, not `<n:select>`
- **Data tables** → Use `<listbox>` or `<grid>`, not `<n:table>`
- **Modal dialogs** → Use `<window mode="modal">`, not `<n:div class="modal">`
- **Layout alignment** → Use `<vlayout>` with CSS `text-align` or `<hlayout>` with `z-valign-*`, not `<vbox>`/`<hbox>` or complex `<grid>` tables.

## Fallback Strategy: HTML + CSS

When a UI control cannot be mapped to an existing ZK component, you can construct it by combining HTML elements with custom CSS.

However, there is a crucial consideration: **whether this UI control needs to send events to the server.**

1. **Requires server events:** Use ZK's own `<div>` or `<span>`.
2. **No server events needed:** Use native HTML elements( e.g. `<n:div>` and `<n:span>` with the native namespace).

```xml
<!-- Example 1: No events needed, using native HTML -->
<n:div class="custom-card" xmlns:n="native">
    <n:div class="card-header">Title</n:div>
    <n:div class="card-body">
        <!-- ZK components inside native divs work fine -->
        <textbox hflex="1"/>
    </n:div>
</n:div>

<!-- Example 2: Click event needed, using ZK components -->
<div sclass="custom-clickable-card" onClick="@command('handleCardClick')">
    <div sclass="card-header">Interactive Title</div>
</div>
```

Common fallback scenarios:
- **Breadcrumbs**: `<n:nav>` with `<a>` links
- **Badges/tags**: `<n:span class="badge">` or `<label>` with sclass
- **Cards with custom layouts**: `<n:div class="card">`
- **Hero/banner sections**: `<n:section>` with CSS
- **Custom grid layouts**: `<n:div class="card-grid">` with `display: grid` in the `<style>` block, when `<hlayout>`/`<vlayout>` are insufficient
- **Progress steps / wizard indicators**: `<n:ol class="steps">`

Always include the companion CSS in a `<style>` element when using fallback components, and attach
it by class name (`class` on `n:` elements, `sclass` on ZK components) rather than by a `style`
attribute — an inline style outranks every stylesheet rule, so it cannot be themed or overridden
later. Do not use the `<?style ?>` processing instruction.