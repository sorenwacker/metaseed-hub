# Spec Builder

The Spec Builder is where you design custom metadata **specifications** — your own entity types, fields, relationships, and validation rules — instead of using a built-in profile. Open it from **Builder** in the header.

A specification exists in two states:

- **Draft** — editable; listed under **My Drafts**.
- **Published** — an immutable released version; listed under **Published Specifications**.

A draft is identified by its name and version within your account, so you can hold several versions of one specification as drafts at once, for instance the version in use and the next one. Creating or importing a second draft at a name and version you already hold is refused; a draft whose name arrives from a template or an import gets a suffix instead.

Both lists group the versions of one specification together, newest first, under a single card. A profile with three versions in progress, or four releases behind it, is one entry in the list rather than several cards carrying the same title, which is what made a list of a few specifications unreadable. The card carries the name, the description and the author of the newest version; each version is a row with its number, its date and its own buttons. Under **Published Specifications** the audience is on the card when every version was published to the same one, and on the row otherwise. Published specifications are grouped within the account they live in, so two accounts that each release a specification of the same name are two cards. A card is titled by the specification's display name; when two cards would carry the same title, as two drafts cloned from one template do, each title also names the specification in brackets.

## Creating a specification

1. On the Specs page, click **+ New Specification**.
2. Choose how to start:
   - **From Scratch** — an empty specification.
   - **From Template** — start from a provided template. Each template offers its versions with the newest selected. A template that cannot be loaded is reported on the form; no draft is created in its place.
   - **Import YAML** — upload an existing specification file (see [Publishing and sharing](publishing.md#importing-and-exporting-yaml)).
3. The hub asks for a name. Leave it empty and the hub names the draft: after the template, after the imported file, or with a numbered default.
4. The draft editor opens.

## The draft editor

The editor is metaseed's Spec Builder editor, the one metaseed's own web interface shows, working on the draft stored in the hub. It combines a diagram (ERD) canvas and a form editor, with **Profile**, **Rules**, **Notes**, **Checks** and **Comments** tabs in the sidebar, with **Share** above them. **Notes** holds Markdown notes kept with the draft, for whoever edits it; **Comments** is where people discuss it. Comments are threaded: a reply can itself be replied to, and the panel shows the whole thread at any depth. A reply to a comment that no longer exists — deleted while you were writing — is refused rather than posted as a new top-level comment.

On **Profile**, the name takes lowercase letters, digits and single hyphens between them, such as `my-profile`; the field converts what you type into that form, and a name in another form is refused. The version takes `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`. An edit the editor refuses, on **Profile** or in the entity, field or rule editor, changes nothing: the draft keeps what it held, and the editor says why.

The toolbar above the diagram arranges it the same way the [Explorer](../explorer.md) does: **Layout** by force, **Tree** as the containment tree with the root at the top. Its actions follow: **Preview**, the downloads, then **New**, **Save** and **Publish**.

### Entities

Click **New Entity** at the top of the sidebar, drag it onto the canvas, or double-click the canvas, to add an entity; then click an entity to edit it. From the entity editor you can rename the entity and mark one entity as the specification's **root**. Deleting an entity also removes the fields that nest it, which could hold nothing once it is gone, clears every reference to it, and drops a validation rule that applied to it alone.

#### SEEK mapping

For a specification whose datasets are pushed to FAIRDOM-SEEK, the entity editor has a **SEEK** section with the table-level settings the push reads:

| Setting | Purpose |
|---------|---------|
| Role | The ISA object this entity becomes in SEEK: Investigation, Study, ObservationUnit, Sample, Assay or DataFile. Empty for an entity SEEK does not receive. |
| ISA template | For the sample-level roles (ObservationUnit, Sample, DataFile), the title of the ISA Template installed on the SEEK instance whose columns this entity's fields are. Empty for a specification that builds its own Sample Types by nesting. |
| Extended metadata type | For the Investigation, Study and Assay roles, the title of the Extended Metadata Type on the instance that the entity's scalar fields are pushed into. |

These settings are what makes a dataset pushable: the SEEK controls appear on a dataset only when its specification has an entity with the Investigation role. ISA tags, by contrast, are a property of fields and are set in the field editor; they say what column a field is in a Sample Type.

The section shows the settings a specification already carries, including one imported from YAML, so a specification's SEEK mapping is visible wherever its entities are edited.

Saving the section changes only the three settings it shows. The settings it has no control for, an Extended Metadata Type's groups and an Assay's measurement and technology type, stay as they are, and the entity's SEEK mapping is removed only when nothing is left in it (#372).

### Fields

Add fields to an entity with **+ Field**. The diagram follows every field edit without a reload: adding, changing, moving or removing a field redraws that entity's box and its relationship lines, and the other entities keep their positions. Each field has:

| Property | Purpose |
|----------|---------|
| Name | The field's identifier |
| Type | `string`, `integer`, `date`, `ontology_term`, `entity`, `list`, and others |
| Required | Whether a value is mandatory |
| Description | Help text |
| Ontologies | For ontology-constrained fields, the source ontologies |
| Within Branch | For ontology-constrained fields, the term whose descendants are the allowed values |
| Reference Resolves | For reference fields, whether the referenced record must be in this dataset or may be held elsewhere |
| ISA tag | The ISA tag the field carries into a SEEK Sample Type attribute |

Every control the field editor shows is saved when you save the field, and clearing one clears the stored value; the same settings are reachable through the MCP `spec_update_field` tool.

Under **Markers** the field editor carries the declarative annotations a consumer of the specification reads: the identifier and label markers, the completeness tier, a human-readable label, a unit, an example value, allowed values, the ownership marker for relationship fields, and the DCAT property described below.

#### DCAT property

A [DCAT](https://www.w3.org/TR/vocab-dcat-3/) record describes a dataset for data catalogues: the discovery-level statement that it exists and where to get it, rather than what is inside it. Each field's **DCAT property** marker names the property of that record the field's value supplies; setting a field's DCAT property to `dct:description`, for example, makes that field's value the record's description. The marker is only read on the specification's **root entity**, because a record describes the dataset as a whole.

In the hub, only a release published to **Everyone** has a record, its [public record](../datasets/publishing.md#public-record), and it takes three properties from the data:

| Property | Fills |
|----------|-------|
| `dct:description` | The record's description |
| `dcat:keyword` | Keywords |
| `dcat:theme` | Themes |

Everything else in the record comes from the release itself: its title, link, license, creators, curators, source and dates, and the hub's operator as publisher and contact point. A contact field in the data never becomes the record's contact point.

The field accepts any value, and the input suggests the further properties metaseed resolves (`dct:title`, `dct:identifier`, `dct:issued`, `dct:license`, `dct:accessRights`, `dct:publisher`, `dct:relation`, `dct:source`, `dct:conformsTo`, `dcat:contactPoint`, `dcat:landingPage`), since DCAT-AP profiles define them and other tools that read the specification use them. They are kept in the specification and do not change a release's public record.

### Relationships

Relationships are expressed through fields whose type references another entity:

- Use type **`entity`** for a one-to-one relationship (for example, *Study* has one principal investigator).
- Use type **`list`** for a one-to-many relationship (for example, *Investigation* has many *Persons*).

Set the field's **Related Entity** to the target entity. A `list` field also defines a parent–child hierarchy: the related entity appears as a child in the entity tree.

| Relationship | Field type | Related entity |
|--------------|-----------|----------------|
| Investigation has many Persons | `list` | Person |
| Study has one principal investigator | `entity` | Person |
| Person belongs to an Organization | `entity` | Organization |

## Checks

The **Checks** tab in the sidebar reports what the draft looks like to metaseed. It separates two kinds of finding, because they call for different responses:

- **Problems** are defects. The specification does not build, so a dataset cannot be created from it until they are fixed — an undefined root entity, a field referring to an entity that is not there, a profile version that is not `MAJOR.MINOR`.
- **Advisories** are advice. The specification builds and works; something in it is probably not what the author intended. An advisory never makes the draft invalid.

The advisory reported today concerns the **identifier**. Every entity has one: the field whose value identifies a record, used wherever a record has to be named or linked. If no field is marked as the identifier, the first field that is not a reference is used. That inference is silent, so it is reported when the field it lands on is a weak choice — an optional free-text field with no pattern, allowed values, or uniqueness scope, whose name does not say it is an identifier. Such a field can be empty or repeated across records, so records become indistinguishable. Mark the intended field with the **Identifier** marker to settle it.

Neither kind blocks saving or publishing. The tab is a report, not a gate.

## Saving

Each edit to an entity, field, or rule is saved as you make it; there is no unsaved state to lose, and the editor shows no "unsaved" marker. **Save** re-checks that the draft has a name and records the draft as a whole.

An edit or a save is applied to the draft as it is stored when it arrives, so a change made since you opened the page, in another tab or by a collaborator who has access to the draft, is kept: the page may not show it until you reload. A save rewrites the draft's entire specification, so it is refused when another change is written to the draft while your save is in progress. You get "This spec changed somewhere else since you opened it" in the notifications rather than a success, because applying your copy would silently discard the other change. Reload the page to pick up the current version and reapply your edit. The refusal reached the editor only as an error status, which the page did not show, until hub #376.

Every save is checked against the rules of the specification format that the installed metaseed applies when it loads a specification, and a change that breaks one is not stored: the editor names the entity, the field and the rule, and the draft keeps the content it had before the change. For example, a pattern on a `list` field applies to each item, so the field needs **Items** set to `string`; a `list` field without an item type holds values of any type and takes no pattern. The same check applies when a draft is created, restored from a withdrawn specification or published. The field editor once stored such a change without checking it; a draft saved that way opens on the Repair page described below.

## A draft that no longer opens

A newer metaseed can refuse a specification it used to accept: a rule added to the specification format applies to every stored draft, including drafts saved before the rule existed. Such a draft opens on a **Repair** page instead of the editor. The page lists each problem with the entity and field it is in, and shows the stored specification as YAML. Correct the YAML and press **Save repaired specification**: the hub checks it against the current rules, saves it if it passes, and opens the editor. If it still fails, the page lists what remains. Only people who may edit the draft can save; others see the problems and who owns the draft.

A dataset built on such a draft cannot be opened until the draft is repaired; its page names the problem and links to the Repair page. A published specification is never changed in place: its page lists the problems, and the author publishes a corrected version.

## Next

- [Validation rules](validation-rules.md) — add custom constraints
- [Publishing and sharing](publishing.md) — import/export YAML, publish, and fork
