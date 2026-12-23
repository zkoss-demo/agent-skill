# Controller Guidelines

When generating controller code for ZUL pages, whether using the MVC or MVVM pattern, the code should serve as a working scaffolding or a starting point for application developers.

## General Principles

1. **Provide Realistic Scaffold Code**: The controller should be fully functional to demonstrate the page layout, using mock or example data. It should not contain real application logic but should clearly indicate (e.g., via comments) where developers should insert their actual service/repository calls.
2. **Generate Sample Data**: Generate realistic example data (e.g., sample messages, dashboard metrics, product lists) to populate tables, lists, and summary cards. This prevents the page from looking empty and helps verify the UI binding and layout.
3. **Use Inner Classes for Models**: For simplicity and self-containment in scaffolding, define model objects representing the data (e.g., `Message`, `Product`) as `public static class` within the controller file. Remind developers that these can be refactored into separate files.
4. **Organize Logically**: Group related fields, formatters, initialization, commands/events, and sample data methods together using comment blocks (e.g., `// --- Wired components ---`, `// --- Sample Data ---`). That dash style is Java-only — XML forbids `--` inside a comment, so the ZUL needs `<!-- ===== Left column ===== -->` instead.

## MVC Pattern (Extending `SelectorComposer`)

When writing a composer for the MVC pattern:

1. **Class Definition**: Extend `SelectorComposer<Component>`.
2. **Wire Components**: Use the `@Wire` annotation to map ZUL component IDs to Java fields (e.g., `@Wire private Label statusLabel;`).
3. **Initialization**: Override the `doAfterCompose(Component comp)` method. **Always call `super.doAfterCompose(comp);`** first (Layer 7 fails an override without it). Inside this method, call helper methods for the initial data loading and UI population.
4. **Event Listening**: Use the `@Listen` annotation for component events (e.g., `@Listen("onClick = #refreshBtn") public void onRefresh()`).
5. **UI Updates**: Write helper methods to manipulate the wired component values directly (e.g., `statusLabel.setValue(...)`, creating `Listitem`s dynamically). Centralize these updates logically (e.g., `loadDashboard()`, `loadStatusCards()`).

## MVVM Pattern (Creating a `ViewModel`)

When writing a ViewModel for the MVVM pattern:

1. **Class Definition**: Create a standard POJO. It does not need to extend any specific ZK class.
2. **State Management**: Define private fields for all UI state (e.g., selected items, search keywords, filtered lists, pagination state) and provide standard getter/setter methods.
3. **Initialization**: Use the `@Init` annotation on a single method to handle setup, such as loading sample data, populating dropdown choices, and applying initial filters.
4. **Commands**: Use the `@Command` annotation on methods triggered by UI interactions (buttons, listbox changes). If a command requires context from the UI, use `@BindingParam("paramName")` in the method signature.
5. **Notification**: Use the `@NotifyChange` annotation on `@Command` methods to explicitly declare which properties have changed and require UI re-rendering (e.g., `@NotifyChange({"filteredList", "totalSize", "activePage"})`).
6. **Data Processing**: Keep filtering, sorting, and paging logic inside the ViewModel acting on the sample data to provide a fully functional example of data manipulation.

### MVVM binding pitfalls

Each of these passed Step 3, Layer 7 and `BINDINGS:`, and broke the running page.

- **Do not read `event.value` of an input's `onChange`.** `onChange="@command('x', v=event.value)"` on
  a number input delivered the value as a String (`"4"`), so a Java `v instanceof Number` check
  rejected every valid edit. Bind the property instead — `value="@bind(vm.qty)"` — and validate with a
  `validator` or a `constraint`; or pass `v=self.value`. The same raw text arrives in Java:
  `((InputEvent) event).getValue()` from `@ContextParam(ContextType.TRIGGER_EVENT)` returned `"100"`,
  so an `instanceof BigDecimal` check turned every typed amount into null and the field was blanked.
  Take the component's converted value (`amount=self.value`, or the box's `getValue()`), never the
  event's.
- **Every extra `@command` argument needs a `key=`, and the key is never `value`.** The command name
  is the annotation's unnamed argument, stored under the default key `value`, and ZK keeps only the last
  unnamed argument: `@command('save', item)` loads without error but loses `'save'` — the command
  name becomes the value of `item`. A key named `value` collides with the command name instead:
  `@command('x', value=self.value)` is rejected at load (`only allow one string of @command`).
  Write `@command('x', picked=self.value)`.
- **Notify the property the bound expression reads.** Notifying a name only refreshes expressions that
  read that name. `@load(vm.rowTotal(row))` did not refresh when the code notified the row's
  `total`. Bind a row property (`@load(row.total)`) and notify it on the row
  (`BindUtils.postNotifyChange(row, "total")`), or notify the property the expression reads
  (`vm`, `"items"`).
- **A dropdown repeated in every row gets a model of its own.** A `ListModelList` holds the
  selection, so one instance bound to each row's combobox (`model="@load(vm.products)"` inside a
  row template) is one selection for all rows: rendered with two rows, picking "Steel Nut" in row 2
  turned row 1 to "Steel Nut" too, while row 1's price and UOM stayed. Return a plain `List`
  (`getProducts()` returning `List<Product>`), which the binder wraps per combobox — rendered the
  same way, each row kept its own product — or build a `ListModelList` per row.
