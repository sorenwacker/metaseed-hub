# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.103.3] - 270102

### Changed
- **Locked to metaseed 0.99.0, bound `>=0.99.0,<1`.** The dataset workbook (**Export**, **Import File**, **Import**) takes 0.99.0's Excel round trip: a record's value objects, such as an ISA Person's roles and comments, sit in its own row as JSON and come back inside it, where the import used to make records of them that belonged to nothing; a **Record key** column names each record that can hold others, and **Belongs to** names a holder by it when the holder has no identifier or shares it, so the records under it come back under it instead of at the top of the dataset. A workbook exported by 0.103.2 or earlier from an ISA or REMBI dataset is refused with one message that asks for a new export, because the values it lost cannot be read back from it.

## [0.103.2] - 270102

### Changed
- **Locked to metaseed 0.98.0, bound `>=0.98.0,<1`.** The hub reads a handed-in specification through 0.98.0's `SpecBuilder.from_yaml` and names a profile through `profile_display_name`, which 0.98.0 declares on its integration surface. The draft editor, drawn with metaseed's editor frame and scripts, takes 0.98.0's fixes with it: a failed save, a refused entity delete or a failed copy of the YAML is an error notification instead of the browser's alert box.

### Fixed
- **A specification file the hub refuses names each problem by entity and field.** **Import YAML** showed pydantic's error text, which locates a problem by list index (*entities.Agent.fields.1*) and links to pydantic's site, and the REST API's push said the same after *Not a profile document*. Both read the file through metaseed's `SpecBuilder.from_yaml`, the one reader of a handed-in specification, and say *Agent.roles: a pattern applies to each item of a list of strings, but this list holds no item type* (`tests/test_a_refused_import_names_its_fields.py`).
- **An import names its profile by its display name.** The bell said *Finished importing 3 ena records* and the import panel *ena, started ...*; both now name the profile as **New Dataset** does (*3 ENA records*), through metaseed's `profile_display_name`. The Explorer's own copy of that lookup, which read the oldest version's display name, is gone.
- **A comment of spaces is refused.** The comment box's *required* accepts spaces, and the route stored what was left after trimming them, so **Post** added an entry with an author, a time and no text. Dataset comments and the threads on drafts, specifications and releases now answer *A comment needs text.* and add nothing; both take the text from one function, `comment_threads.comment_text`.
- **A refused comment, reply, reaction or version request is shown, and the list stays.** These routes answered an htmx request with a bare error element, which metaseed's script swaps in where the answer would have gone, so the whole comment list or version history was replaced by one line. They answer with an error notification through `render.refusal`, which metaseed's script moves to the notification area. `tests/test_refusals_are_notifications.py` fails on a 4xx answer written as a bare error element.
- **Every date is written in ISO 8601, in UTC.** The pages wrote dates three ways: *2027-01-02*, *270102 13:48 UTC* and *Jan 02, 13:48*, the last without a year, on comments and the version history. Two template filters, `day` and `moment`, write them all; `tests/test_dates_have_one_format.py` fails on a template that formats a date itself.

## [0.103.1] - 270102

### Changed
- **Locked to metaseed 0.97.1, bound `>=0.97.1,<1`.** The Explorer calls 0.97.1's `nameProfiles`, `profileName` and `nodeIsVisible`. The pages the hub draws with metaseed's scripts and routes take 0.97.1's fixes with it: the dataset graph's **Hierarchical** layout stacks the records a parent holds that hold nothing, five to a column, and disables the physics controls while the tree is shown (`graph.js`); an ontology field's search dialog looks for the word typed in the field (`lookup.js`); **Layout** after **Tree** in the Explorer spreads the entities out again (`erd-common.js`); the HTML comparison report colours each state as the canvas does; and the Spec Builder links its scripts and stylesheet by content hash.

### Fixed
- **The Explorer tells two versions of one profile apart and hides only what is unchanged.** Comparing MIAPPE 1.1 with 1.2, the *Show/Hide* switches read *miappe* and *miappe*, and unticking *Common* hid every entity present in both profiles, changed ones included. The page now calls metaseed 0.97.1's `nameProfiles`/`profileName` and `nodeIsVisible` instead of its own copies: the switches read *Only in MIAPPE 1.1*, *Only in MIAPPE 1.2* and *Unchanged*, the legend says *Unchanged*, and modified and conflicting entities stay on the canvas. Gated by `tests/test_no_forked_code.py::test_the_explorer_names_and_filters_profiles_as_the_library_does`.

## [0.103.0] - 270101

### Added
- **A tutorial: Work on a dataset with a colleague.** Two people of one collaboration say yes to sharing their names, share a dataset as editor, change a record, comment and reply, read the change in History, and open the dataset to the collaboration, in ten steps with screenshots (`docs/tutorials/work-with-a-colleague.md`). `tests/test_selenium_tutorial_work_with_a_colleague.py` walks it in two browsers as two people it creates in Keycloak, and runs in CI's browser job. `make tutorial-screenshots` walks it against a throwaway stack of its own (`scripts/tutorial_stack.py`: Postgres, Redis and Keycloak on ports 17432, 17379 and 17080, random passwords, removed afterwards) and saves the screenshots. `tests/test_tutorials_run.py` fails when a tutorial has no walk, shows other screenshots than its walk takes, misses one, or is not in the navigation.

### Changed
- **Locked to metaseed 0.96.1, bound `>=0.96.1,<1`.** The hub draws notifications with metaseed's `notifications.js`, which shows a refused answer from 0.95.0 on, and New Dataset asks `metaseed.web.standards.standard_choices`, which 0.95.0 declares on its integration surface; metaseed 0.95.0 was not published to PyPI. The entity form draws its text values with 0.96.1's `partials/text_value.html` and reads submitted values and cells through its `form_value` and `cell_value`.

