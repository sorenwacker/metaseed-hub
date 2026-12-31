# Datasets

A **dataset** holds metadata entities organized according to a **profile** specification. Datasets are the main objects you work with in the hub; the **Datasets** page lists every dataset you own or that has been shared with you.

## The dataset list

Open **Datasets** in the header. The list holds every dataset you own and every one shared with you, in two views you switch between with **Cards** and **Table** above the list; the hub remembers which you used last.

**Cards** show each dataset with its profile, version, last-updated date, and how many entities it holds; hovering over the count shows the number per entity type. A dataset shared with you through a collaboration carries the collaboration's name, and one shared with you in person is marked *Shared with me*. A card's facts each stay on one line; one that does not fit moves to the next line.

**Table** shows the same datasets one per row, with the columns **Name**, **Profile**, **Version**, **Entities**, **Updated** and **Access**, and is where you find one among many:

- **Search** matches the name, the description and the profile as you type; the list narrows without reloading the page.
- **Profile** narrows the list to one profile; the choice lists the profiles your datasets use.
- **Access** narrows the list to datasets you own, datasets shared with you by a person, or datasets reached through a collaboration.
- Click a column heading to sort by it; click again to reverse. The list arrives sorted by last update, newest first.

The filters live in the page address, so a filtered table can be bookmarked or sent to a colleague, who sees it narrowed the same way over their own datasets. Click a row to open the editor.

Below the list, **Published Datasets** lists the dataset releases published to you or to everyone. See [Publishing a dataset](publishing.md#finding-releases).

## Creating a dataset

1. Click **+ New Dataset**.
2. On the **Standards** tab, find the profile. Each card offers its latest version first, as **Create v1.2**; earlier versions are listed under **Older versions**. The supported profiles are listed in the [profiles reference](../reference/profiles.md).
3. Click **Create v…** for the version you want, or **With Example** beside it to start from that version's worked example. **With Example** appears only beside a version that ships one.
4. Name the dataset in the dialog that opens and confirm. The name is asked after the standard and version, as the local metaseed app asks it; a file import suggests the file's name, an example the profile's, and a repository import takes the name from the record and asks nothing.

A dataset name is unique within your account, and a deleted dataset keeps its name. A name you already use, or one held by a dataset you deleted, is refused and nothing is created; the form stays open and says why, so you can choose another name. The same applies when you import a file or a repository record. When creating a dataset fails for another reason, such as an accession that resolves to nothing, the form says that instead.

To start from a file instead of an empty profile, use the **Import File** tab. See [Importing and exporting](import-export.md).

## The dataset editor

The editor has three areas:

| Area | Contents |
|------|----------|
| Left sidebar | **+ &lt;Entity&gt;** buttons for entity types not yet added, **Share** and, for owners, [**Publish**](publishing.md) under the dataset's name, the dataset actions, and the entity tree |
| Center | The [entity overview](entities.md#the-entity-overview) with **History** and **Comments** tabs when no entity is selected; otherwise the form for the selected entity |

From the sidebar you can also **Validate** the dataset, open the **Graph** view, **Import** into the dataset and **Export** it. **Delete** stands alone at the foot of the sidebar, apart from the routine actions.

## Specification drift

Every save records the content hash of the specification the dataset was authored against. When you validate, the hub compares that stamp with the specification's current hash and reports **specification drift** if they differ — the specification changed after this dataset was written, so entities that were complete when you saved them may no longer be.

Drift is reported, not enforced: the dataset still opens, still edits, and still validates against the current specification. The report tells you why a dataset you had finished suddenly has issues.

Datasets saved before the hub started recording the stamp have none. Their provenance is unknown rather than unchanged, so no drift is reported for them; the stamp is recorded the next time the dataset is saved.

See:

- [Editing entities](entities.md) — entity tree, forms, inline tables, validation
- [Graph view](graph.md) — visualize entity structure
- [Versions and history](versions.md) — diff and restore
- [Publishing a dataset](publishing.md) — releases for a collaboration or the whole hub
- [Importing and exporting](import-export.md)

## Deleting a dataset

Click **Delete** (the red button at the foot of the dataset sidebar) and confirm. A dataset with a release still published cannot be deleted until the release is unpublished (see [Publishing a dataset](publishing.md#deleting-a-dataset-that-has-releases)). A deleted dataset is removed from your list and excluded from all queries. Deletion is a soft delete: see [Versions and history](versions.md#soft-delete) for what this means.

## FAIR exposure

A working dataset is not described publicly: it changes from one edit to the next, and only the people it is shared with can open it, so a record of it would point catalogues at something they cannot reach or cite. A dataset's description reaches catalogues and FAIR assessment tools through a release published to **Everyone**, whose [public record](publishing.md#public-record) is readable without signing in, answers content negotiation and carries signposting headers.

An opt-in FAIRness regression check runs F-UJI against a release link (`tests/test_fuji_fairness.py`; set `FUJI_URL` and `FUJI_TARGET`). It asserts the FsF score does not regress below a baseline, which is how a change that quietly removes a harvestability signal gets noticed.
