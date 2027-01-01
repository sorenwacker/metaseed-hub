# Editing entities

Entities are the structural records inside a dataset — for example *Investigation*, *Study*, or *Sample*. The entity types available and how they nest are defined by the dataset's profile.

## The entity tree

The left sidebar shows the dataset's entities as a hierarchy. Click an entity to open its form in the center pane. Entity types that the profile allows but you have not added yet appear as **+ &lt;Entity&gt;** buttons in the sidebar.

## The entity overview

Opening a dataset shows its entities in the center pane before any is selected: a count per entity type, then the entities as links in tree order with their type. Clicking a link opens that entity's form, the same as clicking it in the sidebar.

The overview opens folded, as the sidebar tree does: the root entities and their direct children are listed, and deeper levels are hidden. An entity that holds others carries a toggle beside its name and the number of entities directly below it; the toggle shows or hides that level. **Expand all** and **Collapse all** above the table act on every level at once.

An entity with more than 50 direct children lists the first 50. A **Show more** row beneath them states how many remain and adds the next 50 each time it is used, so a study with several hundred runs does not push the rest of the dataset off the page. The count per entity type always covers the whole dataset, whatever is folded. A dataset with no entities says so and points to the sidebar buttons and the import controls. The overview sits in an **Entities** tab beside **History** and **Comments**; it is the tab that is open on arrival.

## Adding an entity

1. Click **+ &lt;Entity&gt;** in the sidebar (for a root entity) or the add control on a parent entity (for a nested one).
2. Complete the form.
3. Click **Save**.

## Editing an entity

1. Select the entity in the tree.
2. The form groups **Required Fields** (marked with `*`) and **Optional Fields**, which are collapsed by default. Hover a field's label for its note: the description, whether it is required, its type, an example, and its pattern, range, allowed values and the rules that name it, the same note a table heading shows.
3. Edit the values and click **Save**. Each save records a new [version](versions.md).

A form with values typed and not yet saved asks before it is left: **← Overview**, **Back to parent** and another entity in the tree each open a confirmation first. Cancel keeps the form and what was typed; OK leaves it and drops the changes. Closing or reloading the browser tab asks the same through the browser's own prompt. **Save**, a cell in an inline table and **+ Add** keep the form and do not ask. The warning is metaseed's own script, `unsaved-form.js`, which the hub loads on every page.

A value the profile does not accept, such as text in a number field or an ORCID entered as a URL where the profile expects the bare identifier, is saved as typed rather than rejected or discarded. The form shows the problem as a warning after saving. Cells in inline tables, bulk edits and pasted blocks are saved as typed in the same way, without a warning; the problem is reported the next time you run [validation](#validating).

A text value that holds a line break, such as a description of several paragraphs, is shown in a box of several lines, and a save keeps its line breaks: a version lists only the fields you changed.

Some fields are constrained to ontology terms. These provide a search box; see [Ontology lookup](../reference/ontology-lookup.md).

## Related entities and inline tables

When an entity contains a collection of nested entities, the form shows a **Related Entities** section with an inline table per relationship, labeled with the field name and item count.

- Click **+ Add Row** to add a nested entity.
- The column naming the parent, such as `investigation_id` on a Study table, is greyed out and filled from the parent; a new row gets it from the parent. It is the column whose reference names the parent's type, whatever its name.
- Edit cells inline, or open a row for the full form.
- A field that holds several plain values, such as a Study's *Observation unit level hierarchy*, takes them in one cell separated by commas, `block, plot`, as a cell of the Excel workbook does.
- A field with allowed values is a dropdown of them, in a cell as in the form. A stored value outside the list is kept, shown as *(not allowed)*, so editing the row does not drop it. A field's suggested values are offered as you type, and any other value is accepted.
- Hover a column heading for the field's description and what a valid value is: required or optional, the type, pattern, range, allowed values, what it must refer to, and the rules that name it. It is the note the exported Excel heading carries, built the same way.
- Remove a row with its delete control. Rows are positional, so the table is redrawn after a removal and every remaining row keeps addressing its own item — including rows added since the page was opened.

### Filling several cells at once

A value that repeats down a column — the same protocol, unit, or growth facility for every row — can be entered once and applied to a block of cells.

1. Click the cell you want to start from.
2. Shift-click another cell in the same table. Every cell in the rectangle between the two is selected and highlighted.
3. Type the value in the cell you started from and press **Ctrl+Enter** (**Cmd+Enter** on macOS), or click **Apply to selection**.
4. Press **Escape** to clear a selection without applying anything.

The value is written to every selected cell, converted per column the same way a single cell edit is — a number column stores a number, a date column a date. The whole block is applied together and recorded as a single [version](versions.md), so undoing a bulk edit means restoring one earlier version rather than many.

Two kinds of cell are never written by a bulk apply, and are skipped even when they fall inside the selected rectangle:

- **Columns showing the parent reference** (greyed out, for example `investigation_id` on a Study table). This is the link between the row and the entity it belongs to; changing it would move rows to a different parent, which is done by editing the entity, not by filling cells.
- **Cells in a row that no longer exists** — if a collaborator deleted the row while your selection was open, the apply is refused as a whole and nothing is written, rather than partly applied. Reload the dataset and select again.

Selection spans one inline table. Cells in a different table, or in the entity form above it, are not part of it.

### Copying and pasting a block

A selected block can be copied out and pasted back, including to and from a spreadsheet.

- **Copy** — select a block and press **Ctrl+C** (**Cmd+C**). The block is placed on the clipboard as tab-separated rows, which Excel, LibreOffice, and Google Sheets paste as cells.
- **Paste** — click the cell the block should start at and press **Ctrl+V** (**Cmd+V**). Tab-separated text is read as a grid and written starting at that cell, one row per line.

Paste writes a different value to each cell, so it is the way to fill a column with values that vary. Like a bulk apply it is one request and one [version](versions.md), and it lands whole or not at all.

Where a pasted grid does not match the table, it is clipped rather than reshaped:

- Values falling past the last row or last column of the table are dropped. Paste does not create rows — add them with **+ Add Row** first.
- Values falling on a parent-reference column are dropped, and the remaining values keep their positions rather than shifting into the gap.

A value that is not valid for its column is stored as typed, as described under [Editing an entity](#editing-an-entity).

## Validating

Click **Validate** to check the dataset against its profile. The result lists issues per entity and field so you can correct them. Validation does not change the data.

What is checked is what metaseed's validator checks: field constraints (type, pattern, length, range, allowed values), required fields, the profile's validation rules, references between entities (a study id that names no study in the dataset), and identifiers the profile declares unique. An agent asking through the MCP `validate_dataset` tool gets the same report. Validation runs in the background on the server; on a dataset with thousands of entities it takes seconds, and other pages stay responsive meanwhile.

Ontology terms are checked as well, against the ontologies the field names: a term that does not exist, or that comes from another ontology or branch than the field takes, is an issue. A value that could not be checked is reported as *not checked*, not as valid and not as an error: a value that is not a term identifier (a label such as `leaf` instead of `PO:0025034`), or a lookup service that did not answer.

**Validate** in an entity's form checks that one entity the same way before you save it, ontology terms included.

The result also names any stored entity that could not be loaded — for example one whose entity type the current specification no longer defines. Such an entity is not shown in the tree and is not part of the dataset you are editing, so saving removes it; the validation panel is where you find out before that happens.

## Deleting an entity

Use the delete control next to an entity in the tree or on an inline-table row. Deleting an entity records a new version, so the change is reversible by [restoring an earlier version](versions.md#restoring-a-version).