- **A getter computed from another property is notified with it.** `sclass="@load(vm.statusSclass)"`,
  where `getStatusSclass()` reads `status`, kept the Open colour after the user picked Closed: the
  setter notified only `"status"`. Notify both (`@NotifyChange({"status", "statusSclass"})`) or mark
  the getter `@DependsOn("status")`. The same holds for a label, a count or a total computed in a getter.
- **Leave a refused value in its box.** When a command refuses an input (`0`, a negative, a value out
  of range), do not put the last accepted value back into the box, whether by notifying the property
  its `@load` reads or by `setValue` in a composer. The box then already holds that value. A user who
  types it again changes nothing in the browser, so no `onChange` reaches the server and the error
  message stays (measured on ZK 10.3.0.1, no request in 6 of 6 runs, and on 11.0.0-Beta-Eval).
  Instead, keep what the user typed and mark the field: leave the property out of the notification
  and empty the model value, so no total counts it. A `constraint` that refuses the value
  in the browser also keeps the typed text. If the page must restore a value, clear the message in the
  same command.

## Data Model Usage (Listbox & Grid)

ZK components like `Listbox` and `Grid` use a model-driven rendering approach. Developers should manipulate the data model rather than the UI components directly.

### 1. Model-Driven Rendering

```mermaid
graph TD
    M[ListModel] -- notifies --> C[Component Listbox/Grid]
    C -- requests data --> M
    C -- invokes --> R[Renderer]
    R -- creates --> V[View Listitem/Row]
```

*   **ListModel**: Stores domain objects and notifies the component of data changes.
*   **Component**: Acts as a controller, listening for model changes and handling client events.
*   **Renderer**: Composes the UI for each element in the model.

### 2. Recommended Implementation: `ListModelList`

For most collections, use `org.zkoss.zul.ListModelList`. It implements `java.util.List` and handles UI notifications automatically.

```java
ListModelList<String> model = new ListModelList<>(myDataList);
// CRUD operations update the UI automatically
model.add("New Item");
model.remove(0);
model.set(0, "Updated");
```

### 3. Selection & Sorting

> [!IMPORTANT]
> Do NOT use `listbox.setSelectedIndex()` or `listitem.setSelected()` when a model is assigned. Always use the `ListModel` API. Layer 7 (`--controller`) flags `setSelectedIndex`/`setSelectedItem` on a component the controller gives a model.

*   **Selection**: Use `model.getSelection()` and `model.addToSelection(item)`.
*   **Sorting**: Implement `org.zkoss.zul.ext.Sortable` in custom models. `ListModelList` supports sorting via `model.sort(comparator, ascending)`.

> [!WARNING]
> **`setModel()` copies the model's own `multiple` flag onto the component, and `ListModelList` defaults to single selection.** So `setModel(new ListModelList<>(rows))` silently overrules `multiple="true"` in the ZUL — and on a `<listbox checkmark="true">` the checkbox column comes back as **radio buttons**, which is how this gets noticed. Set it on the model, not on the component:
>
> ```java
> ListModelList<Transaction> model = new ListModelList<>(TRANSACTIONS);
> model.setMultiple(true);   // without this, multiple="true" in the ZUL is lost
> txList.setModel(model);
> ```
>
> The ZUL is right, the Java compiles and the page renders. Layer 7 (`--controller`) flags a `setModel()` on a wired `multiple="true"` component when nothing calls `setMultiple(true)`.

### 4. Assignment Methods

| Method | Example (ZUL) |
| :--- | :--- |
| **Composer (MVC)** | `<listbox id="mylist"/>` (wired in Java: `mylist.setModel(model)`) |
| **Data Binding (MVVM)** | `<listbox model="@init(vm.items)"/>` |
| **EL Expression** | `<listbox model="${items}"/>` |

### 5. Reading the model inside a `<template name="model">`

The template repeats markup per item, so it needs an expression whichever pattern the page uses — and the variable is **not** the same one in both.

| Page | Write | The variable |
| :--- | :--- | :--- |
| MVVM (binder) | `@load(node.data.name)` | `var="node"` is honoured |
| MVC / plain EL | `${each.data.name}` | always `each`; a custom `var` is **silently ignored** |

What the variable holds also depends on the component: for a **grid or listbox** template `each` is the item itself (`${each.action}`), but for a **tree** it is the `TreeNode`, so the data is one hop further in (`${each.data.action}`).

Getting either half wrong fails quietly. An unresolvable variable renders as **empty text, not an error** — an MVC tree written with `${node.data.name}` came out with correct structure, indentation, open state and selection, and every label blank. `${each.name}` is the useful mistake: it reports `Property 'name' not found on type org.zkoss.zul.DefaultTreeNode`, which names both the variable and the missing hop. Layer 9 flags `${each.x}` in a tree template outside a `viewModel`.

### 6. Grouped models: `GroupsModelArray` takes four type parameters

`GroupsModelArray<D, H, F, E>` is data, group head, group foot and element. Write all four; a three-argument diamond falls back to the raw type, and the `createGroupHead` / `createGroupFoot` overrides then no longer match the methods they are meant to override. Layer 7 flags any other count.

### 7. A tree model's root is not a row

`new DefaultTreeModel<>(root)` renders the root's children as the top rows; the root itself is never shown.
A bill of materials built as `new DefaultTreeModel<>(bicycle)` opened with Frame Assembly, Wheel
Assembly and Drivetrain as three top rows and no "City Bicycle" row, so the finished product, its fixed
Quantity and its Line Cost were missing. When the page needs a visible top item, wrap it: create a
plain root node and add the top item as its only child (`root.add(bicycle)`).