### Fixed
- **A record saved with one field changed keeps the line breaks of its other values** (metaseed #912). The entity form drew every text value in a one-line text box, which drops line breaks, so a colleague who changed only an Investigation's title stored its description without its line breaks, and the version's diff listed the description as their change. The form draws its text values with metaseed's `partials/text_value.html`, which gives a value holding a line break a box of several lines, and the entity form reads submitted values through metaseed's `form_value` instead of a parser of the hub's own (`tests/test_selenium_tutorial_work_with_a_colleague.py`, step 8).
- **A table cell of a list of plain values stores the values it holds.** The cell route stored `block, plot` as one string, which the model refuses as not a list; it reads a cell through metaseed's `cell_value`, which splits such a cell at its commas as metaseed's own table and the workbook do (`tests/test_a_list_cell_is_split_at_commas.py`).
- **The Welcome page asks the collaboration question.** A first sign-in opens the Welcome page, which did not ask whether to share your name and email with your collaborations, so a newcomer was not listed for colleagues or suggested when they shared until they opened the dataset list or Collaborations. It now asks, as the documentation said (`tests/test_people_consent.py`).
- **A dataset shared with you in person says so on its card.** Its card looked like one of your own; it now carries *Shared with me*, as the table's Access column did (`tests/test_collaboration_pages.py`).
- **A card's facts keep to one line each.** With a mark such as *Shared with me* on the card, the profile and the date broke over two lines; a fact that does not fit now moves to the next line whole.
- **A collaboration is named by its name in the Share dialog.** The Share button's summary, the dialog's grant rows and the refusals for a collaboration showed its key, such as *example:metaseed*; they now show its name, as the rest of the hub does.
- **The Share dialog's email box turns red only once you leave it.** It turned red at the first letter typed, before the address could be complete (`tests/test_selenium_sharing.py`).
- **The dataset sidebar no longer slides sideways after a share.** The collapse toggle sticks out 12 px past the sidebar, which clipped it with `overflow: hidden` but could still be scrolled, and a share scrolled it; the sidebar now clips with `overflow: clip` (`tests/test_selenium_sharing.py`).
- **One notification script on every hub page.** The hub drew notifications with four copies of its own (`showToast` in `hub.js`, the Explorer's `showNotification`, a 3 s timer in the Spec Builder's draft result, an after-swap timer in `hub.js`), and each removed an error after a few seconds; the Explorer's copy wrote the message into the page unescaped. The hub now loads metaseed's `js/notifications.js`, which keeps an error until it is closed. `tests/test_one_notification_script.py` fails on a second definition.
- **A refused publish says why, in the Publish dialog.** The refusal (an ORCID iD that is not one, validation errors, a draft specification, content already published) answered 400, which htmx discards, so the dialog did not change. metaseed's `notifications.js` now draws an HTML refusal where the answer would have gone, and the route answers with an alert for the dialog instead of a notification, which would sit under the modal (`tests/test_selenium_publish_refusal.py`).
- **New Dataset offers each version's own example.** The standard card offered *With Example* for the latest version whether the chosen version shipped one, and labelled the latest *(latest)*. The card now lists the standards from metaseed's `standard_choices()` and draws them with its `version_choices` macro: *Create v1.2* for the latest, older versions under *Older versions*, and *With Example* only beside a version that has one (`tests/test_new_dataset_offers_each_version_s_example.py`).

## [0.102.0] - 261229

### Changed
- **Locked to metaseed 0.91.2, bound `>=0.91.2,<1`** (metaseed #484, #878). The hub uses `MetaseedClient` members and names, such as `build_workbook_from_client`, that 0.90.0 does not have (0.91.0 was never published, and 0.91.1 without its BrAPI plugin). MIAPPE 1.1 `Study.investigation_id` and MIAPPE 1.1 and 1.2 `FactorValue.factor_id` now declare their references: under its holder each is set from the parent and shown *(auto)*, and validation now reports a FactorValue under an ObservationUnit whose `factor_id` names no Factor in the dataset. A workbook export greys a parent link only in the rows where it is one.
- **The hub reaches records only through `MetaseedClient`** (metaseed #484, ADR 008). The hub asked `ProfileFacade` for engine helpers, read and wrote the engine's model instances on `TreeNode.instance`, and unwrapped clients with `MetaseedClient.from_facade(...).facade`; metaseed now keeps the engine behind the client and removes those. `AppState.client` holds a dataset's records, writes pass values to `AppState.add_node` and `update_node`, a record's values are `TreeNode.data`, and the forms, tables, imports and MCP tools read an entity type's fields from `EntitySchema`. `ensure_dataset_facade` and `ensure_dataset_facade_for_write` are renamed `load_dataset_state` and `load_dataset_state_for_write`, `FacadeLoadError` is `ClientLoadError`, and `EntityService.get_helper` is `get_schema`. What a user sees does not change. `tests/test_metaseed_coupling.py` fails on a hub module that imports `metaseed.engine` or `metaseed.facade`, names `ProfileFacade`, or reaches for `get_helper`, `require_helper`, `facade`, `from_facade` or `get_or_create_facade`.

## [0.101.0] - 261224

### Changed
- **Locked to metaseed 0.90.0** (metaseed #879, #877). A record's parent link, such as a Study's `investigation_id`, is set from the record it sits under, whatever a form, table or import sent; a dataset read from the database whose links contradict its tree has them set from the tree. The record tables leave a list reference, such as MIAPPE's `Event.observation_unit_ids`, editable. The Spec Builder no longer offers *Parent Ref*, and a stored `parent_ref` reads as `reference`. The bound stays `>=0.88.0,<1`.

## [0.100.0] - 261223

### Changed
- **Locked to metaseed 0.89.0** (metaseed #575). A health-ri-core dataset's DCAT export is now its catalogue graph (catalogue, datasets, distributions, services and agents), which conforms to the Health-RI core 2.0 shapes; before, it was one blank `dcat:Dataset` built from the root. The bound stays `>=0.88.0,<1`, as no hub code needs 0.89.
- **The FAQ says how to restrict a field's values.** The Spec Builder's Constraints, the MCP tools' parameters, and metaseed's `spec add-field --set 'constraints={...}'`, which reads the object as JSON and was shown nowhere; `update-field` replaces all of a field's constraints.
- **Runs on metaseed 0.88.0** (#397). The tables need `metaseed.web.tables`, first released in 0.88.0, so the bound is `metaseed[all]>=0.88.0,<1`.
- **`hub.css` is split into nine parts under the 1000-line limit** (#434). `hub.css` holds only `@import` rules that load the parts in their former order, each by its content hash, since nginx serves `/hub/hub-static/` for a week as immutable; `make stylesheet` and a pre-commit hook write the hashes with metaseed's `stamp_stylesheet`. The size gate now counts stylesheets, scripts and templates under `src`. Tests read the rules of `hub.css` and the library's `style.css` through `stylesheet_text`, and a gate fails on a test that opens either file itself: one test checking that a rule is absent would otherwise have passed on the empty entry file.
- **A Renovate run fails when it cannot push a branch or write its dashboard** (#386). Its token was refused on every run since 2026-12-12 and each run still passed; the workflow now reads Renovate's log and fails on those errors. The token itself still needs write access to Contents, Pull requests, Issues and Workflows.
- **The entity form's Validate reports ontology terms by metaseed's rule** (#393). The route turned each term verdict into an error or a *not checked* line itself; it now calls `metaseed.validators.term_finding.term_finding`, which metaseed's validators use. What it reports does not change. `tests/test_term_verdicts_are_read_by_metaseed.py` fails on a hub module that reads `.is_problem` or `Outcome.NOT_CHECKED`.
- **The dataset graph, the workbook and the download names are metaseed's** (part of #397). The hub's `build_graph`, `export_to_bytes`, `build_workbook` and `generate_filename` copied `ProfileFacade.to_graph`, `metaseed.workbook.export.workbook_bytes` and `MetaseedClient.export_filename`; they are gone. A download of a dataset whose root is not keyed on `unique_id`, such as ENA (`alias`), ISA (`identifier`) or Darwin Core (`occurrenceID`), was named `YYMMDD-<profile>-<version>-export`; it now carries the root's identifier.
- **A gate holds the hub off metaseed's private engine members** (metaseed #484, ADR 008). `tests/test_no_private_engine_reads.py` fails on a hub module that reads a private member of a facade, graph, client or helper; the hub reads none today, and metaseed's suite holds metaseed to the same rule.
- **A record's tables under Related Entities are metaseed's; the hub passes the rows** (#397, metaseed ADR 013). The hub's `build_inline_tables` and its column, ontology, reference and allowed-value helpers copied `metaseed.web.tables`, and are gone. `record_tables` in `ui/helpers/tables.py` passes metaseed's `inline_table` the rows: a record's stored children, or the values the record itself holds for a list of plain values and a single entity. A new row is rendered from `partials/record_table_row.html`, the template every row is. The Python-built row had no dropdown of allowed values and no suggestions, and is gone with `_build_entity_row_html` and `_build_primitive_row_html`. The table template is now `partials/record_table.html` and no longer shadows metaseed's `partials/inline_table.html`. What changes for a user: the column naming the parent is found by what it references, not by the name `<parent type>_id`, so a Sample naming its Project in `project_ref` shows that column greyed out and filled from the parent. A new row's parent reference is filled with metaseed's `parent_reference_values`, and its identifier is the type's identifier field. Clearing a single entity shows its empty row to fill in again instead of a note. The entity form clears a field ending in `_id` when it is emptied; it kept any such field, as if it named the parent, which the form does not show. In MIAPPE 1.1 (`Study.investigation_id`) and MIAPPE 1.1 and 1.2 (`FactorValue.factor_id`), the column declares no reference, so it is now editable and not prefilled; metaseed #878 tracks declaring it. `tests/test_record_tables_are_metaseed_s.py` fails on a hub module that writes a table row in Python or names the parent column itself, and replaces `tests/test_one_parent_reference_rule.py`, whose rule is now metaseed's.
- **The draft editor is metaseed's editor frame with the hub's parts in it** (#426, metaseed ADR 012). `spec_builder/base.html` was a copy of metaseed's page frame, shadowing it, and its script was a hand-kept copy of metaseed's wiring; the copy left out the functions the entity panel calls (#429). The page is now `spec_builder/draft.html`, which fills metaseed's `editor_frame` with Share, the Checks and Comments tabs and New, Save and Publish, and loads metaseed's scripts through `editor_scripts`; the hub's own script is `spec-builder-lookup.js`, the ontology lookup against `/api/ontology/suggest`. The editor gains metaseed's Hide button in the entity panel, and New Entity opens its dialog on a click; the page's addresses come from the root path rather than a literal `/hub`. The `hub.css` rules for the old page are gone. `tests/test_the_draft_editor_is_metaseed_s.py` fails when a hub template holds the frame's panels, dialogs or core script, and `tests/test_the_served_draft_page.py` renders the page and fails on an inline handler no loaded script publishes.

## [0.98.1] - 261222

### Fixed
- **The entity editor's Apply and Delete work in the hub** (#429). Since #395 the editor's routes are metaseed's, but the page's script still published only a hand-picked list of metaseed's editor functions and rewrote the entity form's body for the hub's old routes. Apply called `updateEntity`, which the page never defined, so the form fell back to a plain browser submit and a rename, description or SEEK setting was lost; Delete Entity called the missing `deleteEntity` and did nothing. The script now publishes every function of metaseed's editor core, as metaseed's own page does, and posts the entity form whole. `tests/test_selenium_entity_details.py` renames an entity, sets its SEEK role and deletes one in the hub's editor.

## [0.98.0] - 261221

### Changed
- **The MCP Spec Builder tools are metaseed's** (#423). The hub's `_spec_tools` and `_rule_tools` defined their own copy of metaseed's 20 tools, which had drifted: the hub's `spec_create` set no display name or ontology, it had no `spec_compare`, and its replies and refusals had a different form. The hub now registers metaseed's tools with `register_spec_builder_tools` against `DraftTableSpecStore` (`mcp/_spec_drafts.py`), which opens and commits the caller's own drafts through the draft table's one save path, with its revision check. What changes for an agent: `spec_create` takes `display_name` and `ontology`; `spec_compare` is new; a refusal is replied as `{"error": ...}` instead of raised; `spec_validate` names its defects `issues`, not `problems`; `spec_preview_yaml` replies with the YAML itself; an edit replies with the draft's address, its summary and its `issues`; `spec_import_yaml` no longer accepts a draft nested under a `spec` key. `tests/test_mcp_spec_tools_are_metaseed_s.py` fails when the hub defines a spec tool of its own. Runs on metaseed 0.86.0, which first defines the tools against a host store, so the bound is `metaseed[all]>=0.86.0,<1`.

## [0.97.0] - 261221

### Added
- **A Notes tab in the draft editor** (#395). Markdown notes kept with the draft, for whoever edits it, beside the Comments where people discuss it. They come with metaseed's editor and are stored in the draft's `spec_data`.

### Changed
- **Runs on metaseed 0.85.1** (#395). The editor mount needs `metaseed.web.spec_editor.editor_url`, `metaseed.web.downloads.attachment_headers` and the declared `SpecBuilderState`, all first released in 0.85.1, so the bound is `metaseed[all]>=0.85.1,<1`.
- **The draft page and the coupling gate ask metaseed** (#395). The page takes the editor's address from `metaseed.web.spec_editor.editor_url` with the prefix the editor is mounted at (`EDITOR_PREFIX`), so the page's panels and metaseed's partials post to one place; `tests/test_the_draft_editor_is_metaseed_s.py` fails on a page that builds it. `tests/test_metaseed_coupling.py` applies metaseed's `integration_surface.allows` instead of its own copy of the rule.
- **The draft editor is metaseed's** (#395). The hub mounts `metaseed.web.spec_editor` at `/spec-builder/{draft_id}` with `DraftTableStore`, which loads a draft with `load_state_for_draft`, refuses a viewer's change with `require_edit_role`, and stores each edit through `save_state_to_draft`. The hub's own entity, field, rule, profile-metadata, preview and download routes, their partials, its field and rule form parsers and its `SpecBuilderState` class are gone; the state is metaseed's, stored by `stored_state` and read by `state_from_stored`. What changes for an author is what metaseed's editor does: the rule editor offers the rule type, the entity editor carries its help, a profile name outside lowercase-hyphen form is refused instead of converted, and deleting an entity removes the fields that nest it instead of leaving them empty. `tests/test_the_draft_editor_is_metaseed_s.py` fails when an editing route comes back in the hub. Requires the next metaseed release.

### Fixed
- **A record identifier cannot add parameters to a download header** (metaseed #863). The dataset YAML and Excel exports name the file after the root record's `unique_id`, and the YAML export wrote it into `Content-Disposition` unchanged: an identifier `x"; filename*=UTF-8''evil.html` set the name the browser saved. Every hub download (dataset workbooks, YAML and adapter exports, releases and their DCAT records, specification documentation, comparison reports, SEEK ISA Templates) names its file through metaseed's `attachment_headers`; the hub's `safe_filename` and the explorer's and SEEK route's own cleaning are gone. `tests/test_download_headers_are_not_user_shaped.py` fails on a header written in the hub. A name with a space or quote now keeps a hyphen in its place (`my-draft-1.2.md`, not `mydraft-1.2.md`).
- **The MCP `list_ontologies` tool asks the configured term sources** (#392). It made its own OLS4 request, which bypassed the service's rate limiter and User-Agent and turned any HTTP error into "could not be reached". It now asks metaseed's term router (`list_ontologies_sync`, off the event loop), as metaseed's own MCP tool does. So the listing comes from the first source that can list ontologies, carries each ontology's homepage, and reports an outage as *not checked*. `tests/test_term_sources_are_adapters.py` no longer exempts the module, and counts `list_ontologies` among the entry points that must ask the router.
- **A rate-limited answer is "not checked", never a failure** (#394). The repository import, SRAM token introspection and the SEEK connection check each had their own copy of metaseed's did-not-answer rule, stopping at server errors. So a repository answering 429 had the accession reported as failed, a 429 from SRAM with a body was read as SRAM's answer and could refuse a valid token, and SEEK's 429 read as an error to fix. All three now ask `metaseed.availability.service_did_not_answer`: a transport failure, a 429 or any 5xx. `tests/test_one_did_not_answer_rule.py` fails on any hub code that compares a status with 500 or names 429 itself.
- **Only allowed values restrict a field; suggested values stay suggestions** (#400). The dataset table offered a field's suggested values (`options`) as a dropdown of its only choices, which showed a stored value outside them as empty. The entity form read `constraints.enum` itself, did not offer suggestions, and dropped a stored value outside the allowed list on the next save. Both now read metaseed's `allowed_values` and `options` (metaseed #776), through one set of template macros (`partials/value_choices.html`). Allowed values, or a validation rule's enum, make a dropdown that keeps and marks a stored value outside it as *(not allowed)*. Suggested values are listed beside a text box that accepts any value. A single nested entity's cells get the dropdown and suggestions too. `tests/test_suggested_values_stay_suggestions.py` holds it, and it fails on any hub code that reads a field's `constraints.enum` itself.
- **The field editor's Cancel stays in the draft** (metaseed #857). metaseed's field form took Cancel from `entity_url`, which rendered it as `/entity/<name>`, outside the hub. The form now comes from metaseed's editor mounted under the draft, which takes it from `editor_url`. `tests/test_spec_builder_routes.py` checks the rendered Cancel URL.
- **A push to SEEK names controlled-vocabulary terms by their ontology IRI** (#401). The push built and ran the provisioning plan itself, without term sources, so every vocabulary it created on SEEK held labels only, and later pushes reused those vocabularies by title. It now calls metaseed's `provision_profile` with the hub's term sources: a term gets the IRI of the ontology term whose label matches it exactly, and stays label-only when none matches or the sources do not answer. `tests/test_seek_push.py` fails on any hub code that builds or runs the plan itself.
- **Integration switches do not change validation** (#401). The per-user Integrations switches govern importing, exporting and pushing; validation runs the checks of every installed plugin for the dataset's profile, such as PRIDE's ProteomeXchange submission rules, so collaborators, agents and the release check get the same report. This was already the behaviour; `tests/test_validation_ignores_the_integration_switches.py` now holds it.

## [0.96.0] - 261220

### Added
- **The admin dashboard measures MCP use** (#414). A new **MCP use (last 30 days)** section shows the users who called a tool on the MCP endpoint, the calls per day and the calls per tool; the User Directory gains a **Last MCP call** column. Every tool call passes through one counting entry point (`metaseed_hub.mcp._usage`) and is counted once its credential is accepted, whether or not the tool then succeeds. Stored are a count per tool and day (table `mcp_tool_calls`) and `users.last_mcp_call_at`; no arguments, results or dataset names. Needs the migration `261218_mcp_tool_calls`; counting starts when it is deployed. `docs/administration.md` (MCP use) and `docs/mcp.md` say what is recorded; `tests/test_mcp_calls_are_counted.py`, `tests/test_usage_stats.py` and `tests/test_admin_shows_mcp_use.py` hold it.

### Changed
- **Runs on metaseed 0.84, and imports nothing from metaseed's web package** (#413). metaseed 0.84 declares its packaged template and static directories in `metaseed.ui_assets`; the hub reads them there, and the boundary module `ui/metaseed_ui.py`, which derived them from `metaseed.ui`, is gone. `tests/test_metaseed_coupling.py` now fails on any hub import of `metaseed.ui`.

### Fixed
- **A dataset form with typed values asks before it is left** (#410). **← Overview**, **Back to parent** and another entity in the tree replaced the form and dropped what was typed without a word. The hub now loads metaseed's `unsaved-form.js` (metaseed #845) and marks the entity form with `data-unsaved-warning`, so these ask first; Save, inline-table cells and **+ Add** do not. `tests/test_typed_forms_ask_before_they_are_left.py` and a browser test hold it.

## [0.95.0] - 261218

### Added
- **`spec_export` on the MCP endpoint returns a specification as Markdown, a fields CSV or an Excel workbook**, Markdown and CSV as text and a workbook as base64, as metaseed's own MCP server does: one of the caller's drafts, or a built-in or published profile they can see. It is the documentation the spec builder and the explorer download, written by metaseed's exporter (metaseed#565).
- **The explorer downloads the comparison of two profiles** (#408). While two profiles are compared, **MD** and **CSV** give metaseed's comparison report (for two versions of one profile, the change report: version bump, breaking changes, compatible changes; CSV one row per change) and **HTML** opens it as a page in place of **XLSX**. The report is metaseed's `comparison_report`, read through the loader the explorer compares with, so it covers the specifications the caller may open.
- **`make next` runs the hub against metaseed's unreleased main** in a container on `localhost:7001`: metaseed's wheels built from a checkout, installed over the locked environment as a deploy installs the hub, against the development stack, so the browser tests show before a metaseed release what the hub must change to take it (`docs/developer/contributing.md`). The port is published on the host's 127.0.0.1 only and the build context is an allowlist without `.env`; `tests/test_the_next_metaseed_container_stays_local.py` holds both.

### Changed
- **Runs on metaseed 0.83, and imports only what metaseed exports or declares** (#403). `tests/test_metaseed_coupling.py` reads `metaseed.__all__` and `metaseed.integration_surface` from the installed metaseed and fails on any other metaseed import in the hub, so an internal name cannot become contract by accident. The hub moved off the paths metaseed kept only for it: the editing session from `metaseed.session.state` (#405), the workbook reader and writer from `metaseed.workbook`, heading notes from `metaseed.specs.heading_note`, and a specification's documentation from `metaseed.specs.documentation` (#402); a draft's summary for agents is `SpecBuilder.summary()` (#404). The boundary module `ui/metaseed_ui.py` now only names metaseed's packaged template and static directories.
- **A documentation download in an unknown format is not found** (#402). The explorer's and the spec builder's documentation routes served Markdown for any format but `xlsx` and `csv`; they now answer 404, and the file name goes through `safe_filename`, since a draft's name is the user's text.
- **Publishing asks metaseed's `bump_satisfies` whether the declared version bump is enough** (#406), the answer metaseed's MCP `spec_compare` and the comparison report give, instead of a ranking table of the hub's own; `tests/test_no_forked_code.py` fails on such a table.

### Fixed
- **metaseed's scripts find `escapeHtml` on every hub page** (#396). metaseed 0.83 defines it once, in `escape.js`, and its scripts no longer carry their own; the hub loads `escape.js` in the head of `base.html`, before any page's scripts, so the graph, lookup results, the explorer panel and ontology autocomplete keep working. `tests/test_metaseed_scripts_load_after_escape.py` holds the order.
- **The anti-fork gates agree with metaseed 0.83** (#407). The function gate reads every directory of the installed metaseed package, so an editable install with plugins in their own directories gives the same answer as a release; the copies metaseed no longer has leave its list; and the hub's draft repair page is `spec_builder/repair_draft.html`, so it no longer shadows metaseed's file repair page.
- **The spec builder accepts a field name with a hyphen, as metaseed does** (#398). The hub carried its own copies of six spec-builder helpers (`create_empty_spec`, `clone_spec`, `spec_to_yaml`, `list_available_templates`, `validate_entity_name`, `validate_field_name`); its `validate_field_name` refused `sample-id`, which metaseed's spec builder accepts and saves. The hub now calls metaseed's; for the 17 shipped profiles the YAML, the template list and an empty specification are identical to the copies'. `tests/test_no_forked_code.py` reads the library's function names from the installed package instead of a hand-kept list, so a new copy fails it; four known copies of metaseed's UI services are listed with #397.
- **A repository import job no longer holds a database transaction while the repository answers** (#383). Its first read opened a transaction that stayed open across the first fetch, holding a pooled connection and its locks for as long as the repository took.
- **Check SEEK finds ISA Templates as the push does** (#350). It compared the download's titles exactly, so Templates installed from a download made before titles carried the version were called missing although the push uses them, and a title several Templates carry was called installed although the push refuses it. It now uses metaseed's `installed_templates`, and names a doubled title with its Template ids.
- **A Spec Builder save refused for a change made elsewhere says so** (#376). When another change was written to the draft while a save was in progress, as from the second production worker, the save was refused with a 409, which htmx does not show: the edit was refused without a word. The refusal now arrives as a notification, as a save refused for breaking a rule does. The Spec Builder docs said a change made in another tab since the page was opened refuses the save; such a change is picked up, and only a write during the save is refused.
- **The SEEK ISA Templates button names where SEEK 1.18 installs them** (#375): Server admin, Enable/disable features, Add default Templates. Its tooltip said Templates, populate, which SEEK 1.18 does not have.
- **The tests no longer read the checkout's `.env`** (#365, #348). A developer's `ADMIN_ROLE` there failed three admin-notification tests that CI, which has no `.env`, passed; the session now runs on the defaults, and those tests set the admin group they use.
- **The Spec Builder no longer stores a specification it cannot open again** (metaseed #540). The field editor changed the field in place without the checks metaseed applies when a specification loads, so a `list` field could be saved with a pattern and no item type, and the draft then opened only on the Repair page and its datasets not at all. Every save, draft creation, restore and publish now checks that the result loads; a change that breaks a rule is not stored, the field editor names the field and the rule, and the draft keeps what it held.
- **Saving an entity in the Spec Builder keeps its SEEK measurement and technology type** (#372). The editor rebuilt the entity's SEEK mapping from the settings it shows, so a description edit of an Assay dropped both. A save now changes only what the form shows.

## [0.94.0] - 261211

### Changed
- **Runs on metaseed 0.81.** A public MetaboLights study, PRIDE project, BrAPI trial or ENA project imported from the repository import page (for users with that feature) now passes its profile: the importers were measured against the real services and corrected. Large ENA projects no longer fail on a timeout.

## [0.93.0] - 261211

### Changed
- **Runs on metaseed 0.80.** A push to SEEK puts an assay with no materials in a stream of its own, instead of next to another assay whose materials SEEK then refused; a re-push puts a new assay in a stream of its own and reports an assay SEEK linked elsewhere instead of failing on each of its samples; Check SEEK and Set up match a vocabulary by its set of terms, in any order. The SEEK import brings back every sample of a study, including those no assay uses, and nests a data file under its material.

### Fixed
- **Forking a published specification follows its audience** (#363). The fork copied any specification by id, so a signed-in non-member holding the id of a collaboration-only specification, or of a withdrawn one, got the whole document as a draft. It now forks only a published specification the caller may see, and answers 404 otherwise.
- Deleting a spec draft that datasets use no longer tells the user to migrate them; the hub has no way to move a dataset to another profile version.

## [0.92.0] - 261210

### Changed
- **Runs on metaseed 0.79.** The SEEK adapter now comes from the `metaseed-seek` distribution. With it: a field's allowed values entered under *Options* show as a dropdown in the entity form; a push to SEEK reuses a sample only when its values equal the row's, and reports which records were created and which were already on SEEK; **Check SEEK** compares Study and Assay types by content and reads them faster; the ISA Templates file is named with the specification version; the Spec Builder warns about a template title without the version; and a field saved with the pattern `None` by an earlier Spec Builder accepts its values again (metaseed #541).

## [0.91.0] - 261210

### Added
- **A draft that the installed metaseed refuses opens on a Repair page** (metaseed #540). A rule added to the specification format applies to drafts saved before it: a draft with a `list` field holding a pattern and no item type, refused since metaseed 0.69.0, answered every page with a server error, and so did the datasets built on it, with no way for the author to fix it. The page lists each problem by entity and field and shows the stored specification as YAML; an editor corrects and saves it, checked against the current rules before it is stored. Any other page reading such a draft names the problems and links to the Repair page, and a dataset built on it says why it cannot open and offers **Repair the specification**.
- **Admins see every stored specification the running metaseed refuses**, under **Specifications that do not load** on the dashboard, with its owner, the problems and the Repair page. These pages no longer fail, so they do not reach the error list; after a metaseed upgrade this is the set the new rules made unusable.
- **A user FAQ** in the documentation: SEEK set-up for a new model, pushing part of a dataset, how the Explorer matches entities and fields, copying from another specification, and allowed values shown as text boxes.
- **A dataset's members, comments, versions and releases are readable through the REST API and the MCP endpoint**, read-only: `GET /api/datasets/{id}/members`, `/comments`, `/versions`, `/versions/{number}` and `/releases`, and the tools `list_dataset_members`, `list_dataset_comments`, `list_dataset_versions`, `get_dataset_version` and `list_dataset_releases`. A script or agent can now see what a dataset holds beyond its entities before replacing it. Sharing, publishing and commenting stay in the web interface.

### Changed
- **The SEEK page and docs name SEEK 1.18's path for uploading ISA Templates**: Server admin, Enable/disable features, Add default Templates (metaseed #530). *Templates, Populate Templates* does not exist there.
- The SEEK documentation explains why profile-named ISA Template titles carry the version.

## [0.90.0] - 261205

### Changed
- **Runs on metaseed 0.78.** The standard profiles and the ENA, PRIDE, MetaboLights and BrAPI adapters now come from metaseed's plugin distributions, and the example datasets from the plugins that carry them.
- **Profile versions may carry a PATCH component** (#340): `1.2.1` for a change to descriptions, display names, labels or examples only. The publish gate accepts a PATCH bump for such a change, orders published versions by all three parts (`1.2.10` after `1.2.9`), and refuses `1.2.0` when `1.2` is already published, and the other way round, since they are the same version. The builder's Version field states the format and checks it as you type.
- **Excel export:** `Belongs to` holds the bare identifier of the holding record, with its type in a `Belongs to type` column (metaseed #487), so sheets join on it directly.
- The deployment of the hosted hub (the Ansible playbook, the production compose file and the operations documentation) moved to a private repository, because it describes the host. The Content-Security-Policy is defined once, in `security_headers.py`; the deployment checks its nginx copy against it. The development realm and the tests name an example organisation for the admin group.

## [0.89.0] - 261202

### Fixed
- The browser tests in CI run the development stack in debug mode. Since the hub refuses to start outside debug mode with development settings, every browser test on `main` had failed because the app did not start; a test now fails when a CI job starts the app without debug mode or deployment settings.

### Changed
- Matomo and its MariaDB run on a container network of their own, separate from PostgreSQL and Redis; Redis requires a password; MariaDB's root password is no longer the Matomo user's; and nginx sets the forwarded headers Matomo trusts instead of passing on the client's (#329, security review 261202). Both new passwords are generated on the host by the playbook. Applying this needs `ansible-playbook deploy.yml --ask-vault-pass --tags containers,config,nginx` from `ansible/`.
- The daily container update applies a compose change from `main` only when it changes image pins. Any other change is refused and logged, and waits for the playbook, which a merge to `main` cannot run (#324).
- Secrets are scanned for with gitleaks: the pre-commit hook scans staged changes, and a CI job scans every commit, pinned to gitleaks 8.30.1 with its checksum checked (#328, security review 261202). The two findings in the existing history, a placeholder token in a docs example and minified property names in the vendored vis-network bundle, are recorded in `.gitleaksignore`.
- What reaches the server and the docs site is pinned (#330, security review 261202). Ansible connects to `metaseed.ewi.tudelft.nl` by its full name and accepts only the host keys in `ansible/known_hosts`; it used to accept any key. The role installs a pinned uv release checked against its SHA-256 instead of piping an install script into a shell. The docs workflow names its actions by commit and builds with the locked mkdocs. `ansible/secrets.yml` is vault-encrypted and every documented playbook run passes `--ask-vault-pass`; a test fails on a plaintext copy (#328, secret scanning still to come).
- Outside debug mode the hub contacts only public `https` addresses for the SEEK instance and the BrAPI import address a user gives: loopback, private, link-local, shared, multicast and reserved addresses are refused before anything is sent, redirects are not followed, and the refusal does not say what was found at the address (#326, security review 261202). For SEEK the check is made at connection time against the address dialled; for BrAPI before the import, until metaseed's importers take the hub's client (metaseed #495). Debug mode still reaches `localhost`.
- Outside debug mode the hub refuses to start with the development `SECRET_KEY`, without a configured sign-in provider, or with an `ADMIN_ROLE` that is not a full group URN; it only logged a warning for the key. The key encrypts the session cookie, not just CSRF tokens as its comment said, so the public default let anyone create a session for any account. `make dev` listens on 127.0.0.1 only (#327, security review 261202). The production configuration sets all three.
- The web process runs as its own account, `metaseed-hub`, outside the `docker` group and without ownership of the checkout it runs, under systemd sandboxing. It ran as `app`, whose Docker access is root on the host, so a code-execution flaw in the hub would have reached the whole machine, backups included (#321, security review 261202). The deploy, backup and container-update units keep running as `app`, whose sudo rules now name exact arguments. The admin dashboard's container drift compares the pins with a record the update script writes on every run, since the web process can no longer ask Docker; it shows when the record was taken and reports a record older than two days as not checked. Applying this needs a playbook run with `--tags setup`, which carries `/app/.local/share/metaseed` over to the new account once (ansible/README.md, *Users and privileges*).
- Container image updates for production wait for a person to merge them. Renovate used to merge minor and patch image bumps itself once CI passed, and the host applies the pins on `main` the next morning, so an upstream image reached production with nobody looking (security review 261202). Python package and GitHub Actions updates still merge themselves.
- The hub depends on `metaseed[all]`, where it named only the DCAT and SEEK extras. From metaseed 0.78 the standard profiles and the ENA, PRIDE, MetaboLights and BrAPI adapters are separate distributions installed through metaseed's extras; without them a fresh install of the hub would have no MIAPPE, ISA or archive importers.

## [0.88.1] - 261201

### Added
- **Specifications as LinkML.** The spec builder's **LinkML** button downloads the draft as a LinkML schema (`<name>.linkml.yaml`) for LinkML's own tools, and **Import YAML**, the REST API and the MCP `spec_import_yaml` tool read such a schema as well as the hub's YAML. A LinkML schema written elsewhere, such as MIxS, cannot be imported yet. Needs metaseed 0.77.1.

### Fixed
- **A search shows the answer to what is typed now.** Typing `3702` into an NCBI Taxonomy search could list the results for `37`; an answer to an earlier keystroke is now dropped.

### Changed
- **Save, Validate and Cancel stay in view.** In an entity's form they sat below every field, so on a long entity they were off screen while editing. They are now on the right of the row with **← Overview**, which stays at the top of the editor as it scrolls, and Validate's answer appears under that row.

## [0.88.0] - 261201

### Changed
- **Taxa are chosen by name.** In ENA, PRIDE, REMBI and SEEK datasets the NCBI taxon field (`taxon_id`, `ncbi_taxonomy_id`, `ncbi_taxon`, `ncbi_id`) is an NCBI Taxonomy term picked by organism name and stored as `NCBITaxon:3702`, where it was a number box or free text. Existing values stay valid: a stored number reads as its term. Validating an entity checks the taxon against NCBI Taxonomy, and says *not checked* when the lookup service cannot be reached. Exports still write the bare number. Needs metaseed 0.77.0, which also stores the shipped profiles as LinkML schemas without changing what they load as.
- **A value the form's Validate refuses is reported once.** A field the entity refused (a taxon field holding an organism name) is no longer listed a second time under *Not checked*.
- **Every dependency is bounded below its next major version.** Thirty requirements, among them fastapi, sqlalchemy, celery, redis and httpx, had only a minimum, so a fresh install could resolve a new major release while the locked test suite stayed green. No installed version changes; a test fails on an unbounded requirement.

## [0.87.0] - 261130

### Added
- **Public records of releases.** A release published to **Everyone** has a public DCAT record that anyone can read without signing in: its link answers `Accept: text/turtle` and `application/ld+json` with the record, shows a visitor who is not signed in the citation, description, creators, curators, license and **Sign in to see the data**, embeds the record as JSON-LD, and signposts it in `Link` headers (`describedby`, `license`, `cite-as`). The release page offers it as **DCAT record (Turtle)** and **DCAT record (JSON-LD)**. The record holds the release's identity, citation, license, provenance and previous public release, the access rights *restricted*, the operator as publisher and contact point, and from the data only the fields the specification marks as description, keyword or theme; after unpublishing it says *withdrawn*. A release published to a collaboration has none. See *Public record* in the documentation (#307).
- **A catalogue for harvesters.** **Catalogue**, at the foot of every page and under **Published Datasets**, is a DCAT catalogue of the releases published to everyone, readable without signing in, in Turtle or JSON-LD, served in pages of 100 with Hydra paging links that continue after the last record rather than counting an offset. Needs metaseed 0.76.0.
- New settings `PUBLISHER_NAME`, `PUBLISHER_URL` and `CONTACT_EMAIL` name the operator in the records; see *Public records* in the administration documentation.

### Removed
- **DCAT on working datasets.** A dataset's page no longer embeds a DCAT record or answers content negotiation with one, and the **DCAT** integration and export are gone: a record behind the sign-in could not be harvested, and only a published release is something to cite. A typed DCAT export address now answers 404.

## [0.86.4] - 261130

### Security
- The deployment host no longer carries a PostgreSQL client. The nightly backup checked each dump with the host's `pg_restore`, from Ubuntu's `postgresql-client-16`, which the scan of 261130 reported at 16.15 while the database container ran 16.16; the check now runs in the container, and the Ansible role removes the client from hosts that have it (`--tags containers`). See *Backups and restore*.

## [0.86.3] - 261130

### Fixed
- Behind SURFconext the header showed the name in the institution's directory form ("Family, G. (username)") and the avatar read "W(". The name is now `given_name` and `family_name` when both are released, and the avatar's initials ignore bracketed parts and words that do not start with a letter. Stored account names are unchanged.

## [0.86.2] - 261130

### Fixed
- Sign-in through SURFconext EngineBlock still failed after 0.86.1: EngineBlock does release `voperson_id`, but as an array holding one value, which the hub refused as missing. An identifier arriving as a one-value array is now read; an array of several values is still refused, since it does not say whose account to open.

## [0.86.1] - 261129

### Fixed
- Sign-in through SURFconext EngineBlock read the person's identifier from userinfo only, where EngineBlock did not release `voperson_id`, so every sign-in failed. The hub now also reads the claims of the verified ID token, and when the identifier is still missing it logs the names of the claims that arrived.

## [0.86.0] - 261129

### Added
- **Discussing releases.** A release has a comment thread for everyone in its audience, like a published specification's; a comment tells the release's author, a reply the author of the comment replied to. Publishing a release to a collaboration tells its members, with a link to the release. A withdrawn release's thread is gone with its data.
- **A release page links what a reader needs next.** A notice when a newer release exists, the changes since the previous release, exports in YAML (headed by a comment block naming the release, its hash, license and link), Excel (with a first *Release* sheet), the release's canonical JSON (the bytes its content hash is computed over) and the profile's adapter formats and its own graph.
- **Reusing and managing releases.** **Copy** on a release, or beside it under **Published Datasets**, creates an editable dataset in your account that keeps the release's license; a release of the copy names the original release as its source. The release's author and the dataset's owners can **Change audience** (widening asks for the personal-data confirmation again) and **Unpublish** with a reason; a withdrawn release's page keeps its citation and says when, by whom and why, without its data. A dataset with a published release cannot be deleted from the web interface, the REST API (409) or the MCP tool.
- **Publishing a dataset.** An owner clicks **Publish**, beside **Share** under the dataset's name, chooses a collaboration (with its member count) or everyone, names its curators (as many as needed, in an order set with arrows), confirms the license and that the release holds no personal data its audience should not see, and gets a release: a frozen copy with its number, content hash, dataset version, a copy of its specification, origin, creators, license and note. The dataset stays editable. Publishing is refused for an empty dataset, one that does not validate, one whose specification the audience could not open, and content already published. A dataset imported from a repository keeps the license and the creators recorded at import: it is cited by the source's creators and credits the curators as *Curated by*, so nobody becomes an author of someone else's data by publishing it; a dataset authored in the hub is cited by its curators. Releases are listed under **Published Datasets** on the Datasets page and open read-only with a citation; the History tab records each publication. See *Publishing a dataset* in the documentation.
- The History tab shows a **Created** event with the dataset's origin, among the editing sessions in time order. **Named only** leaves events out.
- Every dataset records where it came from, shown at the top of its **Entities** tab: the repository record it was imported from with a link, the retrieval date and the license metaseed attached at import (the record's own, else the repository's terms, such as the INSDC policy for ENA); the file it was imported from; the profile example; or that it was created empty, through the REST API or by an agent. Datasets created earlier show nothing. Needs metaseed 0.75.0.
- The History tab of a dataset groups saves into editing sessions: saves by one person no more than 30 minutes apart form one row with their count and time span. A version can be given a name and a note (editors and the owner), and **Named only** lists those. Each new version records the specification name and version it was saved under.

### Changed
- **Browser sessions hold your claims, not the sign-in token.** At sign-in the hub reads who you are from the provider's userinfo endpoint and keeps only your identifier, name, e-mail and groups, encrypted in the `metaseed_session` cookie; the refresh token renews it and re-reads your groups. SURFconext EngineBlock, which SRAM moves to by 270115, issues tokens too large for a cookie. Everyone signs in once more after the upgrade. The sign-in no longer forces the provider's consent screen. New setting `OIDC_USER_ID_CLAIM` names the claim that keys accounts (`sub` by default; `voperson_id` behind SURFconext); see *Sign-in provider* in the administration documentation.
- The comment model behind specification threads is `ThreadComment` (was `SpecComment`), since dataset releases use it too; the table keeps its name.

### Fixed
- The History documentation described Shared, Exported and Restored events and a content hash on each version that the hub never recorded; it now describes what is recorded.

## [0.85.0] - 261127

### Changed
- Sharing is a **Share** button at the top of the sidebar of every dataset, draft and published specification, instead of a sidebar tab. The button says who has access besides you (**Private**, **2 people**, **2 people · tudelft:cropxr**) and opens the sharing panel in a dialog.

### Fixed
- The spec builder's diagram follows field edits without a reload: adding, changing, moving or removing a field redraws that entity's box and its relationship lines, and the other entities keep their positions. Needs metaseed 0.74.0, which ships the updated diagram script.
- Switching an integration on the profile page no longer reloads the page and jumps to the top. The switch is saved in place, and a note says which integration changed and that open pages show it after a reload.
- The Share dialog opens in the middle of the window. The stylesheet's reset pinned it to the top-left corner.

## [0.84.0] - 261126

### Changed
- Repository integrations (ENA, PRIDE, BrAPI, MetaboLights, SEEK, DCAT) are switched on by each user under **Integrations** on their profile page, instead of being granted by an SRAM group named after the integration. SRAM groups no longer affect integrations. Every integration starts off for every user, including users who had it through a group; they switch it on once. The migration adds the `user_features` table.

## [0.83.0] - 261124

### Changed
- Renovate and the host's container update timer run daily instead of weekly. Renovate's run started hours after the Monday timer, so a merged image update waited a further week; PostgreSQL 16.16 would have reached the host on 261130.
- The host installs Ubuntu's `noble-updates` pocket unattended, not only security updates, and a reboot a kernel update asks for happens at 07:30 host time. Ansible adds these in its own file next to the host's base configuration. See the new **Operating system updates** page.

## [0.82.0] - 261123

### Added
- Owners can delete a draft specification over the API, as they could in the browser.

### Changed
- Unpublishing a specification returns it to its existing draft instead of creating a `-2` copy.

### Fixed
- The Checks card in the specification builder took metaseed's centred green success style and its heading overflowed the sidebar. A test fails if the library's rule gains a property the hub does not override.
- Specifications that share a display name are told apart in the explorer picker.
- The API answers 409 for an empty draft, which it listed and then reported as not found.

### Security
- Postgres raised to 16.16 (52 CVEs fixed on 261112, including CVE-2026-6460) and matomo to 5.14.3, whose image ships PHP 8.4.28 with the fix for CVE-2026-126714 (phpAfterShell). Both were listed in the TU Delft vulnerability scan of 261123.

## [0.81.0] - 261111

### Added
- The admin dashboard shows active users in the last 30 days (signed in, saved a dataset), users per month, specifications by source and audience, datasets by sharing state and profile source, individual and collaboration shares, and a **Shared with them** column in the user directory.

### Fixed
- A pooled database connection that Postgres had closed, as on its restart on 261105, was handed to the next request, which failed with "connection is closed". Connections are now checked before use.
- The container drift check reported matomo, the one image pinned by digest, as behind its pin while it ran it. It now compares the image each container was created from.
- Container pins raised for matomo 5.14.2, mariadb 11.8.9 and redis 7.4.12, and Renovate proposes image updates again.

## [0.80.0] - 261030

### Added
- Members of a collaboration are notified when an item is shared with it, or a specification is published to it. A grant's role change or removal, and a publication to everyone, notify nobody.
- Administrators are notified of server errors, once per exception type and path per hour. The notification opens the **Errors** tab of the dashboard.
- A published specification has a **Comments** tab. Everyone who can see the specification can discuss it, and whoever published it is notified of each comment. The thread belongs to that version.

### Fixed
- A specification published to a collaboration could be opened by anyone signed in who had its address. It now answers 404 to everyone outside its audience, as the listings already did.

## [0.79.0] - 261029

### Changed
- Built on metaseed 0.71.0. The hierarchical graph layout is the containment tree, with reference edges drawn over it rather than deciding where a node goes. Records stored with the same id no longer get a new one on every load, which redrew them on every graph poll. A dataset whose profile version is not installed is named on the datasets page instead of answering with a server error.
- The metaseed dependency is bounded, `>=0.71.0,<1`.

## [0.78.0] - 261027

### Changed
- Built on metaseed 0.70.0. An Excel import reads integer, float, boolean, date and datetime cells as their declared type instead of text; a value that does not convert keeps its text and validation reports it.
- The metaseed dependency is bounded, `>=0.70.0,<1`.

## [0.77.0] - 261026

### Changed
- Built on metaseed 0.69.0. Saving a table row in its own form now writes the dataset; it answered "Saved" while only the session held the change, so a record added that way was gone at the next login (metaseed #356). A row added with **+ Add** has the ontology lookup and an Edit button. A dataset load that could not build every entity says so.
- seek-ready-template 4.0 and the SOP role are available, and the SEEK sync result counts data files and SOPs.
- The MCP field tools `spec_add_field` and `spec_update_field` accept `seek_isa_only`.
- The metaseed dependency is bounded, `>=0.69.0,<1`.

## [0.76.0] - 261023

### Changed
- Built on metaseed 0.68.0: taxon fields (`ontology_term` scoped to NCBITaxon) are chosen by name and exported to ENA and SEEK as the NCBI number; the ontology search finds a typed identifier first.
- The field-note box is metaseed's `field-notes.js` rather than a copy in `hub.js`.
- The metaseed dependency is bounded, `>=0.68.0,<1`.

### Added
- Form labels, required and optional, show the field's note on hover, as table headings do.

### Fixed
- A published specification is one explorer entry with its versions in the version selector, not one entry per version.
- A new dataset created from an Excel workbook of a draft or published specification was refused as "from a different profile".
- Matomo is no longer started by `compose up`.

## [0.75.0] - 261022

### Changed
- Built on metaseed 0.67.0: an exported workbook opens with a **How to add data** sheet and places each row with a **Belongs to** column (`Type: identifier`) whose dropdown lists every record that may hold it; a dataset carrying stale embedded copies no longer exports every child twice.

### Fixed
- An imported row goes under the record of the type that holds it in the stated field: a study's person no longer lands under an investigation sharing the study's identifier.

## [0.74.0] - 261022

### Added
- Model documentation export, built on metaseed 0.66.1: MD, CSV and XLSX buttons in the explorer toolbar document the first profile's model, and the same buttons in the spec builder document the draft.

## [0.73.3] - 261021

### Added
- A table cell of a column with allowed values is a dropdown of those values.

### Changed
- A heading's field note is a tooltip the page draws: it appears at once, lays out the description, allowed values and rules as rows, scrolls when long, and stays open while the pointer is on it. The native tooltip it replaces was delayed and not shown in an unfocused window. Headings with a note are underlined.

### Fixed
- The entities overview shows a row's arrow, name and child count on one line.
- The edit and delete icons in a table row sit side by side; the Add Row button keeps its size.
- certifi raised to 2026.10.19 (critical advisory).

## [0.73.2] - 261021

### Security
- Access tokens are verified with PyJWT instead of python-jose, whose algorithm-confusion guard is bypassed by a DER-encoded public key and has no patched release.
- mcp raised to 1.30, which bounds the sessions the StreamableHTTP transport keeps.

## [0.73.1] - 261021

### Added
- The explorer's PNG export carries the legend shown under the canvas (metaseed 0.65.0).
- Ontology-term columns of an inline table carry an icon whose tooltip says how to search the term.

### Fixed
- Inline table headings show the field's description, type, pattern and rules on hover; the template never read the notes it was given.
- The Actions column of an inline table is as wide as its icons instead of 150 px or more.
- The explorer toolbar has a PNG button; 0.73.0 shipped the PNG export in the shared script but no button on the hub's page called it.

## [0.73.0] - 261019

### Changed
- Built on metaseed 0.64.0: a SEEK push refuses an Investigation, Study, Assay or Sample without a title instead of sending it as `New Study`, the explorer exports its graph as a PNG, and compared profiles show each profile's version of a differing validation rule, now also in the explorer sidebar. See metaseed's changelog for v0.63.1 and v0.64.0.

## [0.72.0] - 261015

### Changed
- Built on metaseed 0.63.0: dataset saves are atomic and a failed save is reported, an ontology lookup outage is shown as not searched rather than "no terms found", spec merge resolves fields only some profiles have and no longer fails on profiles that mark different label fields, and the DCAT card and SEEK re-push fixes. See metaseed's changelog for v0.63.0.
- The README and docs index open with metaseed's shared summary, and no longer link to a `metaseed-hub` PyPI project, which does not exist.

## [0.71.0] - 261014

### Fixed
- **The Explorer's comparison says what changed on a modified field** (metaseed 0.62.0). A field changed only in its example or description showed a bare `~` on the canvas and identical `- string` / `+ string` lines in the panel; the canvas now names the changed attributes and the panel shows each with its old and new value.
- **The explorer scripts carry the release version.** They were pinned as `?v=3` and `?v=4` by hand, so a metaseed upgrade that changed them would have kept running the cached copies; a test refuses a hand-kept version on any asset.

### Changed
- Built on metaseed 0.62.0.

## [0.70.0] - 261014

### Fixed
- **Nobody was admin on the hosted hub.** SRAM now reports the admin group as `metaseed-admin`; `ADMIN_ROLE` is `urn:mace:surf.nl:sram:group:example:metaseed:metaseed-admin`, and a test holds production to the group the development realm defines.
- **The repository integrations were off for everyone.** Since a second collaboration was connected to the application, SRAM reports a group named `seek` as `metaseed-seek`. A group whose name is a feature, or ends in a hyphen followed by one, grants it; `seeker` and `seek-old` do not.
- **The header has an Admin link again**, for administrators only. It was hidden on 260604 until SRAM was configured and never restored, so the dashboard was reachable only by typing its address.
- **Sign-in ended in 502** when SRAM's session cookies outgrew nginx's default header buffers; the buffers are larger (applied by ansible).
- **The backups page ran the playbook from the repository root**, where `ansible/ansible.cfg` is not read and `become_user` fails; it runs from `ansible/`, and a test refuses the root form in the docs.

### Added
- **The Collaborations page says where collaborations come from**: they are managed by SURF in SRAM, any collaboration can be connected to the Metaseed Hub application, and groups named after an integration switch it on.

## [0.69.0] - 261011

### Fixed
- **SEEK stayed in the header on the Builder pages.** The Builder and the Explorer render through helpers of their own, which did not carry the integrations a person's groups grant, so the SEEK entry vanished there from 0.67.0 to 0.68.0. The shared page context carries it now, for every render path.
- **The profile page called the Collaborations page People**, a release after the rename. A guessed `/hub/datasets` answered Method Not Allowed; it leads to the list.
- **Two drafts with one display name are told apart.** Two drafts cloned from one template carried the same title and nothing else; such a card now names the specification in brackets.
- **"not shared with the others" is a sentence**, no longer set in Title Case by the role badge's style.

### Changed
- **New Dataset asks the name after the standard and version**, in a dialog, as the local metaseed app asks it since 0.59.0: a file import suggests the file's name, an example the profile's, and a repository import takes the name from the record. The grid of standards is no longer greyed until a name is typed.
- **One page header and one gutter.** Every page opens with its title, the one-line description under it and the page's actions on the right; four pages had the description beside the title. Every page shares the gutter the main area gives it; the specification list, New Dataset, New Specification and the Builder's start page padded theirs again, and the Admin dashboard sat in a centred column of its own. The setup guide's steps use the width.
- **Builder breadcrumbs start at Builder**, since the logo is the way home; the published view had a bare separator and no Builder crumb. Its owner line is set at the author line's size. The "?" help markers stay inside the Builder instead of marking the header's chip and the footer's version string, with metaseed 0.61.0.
- **Delete stands alone at the foot of the dataset sidebar**, apart from the routine actions it sat among.
- **The Explorer opens on the first profile**, so a first visit has a diagram to read instead of an empty canvas.

## [0.68.0] - 261011

### Changed
- **Published specifications are grouped like drafts.** One card per specification within the account it lives in, with a row per version, newest first, each with its date and its own View and Fork; the card carries the description and author of the newest version, and the audience when every version was published to the same one, otherwise each row names its own. Four releases of one profile were four cards with the same title.

## [0.67.2] - 261011

### Removed
- **The beta-testers group.** It granted nothing since 0.67.0 made the integrations per-group, so the "apply to join as a beta tester" invitation on the landing page and the signed-in home is gone, as is the group in the dev realm. Both pages state the rule instead: a group named after the integration, in any collaboration.

## [0.67.1] - 261010

### Changed
- **Pages use the full width of the window.** SEEK, Notifications, New Dataset, the Builder's start page, the specification list, Explorer, Compare and the setup guide each sat in a column of their own; only legal prose keeps a reading column. The buttons on the **From a repository** tab are one width and no longer wrap.

## [0.67.0] - 261010

### Added
- **Repository integrations are enabled per SRAM group.** ENA, PRIDE, BrAPI, MetaboLights, SEEK and the DCAT export are each usable by a person who is in a group of that name in any of their collaborations, as recorded at sign-in; otherwise the button, the import field, the export and the SEEK entry are absent and the server refuses the request. Since 0.57.0 every signed-in user had every integration; the landing page said otherwise.

### Changed
- **The People tab is Collaborations.** The page is one card per collaboration with its members who chose to share, so it is named for what it is; `/hub/collaborations`, with `/hub/people` redirecting.

## [0.66.0] - 261010

### Changed
- **A person is shown to a collaboration only after saying so.** For each collaboration not yet answered for, the hub asks *Do you want to share your profile data (name and email) with this collaboration?*, on the landing page after sign-in and on the collaboration's card on **People**, with *Yes, share* and *No*; either answer is recorded and the question stops, and a *Share my name and email with this collaboration* tick box on the card changes it later. Until a yes, the member's name and address are in that collaboration's list for themselves alone and the Sharing tab does not suggest them. The opt-out of 0.64.0 is replaced; with this release every member starts with the question open.

## [0.65.1] - 261010

### Fixed
- **Built on metaseed 0.60.2: a dataset keeps every entity on reload.** An entity whose values validation refuses (a BrAPI entry type in capitals, a facility term outside MIAPPE's vocabulary, a FAIDARE identifier ending in `=`) was dropped when the dataset page rebuilt it, and its children showed as orphans; it is kept and **Validate** reports it. The BrAPI import writes MIAPPE's vocabularies, and the `miappe` profiles admit a server's own identifiers.
- **`/api` leads to the API reference.** The address a person guesses answered Not Found; it now redirects to `/docs`.

## [0.65.0] - 261009

### Changed
- **Built on metaseed 0.60.1.** The ENA example accession on the New Dataset screen is PRJDA51199, a four-run study that imports in seconds.
- **The top bar reads Datasets, Explorer, Builder, and both overview pages describe the Explorer before the Builder.** Reading the existing standards comes first; the Builder is for when none of them fits.
- `uv.lock` moves past audited vulnerabilities and stale pins: anyio 4.15.1, mako 1.4.3, pyjwt 2.15.1, urllib3 2.8.0, virtualenv 21.14.6, taking Dependabot's five open bumps in one.

## [0.64.0] - 261008

### Changed
- **Built on metaseed 0.60.0.** The BrAPI import takes a trial's or a study's address as well as a server's base URL, and the local application's lists page in thousands; see metaseed's changelog.

### Added
- **Opt out of showing your name and email to a collaboration.** Each collaboration's card on **People** has a tick box that keeps your entry from that collaboration's list and from the Sharing tab's suggestions to its members; your own row says so. Per collaboration, kept across sign-ins.
- **A repository import runs in the background.** A submission on the **From a repository** tab starts a job: its panel shows a progress bar and one row per identifier, filling in as they are fetched, and polls while the job runs. You can leave the screen; a notification under the bell says how the job went when it is over, the imports of the last 24 hours are listed on the tab, and each imported dataset and the end of the job are announced in a toast while you watch. A hub restart marks a running job interrupted, with the identifiers it had not reached as not checked.

## [0.63.0] - 261008

### Added
- **The Explorer has the Tree layout.** A **Tree** button beside **Layout** arranges a specification as its containment tree, root at the top.
- **A dataset exports as YAML.** A **YAML** button beside **Export** in the dataset sidebar downloads the profile, its version and every entity as one file, which the **Import File** tab of the New Dataset screen reads back as the same dataset.
- **Datasets from repository records, on the New Dataset screen.** Its **From a repository** tab takes up to 20 identifiers and has one button per repository metaseed or a plugin can import from (ENA, PRIDE, MetaboLights, BrAPI). The hub creates one dataset per identifier, named by the title the record carries at the repository. The identifiers are fetched one after another and each row reports its outcome: imported with a link, nothing to import, already imported, failed, or not checked when the repository did not answer.
- **An API reference page that renders.** `/docs` shows every `/api` operation in Swagger UI, and *Authorize* takes an access token so an operation can be called from the page. The profile page links it beside the access tokens. Swagger UI 5.33.1 is served from the hub's own static files.
- The MCP tool `get_profile_schema` returns each field's `example` where the specification gives one, so an agent connected to the hub sees the expected form of a value as an agent on the standalone metaseed server already does.

### Changed
- **Built on metaseed 0.59.0.** The `miappe-htp` profile is no longer offered, and a repository import in the standalone application is confined to an empty dataset, as it already was here.
- **The entity overview opens folded.** It listed every entity of a dataset in one table. It now lists the roots and their direct children; an entity that holds others has a toggle and the number directly below it, **Expand all** and **Collapse all** act on every level, and a list of more than 50 children shows 50 with a **Show more** row for the rest.

### Removed
- **The unreachable `POST /hub/datasets/import-accession` route.** It created a dataset from an accession under a name the caller supplied, and no page posted to it; the **From a repository** tab replaces it.
- **`/redoc`, and the OpenAPI pages of the web interface.** `/hub/docs`, `/hub/redoc` and `/hub/openapi.json` listed every cookie-authenticated route of the web interface as though it were an API; they answer 404.

### Fixed
- **The Builder's Tree button arranges the diagram.** The hub's own script for it looked the graph up where the shared script does not put it, so the button did nothing. The toggle now comes from metaseed's shared graph script, which the Builder and the Explorer both load.
- **The Excel export of a dataset on a hub-stored specification has its heading notes and dropdowns again.** metaseed looked the specification up by name among installed profiles, found nothing for a draft or a published specification, and wrote a bare grid. Fixed in metaseed 0.58.0.
- **The Explorer's dropdowns no longer list their own prompt.** "Profile" and "Version" appeared at the top of the lists as though they were choices; they are now prompts shown only in the closed control.
- **The Import File tab sends the version of the profile that is chosen.** Each profile's versions were embedded unescaped in an attribute, which cut them off at the first quote, so the version list never followed the profile and a file imported under any profile but the first was sent with the first profile's version and refused.
- **`/docs` was blank.** The page loaded its script and stylesheet from a CDN, which the Content-Security-Policy refuses, so it answered 200 and showed nothing.

## [0.62.1] - 261006

### Added
- **An ontology field has a Search button and says what its value means.** The search window opened on the Tab key and on nothing else, with no hint on the form. The field now has a **Search** button and names the key, and the hub shows the stored term's name, synonyms and definition under the field, or says that no such term was found.

### Changed
- **A push to SEEK checks the templates first.** If an ISA Template is missing, nothing is sent and the panel names each missing template once; a push used to create the Investigation and Studies and then fail on every sample table.
- **The SEEK project is saved when it is picked.** The select needed a second button, and a push went to the project shown before.

### Fixed
- **The term lookup passes on a term's definition.** The endpoint read `definition` and `id` off a term that carries `description` and `term_id`, so no definition was ever returned.
- **Check SEEK looks for the templates the downloaded file holds.** It built three titles from the profile's name, which matched neither the generated assay template ("... assay - data file") nor any template of a template-bound profile, so installed templates were reported missing, all of them for the CropXR profiles.

## [0.62.0] - 261006

### Added
- **A SEEK page, reachable from the header.** It holds the steps of a push in order: the connection, the project, and every dataset you can open that can be pushed, each with **Push to SEEK**, **Check SEEK** and **ISA templates**. The connection form moved there from the profile page, which keeps the connection's standing and a link. Check and push are disabled, with the reason, until the connection works. The page counts the datasets whose specification cannot be pushed.
- **Notifications.** A bell in the header shows how many are unread and opens the list. You are told when someone shares a dataset, a draft or a published specification with you, changes your role or removes your access, and when someone comments on a dataset or draft you own or replies to a comment of yours. Opening the list marks it read; entries are kept 90 days. Adds the `notifications` table (migration `261005_notifications`).
- **The entity editor has a SEEK section.** SEEK role, ISA template and extended metadata type were read by the push and set only through a YAML import; the builder neither showed nor edited them, so a specification's SEEK mapping was invisible. The section offers the six roles metaseed accepts and preserves the extended metadata groups it does not show.
- **A push waits for SEEK and asks before it starts.** SEEK builds a Study or an Assay with its Sample Types in one request, which took 35 seconds on a small instance; the hub gave up at 30 and reported "timed out" for a request that had succeeded. A push now waits three minutes per request, asks to confirm the dataset, project and instance first, and says after an error that pushing again continues where it stopped.
- **A documentation page for pushing to FAIRDOM-SEEK**, covering the connection, the administrator's template step, the readiness check and the push.

### Changed
- **Creating a specification asks for the name after the choice.** Choose From Scratch, a template or a YAML file, then name the draft in a dialog; the name field above the choices is gone. A template's newest version is listed first and selected, where the oldest was.
- **The SEEK page is laid out.** The three steps are numbered cards, each dataset is a row with its name and specification on the left and its actions on the right, and the help text is set in the small type the rest of the hub uses.

### Fixed
- **The SEEK controls appear on datasets bound to a draft or a published specification.** The panel, **Check SEEK**, **Push to SEEK** and the **ISA templates** download looked the profile up among the installed ones by name, found nothing for a specification stored in the hub, and treated that as "does not map onto SEEK". They now read the specification the dataset is bound to. The template download is addressed by dataset (`/hub/seek/datasets/<id>/templates`); the by-name address is gone, and the download is refused for a specification without an Investigation role.
- **The graph has a Stop Physics button.** The graph script could freeze the force simulation, but neither the graph panel nor the graph window offered the button it looks for, so a graph that never settled kept moving. Both toolbars now carry **Stop Physics**, which becomes **Start Physics** to resume.
- **Searching and filtering the dataset table works, and the cards view loads without a script error.** The filter form's trigger named controls the cards view does not render, so htmx threw on every load of the home page; in the table view it reached only the first input, a hidden field, and the first select, so typing in the search and choosing an access narrowed nothing. The form now listens for the events itself.
- **Ontology suggestions appear in the spec builder.** The lookup answered and the list was built, but the builder's form groups clip their overflow and the list hangs below its input, so no suggestion was ever visible. Containers holding a lookup now let the list out.
- **The Save, audience and Publish controls in the builder toolbar line up.** The select hung below the buttons.
- **The entity overview table has cell padding.** Its text sat against the cell border.
- **Validate in an entity's form checks ontology terms.** It reported "Validation passed" for any value in an ontology-term field, because it only built the entity and terms are not checked at construction. A term that does not exist or comes from the wrong ontology is now an issue; a value that could not be checked, such as a label where an identifier belongs or a lookup that did not answer, is listed as not checked.

## [0.61.0] - 261001

### Added
- **A table view of the dataset list**, beside the cards, with search across name, description and profile as you type, a profile filter, an access filter (mine, shared with me, through a collaboration) and sortable columns. The filters live in the page address, so a narrowed table can be bookmarked; the chosen view is remembered.

## [0.60.1] - 261001

### Fixed
- **The admin error list fits the page.** The time no longer wraps, a request path and a message wrap inside their columns, and a message longer than 200 characters is folded with the rest a click away; the table scrolls rather than pushing past its container. The stylesheet had the rules; no template used them.
- **A member of a collaboration who is in none of its groups is a member.** SRAM reports membership of the collaboration itself as the collaboration's own URN and adds one URN per group; the hub parsed only the group form, so such a person was missing from **People**, saw no collaboration on their own profile, was not reached by a grant to the collaboration, and could not be published to. Seen on the hosted hub with a member who signed in through eduID.

## [0.60.0] - 261001

### Added
- **SRAM application tokens.** A member creates a token for the Metaseed Hub application in SRAM and presents it to the REST API or the MCP endpoint; the hub checks it against SRAM's introspection endpoint with its own credential (`SRAM_INTROSPECTION_TOKEN`), so the token is exactly as alive as the person's place in SRAM and stops when SRAM suspends them, their institution withdraws their login, or SRAM's lifetime for it ends. The answer carries the person's current collaborations, so a request made with it refreshes the collaboration reading like a sign-in. Answers are cached for `SRAM_INTROSPECTION_CACHE_SECONDS` (300). A SRAM that cannot be reached is answered 503, *not checked*, never as a refusal; a hub credential SRAM rejects is logged for the administrator and answered 503. A hub personal access token outlives the account it was issued to, which is why the SRAM token is the credential on the hosted hub; hub tokens remain for local instances.

### Changed
- The REST dependency and the MCP caller decide what a bearer is in one place, `bearers.resolve_bearer`; a gate test keeps it that way.
- metaseed 0.56.0: adapters from outside metaseed through entry points, examples for every shipped profile, the ENA import's study record and analyses, and the shared profile cache.

## [0.59.1] - 261001

### Fixed
- The Explorer's **Compare** works again. Release 0.59.0 filled the template variable `base_url` with the instance's absolute URL, where every template uses it as the `/hub` mount prefix, so the Explorer posted its comparison to `https://<host>/explore/compare`, a path outside the mount, and every click answered 404. The prefix and the origin are now two variables, `base_url` and `app_url`, filled by the one context builder, with a test that the Explorer's own fetch URL is a route the application serves.
- A push runs the structural gate tests in about fifteen seconds instead of the full suite, through the hook the repository now ships; the duplicate-code check that hook declares runs for the first time, and the two duplications it found are gone (one membership mixin, one draft-at-a-free-name helper).
- A loaded profile is copied before a draft is named after it, so naming cannot edit the shared, cached specification in place.

## [0.59.0] - 261001

Fifteen changes from the 260930 codebase review (docs/REVIEW.md), each with a gate test so the rule it restores cannot erode again.

### Fixed
- A dataset is written by one function whichever way it is saved: the REST `PATCH`, a version restore and an agent's edits now take the row lock and record a version like the web interface, and a state written before any version existed is recorded before it is replaced. A draft is saved by one function too: an agent's edit that started before a browser save is refused instead of silently overwriting it, and changing a draft's version onto one you already hold takes a free name instead of failing.
- A specification published to a collaboration exists for its members in every MCP tool; `get_profile_relationships`, `spec_clone` and `create_dataset` answered "No profile named" for one that `list_profiles` had just listed.
- Comparing in the Explorer when a draft shared with you has the same name and version as one of your own loads your own instead of failing.
- A soft-deleted account is refused wherever accounts are resolved, including the home page, instead of being served or re-provisioned.
- Fourteen ordinary actions that ended in a 500 or were silently swallowed now answer: a reply to a reply in spec comments, forking a published specification twice, an unknown field type, a template that cannot be loaded, a file whose entities cannot be loaded under the chosen profile (nothing is created, the form says why), example data that does not fit, an archive answer the importer cannot read (reported as a failed import, not an empty result), malformed comment and version ids, logout while the identity provider is unreachable, restoring a removed specification its owner has republished, a websocket join that fails half-way, an empty compose file on the admin dashboard, and a non-ASCII CSRF token.
- A file imported against a draft or a published specification is bound to it as a dataset created from the New tab is; the import stored the literal picker value and no binding.
- Deleting a row added in the current page session redraws the whole table, so the remaining rows keep addressing their own items; the SEEK forms validate the CSRF token every other form validates.
- The field editor saves ISA tag, Within Branch and Reference Resolves, which it showed but discarded, and offers the ISA tags; a reply to a spec comment that no longer exists is refused instead of posted as a new top-level comment.
- Renaming an entity in the spec builder rewrites a validation rule's reference and keeps the entity's position, as the MCP rename always did; deleting an entity clears a rule reference to it.
- Spec-builder and Explorer pages carry the configured base URL instead of the template's hard-coded production address.
- Expired API tokens are no longer listed as active on the profile page.

### Changed
- A draft created by an agent carries the name it is addressed by as its specification's profile name, and renaming the specification renames the draft; the response carries the new name.
- The spec builder no longer shows an "unsaved changes" marker: every edit is saved as it is made, and Save re-checks the name and records the draft as a whole.
- Version strings are ordered by metaseed's `version_sort_key` everywhere; OIDC discovery is fetched and cached once; the error recorder, the sign-in callback and the websocket manager take their collaborators from the application that composes them.

## [0.58.2] - 260930

### Fixed
- A column heading in an inline table shows the field's description and what a valid value is on hover, the note the exported Excel heading already carried; the heading showed only the name. (#181)
- The dataset graph draws a reference that names only an entity, such as the `Input` lists of the CropXR profiles, as a dashed edge per value, and the editor's reference pickers offer its targets; both ignored that form, so a CropXR dataset rendered as containment only, with no line from an observation unit to its source, from an assay material to its unit, or from a data file to its material. Comes with metaseed 0.55.2, which also lists and pulls a hub dataset stored as a tree with its entities instead of as empty.

## [0.58.1] - 260930

### Fixed
- A dataset created or replaced through the API is stored in the hub's own form, a tree stamped with its specification hash, like every dataset saved in the web interface. It was stored as sent, so a dataset pushed from a metaseed instance showed "No entities" on its card and the drift check had no provenance for it.

## [0.58.0] - 260930

### Fixed
- A dataset created through the API, which is what `metaseed hub push-dataset` does, may be built on a profile pushed to the hub: the name is resolved among the installed profiles, then the published specifications the caller may see, then the caller's own drafts, and the dataset is bound to what was found. It was resolved among the installed profiles only, so a dataset on a pushed profile was refused with 422 although the guide promises that flow. (#177)
- A value the profile rejects in an inline table cell, such as an ORCID entered as a URL, is stored as typed, as every other edit is, instead of ending the request in a 500 and being lost; validation reports it. (#172)
- Creating or importing a dataset under a name you already use, or renaming one onto it, is refused with a message on the form or a 409 from the API instead of a 500, and the New Dataset form shows the reason for every error it is sent back with. (#173)
- Two edits to one dataset that arrive together are applied one after the other: the later starts from what the earlier wrote and each gets its own version, instead of the second failing on the version number and its edit being lost. (#171)
- Validate reports what metaseed's validator reports: required fields, the profile's rules, references between entities and declared uniqueness, the same report an agent gets from `validate_dataset`; it used to report wrong types only. Validation runs in a worker thread, so other requests are not held for its duration. A dataset that validated clean may now show issues it always had. (#170)

## [0.57.0] - 260924

### Fixed
- A profile picker names a specification once and lets the version selector beside it choose the draft. Three versions of a profile appeared as three identical entries with nothing to tell them apart. Both the explorer catalog and the New Dataset page are covered; a key holding a draft id still resolves.

## [0.56.0] - 260924

### Fixed
- A grouped draft card is as tall as its own versions, and each version row carries none of the card's dividers or spacing. A specification with two versions trailed the empty height of one with three, and a rule was drawn beside every date and above every pair of buttons.
- The specifications stylesheet had an unclosed rule, so every rule after it was nested inside it and ignored: the publish control lost its layout and wrapped the toolbar, a label meant to be hidden was shown, and each draft version row carried the card's divider beside its date. A gate now fails when a block does not close or a rule is left nested.
- Publishing names a collaboration or the whole hub, never one of a collaboration's groups. The groups were offered in the picker and accepted by the REST contract; a release belongs to the collaboration, while sharing still reaches a group.

## [0.55.0] - 260924

### Fixed
- The collaboration picker on the **Sharing** tab is readable in a narrow sidebar. Two selects and a button abreast cut a real collaboration name to "metas" and the role to "Viewe"; the collaboration now takes a line of its own, as the address does in the form above it.
- A person whose browser session was older than collaboration support saw no collaborations, and was told their identity provider had reported none, which it had never been asked. The hub now records when it last read a person's membership, not only what the reading said, so never asked, asked and told nothing, and too old to trust are three different messages. Opening any page takes a reading when there is none or it has gone stale, so nobody has to sign out to get one; a credential that carries no group membership, such as an access token, never takes one and never clears the one you have. Migration `260924_membership_read_at`.

### Added
- A specification can be published to a collaboration instead of to the whole hub. Publishing asks who it is for: **Everyone on this hub**, or one of the collaborations your identity provider reported at your last sign-in. A specification published to a collaboration is immutable and version-gated like any release and datasets can be built on it, but for everyone else it is absent from the specifications list, the profile picker, the explorer, the REST API and the agent tools. The audience is read from the recorded membership, so someone who leaves the collaboration loses sight of it without anyone acting. The version-bump gate stays per account whatever the audience. A client pushing over a token can choose the audience too: `POST /api/specs` takes `audience`, and `GET /api/me` reports the collaborations a publish may name. Migration `260924_spec_audience`; every specification published before it stays visible to everyone, which is what it already was.

### Changed
- **My Drafts** groups the versions of one specification into a single card, newest version first, instead of one card per version. Holding several versions of a profile is ordinary now that a draft is keyed by name and version; eight CropXR drafts filled the page with six repetitions of three titles. A version that is not two numbers sorts last rather than breaking the list.

## [0.54.0] - 260924

### Added
- On the datasets list and the specifications list, an item reached through a collaboration grant carries the collaboration's name, so a colleague's dataset no longer appears among your own with nothing to explain it.
- SRAM collaborations. Each sign-in records the group URNs the identity provider reported, replacing the previous record; the profile lists them under **Your collaborations**. **People** in the header lists, per collaboration, the members who have signed in to the hub, and the sharing panel's email field suggests them. An owner can grant a whole collaboration, or one of its groups, the editor or viewer role on a dataset, a draft or a published specification; the grant is a fallback behind every per-person rule, owner cannot be granted, and items reached through a grant appear on the dataset, builder and explorer lists. A record older than `MEMBERSHIP_MAX_AGE_DAYS` (30) grants nothing and lists nobody until the person signs in again, which bounds how long someone who left a collaboration keeps reaching its items through an access token.

### Changed
- A specification draft is one name at one version, not one name. Pushing the next version of a profile from metaseed used to replace the draft of the previous one; it now adds a draft beside it, so an account can hold 1.2 and 1.3 of a profile as drafts at once, as its specs directory does. Creating, importing or cloning a draft is refused only at a name and version already held. An MCP tool's `draft` argument accepts `name@version` when the name alone is ambiguous. Migration `260922_drafts_per_version` rekeys the unique constraint.

## [0.53.0] - 260918

### Added
- A downloaded Excel sheet's column headings say what a valid value is. The workbook is metaseed's, and 0.53.0 extends the note on each heading from the description to the type in words, the pattern, length, range, allowed values, ontologies, the field a value must match, uniqueness and every profile-level rule naming the field — what a person filling in the sheet otherwise learned from the validation report after import. The hub requires metaseed 0.53.0, and a test reads the note from an exported workbook.

## [0.52.0] - 260915

### Added
- A reader whose standard is not listed is told where to ask. The picker showed only what metaseed ships, with nothing to say about the rest; the note sits above the standards, since below the grid it stood 1500px down and a reader who stopped scrolling never saw it.
- A stored SEEK key shows as stars, the same sign metaseed's Plugins page gives. A saved key is never sent back to the page, so a configured connection looked exactly like an unconfigured one.

### Fixed
- The explorer's scripts carry a version the hub keeps current. The hub serves metaseed's `explore-graph.js` and `explore-panel.js` rather than keeping copies, but pins their versions in its own template, and those pins sat at `?v=1` and `?v=3` while the scripts changed — so a user whose browser had the page cached kept drawing the old canvas. The anti-fork gate checks the script paths; a new gate holds every reference to a `?v=` query, which is why this had to be caught by hand.

## [0.51.3] - 260911

### Fixed
- The explorer's Explore button and Show/Hide toggles sit above the profile's description and its validation rules, which ran long and pushed them off the screen. metaseed 0.51.0 made this change and the hub's copy of the page never received it; a test now holds the order in both.

## [0.51.2] - 260911

### Fixed
- The explorer canvas shows the colours the legend explains. The hub's copy of the explorer page carried its own table of colours per diff state and painted nodes from it, so common entities stayed white while the edges between them turned green, and the filter checkboxes matched edges by hex colour and hid the wrong ones. The page now draws what the server sends through metaseed's shared `explore-graph.js`, and a test holds the template free of colour tables.

### Changed
- The metaseed floor is 0.51.2, which ships the shared graph script and the complete node and edge styling.

## [0.51.1] - 260910

### Fixed
- The explorer linked metaseed's stylesheet a second time, without a version query and after the versioned link every page inherits. The unversioned copy is what a browser caches and, being later in the document, it wins the cascade, so the explorer kept the colours from before the 0.51.0 restyle. A test holds the stylesheet to one versioned link in the base template.

### Changed
- The metaseed floor is 0.51.1, so the comparison canvas paints the colours the legend explains: green for common, blue for added, purple for conflict.

## [0.51.0] - 260908

### Changed
- The metaseed floor is 0.51.0, so the deployed hub gets one header and one navigation on every page it renders from the library, the explorer's comparison colours, and the escaped `pattern` attribute.

### Fixed
- The dataset page fills the viewport, so its three panes scroll on their own. The entity table is long, and scrolling it carried the sidebar and the graph off the screen: the page was never added to the two rules that give a full-height layout a bounded height, so its `height: 100%` resolved against nothing and the editor's `overflow: auto` had nothing to overflow.
- A `pattern` attribute with a literal hyphen in a character class is escaped, which the RegExp `v` flag requires. The browser rejects the whole pattern otherwise, and the throw breaks unrelated code on the page.

### Changed
- **The application sends the Content-Security-Policy itself.** nginx set it in production and nothing set it anywhere else, so development, the test client and the Selenium suite all ran against pages with no policy — which is why three separate violations reached the deployed site and stayed there, each behind a green suite. `tests/test_the_production_csp_is_honoured.py` reads the policy from the nginx template so the two cannot drift, and drives a page in a browser failing on any violation.
- The specification builder names both kinds of edge in its legend — Nested and Reference — where it drew two and explained one, and offers a **Tree** layout beside the force-directed one, using the arrangement the dataset graph already uses.
- The development warning says what it means and offers the alternative: run metaseed locally. In full before sign-in, where the decision is still the reader's.
- The documentation uses the application's palette and typefaces, served from the site rather than fetched from Google.

## [0.50.4] - 260908

### Fixed
- **Add Entity, and every other htmx event handler, did nothing on the deployed site.** Eight `hx-on:` attributes across the spec builder and the dataset page were compiled by htmx with `new Function`, which the production Content-Security-Policy forbids. The request itself succeeded — the entity was saved — and only the handler meant to run afterwards threw, so the button appeared inert while the work had already happened. The same broke both comment forms, the validation-rule modal, two redirects after save, and the two SEEK progress notices. They are data attributes now, handled by one delegated listener in `htmx-handlers.js` that evaluates nothing.
- `tests/test_templates_need_no_eval.py` covers `hx-on` as well as `hx-headers` and `hx-vals`. All three are compiled the same way; only the first two were gated, which is why this survived two rounds of fixes.

## [0.50.3] - 260908

### Fixed
- **The metaseed floor is 0.50.2, which carries the other half of the request failure.** 0.50.2 fixed the hub's own templates, but the hub serves metaseed's templates and stylesheet too, so a button in the profile picker still evaluated `hx-vals` and the stylesheet still imported webfonts from Google — both blocked by the Content-Security-Policy, both visible in the browser console on the deployed site.
- `hub.js` and `lookup.js` are requested with the version query every other asset already carried. Without it a browser kept a cached copy indefinitely, so a fix to either script did not reach anyone who had loaded the page before.

## [0.50.2] - 260908

### Fixed
- **Every htmx request failed on the deployed site, so no form did anything.** `hx-headers` sat on `<body>`, and htmx evaluates that value with `new Function`, which the production Content-Security-Policy forbids (`script-src 'self' 'unsafe-inline'`, no `'unsafe-eval'`) — so each request raised `EvalError` and was abandoned before it was sent. Users could not create entities. The headers are set from an `htmx:configRequest` listener now, which needs no eval, so the policy stays strict. The policy is served by nginx and by nothing else, so development, the test client and the Selenium suite all ran against a page without it and the whole suite stayed green; `tests/test_templates_need_no_eval.py` fails on any template attribute htmx evaluates.
- The comment like and dislike buttons were broken for the same reason, on both datasets and specifications: they carried the reaction in `hx-vals`. The value is a hidden input included with the request now, so the routes read the same form field as before.
- The stylesheet imported DM Sans and Fraunces from Google Fonts, which `style-src 'self'` blocks. Both faces were already declared from files this application serves, a few lines above the import, so it fetched a second copy of the same two families and could only ever fail. Removed.
- The browser console no longer carries a line for every htmx request and every form submit; that logging was left from debugging.

## [0.50.1] - 260907

### Changed
- The metaseed floor is 0.50.1, so the deployed hub gets what that release fixed: a dataset loaded from a nested document keeps the types its profile declares, rather than holding a date or an integer as the string its serialization wrote; the ENA export emits every entity it was dropping and validates against ENA's SRA schemas; the ISA-Tab investigation file carries every label its sections define; and a PRIDE submission survives a multi-line value and carries every REQUIRED SDRF column.

## [0.49.0] - 260903

### Fixed
- **Security and correctness fixes from a full codebase review** (see docs/REVIEW.md):
  - Pushing a profile whose draft exists under a bumped version now updates the draft instead of a 500; the lookup matches by name.
  - A dataset state built by the MCP entity tools survives a `save_dataset` overwrite: the previous contents are snapshotted before every differing write.
  - The spec-version error page, and the adapter-export download filename, no longer carry unescaped or unsanitised user text.
  - `verify_tenant_access` treats a soft-deleted account as nonexistent, closing the one credential path that outlived a deleted user on the REST API.
  - Malformed spec-builder route input is a form error or a 404, never a 500 that leaves the cached draft half-mutated (unknown field type, rename clash, non-UUID id).
  - A dataset delete failure emits valid JSON in its toast header; an import file whose top level is a list of entities is no longer silently dropped.
  - Imports order parent entity types before the types they contain, and report nested children they could not create instead of swallowing them.
  - The draft-save conflict guard locks the row, so two concurrent saves cannot both pass the check; unpublishing a specification dedupes the draft name so it cannot collide.
  - Shared rules used once rather than forked: the caller and tenant lookups, the identifier-inference rule, and the add-field constraint-completeness guard.
- A Matomo image bump now also updates Matomo itself: the image keeps the application in a volume its entrypoint refreshes only on first install, so a recreated container served the old application under the new tag. The container-update script syncs the image's files over the volume and runs the schema update whenever the versions differ.

## [0.48.0] - 260831

### Added
- The landing page says how to apply for the features still in development: the same beta-tester registration link the signed-in home carries, so a visitor can apply before signing in.

### Changed
- Matomo 5.13.0.

## [0.47.0] - 260829

### Fixed
- The explorer's rule cards stack name, description and parameters again; the spec builder's one-line rule row had restyled them through a shared class name. Fixed in metaseed 0.48, which the pin now requires.

## [0.46.0] - 260829

### Removed
- **The stylesheet says each thing once.** Forty-three selectors were defined twice (`.sidebar-toggle` three times, with different positions, resolved by source order) and a members-panel family that no longer had a panel; the duplicates are merged into one definition each, the dead family is gone, and two gates keep it so: no top-level selector twice, and no template class without a rule or a script that reads it. Thirty class names the templates carried without any rule are gone from the markup; `btn-warning` and `alert-warning`, which were used but never styled, have rules.
- Seven templates nothing rendered: two diverged copies of an explorer view, a compare page, three partials and a spec-builder start page. A test now fails when a template is neither rendered, included nor extended.

### Changed
- On a narrow screen the spec builder and the published-spec view stack the sidebar above the canvas, as the dataset page already did.
- **Sharing is in the same place on every page**: a *Sharing* tab of the sidebar, on a dataset, a draft and a published specification alike. It was a main-area tab, a sidebar tab and a block above the body respectively, and the home page described none of them. The tab's member count is now updated on every change instead of being read once at page load.
- **One rule for who may do what.** The dataset routes, the REST API, the MCP tools and the spec builder each decided access their own way, with three names for the same three roles; `DatasetRole`, `SpecRole` and `SpecDraftRole` are gone and every layer asks `sharing.role_of`: an explicit membership, else the creator, else the person whose account the item lives in. The tenant-wide viewer grant on drafts, which could never name anyone because an account belongs to one person, is gone with it.

## [0.45.1] - 260828

### Fixed
- **The person who creates a dataset can share it.** No creation path recorded the creator as a member, and the sharing rules read ownership from the membership table alone, so a dataset's creator saw no share form and was refused as "not an owner". Every path (web form, file and accession import, REST API, MCP, hub push) now records the creator as owner, a gate test fails when a new path forgets, and a migration gives every existing dataset its account's user as owner.

## [0.45.0] - 260828

### Changed
- The explorer legend names the rule edges metaseed 0.47 draws (dashed amber, labelled with the rule name), next to nested and reference edges. The pin is `>=0.47.0`.

## [0.44.0] - 260828

### Changed
- **The explorer's entity panel is metaseed's.** The hub loaded its own copy, which showed fields as name and type; it now loads `explore-panel.js` from the library and shows every field attribute, the validation rules, the SEEK mapping and the profile's metadata. Needs metaseed 0.46 or later, which serves the script; the pin is now `>=0.46.0`.

### Changed
- A release deploy finishes by applying the container image pins, so a pin merged with a release lands with it instead of waiting for the weekly timer; a failure there is logged, not a failed deploy. Takes effect on the host after the Ansible role is applied again.
- Renovate runs from `.github/workflows/renovate.yml`, weekly and on demand, instead of relying on the hosted app, which never ran on this repository. It needs a `RENOVATE_TOKEN` secret; see *Where Renovate runs* in `docs/container-updates.md`.

### Changed
- **The license is MIT**, the same as metaseed's. The hub had carried Apache
  2.0 since a LICENSE file was added to match a badge; nothing recorded a
  reason for the difference. The README says what the hub is and does, and
  the package metadata names the license, authors, keywords, and URLs.

## [0.43.0] - 260827

### Fixed
- **A logged value cannot forge a second log record.** The hub's log handler
  uses metaseed's `OneLineFormatter`, which keeps every record on one line;
  CodeQL's log-injection findings are addressed in that one place.
- **A failed explorer, comparison or graph request no longer describes the
  exception to the client**; the cause goes to the log. The sign-in
  destination check also refuses a backslash (browsers read `/\host` as
  another origin), spec-builder redirects URL-quote the ids they carry, and
  table-row markup escapes the ids it interpolates.
- **CI workflows run with read-only permissions by default and every Action
  is pinned to a commit.** CodeQL scanning is on for the repository with the
  extended query suite.

### Changed
- metaseed is pinned to 0.45.0 or later, which carries the formatter.

## [0.42.0] - 260827

### Changed
- **A profile pushed over the API is a private draft, not a publication.** On
  this hub *published* means visible to every user; 0.41.0 published a pushed
  profile straight away, which put an author's work in front of everyone
  without them choosing it. A push now lands as the caller's draft (and a
  revised push updates it); `"publish": true` publishes explicitly, and
  `POST /api/specs/{id}/unpublish` withdraws one, both with the permissions the
  spec builder applies. `GET /api/specs` says which are drafts and which are
  published, and whose.

### Fixed
- **The Unpublish button on a published specification rendered as text and
  could not be pressed.** The sharing panel had been inserted into the middle
  of the button's tag, so its attributes appeared on the page as words. The
  test that covered the button checked for a substring the broken markup still
  contained; it now parses the page and finds a real button.

## [0.41.0] - 260826

### Added
- **The REST API tells a token holder who it is and exchanges specifications.**
  `GET /api/me` names the account and tenant behind a personal access token,
  which a client needs before it can create a dataset; `GET /api/specs` and
  `GET /api/specs/{name}/{version}` list and return published specifications
  as YAML; `POST /api/specs` publishes a profile document under the spec
  builder's version-bump gate. This is what a metaseed instance uses to push
  and pull profiles and datasets.
- **The spec tools accept the SEEK field markers** metaseed 0.43 defines —
  `seek_attribute_type`, `seek_controlled_vocab` and `seek_cv_free_text`. The
  tools refuse to silently drop a marker they do not expose, so the marker
  parity gate turned the dependency bump into a failing suite rather than a
  field an agent could not declare.

### Changed
- **metaseed is pinned to 0.43.0 or later**, the release that carries the
  template-bound profile fields. An older hub answers 422 when a metaseed
  instance pushes a profile that uses them.

- Dependency updates come from **Renovate** on `config:best-practices`
  instead of Dependabot, which cannot update `uv.lock`. Renovate regenerates
  the lockfile, pins Actions and the production images to digests, keeps
  image majors off (PostgreSQL 16, MariaDB 11), groups Python, Actions and
  image updates into one weekly PR each, and merges minor/patch updates
  itself once CI passes — replacing `dependabot-auto-merge.yml`.
- The admin page reports whether the host's container images match the versions
  it pins. Nothing in the application showed whether a deployment had fallen
  behind on them. Admin-only, and off the deployment host it reports "not
  checked" rather than inventing a fault. See `docs/container-updates.md`.

## [0.40.0] - 260820

### Added
- The admin page lists published specifications with how many datasets use
  each, most used first. Which specifications are load-bearing, and which
  nothing uses, was not visible anywhere: the count existed only inside the
  refusal to delete a draft that datasets depend on. Counted the same way that
  refusal counts it — soft-deleted datasets excluded, across every account,
  because publishing is what makes a specification available to others.

### Changed
- Built with hatchling, as metaseed is, rather than setuptools. The two repos
  were scaffolded a month apart and each kept its scaffold's default; nothing
  chose the split. Versions still come from git tags through setuptools-scm,
  which hatch-vcs wraps, and the built wheel was compared file by file against
  the setuptools one: 154 files, identical, same version string.
- The admin page puts errors in their own tab. They sat between the tables an
  admin actually came for, and an exception message or a path carrying a UUID
  is arbitrarily long, so rows grew until the table pushed past the page. Those
  cells now wrap, and the tab strip's switching moved from an inline copy in
  `dataset_new.html` into `hub.js`, so a second page adopting the markup gets
  panels that actually switch.
- The graph page loads metaseed's drawing instead of its own. `graph.html`
  inlined about 280 lines of vis.js — a lesser copy of the library's, without
  the legend counts or click-a-type-to-hide it now gets for free. The page
  supplies the dataset's data URL and nothing else, and a gate test fails if a
  hub-side copy grows back.

### Fixed
- An expired session no longer leaves the hub looking signed in. No response
  carried a cache directive, so a browser answered history navigations — the
  back button, a restored tab, a reopened window — out of its own cache: the
  dataset list kept drawing itself from a snapshot after the session behind it
  had gone, and opening a dataset from it produced an empty editor, because the
  page's panels load over HTMX and every one of them was refused. Hub responses
  are now `no-store`, so the browser asks and the redirect happens. Alongside
  it, one refusal shape everywhere — `AuthRequiredError`, which the handler
  turns into a redirect, an `HX-Redirect`, or JSON naming the sign-in page, so
  an edit made after the session expired can no longer fail in the console
  while the page looks as though it saved. Signing in returns to the page that
  was refused, and cookies the identity provider has explicitly rejected are
  cleared (an unreachable provider is left alone: an outage is not a verdict).
- Matomo records the visitor's address instead of the proxy's. It sits behind
  nginx, which forwards `X-Real-IP` and `X-Forwarded-For`, but Matomo ignores
  those headers unless told to trust them — so every visit was stored as the
  Docker bridge gateway and almost none could be located. The country report
  read "Unknown" for the large majority, and the handful of countries that did
  appear were not derived from an address, so they measured nothing. Applied
  through `common.config.ini.php`, which Matomo merges and never rewrites.
  Visits already recorded stay unlocatable.
- Importing a workbook no longer writes a count into a containment field. The
  export gives each such field a column holding a number, because the children
  are their own sheets; reimporting stored that string where a list of children
  belongs. Pydantic serialized it anyway and only warned, which is how it
  survived. The count was unreliable too — an Investigation with one Study
  exported `studies` as `'0'`.
- A first sign-in is recorded. The stamp was written before the account was
  provisioned, so a brand-new user had no row to write to and the admin
  directory showed "Never" for someone who had just arrived.

### Removed
- Multi-cell editing, and the `MULTI_CELL_EDITING` flag that hid it. What was
  built was a button that applied one value to a selected block; the intent was
  an Excel-like grid, which it was not, and the selection gesture was never
  finished. Bulk editing is served by downloading the workbook, editing it, and
  importing it back — a path this release also fixes.

## [0.39.2] - 260817

### Fixed
- Signing in creates the account, instead of leaving it to whichever page the
  person happened to open first. A newcomer is sent to the Home guide because
  they have no account yet, and that page rendered without creating one — so a
  colleague could sign in, read it, and stay unresolvable to sharing, which
  finds people by the address on their account. They looked signed in and could
  not be shared with.

### Changed
- The browser tests block the build again. They were advisory on the grounds
  that a browser and Keycloak round-trip is too flaky to gate, and then failed
  unnoticed for six days while shipping the bug above, which they had caught.

## [0.39.1] - 260817

### Fixed
- The person who created a spec draft can share it again. Creation writes no
  membership row, and sharing read ownership from that table alone, so the
  creator had no role and every owner-only control — the add-member form
  included — was hidden from them. Ownership now falls back to the resource's
  own creator column, which repairs the drafts that already exist rather than
  needing them migrated. An explicit membership still decides, and datasets,
  which have no creator column, are unchanged.

## [0.39.0] - 260817

### Changed
- Requires metaseed 0.42.0, which no longer ships the ISA-MIAPPE Combined
  (reconciled) profile. A dataset still bound to it has no built-in spec to
  validate against.

### Removed
- `SpecNotFoundError`, which nothing raised; the single load path reports a
  missing or empty spec as `DatasetDataLoadError`. An exception class nothing
  raises invites `except` clauses that can never fire.
- A second `spec_to_dict` in `spec_builder_helpers`, unused and near-identical
  to the one in `spec_builder/state.py` that is actually called.
- The `now` parameter of `select_expired` and `prune`. It was never read, yet
  its docstring said callers could pin a reference time in tests — and six
  tests passed it believing so.

### Fixed
- `/api/health` reports an unhealthy service without describing it. The
  endpoint is unauthenticated and connection errors carry the host, port,
  database name and user; those now go to the server log instead.
- `get_profile_relationships` and `spec_clone` resolve a profile name in the
  caller's own tenant, as `create_dataset` and `get_profile_schema` already
  did. When two tenants publish the same name and version, the tools no longer
  disagree about which specification that name denotes.
- Importing a file into a dataset built on a hub specification no longer
  answers 500. The route derived the root entity through the built-in profile
  loader, which cannot resolve a draft's or published spec's name.
- A browser edit refuses a dataset whose specification could not be loaded.
  The mutation dependency had reimplemented the write-path loader and left out
  its demand for a client, so an empty dataset with a broken spec accepted
  edits against an improvised facade.
- A connection leaving a room deletes only the room it emptied. The check ran
  against a reference captured before three awaits, so two simultaneous leaves
  raised KeyError, and a leave racing a join unsubscribed a room that had live
  connections — those users stopped receiving broadcasts with the socket still
  open.
- Account erasure removes the user's own soft-deleted datasets and specs.
  They never blocked deletion, because no list view shows them, but nothing
  else in the codebase hard-deletes a dataset — so an erased account kept its
  stored data, invisible and unowned. Rows a second owner shares are left
  restorable.
- A soft-deleted user loses membership-based access immediately. The three
  access-ladder helpers resolved the caller by identity provider subject alone,
  so a deleted account with a still-valid token kept reading and editing
  datasets shared with it — the path the MCP layer had already closed.
- The one-shot cookie carrying a new personal access token is marked secure
  outside debug, like every other cookie this app writes. It held a live
  credential for sixty seconds.
- Two error branches of the source import escape what they echo back: the
  submitted value, and the profile name, which for a spec-backed dataset is a
  draft name its author chose.
- A cell edit that names an item the list does not have is refused instead of
  editing a different one. `idx` came off the URL and was checked with
  `idx < len(list)`, which is true for every negative number, so `-1` edited or
  deleted the last item; an index past the end changed nothing yet still
  answered 200.
- A field name the entity does not have is a 400, not a 500. Four table
  handlers passed it to `field_info`, which raises `KeyError`.
- Malformed comment ids on spec drafts are 404s. The ids are UUID-typed
  columns, so an unparsable value raised a database error on Postgres while
  SQLite-backed tests coerced it and passed.
- Example data can only be read from metaseed's examples directory. The
  dataset's profile and version are free text and were joined straight onto
  the path, so `..` walked out of the package and an absolute value discarded
  the base entirely.

### Added
- The footer shows metaseed's GitHub stars beside the hub's, each labelled
  with its repository and carrying a hover title. Two bare star counts side by
  side said nothing about which project they belonged to.

## [0.38.1] - 260817

### Changed
- Block cell selection, fill and paste are behind `MULTI_CELL_EDITING`, off by
  default. The "Apply to selection" control appeared in every inline table
  header while the selection gesture did not work in the browser — a button
  that does nothing, crowding the "+ Add Row" beside it. The server route and
  its whole-or-nothing semantics are unchanged and tested; what was never
  verified was the browser gesture, so the feature is hidden until it is.

## [0.38.0] - 260817

### Changed
- metaseed floor raised to 0.41.0, which carries that library's full 260816
  review remediation. The hub was verified clear of 0.41.0's removed names
  before that release.

### Fixed
- Stored XSS in the delete-draft error: the names of datasets using a spec —
  whatever their owners typed — were interpolated raw into an HTML fragment
  htmx swaps into the page. The same class in `dataset_load_example` for the
  dataset's profile and version. Both escaped, with a scan test that fails on
  any unescaped value in an error `<div>`, because point fixes kept missing
  siblings.
- The members panel no longer 500s. `members_of` joined `User` to filter but
  selected only membership rows, leaving `member.user` a lazy relationship the
  template dereferences per row — a sync load on an async session. It looked
  fine only because tests create every user in one session.
- The comments panel no longer 500s at reply depth 3. The template's reply
  macro recurses without bound while eager loading stopped at two levels; the
  thread is now loaded flat in one query and assembled in Python.
- `/explore` works for built-in profiles again. `HubSpecLoader.load_profile`
  forwarded a `ctx` argument the library's method does not accept, so every
  fall-through to a built-in profile raised TypeError. A test now compares the
  override against the library signature it inherits.
- `PATCH /api/datasets/{id}` validates the payload it stores. It assigned
  `dataset.data` and committed, skipping the write load path every UI mutation
  goes through — so an API client could store nodes the profile cannot place,
  which the next UI save silently deletes.

## [0.37.0] - 260815

### Fixed
- Stored XSS on the dataset page (introduced with the embedded DCAT card in
  0.36.0): the JSON-LD block was rendered unescaped, so a dataset title
  containing `</script>` ended the block and had the rest parsed as markup,
  running attacker-supplied HTML for everyone the dataset was shared with.
  `<`, `>` and `&` are escaped as JSON before embedding, which leaves the
  card valid JSON-LD; the content-negotiated responses are RDF, not HTML,
  and were never affected.
- A block apply is limited to 1000 cells. A selection is bounded by the
  visible table, so an unbounded batch was a crafted request that made the
  worker rebuild arbitrarily many entities.

### Changed
- metaseed floor raised to 0.39.0, whose `graph.js` is reusable without its
  transport (metaseed#254).

### Added
- A value that repeats down a column is entered once: shift-click selects a
  block of inline-table cells, and Ctrl+Enter (or "Apply to selection") writes
  the value to every cell in one request and one dataset version. The block is
  applied whole or refused whole — a target row deleted meanwhile refuses the
  batch rather than half-writing it — and the column naming a row's parent is
  never filled this way, since re-parenting is a link change that
  `metaseed.facade.linking` owns.
- A selected block copies out as tab-separated rows (Ctrl+C) and a
  tab-separated grid pastes in at the clicked cell (Ctrl+V), so a column of
  varying values can come from a spreadsheet. Paste fills cells and never
  adds rows: values past the last row or column, or landing on a
  parent-reference column, are dropped and the rest keep their positions.
  Both gestures are one server write — filling repeats a value, pasting
  varies it — so what is allowed and how a value is converted cannot drift
  between them. A value the column cannot hold is stored as typed and
  reported by validation rather than silently discarded.

## [0.36.0] - 260815

### Added
- The MCP endpoint accepts an OIDC bearer beside personal access tokens
  (metaseed-hub#38's third auth adapter): a hub session's access token
  authenticates an MCP client as its holder, decided by prefix so a hub
  token is never sent to the IdP.
- A dataset page is harvestable (metaseed#30): it embeds the dataset's DCAT
  record as JSON-LD, the dataset URL answers content negotiation
  (`Accept: application/ld+json` / `text/turtle` returns the record itself),
  and responses carry a `rel="describedby"` Link — the signals FAIR
  assessors read. Reachability follows the deployment's authentication.

- An opt-in F-UJI FAIRness regression check (metaseed#31):
  `tests/test_fuji_fairness.py` scores a reachable dataset URL through a
  running F-UJI service (`FUJI_URL`/`FUJI_TARGET`) and fails when the FsF
  score regresses below the baseline. Skipped without the environment, so
  the core suite stays hermetic.

### Removed
- The FeatureGrant mechanism. It gated the SEEK panel and settings, the DCAT
  column in the spec builder, and the whole adapter export menu behind
  per-group grants — and no interface ever wrote a grant row, so everything
  it guarded was hidden from every user since it shipped. Adapters (SEEK,
  DCAT, ENA, …) are plugins available to every signed-in user, as metaseed's
  registry offers them; SEEK's real gate is the per-user connection itself.
  The `feature_grants` table is dropped (with an exact-mirror downgrade).

### Changed
- metaseed floor raised to 0.38.0: the shipped `isa-miappe-combined`
  profile, the cross-profile nested-entity resolution fix, and the
  hub-consumer contract test guarding this hub's imports.
- Entity routes ride the single load path: `EntityService.ensure_state`
  delegates to `ensure_dataset_facade_for_write`, deleting its duplicated
  spec resolution and strict load. A dataset with an unplaceable stored node
  now gets the same 409 refusal from every mutating route, and a writer on
  an empty dataset with a broken spec is refused with the reason instead of
  receiving a silent, unusable state (`require_client`).
- Presence is global. Room membership lives in a per-room Redis sorted set
  scored by heartbeats: every instance stamps its connections in every 30
  seconds, reads the whole set back, and a process that stops refreshing
  ages out after three missed beats. Without Redis, presence falls back to
  the local room, which is then also the whole truth.

## [0.35.0] - 260814

### Fixed
- A published-spec name collision across tenants resolves to the caller's own
  tenant, then the oldest publication — `.first()` on an unordered query
  handed back whichever row the database returned.
- The explore picker only offers what the loader will accept: a draft shared
  via `SpecDraftMember` now loads for its member instead of being offered and
  then refused.
- An import row whose `_parent` matches nothing is reported instead of being
  silently re-rooted.
- A new table row carries only its identity and its parent reference; the
  fabricated placeholders ("New Title", 0, False) that persisted with
  validation skipped are gone, and an unknown field name can no longer 500
  the row editor.
- A rule can apply to several entities over MCP (`applies_to` accepts a list,
  as the spec schema always has).
- Cloning a template is a POST — a state-changing GET minted drafts for
  crawlers and prefetchers — and the spec YAML upload is bounded at 2 MB.
- Both previously unrunnable alembic downgrades run: every constraint the
  migrations touch is named (gated by a scan test), and the tenant_id
  restoration backfills from the owning workspace before adding NOT NULL.
- Docstrings state what the code does: `can_edit_spec` (author or shared edit
  role), the websocket manager (messages scale via pub/sub, presence is
  per-instance), and PAT sessions (no roles, no entitlements — by
  construction). The ontology demo spec uses the `ontologies` key the picker
  actually filters on.

### Removed
- Dead helpers kept alive only by their own tests: `_db_user_id` and
  `require_draft_owner` (`require_owner_role` is the live mechanism).

## [0.34.0] - 260813

### Fixed
- `get_ontology_term` (MCP) no longer reports an outage as nonexistence. The
  term router answers None both for a missing term and for a source that
  failed; the tool now asks whether any source could actually see the
  ontology before calling the term missing — the same three-outcome rule the
  rest of the checks follow, broken at this boundary too.

### Fixed
- Publishing a draft no longer orphans the datasets built on it. Publish
  deleted the draft, the datasets' `spec_draft_id` went NULL with it, and each
  one lost its specification — editing disabled — while `delete_draft` refuses
  in exactly that situation. Publish is the moment a draft becomes the spec,
  so the datasets are rebound to the new Spec row before the draft goes.
- A malformed version typed into profile metadata is refused in the form
  instead of persisted. Pydantic validates `version` on construction, not on
  assignment, so `v1.0` was stored — and every later load of the draft raised,
  bricking it.
- Publishing a name/version that already exists reports the collision as a
  form message instead of a 500 from the unique index.

### Fixed
- Three import routes no longer bypass the unloadable-node refusal. Importing
  into a dataset, loading an example into one, and importing from a source
  all loaded permissively and then saved — so any stored node the profile
  could not place was silently deleted by the very operation that looked like
  it was only adding. They now refuse with the node named, exactly as every
  cell edit already did.
- A long cell value is no longer truncated into the editable input. The table
  cut values over 50 characters for display and rendered the cut string into
  an input whose blur saves — reading a dataset could corrupt it. The full
  value feeds the input; the stylesheet clips it visually.
- Deleting a primitive-list row re-renders the table. The other rows kept
  their original indices in every edit and delete URL, so the next edit
  overwrote the wrong item and an edit past the new end was silently dropped.
- MCP `save_dataset` writes through the canonical path: the stored form
  carries the tree envelope and the spec-hash stamp the drift check reads,
  the previous state becomes a version exactly as a browser save would, and a
  payload whose entities cannot be read or placed is refused with the reason
  — it used to be stored raw and quietly lost on the next load. A legacy raw
  blob is snapshotted before its first canonical migration, so nothing
  pre-envelope becomes unrecoverable.

## [0.33.1] - 2026-08-13

Security release, from the 260813 codebase review (`docs/REVIEW.md`). Every fix
was proven by a failing test first.

### Fixed
- A member's role now decides what they may do. The sharing panel has offered
  VIEWER since sharing shipped, and nothing on the content-mutation paths read
  it: any member could edit or delete a shared dataset. Content mutations —
  every table, cell and row edit, entity create/delete, imports, example
  loading, version restore — authorize through the edit roles; deleting the
  dataset itself requires an owner; reads and comments stay open to every
  member.
- The REST API honours dataset sharing. It answered tenant-owned datasets only,
  so a dataset shared with you was editable in the browser and a 404 over the
  same account's API token. Access control now lives in one non-UI module
  (`metaseed_hub.access`) that the UI, REST API and MCP layers all import — the
  API had been importing its tenancy checks from the UI layer. A stranger's
  probe still reads 404, never 403: existence is not disclosed across tenants.
- A freshly minted access token no longer rides in a redirect URL, where it
  landed in the server access log and browser history. It travels in a
  one-shot encrypted cookie the profile page reads once and expires.
- A soft-deleted user's access token authenticates as nobody. Every other
  lookup treats such a user as nonexistent; authentication was the one
  credential path that outlived the account.
- Token verification accepts only asymmetric JWT algorithms. The allowed list
  came from the IdP's own discovery document, so an issuer advertising HS256
  would have had tokens verified symmetrically against the public RSA key — a
  public value.
- A websocket client can no longer forge server message types: a frame
  claiming `presence` is dropped before broadcast instead of being relayed as
  the room's member list.
- Account deletion is no longer blocked by items the user cannot see. A
  dataset they had already deleted, or a spec they had withdrawn, still
  counted as "needs a new owner" while every list view filtered it out — with
  soft delete the only delete available, the account was unremovable.
- Erasure now takes the per-user tenant row (named after the person) and the
  SeekConnection holding their encrypted SEEK API key. The module docstring
  claimed the cascade removed all personal data; neither hangs off the user
  row. A tenant still holding co-owned work that survives the user is scrubbed
  to an opaque name rather than deleted.

## [0.33.0] - 2026-08-13

### Added
- The spec tools can set `within`, the field marker that scopes a column to one
  branch of an ontology (metaseed #229). The hub's own gate refused to run at
  all while metaseed defined a marker these tools did not expose, which is how
  this was caught rather than shipped.
- The spec tools can set `reference_scope`, which says whether a reference must
  resolve inside the dataset or may name a record held elsewhere — a GBIF taxon,
  a museum catalogue record (metaseed 0.34.0).
- The rule tools take every attribute of the rule format, gated by a test
  against metaseed the way the field markers already are. They took six, so a
  caller could declare a cardinality rule's type but not its bounds, a
  uniqueness rule but not its scope. That now includes `where`, `when` and
  `require`, the predicates that let a rule depend on what a field holds
  (metaseed #211). Exposing them took `_spec_tools.py` past the thousand-line
  limit, so rule authoring now lives in its own `_rule_tools.py`.

### Changed
- Requires metaseed 0.34.0.
- Ontology lookups — the term picker, the MCP search, suggestion and term tools
  — ask metaseed's term router rather than OLS directly, so a vocabulary
  configured on the server is offered here too. The hub held its own OLS-only
  copies of these calls, which meant a local vocabulary would have been
  invisible in the hub while the standalone application offered it. Results say
  which source answered. `tests/test_term_sources_are_adapters.py` fails when a
  lookup goes back to OLS directly; the catalogue listing and the cache
  statistics still name OLS, because both are questions about OLS itself.

### Added
- A reference column in an inline table offers the rows it may name, as the
  exported spreadsheet already does. A reference typed by hand is the commonest
  way a row ends up attached to nothing. Suggestions come from a
  dataset-scoped endpoint: values from another dataset would be useless and a
  disclosure.

## [0.32.0] - 2026-08-12

### Added
- Exported spreadsheets carry the standard's vocabularies (metaseed 0.32.0,
  after RightField): a controlled column becomes a dropdown, a column naming
  another sheet picks from the rows that exist, a repeated identifier is
  flagged, headings carry their descriptions, and each sheet is a table that
  absorbs typed rows with their validation. Rules warn rather than block, and
  conditional formatting keeps marking what was accepted — which is what
  catches pasted values.
- A test that fails if the hub re-implements something the library owns.

### Fixed
- Pushes to SEEK reuse what a previous push created instead of building a
  second copy of everything (metaseed 0.31.0; production never had it because
  the hub was pinned to 0.30.0).
- Importing a workbook no longer reports the export's own hidden sheet as an
  unknown entity type.

### Changed
- The workbook is built by the library, from the facade both applications hold.
  The hub's copy of the builder — correct, and no longer improving — is gone.
- Fraunces and DM Sans are served by the hub rather than fetched from Google's
  CDN on every page load. The stylesheet has always named them; nothing loaded
  them from here.
- The landing page states what the hub does, and says plainly that this is in
  heavy development: features change and stored data may need migrating.
- The privacy page states how long backups keep a deleted account's data (up to
  6 months) and how long recorded errors are kept (30 days), both gated against
  the code's own values.

## [0.31.6] - 2026-08-11

### Security
- The members list of a dataset, draft or specification was readable by any
  signed-in user who knew the resource's id: the routes that change access
  checked ownership, the route that reads it checked nothing. Seeing who has
  access now requires being shared with the resource or owning the account it
  lives in, and an unrelated request gets 404 rather than 403. Introduced in
  0.31.0 with the single sharing mechanism.

### Fixed
- Export filenames were stamped with the server's local date, so a file written
  at 01:00 CEST was dated a day ahead of the instant it was written. All clock
  reads are UTC, and a test fails on a naive one.

## [0.31.5] - 2026-08-11

### Fixed
- Saving an entity that has related items listed could wipe its own fields. The
  inline child tables sat inside the parent's form, and a child row's inputs
  carry the child's field names — a Source has a title just as a Study does —
  so they were submitted with the parent and the last empty cell won.

## [0.31.4] - 2026-08-11

### Added
- Check SEEK, on a dataset's SEEK panel: reports which of the profile's ISA
  Templates the instance is missing and where an administrator installs them.
- A push says it has started and disables its button while it runs.

### Fixed
- A push against a SEEK that is down said "SEEK rejected GET /isa_tags (503)",
  which reads as a bad request. Any 5xx now says the instance is not serving
  SEEK. A push that created nothing says so rather than reporting zero counts
  as success.

## [0.31.3] - 2026-08-11

### Fixed
- The SEEK panel appeared on every dataset, including ENA and PRIDE ones, where
  a push has nothing to hang records on. It now appears only where a push can
  work, read from the profile's own SEEK roles.

## [0.31.2] - 2026-08-11

### Added
- A profile's ISA Templates can be downloaded from the dataset's SEEK panel.
  Only a SEEK administrator can install them, and SEEK's ISA-JSON exporter
  needs them; the file could not be obtained from the hub at all.

## [0.31.1] - 2026-08-11

### Fixed
- Correcting the SEEK URL no longer costs the API key: leaving the field blank
  keeps the stored one.
- Pushes went to whichever project SEEK returned first. The project is chosen
  on the profile page, and a later check keeps the choice.

## [0.31.0] - 2026-08-11

### Added
- Published specifications can be shared. They had a members table and nothing
  that wrote to it, so handing one to a colleague meant editing the database.
- An item always keeps an owner: the last one cannot be demoted, removed, or
  leave.

### Changed
- Datasets, specification drafts and published specifications share one
  sharing mechanism, one set of routes and one panel. There were two nearly
  identical routers, four copies of the members markup — two calling routes
  that no longer existed — and three role vocabularies.
- One role vocabulary everywhere: owner, editor, viewer. `curator` becomes
  `editor` in existing data.

## [0.30.5] - 2026-08-10

### Removed
- Teams and notes. Both were removed from the hub as features long ago but
  their models, tables and test fixtures remained, and one dead branch — "an
  admin or owner of a team in this tenant may edit a specification" — sat in
  the permission check where it could never be true. Production held zero rows
  in all three tables.

### Changed
- "Workspace" no longer appears anywhere. It named a concept the hub does not
  have, in 61 places across function names, error messages and admin screens.
  Everything says account, which is what a tenant is: one person's. A test
  fails if a retired word comes back.
- The test harness resets the whole schema per run rather than dropping the
  tables the models still declare: a table whose model has been deleted is
  invisible to the metadata, stays behind, and its foreign key blocks dropping
  everything else.

## [0.30.4] - 2026-08-10

### Fixed
- Withdrawing a published specification no longer breaks the datasets built on
  it. acdc_ks 2.0 was withdrawn on 260728 and two datasets in another account
  raised an error on every page from then on: withdrawal soft-deletes the spec,
  which removes it from the lookup every dataset performs on load. The check
  lives in `unpublish_spec`, so the API and MCP paths are covered, and it
  searches hub-wide by name and version — datasets bind that way, and the ones
  at risk are usually not the publisher's.

### Added
- The specification page names the datasets built on it and disables Unpublish
  while any exist, rather than only refusing after the click.

## [0.30.3] - 2026-08-10

### Fixed
- Saving a SEEK connection failed with a not-null violation on `created_at`:
  the model declares a server default, the creating migration did not, and
  tests build their tables from the model, which carries it. `feature_grants`
  had the same defect, dormant until something inserted a grant through the
  application; both are fixed.
- `alembic check` covered only twelve hand-listed tables while the application
  had grown past twenty, so `datasets`, `seek_connections`, `feature_grants`
  and the rest were never compared. The list now comes from the models, the
  check compares server defaults, and a test builds a database from the
  migrations alone and asserts it matches — the only test that does not build
  its schema from the models, which is why nothing caught this.

### Added
- The status names the project pushes will land in, and reports an account in
  no project as the blocker it is — SEEK attaches every record to a project.

### Changed
- The SEEK connection is configured on the profile page, beside the other
  per-user credentials, instead of a page nothing linked to. `/hub/seek` and
  `/hub/seek/settings` redirect there.

## [0.30.2] - 2026-08-10

### Fixed
- A SEEK connection is no longer refused for having no project. The check lists
  projects instead of demanding one: reaching SEEK with a valid key is a
  working connection, and an account in no project is reported as the separate
  thing it is.
- A failed check no longer discards the settings. What was typed is stored
  either way — URL and key — with the outcome recorded, so a typo in the URL no
  longer costs the API key and a SEEK that is briefly down no longer wipes a
  working connection.
- Failures name their cause: a hostname the server cannot resolve, nothing
  answering at the port, a rejected key, an answer that is not a SEEK API.

### Added
- The connection's standing is shown on the SEEK settings page and beside the
  push button on the dataset page: working (with the instance and when it was
  checked), not working (with the reason), or not configured.
- Check again re-runs the check against the stored connection, without retyping
  the API key.

## [0.30.1] - 2026-08-10

### Changed
- The SEEK panel sits like its neighbours: Push and Settings share a row, the
  downloadable checkbox reads as one label beneath.

## [0.30.0] - 2026-08-10

### Added
- The SEEK plugin, behind the `seek` feature flag: a per-user connection to a
  FAIRDOM-SEEK instance (API key encrypted at rest, verified against SEEK
  before saving, never rendered back), and a Push to SEEK panel on the dataset
  page that provisions the profile and syncs the dataset. An optional
  "downloadable" checkbox maps to the sharing level SEEK's ISA-JSON export
  requires; unchecked, records stay private to the key's person.
  Import from SEEK is deliberately absent: the importer derives its profile
  from the instance, and hub datasets are bound to installed profiles — it
  arrives when derived specs can be persisted.

### Changed
- The metaseed dependency includes the `seek` extra.

## [0.29.1] - 2026-08-10

### Fixed
- The beta-tester invite on the landing page pointed at the wrong SRAM
  collaboration, routing every applicant — and their group memberships — into
  a collaboration the hub's grants never matched.

## [0.29.0] - 2026-08-10

### Fixed
- Entitlements now arrive from SRAM: the token was the only place the hub
  looked, and SRAM puts `eduperson_entitlement` only on its userinfo endpoint.
  A user in a plugin group saw none of its functions; now `verify_token` falls
  back to userinfo (cached per token), one code path for both issuers.
- Excel import stops flattening every dataset: the export writes a `_parent`
  column and the import files each child under the node whose declared
  identifier it names. Every cell is written as text, so gene names stay names
  and identifiers keep their leading zeros.

### Changed
- Require metaseed `>=0.30.0`: Excel import in the shared templates, the
  optional-fields filter on long forms, the clamped profile picker with the
  full description in a tooltip, and the reference-driven assay link for SEEK.
- Rendered-page tests assert the export buttons a user sees match the features
  their groups grant.
- After changing `keycloak-realm.json`, drop the dev `keycloak` database and
  restart: Keycloak imports the realm once and it persists in postgres.

## [0.28.0] - 2026-08-10

### Changed
- An adapter export is offered only to a user whose group has its plugin
  enabled — for the buttons and for a hand-typed URL alike. Adapter keys and
  feature names are the same six strings, so membership of a plugin's group is
  what turns its export on. The `beta-testers` group is granted all six.
- The landing page says integrations are rolled out per group and links the
  SRAM registration page for beta-tester applications.
- Duplicated code fails the pre-push hook (`pylint --enable=duplicate-code`),
  giving the single-source-of-truth rule the gate it lacked.

## [0.27.0] - 2026-08-09

### Added
- Per-group feature flags. Group membership comes from the identity provider
  (Keycloak in development, SRAM in production, one claim shape for both);
  which feature a group may use is hub state in the new `feature_grants`
  table. `require_feature` gates routes with 404, and the DCAT field marker is
  the first gated feature: without a grant the value is not saved and the
  editor says so. No grants ship, so every gated feature starts off.
- The MCP field tools accept `isa_tag`, with a parity test pinning them to the
  markers metaseed defines — without it the next metaseed upgrade breaks both
  tools at runtime.

### Changed
- Only membership of the SRAM admin group grants admin. Realm roles grant
  nothing: they exist only in the dev Keycloak, so an admin path through them
  was a door that existed in development and not in production. `ADMIN_ROLE`
  names the group, as a full URN or a bare group name.
- The models module is a package split by aggregate; every name still imports
  from `metaseed_hub.models`.
- The test schema is built once per run, dead connections are cleared first,
  and tables are emptied with ordered DELETE — the suite is faster and a
  killed run no longer wedges the next one.

## [0.26.0] - 2026-08-05

### Changed
- Require metaseed `>=0.29.0`, which brings the SEEK export capability to the
  hub: provisioning Sample Types and syncing a dataset to a SEEK instance, the
  browsable "what will be created" preview on the SEEK page, remote data-file
  sync, per-version provisioning, and the `seek-ready-template` built-in
  profile. The lockfile is updated so the deploy installs metaseed 0.29.0.

## [0.25.0] - 2026-08-04

### Changed
- Take the metaseed where the SEEK profile is called SEEK (#103)
- Say why a dataset will not open (#102)

## [0.24.1] - 2026-08-04

### Changed
- Title a specification by its name, not the slug it is stored under (#101)

## [0.24.0] - 2026-08-04

### Changed
- Require the metaseed that stops a half-filled row being refused (#100)
- Keep a draft saveable when another one holds its spec's name (#99)
- Fix dataset sharing, specification creation, and the forked field form (#97)
- Stop re-testing on the tag the commit was already tested under

## [0.23.0] - 2026-08-01

### Changed
- Let people set the DCAT property and see spec advice in the browser, not only over MCP

## [0.22.0] - 2026-08-01

### Changed
- Let agents declare which field identifies an entity, not only its type
- Refuse a browser edit that would delete unloaded entities, as the agent path already does

## [0.21.1] - 2026-08-01

### Changed
- Refuse an edit that would delete the entities a dataset failed to load

## [0.21.0] - 2026-07-31

### Changed
- Report the entities that could not be loaded instead of dropping them out of sight
- Split the MCP tests by tool family and gate the file-size rule that let them drift
- Use metaseed's public model attribute; a private one can be renamed in a patch release

## [0.20.0] - 2026-07-31

### Changed
- Refuse a version bump that hides breaking changes, and stamp datasets with the spec they were authored against

## [0.19.0] - 2026-07-31

### Changed
- Let hub spec drafts express entity relationships; the instructions promised items= but the tool had no such parameter

## [0.18.4] - 2026-07-31

### Changed
- Call the spec builder Builder everywhere; three templates named one destination three ways

## [0.18.3] - 2026-07-30

### Changed
- Declare the mcp dependency the code imports directly, bounded below 2.x

## [0.18.2] - 2026-07-30

### Changed
- Let agents bring external YAML specs and cloned profiles into the hub as drafts

## [0.18.1] - 2026-07-30

### Changed
- Reuse metaseed's spec-builder core instead of maintaining a fork; hub keeps config only

## [0.18.0] - 2026-07-30

### Changed
- Confine metaseed.ui imports to one boundary module and rebuild graph/export on the public API (#53 step 4)
- Answer the recurring MCP questions in one place
- Let agents correct specs, create hierarchies in one call, and look up ontology terms over MCP

## [0.17.3] - 2026-07-30

### Changed
- Load and save datasets through the facade so cache and storage cannot diverge (#53 steps 1-3)

## [0.17.2] - 2026-07-30

### Changed
- Name both connected fields on reference edges; entity-only edges hid the join columns

## [0.17.1] - 2026-07-30

### Changed
- Share the spec-linkage MCP instructions with metaseed so agents stop building flat specs

## [0.17.0] - 2026-07-30

### Changed
- Drop vulture whitelist entries for code that no longer exists
- Escape error output in HTML fragments and fix dataset import and editing defects
- Enforce spec draft roles and reject malformed spec-builder input instead of erroring
- Surface dataset load failures instead of silently saving empty state
- Store and read datasets in tree format over MCP so agent edits cannot clobber web data
- Prevent websocket broadcast corruption and cross-instance connection id collisions
- Fix OIDC config precedence and handle identity-provider network failures gracefully
- Record the codebase review findings and remediation plan

## [0.16.6] - 2026-07-29

### Changed
- Correct the legal basis to public task; a free university tool is not a contract (#93)

## [0.16.5] - 2026-07-29

### Changed
- Disclose analytics and fix fabricated claims on the privacy page; add landing-page SEO metadata and robots.txt (#92)
- Remove the broken Matomo subpath UI; keep tracker public, admin via tunnel only
- Let Matomo use its own CSP so its login JS is not blocked by the hub's
- Restrict the Matomo UI to TU Delft networks; keep tracker public
- Set Matomo site id to 1 now that the site exists
- Expose only the Matomo tracker endpoints publicly, never the installer or admin (#91)

## [0.16.4] - 2026-07-28

### Changed
- Self-hosted Matomo analytics: cookieless, same-origin, config-gated (#90)

## [0.16.3] - 2026-07-28

### Changed
- Fix mobile caching, overflow, tight pages, and two fabricated privacy contacts (#89)

## [0.16.2] - 2026-07-28

### Changed
- Stop icons filling the width on mobile, which also un-centred the page (#88)

## [0.16.1] - 2026-07-28

### Changed
- Make the header and overview usable on a phone (#86)
- Pin the MCP Host allowlist instead of disabling the rebinding check (#87)

## [0.16.0] - 2026-07-28

### Changed
- Tell an agent about the tools it actually has (#85)
- Explain what the hub is for, without taking over the dataset list (#84)

## [0.15.1] - 2026-07-28

### Changed
- Make Cancel on the publish dialog actually cancel (#83)

## [0.15.0] - 2026-07-28

### Changed
- Count each user's authored specs in the admin directory (#82)
- Let an agent populate data and build specs, not just replace whole datasets (#81)
- Correct a comment claiming ValidationResult is truthy when invalid (#80)

## [0.14.5] - 2026-07-28

### Changed
- Report what is missing when an agent saves, from the spec's own rules (#79)

## [0.14.4] - 2026-07-28

### Changed
- Let a script authenticate to the API with a token, not only a browser session (#78)

## [0.14.3] - 2026-07-28

### Changed
- Bound what an agent can destroy through the MCP endpoint (#77)

## [0.14.2] - 2026-07-28

### Changed
- Make the MCP endpoint reachable at the address it is documented as (#76)

## [0.14.1] - 2026-07-28

### Changed
- Serve MCP at /hub/mcp so an agent can work as one hub user (#75)
- Let a dataset be created from a published spec at all (#74)
- Accept the unpublish form's CSRF token so the button can work (#73)

## [0.14.0] - 2026-07-28

### Changed
- Make publishing share a spec with every user, as it always claimed to (#72)
- Stop a spec vanishing from its author when a shared draft is published (#71)
- Let an admin remove content published or created by mistake (#70)
- Match pre-commit ruff to the locked version so it stops undoing the lint gate (#69)
- Run the migrations in the suite so a broken one cannot stay green (#68)
- Let a spec published by mistake be withdrawn to a private draft (#67)
- Say what an import failure was, not just that it failed (#66)

## [0.13.0] - 2026-07-27

### Changed
- Consume metaseed 0.19.0, where a PRIDE import is a tree
- Refuse an import that found nothing instead of reporting success

## [0.12.0] - 2026-07-27

### Changed
- Let a user fill an empty dataset from the repository its profile came from

## [0.11.0] - 2026-07-27

### Changed
- Consume metaseed 0.18.0, with the dcat extra so the record is offered

## [0.10.0] - 2026-07-27

### Changed
- Record unhandled errors and show them in the admin dashboard
- Refuse a spec-draft save that would overwrite a newer edit
- Reformat entity_routes with the pinned ruff
- Show per-user dataset counts and last sign-in to admins
- Stop offering a restore that cannot change anything

## [0.9.0] - 2026-07-27

### Changed
- Back up the database on a timer with tiered retention (#59)
- Add_entity_node writes through the facade (#53 Phase 3.2)
- Add-entity rows write through the facade, not just the cache (#53)
- Revert #54 + add regression: cache-added rows must survive save
- Revert "Merge pull request #54 from sorenwacker/phase2-serialize-via-client"
- Serialize datasets via MetaseedClient, removing the duplicate serializer
- Lock the two dataset serializers to one compatible format (#51)
- Remove dead params/guards and tighten types from review appendix
- Clear editing pointers when a spec draft is reset
- Store role and status enums by value, consistent with reactions
- Validate dataset name in the REST create/update endpoints
- Surface malformed constraint input as a form error, not a 500
- …and 17 further changes; see git history.

## [0.8.0] - 2026-07-25

### Changed
- Security best practices: app-wide CSRF guard, SAST gate, self-hosted JS (#31)
- Close spec-builder CSRF gaps from the second review (#30)

## [0.7.0] - 2026-07-25

### Changed
- Security review hardening (#29)

## [0.6.1] - 2026-07-25

### Changed
- Browser E2E for adapter export + advisory selenium CI job (#28)

## [0.6.0] - 2026-07-25

### Changed
- Surface metaseed adapter exports in the dataset UI; require metaseed>=0.16.0 (#27)

## [0.5.0] - 2026-07-24

### Changed
- Deps: depend on metaseed from PyPI instead of a git pin (#26)
- Bump pyasn1 from 0.6.3 to 0.6.4 (#24)
- Add the Apache 2.0 LICENSE the README already advertises
- Bump mcp from 1.27.1 to 1.28.1 (#21)

## [0.4.65] - 2026-06-23

### Added
- The admin dashboard shows a security warning when the application is running with the default development `SECRET_KEY`

## [0.4.64] - 2026-06-23

### Added
- CSRF tokens are signed with the application `secret_key` (HMAC), so the server only accepts cookies it issued; this hardens the double-submit check against cookie fixation and forgery

### Removed
- Removed the non-functional team chat: messages were never persisted or broadcast. The route, template, model, and the unused `chat_messages` table are dropped; discussion is served by comments

## [0.4.63] - 2026-06-23

### Fixed
- Restored the `secret_key` setting so the `SECRET_KEY` provided by the deployment environment is accepted; its earlier removal made settings loading reject the variable, which aborted the auto-deploy at the migration step

## [0.4.62] - 2026-06-23

### Changed
- Updated metaseed to v0.10.0

## [0.4.61] - 2026-06-23

### Fixed
- CI runs the test suite against a PostgreSQL service so database-backed tests execute instead of erroring on a missing connection
- CI runs on version tag pushes so a release tag fails visibly when the suite is broken

## [0.4.60] - 2026-06-22

### Fixed
- Multi-tenant isolation: table mutations, dataset member management, and spec-comment reactions are now scoped to the caller's access
- Soft-deleted datasets are excluded from the shared access helper, the mutation path, and draft publish
- Stored XSS in entity validation output from unescaped user-derived labels and messages
- WebSocket Redis pub/sub: serialized shared-connection access and stopped the listener spinning before the first subscription
- CSRF validation on dataset member-management and entity-validate routes
- Field renames are validated like field creation, rejecting invalid and duplicate names
- Auth callback rejects a missing access token instead of setting a broken session cookie

### Changed
- Routed tenant/user provisioning, page rendering, and form coercion through their canonical helpers
- Removed dead auth, config, and form surface

## [0.4.59] - 2026-06-16

### Changed
- Remove tenant from admin dashboard as it is not a relevant monitoring axis
- Request eduperson_entitlement and offline_access scopes so SRAM releases admin group membership
- Bump cryptography from 48.0.0 to 48.0.1 (#13)
- Bump pyjwt from 2.12.1 to 2.13.0 (#12)

## [0.4.58] - 2026-06-15

### Added
- GitHub star count for the hub repository in the footer

### Fixed
- Keycloak user sync returning 403 by authenticating as the master-realm admin

## [0.4.57] - 2026-06-15

### Changed
- Updated metaseed to v0.8.1

## [0.4.55] - 2026-06-10

### Changed
- Add changelog

## [0.4.53] - 2026-06-10

### Added
- Pre-push hook that runs tests before pushing
- Support for `ontologies` field in spec builder
- Auto-convert spec names to lowercase slug format

### Fixed
- Draft spec profile case mismatch causing "Version not found" errors
- Dataset name field width in create dataset form
- Button layout in dataset creation UI

### Changed
- Updated metaseed to v0.7.7

## [0.4.52] - 2026-06-08

### Removed
- Non-functional export buttons from explorer

## [0.4.51] - 2026-06-07

### Added
- Configurable OAuth scope for different IdPs

## [0.4.50] - 2026-06-06

### Fixed
- Create dataset versions when saving via EntityService
- Ensure all save paths create version history

## [0.4.40-0.4.49] - 2026-05-26 to 2026-06-05

### Added
- Admin role configuration for SRAM
- Version display on login page
- Comment pagination and compact UI

### Fixed
- Spec export download and session timeout
- Date serialization to ISO strings for JSONB storage
- Pydantic URL type handling in JSON serialization
- Modal dialog text colors and input styling

### Changed
- Updated metaseed to v0.7.4

## [0.4.30-0.4.39] - 2026-05-20 to 2026-05-25

### Added
- Field reordering in spec builder
- Ontology demo spec
- Single-select ontology modal fix

### Fixed
- Redirect to home after dataset delete
- Use MetaseedClient.load() for graph operations
- Skip validation on entity save, show warnings instead

### Changed
- Migrated to MetaseedClient public API
- Removed global dataset_states cache

## [0.4.20-0.4.29] - 2026-05-15 to 2026-05-19

### Fixed
- Preserve nested entity values when saving
- Skip 'Field required' warning for nested fields with partial data
- Use cached state for draft specs

### Changed
- Updated metaseed to v0.3.9

## [0.4.10-0.4.19] - 2026-05-10 to 2026-05-14

### Added
- YAML copy button
- Show shared specs in Create Dataset

### Fixed
- Load draft specs from database for dataset mutations
- Disable cache for draft specs
- Preserve entities even when validation fails

## [0.4.0-0.4.9] - 2026-05-01 to 2026-05-09

### Added
- GitHub issues link to footer
- OLS ontology API integration
- Comprehensive RBAC tests for datasets and specs

### Fixed
- Show shared datasets on home page
- Grant dataset access via DatasetMember sharing

### Refactored
- Split spec_builder router into focused route modules
- Extract auth dependency and add type aliases

## [0.3.0-0.3.9] - 2026-04-15 to 2026-04-30

### Added
- Threaded comments with reactions
- Excel template export/import workflow
- Auto-versioning for datasets on save
- Detailed git-style diff view for version history
- Delete button to dataset sidebar
- User profile page showing SRAM info

### Fixed
- State caching to prevent data loss on save
- Refresh root type buttons on entity create/delete

### Refactored
- Renamed Project to Dataset throughout codebase
- Simplified dataset UI and navigation

## [0.2.0-0.2.9] - 2026-04-01 to 2026-04-14

### Added
- Explorer tool with dark header navigation
- Workspace members and spec draft integration
- Delete button for spec drafts
- Import/export and single entity field support
- DatabaseDatasetRepository for metaseed DI integration

### Fixed
- Footer visibility and layout
- Version info display
- Full-page layout handling

### Changed
- Initial metaseed integration (v0.2.0-0.2.4)
## [0.4.49] - 2026-06-08

### Changed
- Pin metaseed to v0.7.4

## [0.4.48] - 2026-06-08

### Changed
- Add contract tests for metaseed serialize() JSON output
- Update metaseed to main branch with JSON serialization fix

## [0.4.47] - 2026-06-08

### Changed
- Handle Pydantic URL types in JSON serialization

## [0.4.46] - 2026-06-08

### Changed
- Serialize date objects to ISO strings before JSONB storage

## [0.4.45] - 2026-06-08

### Changed
- Spec export download and session timeout
- Bump starlette from 1.0.0 to 1.0.1 (#11)

## [0.4.44] - 2026-06-04

### Changed
- Hide admin button until SRAM configured

## [0.4.43] - 2026-06-04

### Changed
- Widen profile page for long SRAM entitlements

## [0.4.42] - 2026-06-04

### Changed
- Request eduperson_entitlement scope from SRAM

## [0.4.41] - 2026-06-04

### Changed
- Show version on login page

## [0.4.40] - 2026-06-04

### Changed
- Add admin_role to Settings for pydantic validation

## [0.4.39] - 2026-06-04

### Changed
- Add SRAM admin role configuration
- Update metaseed to v0.7.0
- Add comment pagination and compact UI improvements

## [0.4.38] - 2026-06-01

### Changed
- Modal dialog text colors and input styling

## [0.4.37] - 2026-06-01

### Changed
- Add text color to modal dialog
- Redirect to home after dataset delete
- Add field reordering, ontology demo spec, single-select ontology fix
- Use MetaseedClient.load() in ensure_dataset_facade for graph
- Migrate to MetaseedClient public API

## [0.4.36] - 2026-05-28

### Changed
- Remove global dataset_states cache, always load from DB

## [0.4.35] - 2026-05-28

### Changed
- Upgrade metaseed to v0.3.9

## [0.4.34] - 2026-05-28

### Changed
- Debug: add logging to add_table_row and check for null facade
- Skip 'Field required' warning for nested fields with partial data
- Use cached state for draft specs to preserve in-memory changes
- Debug: add logging to single entity field save flow
- Preserve nested entity values when saving main form

## [0.4.33] - 2026-05-28

### Changed
- Merge single entity field values instead of replacing

## [0.4.32] - 2026-05-28

### Changed
- Don't auto-fill reference fields with random UUIDs

## [0.4.31] - 2026-05-28

### Changed
- Ignore tests requiring PostgreSQL

## [0.4.30] - 2026-05-28

### Changed
- Skip validation on entity save, show warnings instead

## [0.4.29] - 2026-05-28

### Changed
- Add comprehensive error handling to entity save flow

## [0.4.28] - 2026-05-28

### Changed
- Always use model_construct to skip validation on entity save

## [0.4.27] - 2026-05-28

### Changed
- Remove dead code, simplify entity save flow

## [0.4.26] - 2026-05-28

### Changed
- Allow saving entities without required nested entities

## [0.4.25] - 2026-05-28

### Changed
- Debug: add logging to deserialize_tree to trace entity loading

## [0.4.24] - 2026-05-28

### Changed
- Verify entities with validation errors still appear in sidebar

## [0.4.23] - 2026-05-28

### Changed
- Preserve entities even when validation fails during deserialization

## [0.4.22] - 2026-05-28

### Changed
- Disable cache for draft specs and improve error handling

## [0.4.21] - 2026-05-28

### Changed
- Ensure draft specs are loaded for all dataset operations
- Load draft specs from database for dataset mutations

## [0.4.20] - 2026-05-28

### Changed
- Serialize spec enums as strings in YAML export

## [0.4.19] - 2026-05-28

### Changed
- Add YAML copy button, show shared specs in Create Dataset

## [0.4.18] - 2026-05-28

### Changed
- Use metaseed OntologyService for OLS lookups
- Add GitHub issues link to footer

## [0.4.17] - 2026-05-28

### Changed
- Grant dataset access via DatasetMember sharing

## [0.4.16] - 2026-05-28

### Changed
- Add comprehensive RBAC tests for datasets and specs
- Show shared datasets on home page, add tests

## [0.4.15] - 2026-05-28

### Changed
- Add test for home page showing shared specs
- Add OLS ontology API and fix shared specs visibility

## [0.4.14] - 2026-05-26

### Changed
- Extract auth dependency and add type aliases

## [0.4.13] - 2026-05-26

### Changed
- Split spec_builder router.py into focused route modules

## [0.4.12] - 2026-05-26

### Changed
- Handle None values for description and root_entity in dict_to_spec

## [0.4.11] - 2026-05-26

### Changed
- Remove stale keycloak_id lookups in spec_builder_list and edit_draft
- Make user ID handling robust and consistent
- Owned_drafts query to use users.id not keycloak_id

## [0.4.10] - 2026-05-26

### Changed
- Add comprehensive spec draft sharing tests

## [0.4.9] - 2026-05-26

### Changed
- Shared drafts query filter by tenant, add sharing tests

## [0.4.8] - 2026-05-26

### Changed
- Filter owner query by tenant, show disabled dropdown for owner

## [0.4.7] - 2026-05-26

### Changed
- Show owner in sharing panel even if User record not found

## [0.4.6] - 2026-05-26

### Changed
- Include shared drafts in explorer

## [0.4.5] - 2026-05-26

### Changed
- Use display_name from spec_data in explorer

## [0.4.4] - 2026-05-26

### Changed
- Show shared spec drafts to members, allow member access
- Improve sharing UI, add docs link, fix sidebar tabs
- Upgrade metaseed to v0.3.7
- Add user to spec_builder render context for navbar avatar

## [0.4.3] - 2026-05-26

### Changed
- Show user initials in circle avatar in navbar

## [0.4.2] - 2026-05-26

### Changed
- Add user profile page showing SRAM info
- Show error when sharing with user who hasn't logged in yet
- Pin metaseed to v0.3.3
- Ensure redirect works after dataset delete
- Add profile/version selection to dataset import
- Add New Dataset button to empty state
- Remove Edit Specification button from published spec view
- Improve delete error handling with toast notifications
- Manually cascade delete dataset relations
- Refresh root type buttons on entity create/delete
- Clear state cache on dataset delete

## [0.4.1] - 2026-05-21

### Changed
- Add delete button to dataset sidebar

## [0.4.0] - 2026-05-21

### Changed
- Upgrade metaseed to latest main (0.3.3.dev11)
- Add state caching tests to prevent data loss regression
- Use cached state in ensure_dataset_facade to prevent data loss on save
- Add detailed git-style diff view for version history
- Use tabs for overview (History, Comments, Sharing)
- Overview route returns full overview content with version history
- Move history to overview page with diffs, comments/sharing to collapsibles
- Add auto-versioning for datasets on save
- Remove template export feature
- Add import button to dataset page for updating existing datasets
- Add Excel template export/import workflow
- Add threaded comments with reactions to datasets and specs
- …and 15 further changes; see git history.

## [0.3.11] - 2026-05-12

### Changed
- Add toast notification styles for save messages

## [0.3.10] - 2026-05-12

### Changed
- Add YAML spec import and fix explore page spec loading

## [0.3.9] - 2026-05-12

### Changed
- Show version footer on login page

## [0.3.8] - 2026-05-12

### Changed
- Add prompt=consent for offline_access scope

## [0.3.7] - 2026-05-12

### Changed
- Add refresh token support for longer sessions
- Bump urllib3 from 2.6.3 to 2.7.0 (#6)

## [0.3.6] - 2026-05-11

### Changed
- Update metaseed to v0.2.4
- Use ensure_project_facade in all project routes
- Load spec before deserializing tree
- Handle SpecBuilderState format in spec_data
- Support user-defined specs for projects
- Show actual error messages in explorer

## [0.3.5] - 2026-05-11

### Changed
- Show user drafts and published specs in explorer
- Use fixed height viewport for erd-layout pages
- Make erd-layout fill vertical space with flex
- Add erd-layout to full-page layout handling
- Add smoke tests for explorer and static assets
- Install all extras in CI for dev dependencies
- Include metaseed CSS for explorer layout styles
- Correct erd-common.js path in explorer template

## [0.3.4] - 2026-05-08

### Changed
- Reinstall package on deploy for clean version
- Fetch tags in deploy script for clean versions
- Use base.html for chat and explore pages
- Update metaseed to v0.2.3, removes vulnerable deps
- Update metaseed to v0.2.2
- Reduce code duplication in UI routes and helpers
- Correct health check URL and add version to response
- Allow systemctl status with flags in sudoers

## [0.3.3] - 2026-05-07

### Changed
- Add import/export and single entity field support

## [0.3.2] - 2026-05-07

### Changed
- Pin metaseed to v0.2.0

## [0.3.1] - 2026-05-07

### Changed
- Improve workspace and project UI styling
- Force git fetch to handle tag conflicts
- Improve deploy script robustness and error handling
- Bump python-multipart from 0.0.26 to 0.0.27 (#5)
- Bump mako from 1.3.11 to 1.3.12 (#4)

## [0.3.0] - 2026-05-06

### Changed
- Add workspace members and spec draft integration
- Add Explorer tool and dark header navigation
- Add delete button for spec drafts
- Use window.entities instead of const for spec builder
- Use calc height for layouts and make version text visible
- Use height 100% for full-page layouts
- Make hub-main a flex container for full-page layouts
- Add version_info to spec builder templates
- Use flex layout instead of fixed height for full-page layouts
- Move footer inside hub-layout so it's visible
- Host vis-network locally instead of CDN
- Include commit info in version display

## [0.2.0] - 2026-05-04

### Changed
- Use git reset instead of pull in deploy script
- Add /version endpoint
- Add version_info to shared render_template
- Add CI/CD badges to README
- Ignore database tests in CI, add live link to README
- Display package version in footer
- Update test imports for serialize/deserialize_tree
- Clean up README
- Consolidate UI code and add security hardening
- Remove unused valid_count variable
- Remove debug logging
- Use metaseed's build_graph for proper ISA relationship visualization
- …and 90 further changes; see git history.

## [0.1.0] - 2026-05-01

### Changed
- UI improvements and infrastructure hardening
- Look for examples in /app/examples on server
- Add load example data button and make delete button visible
- Use alias for csrf_token form field
- Accept CSRF token from form data in addition to header
- Remove debug logging
- Support all OIDC signing algorithms from discovery
- Debug: add token verification error logging
- Debug: add token exchange error logging
- Use OIDC discovery for auth endpoints
- Use generic OIDC instead of Keycloak-specific auth
- Ignore app user home files
- …and 55 further changes; see git history.

